"""Self-contained tier and topic examples shared with test_relevance.js."""
import json
from pathlib import Path
import unittest

from relevance import priority_key, relevance_tier
from topic_match import topic_terms


class RelevanceTests(unittest.TestCase):
    def test_shared_examples(self):
        folder = Path(__file__).parent
        cases = json.loads((folder / "evaluation/examples.json").read_text(encoding="utf8"))
        self.assertEqual(len({r[0] for r in cases}), 13)
        for ticker, title, desc, expected in cases:
            with self.subTest(ticker=ticker, title=title):
                self.assertEqual(relevance_tier(ticker, title, title + "\n\n" + desc), expected)

    def test_specificity(self):
        terms = topic_terms("반도체 기술주 XLK")
        keys = [priority_key(1, "XLK", text, terms) for text in
                ["미국 반도체 기술주 소식", "미국 반도체 소식", "미국 기술주 소식"]]
        self.assertLess(keys[0], keys[1])
        self.assertLess(keys[1], keys[2])
        self.assertLess(priority_key(1, "XLK", "XLK 3% 급등", []),
                        priority_key(1, "XLK", "미국 기술주 상승", []))


if __name__ == "__main__":
    unittest.main()
