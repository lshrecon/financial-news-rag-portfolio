"""Explain the selected articles and observation limits without reranking or fetching."""
from urllib.parse import urlsplit

from etf_match import direct_tickers
from relevance import _RULES, relevance_tier
from source_evidence import safe_article_url


REVIEW_NOTICE = "저장된 링크의 접속 여부와 원문의 진위는 확인하지 않았습니다. 기사와 가격 변동의 인과관계도 확인되지 않았습니다."


def _portal(url):
    host = urlsplit(url).hostname.rstrip(".")
    return host in ("naver.com", "naver.me") or host.endswith(".naver.com")


def _link_kind(original, saved):
    if original:
        return "original"
    if not saved:
        return "missing"
    return "portal" if _portal(saved) else "saved"


def _article_review(ticker, hit, source, text):
    title = hit.get("title") or ""
    weak = relevance_tier(ticker, title, text) >= 3
    raw_mention = ticker in direct_tickers(title + "\n" + text)
    if ticker == "QQQ":
        # A separate QQQ token inside another fund's name is not a direct mention.
        title = _RULES["otherProduct"].sub(" ", title)
        text = _RULES["otherProduct"].sub(" ", text)
    if ticker in direct_tickers(title):
        match = "title"
    elif ticker in direct_tickers(text):
        match = "excerpt"
    elif ticker == "QQQ" and raw_mention:
        match = "other_product"
        weak = True
    else:
        match = "indirect"
    original = safe_article_url(hit.get("original_url"))
    saved = safe_article_url(source.get("url"))
    if original and _portal(original):
        saved = saved or original
        original = None
    return {
        "source_id": source["source_id"],
        "original_url": original,
        "saved_url": saved if saved != original else None,
        "link_kind": _link_kind(original, saved),
        "code_match": match,
        "weak_relevance": weak,
    }


def review_evidence(ticker, hits, window, hit_text):
    """Use the same complete excerpts and price/history summaries as the graph."""
    history = window["historical_stats"]
    return {
        "articles": [_article_review(ticker, hit, source, hit_text(hit))
                     for hit, source in zip(hits, window["event_sources"], strict=True)],
        "price_status": window["status"],
        "horizon_sessions": window["horizon_sessions"],
        "available_post_event_closes": window.get("available_post_event_closes"),
        "history_n": history["n"],
        "small_sample": history["small_sample"],
        "concentrated": history["concentrated"],
        "peak_month": history["peak_month"],
        "peak_n": history["peak_n"],
    }


def review_lines(review):
    """Short Korean notes shared by the notebook example and Markdown report."""
    status = review["price_status"]
    observation = "가격 관측 완료" if status == "complete" else "가격 관측 보류"
    available = review["available_post_event_closes"]
    if available is not None:
        observation += f" (기사 이후 종가 {available}/{review['horizon_sessions']}개)"
    parts = [observation, f"과거 비교 구간 n={review['history_n']}"]
    if not review["history_n"]:
        parts.append("비교 가능한 과거 구간 없음")
    if review["small_sample"]:
        parts.append("표본 부족")
    if review["concentrated"]:
        parts.append(f"시기 편중({review['peak_month']} 시작 {review['peak_n']}건)")
    yield " · ".join(parts)

    matches = {"title": "제목에 종목 코드", "excerpt": "발췌문에 종목 코드",
               "other_product": "다른 상품명에만 코드 등장", "indirect": "키워드로 간접 연결"}
    labels = {"original": "원문 주소", "portal": "포털 링크만 있음", "saved": "저장 링크만 있음",
              "missing": "유효한 링크 없음"}
    for article in review["articles"]:
        link = labels[article["link_kind"]]
        if article["original_url"]:
            link += f" <{article['original_url']}>"
        parts = [f"[{article['source_id']}]", matches[article["code_match"]], link]
        if article["weak_relevance"]:
            parts.append("주의 · 종목과의 관련성이 낮을 수 있음")
        yield " · ".join(parts)
