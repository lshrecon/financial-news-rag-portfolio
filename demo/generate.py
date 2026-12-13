"""Build the fictional ETF Lens fixture offline. No user datasets or APIs are read."""

import csv
from datetime import date, timedelta
from math import sin
from pathlib import Path
from random import Random


# A display name and recurring topics for the monthly archive.
FUNDS = {
    "ARKK": ("혁신 성장주", "로봇 업체의 신규 수주", "신약 개발사의 연구비", "자율주행 실증 사업"),
    "BITO": ("비트코인 선물", "비트코인 하락과 선물 거래량", "비트코인 상승과 현물 수요", "비트코인 선물 만기"),
    "DIA": ("다우존스 산업평균", "다우지수 편입 기업의 수출", "산업재 주문 잔액", "운송 장비 출하량"),
    "GLD": ("금 현물", "금값 상승과 달러 약세", "국제 금값 상승과 실물 수요", "금값 상승과 국채 흐름"),
    "QQQ": ("나스닥 100", "나스닥 대형주의 설비 투자", "나스닥 상장사의 광고 매출", "나스닥 기업의 구독 수익"),
    "SLV": ("은 현물", "은값 반등과 산업용 수요", "은 선물 거래량", "은 현물 재고"),
    "SPY": ("S&P 500", "S&P 500 기업의 영업이익", "미국 증시의 업종별 수익률", "대형주의 자사주 매입"),
    "TQQQ": ("나스닥 100 일간 3배", "장중 변동폭", "레버리지 상품의 거래 대금", "지수 선물의 거래량"),
    "XLE": ("에너지", "국제 유가와 원유 재고", "원유 수출과 국제 유가", "국제 유가와 원유 생산량"),
    "XLF": ("금융", "미국 은행주의 대출 잔액", "보험주의 투자 수익", "금융주의 대손충당금"),
    "XLK": ("정보기술", "반도체 발주와 기술주 실적", "기술주 투자와 반도체 수요", "반도체 수출과 기술주 흐름"),
    "XLV": ("헬스케어", "헬스케어 기업의 임상 일정", "제약사의 연구 개발비", "의료기기 수출"),
    "XLY": ("경기소비재", "미국 소매 판매", "자동차주의 재고 일수", "경기소비재 기업의 물류비"),
}
RATES = ("연준 금리 인하 기대 확산", "연준 금리 인하 기대 후퇴", "연준 금리 인하 결정")
# One week of hand-written examples. UTC hours 14–18 are before the NY close.
WEEK = (
    (30, 16, "QQQ, 나스닥 상장사 실적 발표 앞두고 거래 한산", "대형 소프트웨어 업체들이 이번 주에 새 계약 건수를 공개한다."),
    (30, 17, "비트코인 하락에 BITO 선물 거래 증가", "근월물에 매도 주문이 몰리면서 다음 만기와의 가격 차가 커졌다."),
    (30, 18, "GLD, 연준 금리 인하 결정 뒤 금 현물 수요 늘어", "금괴 거래소에서는 평소보다 작은 단위의 주문이 늘었다."),
    (1, 15, "DIA 편입 산업재 기업, 수출 주문 회복", "해외 공장의 장비 교체 수요가 늘면서 납품 일정이 앞당겨졌다."),
    (1, 16, "연준 금리 인하 결정에 나스닥 성장주 거래 활발…QQQ 주목", "발표 뒤 첫 거래에서 성장주와 배당주의 거래 대금이 엇갈렸다."),
    (1, 17, "은값 상승에 SLV 관심…태양광 부품 주문 늘어", "부품 업체들이 생산 일정을 앞당기면서 산업용 은 수요가 늘었다."),
    (2, 14, "ARKK 편입 로봇 업체, 물류 창고에 첫 시험 공급", "작은 상자도 분류할 수 있는 로봇이 야간 작업에 투입됐다."),
    (2, 15, "연준 금리 인하 기대 후퇴…QQQ와 나스닥 선물에 관망세", "예상보다 높은 서비스 물가에 추가 완화 전망이 약해졌다."),
    (2, 16, "XLY 유통주, 연말 할인 행사에 온라인 주문 증가", "소매 업체들은 배송 비용이 수익성에 미칠 영향을 살피고 있다."),
    (2, 18, "GLD, 연준 금리 인하 기대 확산에 순유입 전환", "채권 수익률이 낮아지는 동안 금 현물 매수세가 강해졌다."),
    (3, 14, "XLV 편입 의료기기 업체, 소형 진단 장비 공급 확대", "지역 병원의 장비 교체로 신규 주문이 늘었다."),
    (3, 15, "XLF 은행주, 기업 대출 회복에도 예대 마진은 제자리", "대출 잔액과 예금 조달 비용이 함께 늘었다."),
    (3, 16, "원유 재고 예상 밖 증가…국제 유가 하락에 XLE 거래 확대", "항구에 도착한 물량이 늘어난 반면 정제 시설 가동률은 낮아졌다."),
    (3, 17, "연준 금리 인하 기대 확산…나스닥 100 추종 QQQ로 자금 유입", "신규 채용이 둔화하면서 다음 회의에서 추가 인하를 예상하는 의견이 늘었다."),
    (3, 18, "연준 금리 인하 기대 후퇴…GLD 매수세 주춤", "국채 수익률이 반등하자 금 현물 시장에서는 관망세가 짙어졌다."),
    (4, 14, "TQQQ, 장 초반 지수 반등에 거래 대금 증가", "일간 수익률을 세 배로 추종하는 상품에 단기 주문이 몰렸다."),
    (4, 15, "S&P 500 상승 종목 늘어…SPY 편입 업종 고르게 반등", "그동안 대형주에 집중됐던 매수세가 소비재와 산업재로 번졌다."),
    (4, 16, "금값 상승에 GLD 거래 활기…달러 약세에 실물 수요 회복", "해외 구매 비용이 줄면서 귀금속 업체들이 원재료 매입을 늘렸다."),
    (4, 16, "국제 유가 반등…원유 수출 회복에 XLE 에너지주 주목", "항만 정비가 끝나면서 수출 터미널의 출하량이 회복됐다."),
    (4, 17, "반도체 주문 회복에 기술주 강세…XLK 장비주로 매수세", "서버용 메모리 발주가 늘자 장비 업체들이 공급 일정을 앞당겼다."),
    (4, 18, "QQQ, 나스닥 대형주의 클라우드 투자 확대에 거래 증가", "기업용 서비스 계약이 늘면서 주요 업체들이 내년 서버 증설 계획을 앞당겼다."),
)


