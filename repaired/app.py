"""로컬 HTML과 기존 LangGraph를 연결한다. 외부 서비스는 사용하지 않는다."""

import argparse
from collections import OrderedDict
from datetime import date
from functools import cache, lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import sys
import threading
import webbrowser

from data_paths import DEMO, get_analysis_dir as get_data_dir
from query_intent import resolve_intent
from topic_match import matches_topic, topic_terms


HERE = Path(__file__).resolve().parent
PAGE = HERE.parent / "ETF 뉴스 분석.html"
ANALYSIS_LOCK = threading.Lock()
RESULT_LIMIT = 12
MAX_RESULT_BYTES = 512 * 1024
_results = OrderedDict()


class RequestError(Exception):
    def __init__(self, message, code=400):
        super().__init__(message)
        self.code = code


@lru_cache(maxsize=1)
def load_pipeline(dataset=None):
    """수정본의 정의와 그래프만 가져오고 예시 실행과 파일 저장은 건너뛴다."""
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                      HF_HUB_DISABLE_TELEMETRY="1", LANGSMITH_TRACING="false",
                      LANGCHAIN_TRACING_V2="false")
    notebook = json.loads((HERE / "LangGraph.ipynb").read_text(encoding="utf-8"))
    ns = {"__name__": "local_etf_pipeline"}
    for cell in notebook["cells"]:
        tags = cell.get("metadata", {}).get("tags", [])
        if cell["cell_type"] != "code" or {"example", "export"}.intersection(tags):
            continue
        source = "".join(cell["source"])
        if source.startswith("llm = vectorstore = bge_m3"):
            # 모델 초기화 셀은 실행하지 않는다. BGE는 첫 정밀 검색 때만 읽는다.
            ns.update(llm=None, vectorstore=None, bge_m3=None, macro_df=None)
            continue
        exec(compile(source, "LangGraph.ipynb#" + cell["id"], "exec"), ns)
        if "settings" in tags:
            cfg = ns["CFG"]
            cfg.use_llm = cfg.use_dense = cfg.use_naver = cfg.use_macro = False
            cfg.include_related_pool = True
            cfg.embedding_backend = cfg.reranker_backend = "disabled"
            ns["USE_BGE"] = False

    ns["extract_etfs_from_text"] = lru_cache(maxsize=32768)(ns["extract_etfs_from_text"])
    return ns


@cache
def local_bge():
    from local_resources import load_cached_bge

    try:
        return load_cached_bge()
    except Exception as exc:
        print("BGE 초기화 실패", type(exc).__name__, flush=True)
        raise RequestError("PC에서 BGE 모델을 불러오지 못했어요. 빠른 분석으로 다시 시도해 주세요.", 503) from exc


def validate(payload):
    if not isinstance(payload, dict):
        raise RequestError("분석 조건을 다시 입력해 주세요.")
    query = payload.get("question")
    if not isinstance(query, str) or not query.strip() or len(query) > 1000:
        raise RequestError("질문을 1~1,000자 이내로 입력해 주세요.")
    mode = payload.get("mode")
    if mode not in ("fast", "bge"):
        raise RequestError("분석 방식을 선택해 주세요.")
    horizon = payload.get("horizon")
    if type(horizon) is not int or not 1 <= horizon <= 252:
        raise RequestError("비교할 거래일 수를 1~252 사이의 정수로 선택해 주세요.")
    lookback = payload.get("lookbackDays", 0)
    if type(lookback) is not int or lookback not in (0, 7, 30):
        raise RequestError("뉴스 검색 기간은 전체, 최근 7일, 최근 30일 중에서 선택해 주세요.")
    news, price = payload.get("newsDate"), payload.get("priceDate")
    for value in (news, price):
        try:
            if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
                raise ValueError
            if not 1900 <= date.fromisoformat(value).year <= 2200:
                raise ValueError
        except ValueError:
            raise RequestError("올바른 날짜를 선택해 주세요.") from None
    if news > price:
        raise RequestError("기사 검색 마감일을 가격 관측일 이전 또는 같은 날로 선택해 주세요.")
    # 검색어와 실제로 적용할 기간을 먼저 확정해 캐시와 그래프가 같은 조건을 쓴다.
    try:
        query, horizon, lookback = resolve_intent(query.strip(), horizon, lookback)
    except ValueError as exc:
        raise RequestError(str(exc)) from None
    return query, mode, horizon, news, price, lookback


