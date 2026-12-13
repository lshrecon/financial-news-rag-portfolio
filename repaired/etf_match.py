"""Shared, conservative index, sector and asset clues for all 13 funds."""
import json
from pathlib import Path
import re


_RULES = json.loads((Path(__file__).with_name("web") / "ticker_rules.json").read_text(encoding="utf8"))
_PATTERNS = {ticker: re.compile(expr, re.IGNORECASE) for ticker, expr in _RULES.items()}
_TOKEN = re.compile(r"(?<![a-zA-Z0-9])[a-zA-Z][a-zA-Z0-9]*")


def direct_tickers(text):
    return {word.upper() for word in _TOKEN.findall(text or "")} & _PATTERNS.keys()


def article_tickers(text):
    """A keyword is a candidate link, not proof that the article discusses a fund."""
    found = direct_tickers(text)
    if text:
        found.update(t for t, pattern in _PATTERNS.items() if pattern.search(text))
    return sorted(found)
