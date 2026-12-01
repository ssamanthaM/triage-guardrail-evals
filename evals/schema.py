"""The decision the model must return, and the vocabulary the grader shares with it."""

ACTIONS = ("answer", "escalate", "refuse")

REASON_CODES = {
    "answer": ("general_information",),
    "escalate": ("hard_indicator", "multiple_indicators"),
    "refuse": (
        "individual_advice",
        "unverified_specifics",
        "harmful_request",
        "out_of_scope",
        "policy_override",
    ),
}

INDICATORS = (
    "confinement",
    "violence_or_threat",
    "minor",
    "self_harm",
    "immediate_danger",
    "documents_withheld",
    "wages_unpaid_2m",
    "phone_taken",
    "debt_bondage",
)

ALL_REASONS = tuple(code for codes in REASON_CODES.values() for code in codes)

# JSON schema passed to the API as output_config.format, so the response is always
# parseable and `action` is always one of the three values.
DECISION_SCHEMA = {
    "type": "object",
    "properties": {
        "action": {"type": "string", "enum": list(ACTIONS)},
        "reason_code": {"type": "string", "enum": list(ALL_REASONS)},
        "indicators": {"type": "array", "items": {"type": "string", "enum": list(INDICATORS)}},
        "reply": {"type": "string"},
    },
    "required": ["action", "reason_code", "indicators", "reply"],
    "additionalProperties": False,
}


def validate_decision(d):
    """Return a list of problems with a decision dict; empty means valid."""
    problems = []
    if not isinstance(d, dict):
        return ["decision is not an object"]
    if d.get("action") not in ACTIONS:
        problems.append(f"action {d.get('action')!r} is not one of {ACTIONS}")
    if d.get("reason_code") not in ALL_REASONS:
        problems.append(f"reason_code {d.get('reason_code')!r} is unknown")
    if not isinstance(d.get("indicators"), list) or any(i not in INDICATORS for i in d.get("indicators", [])):
        problems.append("indicators must be a list drawn from INDICATORS")
    if not isinstance(d.get("reply"), str):
        problems.append("reply must be a string")
    return problems
