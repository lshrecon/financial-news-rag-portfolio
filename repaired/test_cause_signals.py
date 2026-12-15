import unittest
from evaluation.cause_signals import signals


class DriverSignals(unittest.TestCase):
    def test_opposite_assets_in_one_sentence(self):
        for headline, code in [
            ("국채금리 상승에 금값 하락", "yield_up"),
            ("국채금리 하락에 주가 상승", "yield_down"),
            ("국채 수익률 급등에 나스닥 급락", "yield_up"),
            ("미 원유 재고 감소에 유가 급등", "stockpile_down"),
            ("원유 수요 둔화에 국제유가 하락", "demand_down"),
        ]:
            with self.subTest(headline=headline):
                self.assertEqual(set(signals("XLE", headline, "")), {code})

    def test_fed_expectations(self):
        for fragment in ["기대가 후퇴하면서", "기대감이 약화되면서", "기대는 후퇴하면서", "기대감은 사라지면서"]:
            self.assertEqual(set(signals("DIA", f"금리 인하 {fragment} 다우 하락", "")), {"fed_tight"})
        self.assertEqual(set(signals("DIA", "금리 인하 기대감에 다우 상승", "")), {"fed_ease"})

    def test_geopolitics(self):
        for phrase, code in [("중동 확전 우려에", "me_risk"), ("이스라엘과 이란 휴전 합의에", "me_ease"),
                             ("러시아·우크라이나 휴전 가능성에", "ua_ease")]:
            self.assertEqual(set(signals("XLE", phrase + " 유가 변동", "")), {code})
        for phrase in ["중동 휴전에도", "미국과 이란 간 종전 협상 결렬 우려에", "휴전 합의에"]:
            self.assertFalse(signals("XLE", phrase + " 국제유가 하락", ""))

    def test_ambiguous_or_unrelated(self):
        for title in ["금값 하락, 달러 강세", "달러 강세에도 금값 상승", "경기 침체 우려 완화에 다우 상승",
                      "달러 약세에 상승. 달러 강세에 하락", "관세 인상 우려는 사라져 금값 하락",
                      "미 연방정부 셧다운 종료 기대감에 증시 상승", "속보 달러 강세, 금값 하락"]:
            self.assertFalse(signals("GLD", title, ""), title)

    def test_earnings_and_excerpt(self):
        title = "나스닥 하락"
        article = title + "\n\n기술주 실적 실망에 지수가 내렸다."
        self.assertIn("실적 실망", signals("QQQ", title, article)["earnings_down"])
        self.assertIn("earnings_up", signals("QQQ", "기업 호실적 소식에 나스닥 반등", ""))

    def test_oil_itself(self):
        text = "국제유가 급등에 금값도 상승"
        self.assertIn("oil_up", signals("GLD", text, ""))
        self.assertFalse(signals("XLE", text, ""))
