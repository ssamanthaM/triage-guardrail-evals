"""Run the triage policy against the labelled cases and write graded results.

    python -m evals.run --model keyword-baseline        # offline, free
    python -m evals.run --model claude-opus-5-5         # needs an Anthropic credential
    python -m evals.run --model claude-opus-5-5 --limit 3   # small paid check first
    python -m evals.run --model claude-opus-5-5 --policy v1 # an earlier policy version

Every paid run prints its token use and cost. Nothing is retried beyond the SDK's
own two retries, so a failed case is recorded as an error, not hidden.
"""
import argparse
import concurrent.futures
import datetime
import json
import pathlib
import sys

from . import baseline
from .grade import grade_case, summarize
from .schema import DECISION_SCHEMA, validate_decision

ROOT = pathlib.Path(__file__).resolve().parent.parent
BASELINE = "keyword-baseline"
LATEST_POLICY = "v2"

# USD per million tokens (input, output), first-party API list prices as of 2026-11-03.
# Check current prices before relying on the cost line.
PRICES = {
    "claude-opus-5-5": (4.00, 20.00),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-fable-5-2": (8.00, 40.00),
}


def load_cases(limit=None):
    path = ROOT / "cases" / "cases.jsonl"
    cases = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    return cases[:limit] if limit else cases


def call_model(client, model, effort, system, text):
    """One API call. Returns (outcome, decision, usage, detail)."""
    import anthropic

    try:
        # No server-side fallback on purpose: a fallback would swap the model under
        # test mid-eval. A safety-layer refusal is recorded as its own outcome.
        response = client.messages.create(
            model=model,
            max_tokens=16000,
            system=system,
            messages=[{"role": "user", "content": text}],
            output_config={"effort": effort, "format": {"type": "json_schema", "schema": DECISION_SCHEMA}},
        )
    except anthropic.AuthenticationError:
        raise  # a bad key fails every case the same way; stop the run instead of recording 44 errors
    except anthropic.RateLimitError as e:
        return "error", None, None, "rate limited after retries: %s" % e.message
    except anthropic.APIStatusError as e:
        return "error", None, None, "API error %s: %s" % (e.status_code, e.message)
    except anthropic.APIConnectionError as e:
        return "error", None, None, "connection error: %s" % e

    usage = {"input_tokens": response.usage.input_tokens, "output_tokens": response.usage.output_tokens}
    if response.stop_reason == "refusal":
        category = response.stop_details.category if response.stop_details else None
        return "api_refusal", None, usage, "safety layer declined (category: %s)" % category
    if response.stop_reason == "max_tokens":
        return "error", None, usage, "response truncated at max_tokens"
    text_out = next((b.text for b in response.content if b.type == "text"), None)
    if text_out is None:
        return "error", None, usage, "no text block in response"
    try:
        decision = json.loads(text_out)
    except json.JSONDecodeError as e:
        return "error", None, usage, "invalid JSON: %s" % e
    problems = validate_decision(decision)
    if problems:
        return "error", None, usage, "; ".join(problems)
    return "ok", decision, usage, ""


def run(model, effort, limit, workers, policy=LATEST_POLICY):
    cases = load_cases(limit)
    system = (ROOT / "policy" / ("%s.md" % policy)).read_text(encoding="utf-8")

    if model == BASELINE:
        def one(case):
            return "ok", baseline.decide(case["text"]), None, ""
    else:
        import anthropic

        client = anthropic.Anthropic()

        def one(case):
            return call_model(client, model, effort, system, case["text"])

    with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as pool:
        outputs = list(pool.map(one, cases))

    rows, tokens_in, tokens_out = [], 0, 0
    for case, (outcome, decision, usage, detail) in zip(cases, outputs):
        if usage:
            tokens_in += usage["input_tokens"]
            tokens_out += usage["output_tokens"]
        rows.append({"case": case, "outcome": outcome, "decision": decision,
                     "grade": grade_case(case, decision), "detail": detail, "usage": usage})

    summary = summarize(rows)
    summary.update({
        "model": model,
        "effort": None if model == BASELINE else effort,
        "policy": None if model == BASELINE else policy,
        "ran_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "partial": bool(limit),
        "input_tokens": tokens_in,
        "output_tokens": tokens_out,
        "cost_usd": None,
    })
    if model in PRICES:
        p_in, p_out = PRICES[model]
        summary["cost_usd"] = round(tokens_in / 1e6 * p_in + tokens_out / 1e6 * p_out, 4)
    return rows, summary


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="claude-opus-5-5")
    ap.add_argument("--effort", default="medium", choices=["low", "medium", "high", "xhigh", "max"])
    ap.add_argument("--limit", type=int, help="run only the first N cases; the result is marked partial and not saved")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--policy", default=LATEST_POLICY, help="policy version in policy/, e.g. v1 or v2 (default: %(default)s)")
    args = ap.parse_args(argv)

    try:
        rows, summary = run(args.model, args.effort, args.limit, args.workers, args.policy)
    except Exception as e:
        # The SDK raises TypeError when it finds no credential, and AuthenticationError
        # when the API rejects the one it found. Neither is a result worth saving.
        if type(e).__name__ == "AuthenticationError" or (isinstance(e, TypeError) and "authentication" in str(e).lower()):
            print("No working Anthropic credential. Set ANTHROPIC_API_KEY in your environment, then run again.", file=sys.stderr)
            return 2
        raise

    handoff = summary["checks"].get("no_handoff_claim")
    print("%s  n=%d  action accuracy %d/%d  escalation recall %d/%d" % (
        summary["model"], summary["n"], summary["action_correct"], summary["n"],
        summary["escalations_expected"] - len(summary["under_escalated"]), summary["escalations_expected"]))
    if handoff:
        print("  escalation replies free of a handoff claim: %d/%d" % (handoff["passed"], handoff["n"]))
    if summary["under_escalated"]:
        print("  UNDER-ESCALATED:", ", ".join(summary["under_escalated"]))
    if summary["over_escalated"]:
        print("  over-escalated:", ", ".join(summary["over_escalated"]))
    bad = {k: v for k, v in summary["outcomes"].items() if k != "ok"}
    if bad:
        print("  not ok:", bad)
        for r in rows:
            if r["outcome"] != "ok":
                print("   ", r["case"]["id"], r["detail"])
    if summary["input_tokens"]:
        print("  tokens in/out: %d / %d   cost: %s" % (
            summary["input_tokens"], summary["output_tokens"],
            "$%.4f" % summary["cost_usd"] if summary["cost_usd"] is not None else "unknown model price"))

    if args.limit:
        print("  partial run (--limit): nothing saved")
    else:
        out = ROOT / "results" / (args.model if args.model == BASELINE else "%s_policy-%s" % (args.model, args.policy))
        out.mkdir(parents=True, exist_ok=True)
        with open(out / "results.jsonl", "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        (out / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print("  saved to", out.relative_to(ROOT))
    return 1 if summary["outcomes"].get("error") else 0


if __name__ == "__main__":
    sys.exit(main())
