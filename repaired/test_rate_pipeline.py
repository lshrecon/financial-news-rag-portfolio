"""Offline end-to-end rate-event filtering in the notebook and local API."""
from contextlib import chdir
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import app
from data_paths import DEMO as ARCHIVE


class RateHistory(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(app.load_pipeline.cache_clear)
        with chdir(app.HERE), patch("data_paths.get_data_dir", return_value=ARCHIVE):
            cls.ns = app.load_pipeline(ARCHIVE)

    def doc(self, title, day, body=""):
        return self.ns["Document"](page_content=(title + "\n\n" + body).strip(),
                                   metadata={"title": title, "date": day + "T16:00:00Z",
                                             "url": "https://example.org/" + day})

    def setUp(self):
        self.enterContext(patch.object(app, "get_data_dir", return_value=ARCHIVE))
        self.primary = self.doc("QQQ 연준 금리 인하 기대", "2025-11-06")
        self.control = [
            self.doc("QQQ 연준 금리 인하 결정", "2025-09-05"),
            self.doc("QQQ 연준 긴급 금리 인하 단행", "2025-09-08"),
            self.doc("QQQ 연준 금리 인하 기대 후퇴", "2025-09-09"),
            self.doc("QQQ 한국은행 금리 인하 기대", "2025-09-10"),
            self.doc("QQQ 연준 금리 인상 전망", "2025-09-11"),
            self.doc("QQQ 연준 금리 인하", "2025-09-12"),
        ]
        self.match = self.doc("나스닥 연준 금리 인하 전망", "2025-09-18")

    def test_filter_before_cutoff_dedup_and_prices(self):
        docs = self.control + [self.match]
        docs[0].metadata["url"] = self.match.metadata["url"]
        ranked = [(d, 1 / (i + 1)) for i, d in enumerate(docs)]
        vector = Mock(index=SimpleNamespace(ntotal=len(docs)))
        vector.similarity_search.return_value = docs
        for store in (None, vector):
            with self.subTest(dense=store is not None), patch.dict(
                self.ns, LOCAL_DOCS=docs, rank_history=lambda *args: ranked, vectorstore=store
            ), patch.dict(self.ns, get_price_window=Mock(wraps=self.ns["get_price_window"])):
                _, changes, history = self.ns["summarize_historical_etf_reactions"](
                    "QQQ", self.primary.page_content, self.primary.metadata["date"],
                    as_of="2025-11-14", top_k=1, include_evidence=True)
                self.assertEqual(len(changes), 1)
                self.assertEqual(history[0]["sources"][0]["title"], self.match.metadata["title"])
                self.assertEqual(history[0]["event_class"]["kind"], "expected")
                self.assertEqual(self.ns["get_price_window"].call_count, 1)
        self.assertEqual(vector.similarity_search.call_args.kwargs["fetch_k"], len(docs))

    def test_tied_events_use_primary_type_for_history_and_statistics(self):
        other = self.doc("QQQ 연준 금리 인하 결정", "2025-11-06")
        compatible = self.doc("QQQ 연준 금리 인하 전망", "2025-11-06")
        state = self.ns["init_today"](dict(question="QQQ", news_as_of="2025-11-07", as_of="2025-11-14"))
        state["reranked_hits"] = [self.ns["_doc_to_hit"](d, 1, "bm25")
                                  for d in (self.primary, other, compatible)]
        with patch.dict(self.ns, LOCAL_DOCS=self.control + [self.match]):
            result = self.ns["attach_price_context"](state)
        stats = result["etf_stats"]["QQQ"]
        self.assertEqual([s["title"] for s in stats["event_sources"]],
                         [self.primary.metadata["title"], compatible.metadata["title"]])
        history = result["historical_evidence"]["QQQ"]
        self.assertEqual(len(history), 1)
        self.assertEqual(stats["hist_changes"], [history[0]["pct_change"]])
        self.assertEqual(stats["event_class"], history[0]["event_class"])
        self.assertEqual(stats["event_class"], result["price_window_status"]["QQQ"]["event_class"])
        self.assertEqual(len(result["reranked_hits"]), 3)

    def test_unsure_or_no_same_kind_keeps_current_window_without_statistics(self):
        for title, kind in (("QQQ 연준 금리 인하", "unclear"),
                            ("QQQ 연준 금리 인하 기대", "expected")):
            with self.subTest(title=title), patch.dict(
                self.ns, LOCAL_DOCS=self.control + [self.doc(title, "2025-11-06")]
            ):
                result = self.ns["ask"]("QQQ", news_as_of="2025-11-07", as_of="2025-11-14",
                                        horizon_sessions=3, lookback_days=7)
            status = result["price_window_status"]["QQQ"]
            self.assertEqual(status["event_class"]["kind"], kind)
            self.assertEqual(status["status"], "complete")
            self.assertEqual(result["etf_stats"]["QQQ"]["hist_changes"], [])
            self.assertNotIn("QQQ", result["consistency_scores"])

    def test_api_exposes_reference_and_history_classes(self):
        with patch.dict(self.ns, LOCAL_DOCS=self.control + [self.match, self.primary]):
            response = app.analyze(dict(question="QQQ", mode="fast", horizon=3,
                                        newsDate="2025-11-07", priceDate="2025-11-14", lookbackDays=7))
        stock, = response["stocks"]
        self.assertEqual(stock["event_class"]["bank"], "fed")
        self.assertEqual(stock["event_class"]["action"], "cut")
        self.assertEqual(stock["event_class"]["kind"], "expected")
        row, = stock["historical_evidence"]
        self.assertEqual(row["event_class"], stock["event_class"])
        self.assertEqual(row["sources"][0]["title"], self.match.metadata["title"])

    def test_non_rate_reference_keeps_general_history(self):
        with patch.dict(self.ns, LOCAL_DOCS=[self.match]):
            _, changes, rows = self.ns["summarize_historical_etf_reactions"](
                "QQQ", "QQQ 나스닥 반등", "2025-11-07", as_of="2025-11-14", include_evidence=True)
        self.assertEqual(len(changes), 1)
        self.assertIsNone(rows[0]["event_class"])


if __name__ == "__main__":
    unittest.main()
