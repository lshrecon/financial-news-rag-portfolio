"""검색 순위와 별개로 질문의 주제가 기사에 있는지 검사한다. web/search.js와 같은 규칙이다."""
import re
import unicodedata


# '국제금융', '현금 ETF', '낮은 가격', '골드만삭스' 등을 귀금속 기사로 보지 않는다.
_METAL_PREFIX = r"(?<![가-힣a-z0-9])(?:(?:국제|국내|뉴욕|krx)\s*)?"
_METAL_CONTEXT = r"\s*(?:값|가격|시세|현물|선물|실물|etf|1돈|1kg)"
_GOLD = (_METAL_PREFIX + r"금" + _METAL_CONTEXT
         + r"|금괴|골드바|금\(金\)|(?<![a-z])gold(?![a-z])|금\s*[·과]\s*은(?:값|\s*가격)")
_SILVER = (_METAL_PREFIX + r"은" + _METAL_CONTEXT
           + r"|실버바|은\(銀\)|(?<![a-z])silver(?![a-z])")
METAL_PATTERNS = {_GOLD: ["GLD"], _SILVER: ["SLV"]}
_BARE_METAL = re.compile(r"(?<![가-힣a-z0-9])(?:국제\s*)?(금|은|골드|실버)(?![가-힣a-z0-9])", re.I)


def metal_tickers(question):
    """질문에서만 한 글자 '금', '은'도 허용한다. 기사에는 금속이라는 단서가 필요하다."""
    tickers = {ts[0] for pat, ts in METAL_PATTERNS.items() if re.search(pat, question, re.I)}
    for metal in _BARE_METAL.findall(question):
        tickers.add("GLD" if metal in ("금", "골드") else "SLV")
    return tickers


_STOP = set("""
    qqq tqqq spy dia xlk xle xlf xlv xly gld slv bito arkk etf etfs
    news price impact on of and the for about
    뉴스 기사 소식 이슈 최근 최신 오늘 금일 요즘 주요 이번 지금 현재 국제 관련 관련된 관한 대한
    대해 대해서 경우 이후 전후 직후 영향 반응 가격 주가 주식 지수 변동 변화 수익률 분석 비교
    내용 설명 정리 요약 결과 어떤 어떻게 얼마나 무슨 왜 그리고 알려 줘 주세요 해줘 해주세요
    동향 추이 흐름 변동률 시세 얼마 일이 뭐야 줬어 미친 미치는 준 주는 받은 받는
""".split())
_REQUEST = re.compile(
    r"^(?:알려|보여|찾아|검색해|설명해|분석해|정리해|요약해|비교해|영향받|살펴봐|"
    r"움직|변했|반응했|미쳤|어땠|줬|있었|있나요|있을|있는지|얼마)"
)
_SUFFIX = re.compile(r"(?:에서는|에서|으로|에는|까지|에게|이나|에도|[을를이가은는의에도와과로])$")
_ALIASES = {
    "nasdaq": "나스닥", "ndx": "나스닥", "나스닥지수": "나스닥",
    "기준금리": "금리", "정책금리": "금리", "국제유가": "유가",
    "btc": "비트코인", "bitcoin": "비트코인",
    "gold": "금값", "silver": "은값", "금가격": "금값", "은가격": "은값",
    "국제금값": "금값", "국제은값": "은값", "금시세": "금값", "은시세": "은값",
}
_RATE = r"금리[를가는의]?[\s,·]*(?:(?:긴급|전격|추가|연속|또|재차|\d+(?:\.\d+)?(?:%p?|bp|차례|회|연속)?)\s*){0,3}"
_PATTERNS = {
    "금리인하": _RATE + r"(?:인하|낮춰|내린)", "금리인상": _RATE + r"(?:인상|올린)",
    "금리동결": _RATE + "동결", "금값": _GOLD, "은값": _SILVER,
    "나스닥": r"나스닥|(?<![a-z0-9])(?:nasdaq|ndx|t?qqq)(?![a-z0-9])",
    "sp500": r"에스앤피|에스피500|s\s*&\s*p|sp\s*500|spx",
    "원유": r"원유|브렌트|wti|brent|(?<![a-z])oil(?![a-z])",
    "유가": r"(?:국제|(?<![가-힣]))유가(?!\s*증권|족)",
    "비트코인": r"비트코인|bitcoin|(?<![a-z])btc(?![a-z])",
    "반도체": r"반도체|semiconductor", "기술주": r"기술주|테크주|빅테크|정보기술",
    "상승": r"상승|급등|폭등|강세|오르|올랐|올라|오른|↑",
    "하락": r"하락|급락|폭락|약세|내렸|내려|내린|떨어졌|떨어진|↓",
}
_COMPILED = {term: re.compile(pat, re.I) for term, pat in _PATTERNS.items()}
_PAIRS = (("원유", "유가"), ("반도체", "기술주"))

