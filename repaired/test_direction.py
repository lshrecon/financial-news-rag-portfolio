"""Queries about one asset must not inherit a different asset's price movement."""
import unittest

from topic_match import matches_topic, topic_terms


class DirectionTests(unittest.TestCase):
    def test_reject_wrong_subject_and_negations(self):
        for query, article in [
            ("비트코인 하락 BITO", "비트코인 '장중 상승', COIN주가 하락 vs BITO 급락"),
            ("비트코인 하락 BITO", "리플(XRP) 3.99% 하락…비트코인보다 하락폭 작아"),
            ("비트코인 하락 BITO", "비트코인 가격은 하락하지 않았다"),
            ("금값 상승 GLD", "금가격 하락 물가 상승"),
            ("금값 상승 GLD", "금값은 금리 상승과 달러 강세에 하락했다"),
            ("금값 상승 GLD", "금값, 은값 상승을 따라가지 못해"),
            ("은값 하락 SLV", "은값은 올랐다\n국제유가 급락"),
            ("원유 국제 유가 상승 XLE", "유가 하락에 힘입어 증시 상승"),
            ("원유 국제 유가 상승 XLE", "원유 수입량 증가, 물가 상승"),
            ("원유 하락 XLE", "원유 상승\n\n하락한 나스닥"),
        ]:
            with self.subTest(query=query, article=article):
                self.assertFalse(matches_topic(article, topic_terms(query)))

    def test_accept_related_movements(self):
        for query, article in [
            ("비트코인 하락 BITO", "비트코인(BTC) 가격이 전일 대비 3.99% 하락했다"),
            ("비트코인 하락 BITO", "리플 상승, 비트코인 하루 새 6% 급락"),
            ("비트코인 하락 BITO", "비트코인 상승 후 반전…BTC는 장중 4.1%↓"),
            ("금값 상승 GLD", "급등한 국제 금값…국내 시세는?"),
            ("금값 상승 GLD", "금 선물 0.12%↑"),
            ("은값 하락 SLV", "금·은 가격 동향\n은값은 소폭 내려"),
            ("원유 국제 유가 상승 XLE", "국제유가 6% 급등, 기술주 약세"),
            ("원유 국제 유가 하락 XLE", "WTI 선물 전 거래일 대비 2.2% 하락"),
            ("비트코인 BITO", "비트코인 변동성에 대한 논의"),
            ("나스닥 상승 QQQ", "나스닥은 연준의 발표 이후 상승했다"),
        ]:
            with self.subTest(query=query, article=article):
                self.assertTrue(matches_topic(article, topic_terms(query)))


if __name__ == "__main__":
    unittest.main()