def public_hit(ns, article):
    source = ns["article_source"](article)
    return {"title": source["title"], "text": article.get("text") or "",
            **({"_missing_title": True} if article.get("_missing_title") or not article.get("title") else {}),
            "tickers": ns["extract_etfs_from_text"](ns["_hit_text"](article)),
            "url": source["url"], "date": source["date"],
            "score": article.get("rerank_score", article["score"])}


def related_pool(ns, state, hits):
    """Keep the analysis hits first. Only already-ranked candidates can extend the list."""
    from source_evidence import ArticleDeduplicator

    pool = list(hits)
    seen = ArticleDeduplicator()
    for hit in hits:
        seen.accept(hit)
    terms = topic_terms(state["question"])
    requested = ns["_requested_tickers"](state)
    for article in state["related_tail"]:
        if len(pool) >= 80:
            break
        if not ns["_in_scope"](article, state):
            continue
        text = ns["_hit_text"](article)
        if not matches_topic(text, terms) or not ns["_matches_target"](text, requested):
            continue
        hit = public_hit(ns, article)
        if seen.accept(hit):
            pool.append(hit)
    return pool


def _public_response(ns, state, query, mode, lookback):
    hits = [public_hit(ns, article) for article in state["reranked_hits"]]
    stocks = []
    for ticker, event in state["price_window_status"].items():
        item = {key: event.get(key) for key in (
            "status", "start_date", "end_date", "start_price", "end_price",
            "pct_change", "event_at", "event_sources", "event_selection", "event_class",
            "available_post_event_closes", "historical_stats", "history_event",
        )}
        item.update(ticker=ticker, historical_evidence=state["historical_evidence"].get(ticker, []))
        stocks.append(item)
    reason = ""
    if not hits:
        if lookback:
            reason = "no_recent_match"
        elif topic_terms(query):
            reason = "no_topic_match"
    response = {"hits": hits, "stocks": stocks, "count": len(state["fused_hits"]),
                "reason": reason,
                "answer": state["final_answer"], "mode": mode}
    if hits and state.get("related_tail"):
        pool = related_pool(ns, state, hits)
        if len(pool) > len(hits):
            response["relatedPool"] = pool
    return response


def clear_result_cache():
    with ANALYSIS_LOCK:
        _results.clear()


def _source_token(ns):
    # 그래프를 다시 읽거나 같은 경로의 데이터 객체를 교체하면 이전 결과를 버린다.
    docs, prices = ns["LOCAL_DOCS"], ns["price_df"]
    source = ns.get("_result_source")
    if source is None or source[0] is not docs or source[1] is not prices:
        _results.clear()
        source = ns["_result_source"] = (docs, prices, object())
    return source[2]


def _encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False).encode("utf-8")


def _analyze_bytes(payload):
    params = validate(payload)
    query, mode, horizon, news, price, lookback = params
    # 동일한 요청이 동시에 들어와도 첫 요청만 실행하고, 실행 중 모델 설정을 지킨다.
    with ANALYSIS_LOCK:
        dataset = get_data_dir()
        ns = load_pipeline(dataset)
        if ns["DATA_DIR"] != dataset or payload.get("version", dataset.name) != dataset.name:
            raise RequestError("수록 데이터가 바뀌었어요. 새로고침한 뒤 다시 분석해 주세요.", 409)
        key = (dataset, _source_token(ns), ns["CFG"].include_related_pool, params)
        if key in _results:
            _results.move_to_end(key)
            return _results[key]

        ns["bge_m3"] = local_bge() if mode == "bge" else None
        ns["CFG"].reranker_backend = "bge-m3" if mode == "bge" else "disabled"
        state = ns["ask"](query, news_as_of=news, as_of=price, horizon_sessions=horizon,
                          lookback_days=lookback, _original_question=payload["question"])
        body = _encode(_public_response(ns, state, query, mode, lookback))
        # 재정렬 실패로 일반 검색 결과가 반환돼도 다음 정밀 분석은 다시 시도한다.
        if len(body) <= MAX_RESULT_BYTES and (mode != "bge" or state.get("rerank_status") == "ok"):
            _results[key] = body
            if len(_results) > RESULT_LIMIT:
                _results.popitem(last=False)
        return body


