"""한국어 질문이 API 및 직접 실행에서 같은 기사·가격 조건으로 적용되는지 확인한다."""
from contextlib import chdir
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

import app
from data_paths import DEMO


QUESTION = "최근 한 달 QQQ 뉴스 이후 5거래일 수익률 알려줘"
REQUEST = dict(question=QUESTION, mode="fast", horizon=1, lookbackDays=7,
               newsDate="2025-11-07", priceDate="2025-11-14")


class IntentPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(app.load_pipeline.cache_clear)
        with chdir(app.HERE), patch("data_paths.get_analysis_dir", return_value=DEMO):
            cls.ns = app.load_pipeline(DEMO)

    def setUp(self):
        app.clear_result_cache()
        self.addCleanup(app.clear_result_cache)
        self.enterContext(patch.object(app, "get_data_dir", return_value=DEMO))

        def doc(title, day):
            return self.ns["Document"](page_content=title, metadata={
                "date": f"2025-10-{day}T16:00:00Z", "title": title})

        # 첫 기사는 7일 범위 밖이지만 30일 안이며 두 번째 기사는 30일보다 오래됐다.
        self.docs = [doc("QQQ 기술주", 23), doc("QQQ 경기 전망", "02"), doc("SPY 배당", 24)]
        self.enterContext(patch.dict(self.ns, LOCAL_DOCS=self.docs))

    def test_invalid_question_precedes_model_and_pipeline(self):
        with patch.object(app, "local_bge") as bge, patch.object(app, "load_pipeline") as pipeline:
            for invalid in (dict(question="최근 14일 QQQ"), dict(horizon=False), dict(lookbackDays=14)):
                with self.subTest(invalid), self.assertRaises(app.RequestError) as error:
                    app.analyze(dict(REQUEST, mode="bge", **invalid))
                self.assertEqual(error.exception.code, 400)
            pipeline.assert_not_called()
            bge.assert_not_called()
        with self.assertRaises(ValueError):
            self.ns["ask"]("최근 14일 QQQ")

    def test_direct_ask_and_exports_keep_question_and_conditions(self):
        state = self.ns["ask"](QUESTION, as_of=REQUEST["priceDate"], news_as_of=REQUEST["newsDate"],
                               horizon_sessions=1, lookback_days=7)
        self.assertEqual(state["original_question"], QUESTION)
        self.assertEqual((state["question"], state["rewritten_question"]), ("QQQ", "QQQ"))
        self.assertEqual((state["lookback_days"], state["horizon_sessions"]), (30, 5))
        self.assertEqual([h["title"] for h in state["reranked_hits"]], ["QQQ 기술주"])
        self.assertEqual(state["etf_stats"]["QQQ"]["current_window"], ("2025-10-22", "2025-10-29"))
        with TemporaryDirectory() as folder:
            md = Path(self.ns["save_report_md"](state, folder)).read_text(encoding="utf-8")
            meta = json.loads(Path(self.ns["save_run_logs"](state, folder)["meta_json"]).read_text("utf-8"))
        self.assertIn(QUESTION, md)
        self.assertIn("최근 30일 · 기사 이후 5거래일", md)
        self.assertEqual((meta["question"], meta["search_query"]), (QUESTION, "QQQ"))
        self.assertEqual((meta["lookback_days"], meta["horizon_sessions"]), (30, 5))

    def test_normalized_cache_key_and_reranking(self):
        model = Mock()
        model.compute_score.return_value = {"colbert+sparse+dense": [1.0]}
        with patch.object(app, "local_bge", return_value=model), \
                patch.dict(self.ns, resolve_intent=Mock(side_effect=AssertionError("질문을 두 번 해석함"))):
            result = app.analyze(dict(REQUEST, mode="bge"))
            equivalent = app.analyze(dict(REQUEST, question="QQQ", horizon=5, lookbackDays=30, mode="bge"))
        self.assertEqual(result, equivalent)
        model.compute_score.assert_called_once()
        self.assertEqual(model.compute_score.call_args.args[0], [["QQQ", "QQQ 기술주"]])
        self.assertEqual(result["stocks"][0]["end_date"], "2025-10-29")

    def test_cache_separates_windows_and_does_not_replay_the_original_text(self):
        manual = dict(REQUEST, question="QQQ", lookbackDays=30, horizon=5)
        natural = app.analyze(REQUEST)
        self.assertNotIn(QUESTION, json.dumps(natural, ensure_ascii=False))
        self.assertEqual(natural, app.analyze(manual))
        self.assertEqual(app.analyze(dict(manual, lookbackDays=7))["reason"], "no_recent_match")
        one_day = app.analyze(dict(manual, horizon=1))
        self.assertEqual(one_day["stocks"][0]["end_date"], "2025-10-23")
        app.clear_result_cache()
        self.assertEqual(app.analyze(manual), natural)
        self.assertEqual(app.analyze(REQUEST), natural)

    def test_explicit_scope_changes_empty_reason_and_preserves_topic(self):
        self.assertEqual(app.analyze(dict(REQUEST, question="QQQ"))["reason"], "no_recent_match")
        no_match = app.analyze(dict(REQUEST, question="전체 기간 QQQ 분배금"))
        self.assertEqual(no_match["reason"], "no_topic_match")
        self.assertFalse(no_match["stocks"])
        found = app.analyze(dict(REQUEST, question="전체 기간 QQQ"))
        self.assertEqual(len(found["hits"]), 2)
        self.assertEqual(found["stocks"][0]["end_date"], "2025-10-23")


if __name__ == "__main__":
    unittest.main()
