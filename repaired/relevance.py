"""Recent search priority. The browser uses the same patterns and tier order."""
import json
from pathlib import Path
import re

from etf_match import article_tickers, direct_tickers

_raw = json.loads((Path(__file__).parent / "web" / "relevance_rules.json").read_text(encoding="utf8"))
_PRIMARY = {t: re.compile(p, re.I) for t, p in _raw.pop("primary").items()}
_RULES = {k: re.compile(p, re.I) for k, p in _raw.items()}
_CODES = {t: re.compile(r"(?<![a-z0-9])" + t + r"(?![a-z0-9])", re.I) for t in _PRIMARY}
_US_FINANCE = re.compile(r"(?:미국|美)[^.!?…\n]{0,18}(?:은행주|금융주|보험주)")


def relevance_tier(ticker, title, text):
    """Lower is better. Apply only after ETF and topic eligibility checks."""
    title, text = title or "", text or ""
    if ticker not in _PRIMARY:
        return 4
    if ticker == "QQQ":
        # The name of a leveraged product can contain QQQ as a separate word.
        title = _RULES["otherProduct"].sub(" ", title)
        text = _RULES["otherProduct"].sub(" ", text)
    code = _CODES[ticker]
    listed = _RULES["list"].search(title)
    direct = code.search(text)
    subject = code.search(title)
    if subject and (not listed or _RULES["rankedSubject"].search(title[subject.end():])):
        return 0
    if not direct and "ETF" in title.upper() and _RULES["localFund"].search(text):
        return 4
    if not direct and _RULES["noise"].search(text):
        return 4
    if _RULES["away"].search(title):
        # A local fund launch or domestic index move may cite a US benchmark.
        return 2 if direct or (ticker == "XLF" and _US_FINANCE.search(text)) else 4
    if _PRIMARY[ticker].search(title) and not listed:
        return 1
    if direct and not listed and not _RULES["list"].search(text):
        # A fund-level fact should be near its ticker, not another fund's quote.
        for match in code.finditer(text):
            context = text[match.end():match.end() + 56]
            if not (direct_tickers(context) - {ticker}) and _RULES["metric"].search(context):
                return 1
    if ticker in article_tickers(title):
        return 2
    if _RULES["us"].search(title) and not listed and ticker in article_tickers(text):
        return 2
    return 3


def priority_key(tier, ticker, text, terms):
    """Prefer the narrower query topic within a tier. Oil terms are synonyms."""
    specific = 0
    if "반도체" in terms and "기술주" in terms:
        from topic_match import matches_topic
        specific = (int(not matches_topic(text, ["반도체"])) * 2
                    + int(not matches_topic(text, ["기술주"])))
    return tier, specific, int(tier == 1 and not _CODES[ticker].search(text))
