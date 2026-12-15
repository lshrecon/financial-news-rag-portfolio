"""Rank local historical candidates using the same BM25 variant as web/search.js."""
from collections import Counter
from datetime import datetime
from functools import lru_cache
import json
from math import log
from pathlib import Path
import re

from etf_match import article_tickers

_rules = json.loads((Path(__file__).parent / "web" / "word_rules.json").read_text(encoding="utf8"))
_STOP = frozenset(_rules["stop"].split())
_INDEX, _KEYWORD, _TOKEN, _ENDING = (re.compile(_rules[k]) for k in ("sp500", "split", "tokens", "ending"))


def words(text):
    normalized = _KEYWORD.sub(r" \1 ", _INDEX.sub(" sp500 ", text.lower()))
    for token in _TOKEN.findall(normalized):
        if len(token) > 2 and "가" <= token[-1] <= "힣":
            token = _ENDING.sub("", token)
        if len(token) > 1 and token not in _STOP:
            yield token


@lru_cache(maxsize=32768)
def history_tickers(text):
    return tuple(article_tickers(text))


def rank_history(documents, query, include_unmatched=False):
    """Only a strict headline match can qualify without shared words across languages."""
    terms = set(words(query))
    if not documents or (not terms and not include_unmatched):
        return []
    df, total, matches = Counter(), 0, []
    for doc in documents:
        text = doc.page_content
        tokens = list(words(text))
        # Browser index adds an @symbol per linked ETF. These add to document
        # length, but the reference query never contains synthetic symbols.
        length = len(tokens) + len(history_tickers(text))
        total += length
        counts = Counter(t for t in tokens if t in terms)
        if counts or include_unmatched:
            df.update(counts.keys())
            matches.append((doc, length, counts))

    average = total / len(documents) or 1
    idf = {t: log((len(documents) + 1) / (freq + 0.5)) for t, freq in df.items()}
    ranked = []
    for doc, length, counts in matches:
        k = 1.5 * (0.25 + 0.75 * length / average)
        score = sum(idf[t] * freq * 2.5 / (freq + k) for t, freq in counts.items())
        ranked.append((doc, score))

    def order(pair):
        doc, score = pair
        meta = doc.metadata
        stamp = datetime.fromisoformat(str(meta["date"])).timestamp()
        return -score, -stamp, meta.get("title") or "", doc.page_content, meta.get("url") or ""

    return sorted(ranked, key=order)
