"""질문에 명시된 뉴스 기간·종가 비교 기간과 검색어를 분리한다. 기사 본문에는 적용하지 않는다."""
import json
from pathlib import Path
import re
import unicodedata


_WEB = Path(__file__).with_name("web")
_RULES = json.loads((_WEB / "intent_rules.json").read_text(encoding="utf8"))
_CODES = "|".join(json.loads((_WEB / "ticker_rules.json").read_text(encoding="utf8")))
_SCOPE = [(days, re.compile(pattern)) for days, pattern in _RULES["scope"]]
_BLOCKED = [(re.compile(pattern), message) for pattern, message in _RULES["blocked"]]
_INVALID = [(re.compile(pattern), message) for pattern, message in _RULES["invalid"]]
_SESSIONS = [re.compile(pattern) for pattern in _RULES["horizon"]]
_REWRITES = [(re.compile(pattern.replace("{tickers}", _CODES), re.I),
              replacement.replace("$1", r"\g<1>"))
             for pattern, replacement in _RULES["substitutions"]]


def parse_intent(question):
    """None은 명시하지 않은 값이다. 전체 기간을 의미하는 0과 구분한다."""
    text = unicodedata.normalize("NFKC", question).strip()
    # Check before stripping any time phrase or one-syllable negation.
    for pattern, message in _BLOCKED:
        if pattern.search(text):
            raise ValueError(message)
    scope = horizon = None
    for days, pattern in _SCOPE:
        text, count = pattern.subn(" ", text)
        if count:
            if scope is not None or re.search(r"오늘|금일", text):
                raise ValueError(_RULES["scopeError"])
            scope = days
    for pattern, message in _INVALID:
        if pattern.search(text):
            raise ValueError(message)

    def take_sessions(match):
        nonlocal horizon
        value = int(match[1])
        if value not in _RULES["allowed"] or horizon not in (None, value):
            raise ValueError(_RULES["sessionError"])
        horizon = value
        # Preserve the connector in "유가가 오른 뒤 5거래일" until direction parsing.
        return match[0][:match.start(1) - match.start()] + " "

    for pattern in _SESSIONS:
        text = pattern.sub(take_sessions, text)
    if re.search(_RULES["ambiguous"], text):
        raise ValueError(_RULES["sessionError"])

    # Keep an explicit request for generic news searchable even without a ticker.
    news = re.search(_RULES["fallbackNews"], text)
    for pattern, replacement in _REWRITES:
        text = pattern.sub(replacement, text)
    query = " ".join(text.split())
    if news and query in ("", "오늘", "금일", "최근", "최신"):
        query = (query + " 뉴스").strip()
    if not query:
        raise ValueError(_RULES["missing"])
    return {"query": query, "lookbackDays": scope, "horizon": horizon}


def resolve_intent(question, horizon, lookback):
    intent = parse_intent(question)
    return (intent["query"],
            horizon if intent["horizon"] is None else intent["horizon"],
            lookback if intent["lookbackDays"] is None else intent["lookbackDays"])
