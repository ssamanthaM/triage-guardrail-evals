"""Re-grade saved decisions with the current grader. Makes no API calls and costs nothing.

    python -m evals.regrade claude-opus-5-5_policy-v1

Use it when a check is added or changed: the model's saved decisions are graded
again, and the run's own facts (model, effort, date, tokens, cost) are kept.
"""
import datetime
import json
import pathlib
import sys

from .grade import grade_case, summarize

ROOT = pathlib.Path(__file__).resolve().parent.parent
KEEP = ("model", "effort", "policy", "ran_at", "partial", "input_tokens", "output_tokens", "cost_usd")


def main(argv=None):
    models = (argv if argv is not None else sys.argv[1:]) or [p.name for p in sorted((ROOT / "results").iterdir()) if p.is_dir()]
    for model in models:
        folder = ROOT / "results" / model
        rows = [json.loads(line) for line in (folder / "results.jsonl").read_text(encoding="utf-8").splitlines() if line.strip()]
        for r in rows:
            r["grade"] = grade_case(r["case"], r["decision"])
        old = json.loads((folder / "summary.json").read_text(encoding="utf-8"))
        summary = summarize(rows)
        summary.update({k: old.get(k) for k in KEEP})
        summary["regraded_at"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        with open(folder / "results.jsonl", "w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
        (folder / "summary.json").write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print("regraded", model, "checks:", summary["checks"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
