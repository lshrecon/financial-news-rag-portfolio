"""로컬 분석 응답 캐시 검증. 실제 데이터, 모델, 네트워크를 사용하지 않는다."""
from concurrent.futures import ThreadPoolExecutor
from email.message import Message
from io import BytesIO
from pathlib import Path
from threading import Barrier
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import app


class ResultCacheTests(unittest.TestCase):
    def setUp(self):
        app.clear_result_cache()
        self.addCleanup(app.clear_result_cache)
        self.request = dict(question="QQQ", mode="fast", horizon=3,
                            newsDate="2025-11-07", priceDate="2025-11-14")
        self.ns = dict(DATA_DIR=Path("old"), LOCAL_DOCS=[], price_df=object(),
                       CFG=SimpleNamespace(include_related_pool=True), ask=Mock())
        self.ns["ask"].return_value = dict(
            reranked_hits=[], fused_hits=[], rerank_status="ok", final_answer="결과",
            price_window_status={"QQQ": {"historical_stats": {"n": 1}}}, historical_evidence={})
        self.dataset = self.enterContext(patch.object(app, "get_data_dir", return_value=self.ns["DATA_DIR"]))
        self.enterContext(patch.object(app, "load_pipeline", return_value=self.ns))
        self.bge = self.enterContext(patch.object(app, "local_bge"))

    def run_query(self, **options):
        return app.analyze({**self.request, **options})

    def test_reuse_matches_validated_input_and_keeps_nested_values_private(self):
        result = self.run_query()
        result["stocks"][0]["historical_stats"]["n"] = 100
        copied = self.run_query(question=" QQQ ", lookbackDays=0, version="old")
        self.assertEqual(copied["stocks"][0]["historical_stats"]["n"], 1)
        self.ns["ask"].assert_called_once()
        for option in (dict(question="SPY"), dict(newsDate="2025-11-06"),
                       dict(priceDate="2025-11-15"), dict(horizon=1), dict(lookbackDays=7),
                       dict(mode="bge")):
            self.run_query(**option)
            self.run_query(**option)
        self.assertEqual(self.ns["ask"].call_count, 7)
        self.bge.assert_called_once()

    def test_version_and_validation_checked_before_reuse(self):
        self.run_query(horizon=1)
        with self.assertRaises(app.RequestError) as error:
            self.run_query(version="previous", horizon=1)
        self.assertEqual(error.exception.code, 409)
        with self.assertRaises(app.RequestError):
            self.run_query(horizon=True)
        self.ns["ask"].assert_called_once()
        self.dataset.return_value = self.ns["DATA_DIR"] = Path("next")
        self.run_query(horizon=1)
        self.ns["LOCAL_DOCS"] = []
        self.run_query(horizon=1)
        self.ns["price_df"] = object()
        self.run_query(horizon=1)
        self.assertEqual(self.ns["ask"].call_count, 4)

    def test_model_error_and_fallback_are_retried(self):
        state = self.ns["ask"].return_value
        self.ns["ask"].side_effect = [RuntimeError(), dict(state, rerank_status="disabled"), state]
        with self.assertRaises(RuntimeError):
            self.run_query(mode="bge")
        for _ in range(3):
            self.run_query(mode="bge")
        self.assertEqual(self.ns["ask"].call_count, 3)

    def test_lru_promotes_hits_and_skips_oversized_payloads(self):
        with patch.object(app, "RESULT_LIMIT", 2):
            for symbol in ("QQQ", "SPY", "QQQ", "GLD", "QQQ", "SPY"):
                self.run_query(question=symbol)
        self.assertEqual(self.ns["ask"].call_count, 4)
        with patch.object(app, "MAX_RESULT_BYTES", 1):
            self.run_query(question="XLF")
            self.run_query(question="XLF")
        self.assertEqual(self.ns["ask"].call_count, 6)

    def test_concurrent_repeats_run_once(self):
        start = Barrier(4, timeout=10)

        def request(_):
            start.wait()
            return self.run_query(mode="bge")

        with ThreadPoolExecutor(max_workers=4) as pool:
            responses = list(pool.map(request, range(4)))
        self.ns["ask"].assert_called_once()
        self.bge.assert_called_once()
        self.assertTrue(all(value == responses[0] for value in responses))

    def test_clear_endpoint_requires_same_origin_and_empty_json(self):
        def clear(origin="http://127.0.0.1:5555", body=b"{}"):
            handler = object.__new__(app.Handler)
            handler.server = SimpleNamespace(server_port=5555)
            handler.command, handler.path = "POST", "/api/clear-cache"
            handler.headers = Message()
            handler.headers["Host"] = "127.0.0.1:5555"
            handler.headers["Origin"] = origin
            handler.headers["Content-Type"] = "application/json"
            handler.headers["Content-Length"] = str(len(body))
            handler.rfile, handler._respond = BytesIO(body), Mock()
            handler._dispatch()
            handler._respond.assert_called_once_with(200, {"cleared": True})

        self.run_query()
        with self.assertRaises(app.RequestError) as error:
            clear(origin="https://example.invalid")
        self.assertEqual(error.exception.code, 403)
        with self.assertRaises(app.RequestError):
            clear(body=b'{"unused":1}')
        self.run_query()
        self.ns["ask"].assert_called_once()
        clear()
        self.run_query()
        self.assertEqual(self.ns["ask"].call_count, 2)


if __name__ == "__main__":
    unittest.main()
