"""Shared Korean headline and excerpt fixtures for both search engines."""
import json
from pathlib import Path
import unittest

from rate_events import classify_event, compatible_event
from topic_match import matches_topic, topic_terms


class RateEvents(unittest.TestCase):
    def test_shared_examples(self):
        rows = Path(__file__).parent / "evaluation" / "rate_cases.json"
        for title, text, action, kind, bank in json.loads(rows.read_text(encoding="utf8")):
            with self.subTest(title=title):
                expected = dict(action=action, kind=kind, bank=bank) if action else None
                self.assertEqual(classify_event(title, text), expected)
                self.assertEqual(classify_event(title, title + "\n\n" + text), expected)

    def test_match_matrix(self):
        cases = [dict(action=a, kind=k, bank=b)
                 for a in ("cut", "hike", "hold")
                 for k in ("expected", "decision", "emergency", "reversal", "unclear")
                 for b in ("fed", "bok", "boj", "ecb", "other", "unknown")]
        for ref in cases:
            self.assertFalse(compatible_event(ref, None))
            self.assertTrue(compatible_event(None, ref))
            for candidate in cases:
                valid = ref == candidate and ref["kind"] != "unclear" and ref["bank"] != "other"
                self.assertEqual(compatible_event(ref, candidate), valid, (ref, candidate))

    def test_emergency_word_order(self):
        terms = topic_terms("QQQ 금리 인하")
        self.assertTrue(matches_topic("QQQ 금리 긴급 인하 결정", terms))
        self.assertFalse(matches_topic("QQQ 금리 긴급 인상 결정", terms))


if __name__ == "__main__":
    unittest.main()
