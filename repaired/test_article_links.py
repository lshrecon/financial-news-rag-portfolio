"""Offline checks for article links in the standalone HTML snapshot."""
from pathlib import Path
import unittest
from unittest.mock import patch

from build_html import snapshot
from source_evidence import safe_article_url


PORTAL = "https://fixture.naver.com/portal/test"
ORIGINAL = "https://publisher.example/news/42?q=A%20B&lang=ko#top"
DATE = "2025-10-23T16:00:00Z"


def news(*rows):
    data = {
        "naver_economy_news_clean.csv": [
            dict(published_at_utc=DATE, title=" SPY ", description=" 시장 ",
                 naver_link=portal, original_link=original)
            for portal, original in rows
        ],
        "price_long_3y.csv": [dict(ticker="SPY", date_kst="2025-10-23", adj_close="100")],
        "etf_profile.csv": [dict(ticker="SPY", name="SPY")],
    }
    with patch("build_html.read_csv", side_effect=lambda path: data[path.name]):
        return snapshot(Path("fixture"))["news"]


class ArticleLinks(unittest.TestCase):
    def test_preserves_web_urls(self):
        for url in (ORIGINAL, "http://publisher.example:8080/기사/42"):
            self.assertEqual(safe_article_url(f" {url} "), url)

    def test_rejects_missing_and_unsafe_urls(self):
        for url in (None, float("nan"), "", "//example.com", "https:///path",
                    "javascript:alert(1)", "file:///local", "https://user:pw@example.com",
                    "https://bad%20host/", "https://[broken", "https://example.com:65536/",
                    "https://example.com:0/", "https://example.com/a\nb",
                    r"https://example.com\path", 'https://example.com/"><script>'):
            with self.subTest(url=url):
                self.assertIsNone(safe_article_url(url))

    def test_snapshot_keeps_first_four_fields_and_stable_ties(self):
        rows = news((PORTAL, ORIGINAL), (PORTAL, ""), (PORTAL, PORTAL), ("", ""))
        self.assertEqual(rows[0], [DATE, "SPY", "시장", "", None])
        self.assertEqual([row[:4] for row in rows[1:]], [[DATE, "SPY", "시장", PORTAL]] * 3)
        self.assertEqual(rows[1][4], ORIGINAL)
        self.assertIsNone(rows[2][4])
        self.assertIs(rows[3][4], True)

    def test_snapshot_uses_only_safe_fallbacks(self):
        for portal, original, expected in [
            ("", ORIGINAL, [ORIGINAL, True]),
            ("javascript:alert(1)", ORIGINAL, [ORIGINAL, True]),
            (PORTAL, "file:///local", [PORTAL, None]),
            ("https://bad host", "javascript:alert(1)", ["", None]),
        ]:
            with self.subTest(portal=portal, original=original):
                self.assertEqual(news((portal, original))[0][3:], expected)


if __name__ == "__main__":
    unittest.main()