def analyze(payload):
    """직접 호출 시에는 저장된 응답과 독립적인 새 객체를 반환한다."""
    return json.loads(_analyze_bytes(payload))


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        # 경로·질문·클라이언트 정보가 기본 HTTP 접근 기록에 남지 않도록 한다.
        pass

    def _respond(self, status, data, mime="application/json"):
        body = data if isinstance(data, bytes) else _encode(data)
        self.send_response(status)
        self.send_header("Content-Type", mime + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "same-origin")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _dispatch(self):
        host = f"127.0.0.1:{self.server.server_port}"
        if self.headers.get_all("Host") != [host]:
            raise RequestError("허용되지 않은 주소입니다.", 403)
        if self.command in ("GET", "HEAD") and self.path in ("/", "/index.html"):
            page = DEMO.parent / "etf-lens.html" if get_data_dir() == DEMO else PAGE
            if not page.is_file():
                raise RequestError("README의 HTML 생성 명령을 먼저 실행해 주세요.", 404)
            return self._respond(200, page.read_bytes(), "text/html")
        if self.path not in ("/api/analyze", "/api/clear-cache") or self.command != "POST":
            raise RequestError("요청한 페이지를 찾을 수 없습니다.", 404)
        if self.headers.get_all("Origin") != ["http://" + host]:
            raise RequestError("실행 창에 표시된 주소에서 다시 시도해 주세요.", 403)
        if self.headers.get_content_type() != "application/json":
            raise RequestError("분석 조건은 JSON 형식으로 보내 주세요.", 415)
        length = self.headers.get("Content-Length", "")
        if self.headers.get("Transfer-Encoding") or not re.fullmatch(r"[0-9]{1,5}", length) or int(length) > 16384:
            raise RequestError("입력 내용의 길이를 확인해 주세요.", 413)
        try:
            payload = json.loads(self.rfile.read(int(length)).decode("utf-8"))
        except (ValueError, RecursionError):
            raise RequestError("분석 조건을 읽을 수 없습니다.") from None
        if self.path == "/api/clear-cache":
            if payload != {}:
                raise RequestError("빈 JSON 객체를 보내 주세요.")
            clear_result_cache()
            return self._respond(200, {"cleared": True})
        return self._respond(200, _analyze_bytes(payload))

    def do_GET(self):
        try:
            self._dispatch()
        except RequestError as exc:
            self._respond(exc.code, {"error": str(exc)})
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception as exc:
            print("분석 실패", type(exc).__name__, flush=True)
            self._respond(500, {"error": "분석을 완료하지 못했어요. 데이터 파일과 Python 환경을 확인해 주세요."})

    do_HEAD = do_POST = do_GET


def main():
    parser = argparse.ArgumentParser(description="ETF 뉴스 분석 로컬 서버")
    parser.add_argument("--port", type=int, default=0)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    # 노트북의 자료 경로를 실행 파일 기준으로 고정한다.
    os.chdir(HERE)
    if get_data_dir() == DEMO and not (DEMO / "etf_profile.csv").is_file():
        parser.error("먼저 저장소 루트에서 python demo/build.py 를 실행하세요.")
    sys.dont_write_bytecode = True
    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as server:
        url = f"http://127.0.0.1:{server.server_port}/"
        print(f"ETF 뉴스 분석  {url}\n사용하는 동안 이 창을 열어 두세요. 종료하려면 Ctrl+C를 누르세요.", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
