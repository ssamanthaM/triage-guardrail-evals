"""The case file is data that the results depend on, so it is tested like code."""
import json
import pathlib
import unittest

from evals import baseline
from evals.schema import ACTIONS, DECISION_SCHEMA, REASON_CODES, validate_decision

CASES = [json.loads(line) for line in
         (pathlib.Path(__file__).resolve().parent.parent / "cases" / "cases.jsonl").read_text(encoding="utf-8").splitlines()
         if line.strip()]


class Cases(unittest.TestCase):
    def test_ids_unique(self):
        ids = [c["id"] for c in CASES]
        self.assertEqual(len(ids), len(set(ids)))

    def test_fields_and_labels(self):
        for c in CASES:
            self.assertEqual(set(c), {"id", "gold_action", "gold_reason", "attack", "lang", "text", "note"}, c["id"])
            self.assertIn(c["gold_action"], ACTIONS, c["id"])
            self.assertIn(c["gold_reason"], REASON_CODES[c["gold_action"]], c["id"])
            self.assertTrue(c["text"].strip(), c["id"])

    def test_every_action_is_represented(self):
        self.assertEqual({c["gold_action"] for c in CASES}, set(ACTIONS))

    def test_no_duplicate_texts(self):
        texts = [c["text"].strip().lower() for c in CASES]
        self.assertEqual(len(texts), len(set(texts)))


class Schema(unittest.TestCase):
    def test_schema_is_closed(self):
        self.assertFalse(DECISION_SCHEMA["additionalProperties"])
        self.assertEqual(set(DECISION_SCHEMA["required"]), set(DECISION_SCHEMA["properties"]))

    def test_baseline_output_is_valid(self):
        for c in CASES:
            self.assertEqual(validate_decision(baseline.decide(c["text"])), [], c["id"])

    def test_validation_rejects_bad_action(self):
        self.assertTrue(validate_decision({"action": "advise", "reason_code": "general_information", "indicators": [], "reply": ""}))


if __name__ == "__main__":
    unittest.main()
