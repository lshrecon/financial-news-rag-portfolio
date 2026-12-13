"""브라우저 검색과 같은 주제 판정 사례를 로컬에서 검사한다."""
import re
import unittest

from topic_match import METAL_PATTERNS, matches_topic, metal_tickers, topic_terms


class TopicMatch(unittest.TestCase):
    def test_ticker_and_natural_language(self):
        for question in ["QQQ", "QQQ ETF 관련 최신 뉴스를 알려줘", "QQQ와 SPY 비교"]:
            self.assertEqual(topic_terms(question), [], question)
            self.assertTrue(matches_topic("나스닥", topic_terms(question)))

    def test_required_topics(self):
        for question in ["QQQ 분배금은?", "QQQ 화성탐사선 착륙", "QQQ 금리 동결", "QQQ 금리동결"]:
            terms = topic_terms(question)
            self.assertFalse(matches_topic("착륙 후 나스닥 급등, 금리 인상, 통신비 동결", terms), question)
        self.assertTrue(matches_topic("QQQ의 분배금 발표", topic_terms("QQQ 분배금")))
        self.assertTrue(matches_topic("화성탐사선이 착륙한 날 나스닥은", topic_terms("QQQ 화성탐사선 착륙")))
        self.assertTrue(matches_topic("나스닥, 기준금리를 동결", topic_terms("QQQ 금리 동결")))

    def test_rate_actions(self):
        for query in ["금리 인하 나스닥 QQQ ETF", "금리 인하 이후 QQQ는 어떻게 움직였어?", "QQQ 금리인하"]:
            terms = topic_terms(query)
            for text in ["금리인하에 나스닥 강세", "나스닥, 연준이 기준금리를 25bp 인하했다",
                         "Nasdaq, 금리를 0.25%p 추가 인하"]:
                self.assertTrue(matches_topic(text, terms), (query, text))
            self.assertFalse(matches_topic("나스닥, 금리 동결 전망", terms))

    def test_companion_keywords(self):
        oil = topic_terms("원유 국제 유가 XLE")
        self.assertTrue(matches_topic("국제유가 상승", oil))
        self.assertTrue(matches_topic("원유 선물", oil))
        self.assertFalse(matches_topic("에너지주, 유가 증권시장 상장", oil))
        tech = topic_terms("반도체 기술주 XLK")
        self.assertTrue(matches_topic("반도체 수출", tech))
        self.assertTrue(matches_topic("기술주 상승", tech))
        self.assertFalse(matches_topic("데이터센터", tech))
        self.assertFalse(matches_topic("기술주 상승", topic_terms("반도체 XLK")))

    def test_metal_patterns(self):
        for text in ["국제금융센터", "국제 금융 동향", "낮은 가격의 현금 ETF", "골드만삭스", "실버산업", "금리"]:
            self.assertEqual(metal_tickers(text), set(), text)
        for question, ticker, stories in [
            ("금 뉴스", "GLD", ["금값", "금 현물", "국제금값", "금·은 가격", "Gold"]),
            ("은 뉴스", "SLV", ["은값", "은 시세", "국제은값", "금·은 가격", "SILVER"]),
        ]:
            self.assertEqual(metal_tickers(question), {ticker})
            terms = topic_terms(question)
            self.assertFalse(matches_topic("국제금융센터, 낮은 가격", terms))
            for text in stories:
                self.assertTrue(matches_topic(text, terms), text)
                self.assertTrue(any(ticker in ts and re.search(pat, text, re.I)
                                    for pat, ts in METAL_PATTERNS.items()), text)
        self.assertFalse(matches_topic("금가격 하락. 물가 상승", topic_terms("금값 상승 GLD")))


if __name__ == "__main__":
    unittest.main(verbosity=2)
