"""Use the same sentence fixtures in Python and the portable browser build."""
import json
from pathlib import Path
import unittest

from query_intent import parse_intent, resolve_intent


DATA = Path(__file__).with_name("evaluation")
CASES = json.loads((DATA / "intent_cases.json").read_text(encoding="utf8"))["cases"]
EDGES = json.loads((DATA / "intent_edges.json").read_text(encoding="utf8"))


class QueryIntentTest(unittest.TestCase):
    def test_manual_equivalents(self):
        for case in CASES:
            with self.subTest(question=case["question"]):
                self.assertEqual(resolve_intent(case["question"], 3, case.get("initialDays", 7)),
                                 (case["query"], case["horizon"], case["lookbackDays"]))

    def test_preserve_defaults_and_whole_archive(self):
        self.assertEqual(resolve_intent("QQQ", 20, 30), ("QQQ", 20, 30))
        self.assertEqual(resolve_intent("전체 기간 QQQ", 10, 7), ("QQQ", 10, 0))
        self.assertEqual(resolve_intent("최근 일주일 QQQ", 5, 0), ("QQQ", 5, 7))

    def test_phrases_and_non_period_numbers(self):
        for question, query, days, horizon in EDGES["valid"]:
            with self.subTest(question=question):
                self.assertEqual(parse_intent(question),
                                 dict(query=query, lookbackDays=days, horizon=horizon))

    def test_ambiguous_or_unsupported_questions(self):
        for question in EDGES["invalid"]:
            with self.subTest(question=question), self.assertRaises(ValueError):
                parse_intent(question)


if __name__ == "__main__":
    unittest.main()
