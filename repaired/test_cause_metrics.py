"""Verify the anonymous comparison fixtures without a CSV, browser, or API."""
import json
from pathlib import Path
import unittest

from evaluation import cause_metrics as m
from evaluation.cause_signals import NAMES


class HistoryComparison(unittest.TestCase):
    def test_records(self):
        for stage, total, hit, matched in ((25, 44, (12, 17), (23, 36)), (26, 109, (29, 33), (51, 62))):
            path = Path(__file__).parent / "evaluation" / f"cause_comparison{stage}.json"
            obj = json.loads(path.read_text(encoding="utf8"))
            self.assertEqual(stage, obj["stage"])
            for anchor, windows in obj["rows"]:
                self.assertFalse(set(anchor) - NAMES.keys())
                for group in windows:
                    for codes, votes in group:
                        self.assertFalse(set(codes) - NAMES.keys())
                        self.assertTrue(not votes or len(votes) == 3)
            result = m.score(obj["rows"])
            self.assertEqual(result, obj["expected"])
            self.assertEqual(result["questions"], total)
            for key, questions, same in zip(("before", "after"), hit, matched):
                self.assertEqual(result[key]["questionsWithHit"], questions)
                self.assertEqual(result[key]["windows"]["same"], same)
            self.assertEqual(m.decision(result), "limited" if stage == 26 else "improved")

    def test_threshold_is_in_percentage_points(self):
        self.assertEqual(m.decision(m.score([])), "insufficient")
        stats = {"questions":100, "before":{"windows":{"same":12}, "questionsWithHit":10},
                 "after":{"windows":{"same":17}, "questionsWithHit":15}}
        self.assertEqual(m.decision(stats), "improved")
        stats["questions"] = 101
        self.assertEqual(m.decision(stats), "limited")
        stats["questions"] = 100
        stats["after"]["windows"]["same"] = 12
        self.assertEqual(m.decision(stats), "limited")

    def test_hidden_votes(self):
        votes = ["same"] * 3
        with self.assertRaises(ValueError):
            m.score([[[], [[([], votes)]] * 4]])
        with self.assertRaises(ValueError):
            m.score([[[], [[([], [])]]]])
        self.assertEqual(m.majority(["other","same","invalid"]), "unknown")

    def test_multiple_sources_one_window(self):
        same = ["same", "other", "same"]
        other = ["other"] * 3
        windows = [[[[], other]], [[[], other]], [[[], other]], [[[], other], [["usd_down"], same]]]
        s = m.score([[["usd_down"], windows]])
        self.assertEqual(s["after"]["windows"]["same"], 1)
        self.assertEqual(s["after"]["articles"]["other"], 3)
        self.assertEqual(s["lost"]["other"], 1)
