"""Article provenance carried with numeric comparisons, without network lookups."""
import hashlib
import json
import re
import unicodedata
from urllib.parse import urlsplit

from price_windows import market_timestamp


def text_value(value):
    """Do not turn missing CSV values into the visible source label 'nan'."""
    return value.strip() if isinstance(value, str) else ""


def headline_key(article):
    """Compare headlines on the date shown in the UI. Keep prices, signs and arrows."""
    title = unicodedata.normalize("NFKC", text_value(article.get("title"))).lower()
    title = re.sub(r"""[\s\u200b\ufeff'"‘’“”]+|\.{3,}""", "", title)
    if not title or not article.get("date"):
        return None
    try:
        day = market_timestamp(article["date"]).tz_convert("America/New_York").date()
    except (TypeError, ValueError):
        return None
    return day, title


class ArticleDeduplicator:
    """Consume eligible articles in rank order, retaining the first source unchanged."""

    def __init__(self):
        self.sources = set()
        self.headlines = set()

    def accept(self, article, text=""):
        source = text_value(article.get("url")) or (
            article.get("date"), text or article.get("text") or article.get("title"))
        headline = headline_key(article)
        if source in self.sources or headline in self.headlines:
            return False
        self.sources.add(source)
        if headline is not None:
            self.headlines.add(headline)
        return True


def safe_article_url(value):
    """Validate a recorded web address for display only. Never fetch the article."""
    raw = text_value(value)
    if not raw or re.search(r'[\s\x00-\x1f\x7f\\<>"\x60]', raw):
        return None
    try:
        parts = urlsplit(raw)
        if (parts.scheme.lower() not in ("http", "https") or not parts.hostname
                or "@" in parts.netloc or "%" in parts.netloc or parts.port == 0):
            return None
    except ValueError:
        return None
    return raw


def article_source(hit):
    text = text_value(hit.get("text")) or text_value(hit.get("title"))
    title = text_value(hit.get("title")) or (text.splitlines()[0] if text else "제목 미확인")
    url = safe_article_url(hit.get("url"))
    try:
        date = market_timestamp(hit.get("date")).tz_convert("UTC").isoformat()
    except (TypeError, ValueError):
        date = None
    text_hash = hashlib.sha256(text.encode("utf-8")).hexdigest()
    identity = json.dumps({"date": date, "url": url, "text_sha256": text_hash}, sort_keys=True, ensure_ascii=False)
    return {"source_id": "src-" + hashlib.sha256(identity.encode("utf-8")).hexdigest()[:16],
            "date": date, "title": title, "url": url,
            "url_status": "recorded_not_fetched" if url else "missing_or_invalid",
            "summary": text[:400], "text_sha256": text_hash}


def document_source(document):
    return article_source({**document.metadata, "text": document.page_content})


def report_source_line(source):
    title = source["title"].replace("\n", " ").replace("|", "\\|")
    line = f"[{source['source_id']}] {source['date'] or '시각 미확인'} | {title} | {source['url'] or 'URL 미확인'}"
    if source.get("event_evidence"):
        line += " | 요약문 근거 · " + source["event_evidence"]
    return line
