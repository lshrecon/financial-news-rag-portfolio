"""분석에 쓴 상위 기사와 웹 화면의 추가 후보를 분리하는 회귀 검사."""
import unittest
from contextlib import chdir
from unittest.mock import Mock, patch

import app
from data_paths import DEMO as ARCHIVE


def document(ns, key, title, date="2025-11-07T18:00:00Z"):
    return ns["Document"](page_content=title, metadata={
        "date": date, "url": f"https://example.org/{key}", "title": title})


class RelatedPool(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.addClassCleanup(app.load_pipeline.cache_clear)
        with chdir(app.HERE), patch("data_paths.get_data_dir", return_value=ARCHIVE):
            cls.ns = app.load_pipeline(ARCHIVE)
        cls.request = dict(question="오늘 QQQ 금리 인하", mode="fast", horizon=3,
                           newsDate="2025-11-07", priceDate="2025-11-14")
        cls.docs = [document(cls.ns, i, f"나스닥 금리 인하 전망 {i}") for i in range(18)]
        cls.docs += [
            document(cls.ns, "copy", "나스닥 금리 인하 전망 0"),
            document(cls.ns, "topic", "나스닥 금리 동결"),
            document(cls.ns, "ticker", "원유 금리 인하"),
            document(cls.ns, "late", "나스닥 금리 인하 내일", "2025-11-08T05:00:00Z"),
            document(cls.ns, "early", "나스닥 금리 인하 어제", "2025-11-07T14:59:59Z"),
        ]

    def setUp(self):
        self.enterContext(patch.object(app, "get_data_dir", return_value=ARCHIVE))
        self.enterContext(patch.dict(self.ns, LOCAL_DOCS=self.docs, find_similar_news=lambda *a, **kw: []))

    def test_extra_hits_preserve_analysis_and_scope(self):
        with patch.object(self.ns["CFG"], "include_related_pool", False):
            original = app.analyze(self.request)
        response = app.analyze(self.request)
        pool = response.pop("relatedPool")
        self.assertEqual(response, original)
        self.assertEqual(pool[:12], response["hits"])
        self.assertEqual(len(pool), response["count"])
        self.assertEqual(len(pool), 18)
        self.assertEqual({h["url"] for h in pool}, {f"https://example.org/{i}" for i in range(18)})
        self.assertEqual([h["score"] for h in pool], sorted((h["score"] for h in pool), reverse=True))

    def test_same_bge_batch_and_order(self):
        model = Mock()
        model.compute_score.return_value = {"colbert+sparse+dense": list(range(18))}
        with patch.object(app, "local_bge", return_value=model):
            response = app.analyze(dict(self.request, mode="bge"))
        model.compute_score.assert_called_once()
        self.assertEqual(len(model.compute_score.call_args.args[0]), 18)
        self.assertEqual(response["relatedPool"][:12], response["hits"])
        self.assertEqual([h["score"] for h in response["relatedPool"]], list(reversed(range(18))))

    def test_no_extra_rows_omit_pool(self):
        for size in (0, 1, 12):
            with self.subTest(size=size), patch.dict(self.ns, LOCAL_DOCS=self.docs[:size]):
                response = app.analyze(self.request)
                self.assertEqual(len(response["hits"]), size)
                self.assertNotIn("relatedPool", response)


if __name__ == "__main__":
    unittest.main()
