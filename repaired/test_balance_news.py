"""Offline tests for sparse-date collection and cache reuse."""
from contextlib import redirect_stdout
from datetime import date
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import balance_news as b
from update_data import NEWS_FIELDS, UpdateError, read_rows


def row(i, day=9, title=None, publisher=None, query=None):
    return dict.fromkeys(NEWS_FIELDS, "") | {
        "title": title or f"뉴욕증시 주간 전망 {i}",
        "published_at_utc": f"2025-03-{day:02d}T16:00:00+00:00",
        "naver_link": f"https://news.example/{i}",
        "original_link": f"https://{publisher or i}.example/{i}",
        "query_used": query or b.QUERIES[0],
    }


class TestBalance(unittest.TestCase):
    def test_thin_only_with_new_york_boundaries(self):
        original = [row(1, 8), row(2, 8), row(3, 10)]
        dst = dict(row(4), published_at_utc="2025-03-10T03:59:59+00:00")
        same_day = dict(row(5), published_at_utc="2025-03-10T04:00:00+00:00")
        later = dict(row(6), published_at_utc="2025-03-10T16:00:01+00:00")
        candidates = [row(7, 7), row(8, 8), dst, same_day, later, row(9, 11)]
        self.assertEqual(b.count_days(original)[date(2025, 3, 9)], 0)
        self.assertEqual(b.select(original, candidates, 2), [dst, same_day])
        self.assertEqual(len(original), 3)

    def test_duplicate_or_unusable_candidate(self):
        original = [row(1, 8), row(2), row(3, 10)]
        bad = [dict(row(4), naver_link=row(2)["naver_link"]),
               row(5, title="뉴욕 증시 ...주간 전망 2"),
               row(6, title="야구 경기"), dict(row(7), original_link="javascript:bad"),
               dict(row(8), naver_link="https://sports.naver.com/news"),
               row(9, title="지역 문화제", query="경제") | {"description": "금리"}]
        self.assertEqual(b.select(original, [*bad, row(10), row(10)]), [row(10)])

    def test_cap_and_idempotence(self):
        original = [row(1, 8), row(2, 10)]
        pool = [row(i) for i in range(3, 12)] + [
            row(i, publisher="shared", query=b.QUERIES[1]) for i in range(12, 23)]
        added = b.select(original, pool)
        self.assertEqual(len(added), 6)
        self.assertEqual(sum(b.publisher(x) == "shared.example" for x in added), 2)
        self.assertEqual(b.select(original + added, pool), [])
        self.assertEqual(len(b.select(original, pool, 3)), 3)

    def test_skip_repeat_requests_and_invalid_item(self):
        item = dict(title="뉴욕증시", description="금리", link="https://a.example/a",
                    pubDate="Mon, 10 Mar 2025 16:00:00 +0000")
        with TemporaryDirectory() as tmp, patch.object(b, "CACHE", Path(tmp)), \
                patch.object(b, "naver_headers", return_value={}) as auth, \
                patch.object(b, "fetch_page", return_value=([{}, item], 2)) as fetch, \
                redirect_stdout(StringIO()):
            for _ in range(2):
                b.fetch_series(date(2025, 3, 9), ["q"])
            self.assertEqual(len(list(read_rows(b.cache_path("q"), NEWS_FIELDS))), 1)
            fetch.assert_called_once()
            auth.assert_called_once()

    def test_error_never_commits_partial_cache(self):
        with TemporaryDirectory() as tmp, patch.object(b, "CACHE", Path(tmp)), \
                patch.object(b, "naver_headers", return_value={}), \
                patch.object(b, "fetch_page", return_value=([{}], 1)):
            with self.assertRaises(UpdateError):
                b.fetch_series(date(2025, 3, 9), ["q"])
            self.assertFalse(b.cache_path("q").exists())


if __name__ == "__main__":
    unittest.main()