# Treat oil synonyms as one subject. Match a short price phrase, never an
# arbitrary gap that could contain a different subject ("금값은 물가 상승에...").
_ASSETS = (("금값",), ("은값",), ("비트코인",), ("원유", "유가"))
_PRICE_TOKEN = re.compile(
    r"""[ \t,'"‘’“”():%+~-]|[0-9]+(?:[.,][0-9]+)*"""
    r"|가격|시세|현물|선물|종가|기준|거래일|전일|전날|전주|대비|하루|장중|연속|사상|추가|다시|새"
    r"|첫|발표 직후|개월|전부터|고점서|고점 대비|전 거래일|소폭|큰 폭으로|큰 폭|크게|최대|약|가까이"
    r"|달러|만|원|주|일|시간|동안|까지|대로|대|(?!은값)[은는이가의도값]"
)
_BEFORE_ASSET = {
    "상승": re.compile(r"(?:급등한|폭등한|상승한|오른)[ \t]*\Z"),
    "하락": re.compile(r"(?:급락한|폭락한|하락한|내린|떨어진)[ \t]*\Z"),
}
_NEGATIVE = re.compile(r"[ \t]*(?:하?지[ \t]*(?:않|못)|없이|[은는이]?[ \t]*아니)")


def _linked_move(text, asset, move):
    for hit in _COMPILED[asset].finditer(text):
        if _BEFORE_ASSET[move].search(text[max(0, hit.start() - 14):hit.start()]):
            return True
        pos = hit.end()
        while pos - hit.end() <= 48:
            action = _COMPILED[move].match(text, pos)
            if action and not _NEGATIVE.match(text, action.end()):
                return True
            token = _PRICE_TOKEN.match(text, pos)
            if not token:
                break
            pos = token.end()
    return False


def topic_terms(question):
    """티커와 질문 표현을 제외하고 조사 및 띄어쓰기 차이를 정리한다."""
    text = unicodedata.normalize("NFKC", question).lower()
    text = _BARE_METAL.sub(lambda m: "금값" if m[1] in ("금", "골드") else "은값", text)
    text = re.sub(r"s\s*&\s*p\s*500", " sp500 ", text)
    text = re.sub(r"(?:기준|정책)?금리[를가는의]?\s*(인하|인상|동결)", r" 금리\1 ", text)
    text = re.sub(r"(상승|하락)(?:하|할|했|한)[가-힣]*", r"\1", text)
    terms = []
    for word in re.findall(r"[a-z]+\d*|[가-힣]+", text):
        if len(word) > 2 and word not in _ALIASES and word not in _STOP:
            word = _SUFFIX.sub("", word)
        term = _ALIASES.get(word, word)
        if len(term) > 1 and term not in _STOP and not _REQUEST.match(term) and term not in terms:
            terms.append(term)
    return terms


def matches_topic(text, terms):
    """서로 다른 조건은 모두 요구하고, 같은 분야의 병렬 키워드는 하나만 있어도 된다."""
    if not terms:
        return True
    text = unicodedata.normalize("NFKC", text).lower()
    for move in ("상승", "하락"):
        if move in terms:
            for group in _ASSETS:
                named = [asset for asset in group if asset in terms]
                if named and not any(_linked_move(text, asset, move) for asset in named):
                    return False
    missing = {t for t in terms if not (_COMPILED[t].search(text) if t in _COMPILED else t in text)}
    for a, b in _PAIRS:
        if a in terms and b in terms and (a not in missing or b not in missing):
            missing.difference_update((a, b))
    return not missing
