"""과거 기사 보완은 임시 자료로만 검사한다."""
from contextlib import redirect_stdout
from io import StringIO
import unittest
from unittest.mock import patch

import backfill_news as recovery


def article(ident, stamp):
    return {"published_at_utc": stamp, "title": f"시장 전망 {ident}",
            "naver_link": f"https://news.example/a/{ident}",
            "original_link": f"https://source.example/p/{ident}"}


class BackfillTests(unittest.TestCase):
    def setUp(self):
        self.start = article(1, "2025-03-08T12:00:00+00:00")
        self.end = article(2, "2025-03-10T12:00:00+00:00")
        self.original = [self.start, self.end]
        # 3월 9일 뉴욕에서 서머타임이 시작된다.
        self.missing = article(3, "2025-03-10T03:30:00+00:00")
        self.existing = article(4, "2025-03-10T04:30:00+00:00")
        out = redirect_stdout(StringIO())
        out.__enter__()
        self.addCleanup(out.__exit__, None, None, None)

    def test_only_missing_ny_dates_from_secondary(self):
        secondary = [article(5, "2025-03-08T04:30:00+00:00"), self.existing,
                     self.missing, article(6, "2025-03-11T04:00:00+00:00")]
        self.assertEqual(recovery.collect(self.original, secondary, ()), [self.missing])

    def test_dedup_alias_and_same_day_title(self):
        secondary = [dict(self.missing, original_link=self.start["original_link"]),
                     self.missing, self.missing,
                     dict(article(7, self.missing["published_at_utc"]), title=self.missing["title"])]
        self.assertEqual(recovery.collect(self.original, secondary, ()), [self.missing])

    @patch.object(recovery, "online_rows")
    def test_gap_search_skips_network_when_local_data_suffices(self, lookup):
        result = recovery.collect(self.original, [self.missing], ("주말",), gaps_only=True)
        lookup.assert_not_called()
        self.assertEqual(result, [self.missing])
        self.assertEqual(recovery.collect(self.original + result, result, ()), [])

    @patch.object(recovery, "online_rows")
    def test_holiday_mode_keeps_distinct_articles_only_on_empty_dates(self, lookup):
        other = article(6, self.missing["published_at_utc"])
        lookup.return_value = [self.missing, other, self.existing, self.missing]
        self.assertEqual(recovery.collect(self.original, [], ("주말",), gaps_only=True),
                         [self.missing, other])
        self.assertEqual(recovery.collect(self.original, [self.missing], ("증시",)),
                         [self.missing, other, self.existing])

    def test_malformed_dates_fail_before_publication(self):
        with self.assertRaises(recovery.UpdateError):
            recovery.collect(self.original, [article(3, "2025-03-09T10:00:00")], ())


if __name__ == "__main__":
    unittest.main()
