"""금융 뉴스 시제품의 로컬 모델, 검증된 검색 인덱스 및 선택적 거시 자료."""

import csv
from hashlib import sha256
from io import StringIO
import os
from pathlib import Path


_NEWS_SHA256 = "fd059a188120f20d959125bae88c263c29673539cb523239566823b609ca73aa"
_INDEX_SHA256 = "cffd5f78487c281ada1f9f769f4fc35162639b128d50bcf2257300c27d03e389"
_NEWS_COUNT = 12_152
_TICKERS = {
    "SPX": "^GSPC", "VIX": "^VIX", "UST10Y": "^TNX",
    "DXY": "DX-Y.NYB", "GOLD": "GC=F", "BTC": "BTC-USD",
}


def _bge_snapshot():
    cache = Path(os.getenv("XDG_CACHE_HOME", Path.home() / ".cache"))
    home = Path(os.getenv("HF_HOME", cache / "huggingface"))
    hub = Path(os.getenv("HF_HUB_CACHE", os.getenv("HUGGINGFACE_HUB_CACHE", home / "hub")))
    model = hub.expanduser() / "models--BAAI--bge-m3"
    # 같은 리비전의 토크나이저, 본체와 두 점수 계산층을 모두 요구한다.
    required = ("config.json", "tokenizer.json", "tokenizer_config.json",
                "colbert_linear.pt", "sparse_linear.pt")
    ref = model / "refs" / "main"
    preferred = ref.read_text(encoding="utf-8").strip() if ref.is_file() else ""
    candidates = (model / "snapshots").glob("*")
    for folder in sorted(candidates, key=lambda p: (p.name != preferred, p.name)):
        def exists(name):
            path = folder / name
            return path.is_file() and path.stat().st_size > 0

        if all(map(exists, required)) and (exists("model.safetensors") or exists("pytorch_model.bin")):
            return folder.resolve()
    raise FileNotFoundError(f"완전한 BAAI/bge-m3 로컬 스냅샷이 없습니다. 캐시 경로: {model}")


def load_cached_bge():
    """로컬 BGE-M3를 CPU에서만 사용한다. 누락된 모델을 다운로드하지 않는다."""
    snapshot = _bge_snapshot()
    # 라이브러리는 최초 import 때 오프라인 설정을 읽는다.
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1",
                      HF_HUB_DISABLE_TELEMETRY="1", TOKENIZERS_PARALLELISM="false")
    import torch
    from FlagEmbedding import BGEM3FlagModel

    torch.set_num_threads(min(2, torch.get_num_threads()))
    return BGEM3FlagModel(str(snapshot), devices="cpu", use_fp16=False,
                          batch_size=4, trust_remote_code=False)


def _checked_bytes(path, digest):
    data = path.read_bytes()
    if sha256(data).hexdigest() != digest:
        raise ValueError(f"{path.name}의 SHA-256이 원본과 다릅니다.")
    return data


def load_dense_store(root, documents, embeddings):
    """검증한 원본 벡터에 CSV 순서의 문서를 연결한다. 피클은 읽지 않는다."""
    root = Path(root)
    news = _checked_bytes(root / "data/naver_economy_news_clean.csv", _NEWS_SHA256)
    rows = csv.DictReader(StringIO(news.decode("utf-8-sig"), newline=""))
    docs = {}
    for i, (row, doc) in enumerate(zip(rows, documents, strict=True)):
        title = row["title"].strip()
        text = (title + "\n\n" + row["description"].strip()).strip()
        expected = {
            "title": title,
            "date": row["published_at_utc"].strip(),
            "url": row["naver_link"].strip() or row["original_link"].strip() or None,
        }
        if doc.page_content != text or any(doc.metadata.get(k) != v for k, v in expected.items()):
            raise ValueError(f"문서 {i + 1}번의 본문, 메타데이터 또는 순서가 CSV와 다릅니다.")
        docs[str(i)] = doc
    if len(docs) != _NEWS_COUNT:
        raise ValueError("원본 뉴스 문서 수가 일치하지 않습니다.")

    # 검사한 바이트를 그대로 읽어 파일 교체와 한글 경로 문제를 모두 피한다.
    data = _checked_bytes(root / "vectorstore/etf_news_faiss/index.faiss", _INDEX_SHA256)
    import faiss
    import numpy as np
    from langchain_community.docstore.in_memory import InMemoryDocstore
    from langchain_community.vectorstores import FAISS

    index = faiss.deserialize_index(np.frombuffer(data, dtype=np.uint8))
    if index.ntotal != len(docs):
        raise ValueError("FAISS 벡터 수와 뉴스 문서 수가 다릅니다.")
    return FAISS(embedding_function=embeddings, index=index, docstore=InMemoryDocstore(docs),
                 index_to_docstore_id=dict(enumerate(docs)))


def load_macro_data(period="2y"):
    """호출 시에만 yfinance에서 날짜별 종가를 가져온다. 결측치는 채우지 않는다."""
    import pandas as pd
    import yfinance as yf

    series = {}
    for name, ticker in _TICKERS.items():
        frame = yf.download(ticker, period=period, auto_adjust=False, progress=False)
        if frame is None or frame.empty:
            continue
        # 구버전의 단일 열과 신버전의 (가격, 종목) 또는 (종목, 가격) 열을 지원한다.
        if isinstance(frame.columns, pd.MultiIndex):
            keys = [col for col in frame.columns if "Close" in col and ticker in col]
            if len(keys) != 1:
                raise ValueError(f"{ticker}의 종가 열을 하나로 특정할 수 없습니다.")
            close = frame[keys[0]]
        else:
            close = frame["Close"]
        close = pd.to_numeric(close, errors="coerce")
        # 시간대를 변환하면 거래일이 달라지므로 현지 날짜를 그대로 유지한다.
        close.index = pd.to_datetime(frame.index, errors="coerce").tz_localize(None).normalize()
        close = close[close.index.notna()]
        series[f"{name}_close"] = close[~close.index.duplicated(keep="last")]

    columns = [f"{name}_close" for name in _TICKERS]
    if not series:
        return pd.DataFrame(columns=["date", *columns])
    result = pd.concat(series, axis=1).reindex(columns=columns)
    return result.sort_index().rename_axis("date").reset_index()