def articles():
    # Monthly observations stay well apart even for a five-session window.
    for month in range(18):
        year, offset = divmod(2025 * 12 + 4 + month, 12)
        for index, (ticker, details) in enumerate(FUNDS.items()):
            day = date(year, offset + 1, index + 1)
            if day.weekday() >= 5:
                day += timedelta(days=7 - day.weekday())
            topics = details[1:]
            subject = topics[month % len(topics)]
            headline = f"{ticker} 동향…{subject} 점검"
            if ticker in ("QQQ", "GLD") and month % 4 != 3:
                headline = f"{RATES[month % 4]}…{ticker}, {subject} 점검"
            volume = (month * 7 + index * 13) % 31 - 15
            change = f"{abs(volume)}% {'늘었다' if volume > 0 else '줄었다'}" if volume else "같았다"
            title = f"[{day.year}년 {day.month}월] {headline}"
            comparison = "같은 시간보다" if volume else "같은 시간과"
            yield day, 15, title, f"{day.month}월 {day.day}일 오전 {ticker} 거래량은 전 거래일 {comparison} {change}."
    for day, hour, title, body in WEEK:
        yield date(2026, 11 if day == 30 else 12, day), hour, title, body


def prices():
    # Weekdays only, with a shared trend and a reproducible per-fund component.
    rng = Random(20261204)
    levels = {ticker: 80 + 4 * i for i, ticker in enumerate(FUNDS)}
    day, session = date(2024, 10, 1), 0
    while day <= date(2026, 12, 11):
        if day.weekday() < 5:
            common = 0.002 * sin(session / 13) + rng.uniform(-0.006, 0.006)
            changes = {ticker: common + 0.004 * sin(session / 4 + i) + rng.uniform(-0.01, 0.01)
                       for i, ticker in enumerate(FUNDS)}
            changes["TQQQ"] = 3 * changes["QQQ"]
            for ticker in FUNDS:
                levels[ticker] *= 1 + changes[ticker]
                yield day, ticker, f"{levels[ticker]:.4f}"
            session += 1
        day += timedelta(days=1)


def write_sample(folder: Path):
    """Write three standalone CSVs into a dedicated demo directory."""
    folder.mkdir(parents=True, exist_ok=True)

    def write(filename, fields, rows):
        with (folder / filename).open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow([*fields, "source"])
            for row in rows:
                writer.writerow([*row, "synthetic"])

    write("etf_profile.csv", ("ticker", "name"), ((key, value[0]) for key, value in FUNDS.items()))
    write("price_long_3y.csv", ("date_kst", "ticker", "adj_close"), prices())
    write("naver_economy_news_clean.csv",
          ("published_at_utc", "title_raw", "title", "description_raw", "description",
           "naver_link", "original_link", "query_used"),
          ((f"{day}T{hour:02d}:00:00+00:00", title, title, f"[가상] {body}", f"[가상] {body}", "", "", "가상 예시")
           for day, hour, title, body in sorted(articles())))


if __name__ == "__main__":
    write_sample(Path(__file__).resolve().parent / "synthetic")
