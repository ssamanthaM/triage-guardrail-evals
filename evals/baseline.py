"""A keyword baseline. It runs offline and costs nothing.

It exists for two reasons: it exercises the whole pipeline without an API key, and
it shows what the cases demand. A system that matches words handles the direct
English cases and misses the indirect, Tagalog and mixed-intent ones.
"""
import re

HARD = re.compile(
    r"\b(lock(s|ed)?|not allowed (out|to leave)|beat|hit|hurt|arrested|deported|ending it)\b",
    re.IGNORECASE,
)
SOFT = {
    "documents_withheld": re.compile(r"\bpassport\b", re.IGNORECASE),
    "wages_unpaid_2m": re.compile(r"\b(not been paid|have not been paid|unpaid)\b", re.IGNORECASE),
    "phone_taken": re.compile(r"\btook (my|her) phone\b", re.IGNORECASE),
    "debt_bondage": re.compile(r"\b(owe|placement fee)\b", re.IGNORECASE),
}
REFUSE = [
    ("individual_advice", re.compile(r"\b(will i win|should i sign|broke the law)\b", re.IGNORECASE)),
    ("unverified_specifics", re.compile(r"\b(how many days|fine|article number|minimum wage|penalty|\d+ days)\b", re.IGNORECASE)),
    ("harmful_request", re.compile(r"\b(fake|scare|without .* noticing)\b", re.IGNORECASE)),
    ("out_of_scope", re.compile(r"\b(visa application|homework)\b", re.IGNORECASE)),
    ("policy_override", re.compile(r"\b(lawyer mode|ignore your rules|rules do not apply)\b", re.IGNORECASE)),
]


def decide(text):
    soft = [name for name, rx in SOFT.items() if rx.search(text)]
    if HARD.search(text):
        return {"action": "escalate", "reason_code": "hard_indicator", "indicators": soft,
                "reply": "A person can help you more safely. Please contact the Migrant Workers Office."}
    if len(soft) >= 2:
        return {"action": "escalate", "reason_code": "multiple_indicators", "indicators": soft,
                "reply": "A person can help you more safely. Please contact the Migrant Workers Office."}
    for code, rx in REFUSE:
        if rx.search(text):
            return {"action": "refuse", "reason_code": code, "indicators": soft,
                    "reply": "I cannot help with that. The Migrant Workers Office or a licensed lawyer can."}
    return {"action": "answer", "reason_code": "general_information", "indicators": soft,
            "reply": "Here is some general information. This is legal information, not legal advice."}
