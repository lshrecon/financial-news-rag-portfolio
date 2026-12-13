# ETF Lens | データの扱い · 데이터 관리

[日本語 README](README.md) · [한국어 README](README.ko.md)

## 公開デモ · 공개 데모

`python demo/build.py` は固定シードの生成器で `demo/synthetic/` のCSVを作り直し、`demo/etf-lens.html` を生成します。初期データの取得や認証は不要です。実データ用の更新コマンドは使いません。

`python demo/build.py`는 `demo/synthetic/` 아래 CSV 세 개를 합성 데이터로 다시 쓰고 `demo/etf-lens.html`을 만듭니다. 실제 데이터나 인증 정보는 필요 없습니다. 아래 갱신 명령은 실제 자료가 있을 때만 사용합니다.

## ローカルデータ · 개인용 데이터

利用権のあるデータをリポジトリ直下の `data/` に用意してください。自動収集をゼロから開始する機能はありません。初期CSVの列は次の順序です。デモ専用の `source` 列を追加しないでください。

사용 권한이 있는 초기 자료를 저장소 최상위의 `data/`에 준비합니다. 갱신 프로그램은 빈 폴더에서 최초 데이터 세트를 만들지 않습니다. UTF-8 CSV 헤더 순서는 다음과 같습니다. 데모 전용 `source` 열은 넣지 않습니다.

| File | CSV header |
|---|---|
| `naver_economy_news_clean.csv` | `published_at_utc,title_raw,title,description_raw,description,naver_link,original_link,query_used` |
| `price_long_3y.csv` | `date_kst,ticker,adj_close` |
| `etf_profile.csv` | `ticker,name` |

- `published_at_utc` はタイムゾーン付きのISO 8601、`date_kst` は既存の列名で、値はニューヨーク取引日です。銘柄ごとに同じ取引日を揃えます。
- `published_at_utc`는 시간대를 포함하는 ISO 8601 형식입니다. 기존 열 이름인 `date_kst`의 실제 값은 뉴욕 거래일입니다. 모든 종목에 같은 거래일이 있어야 합니다.
- ARKK, BITO, DIA, GLD, QQQ, SLV, SPY, TQQQ, XLE, XLF, XLK, XLV, XLY

```sh
python repaired/build_html.py
python repaired/app.py
```

## 手動更新 · 수동 갱신

ニュースには環境変数 `NAVER_CLIENT_ID` と `NAVER_CLIENT_SECRET`、価格には yfinance を使います。インターネット接続が必要です。検索語ごとに直近最大1,000件を取得するため、過去の欠落をすべて補える保証はありません。

뉴스는 환경 변수 `NAVER_CLIENT_ID`와 `NAVER_CLIENT_SECRET`을 사용하고 가격은 yfinance로 받아옵니다. 인터넷 연결이 필요합니다. 검색어마다 최근 최대 1,000건을 조회하므로 과거 공백을 모두 채우지는 못합니다.

```sh
python repaired/update_data.py --source all
```

`all` の代わりに `news` または `prices` も指定できます。更新後は `repaired/snapshots/current.txt` が示す版を優先します。ローカル用の `ETF 뉴스 분석.html` は実データを含むため、外部に共有しないでください。

`all` 대신 `news` 또는 `prices`도 지정할 수 있습니다. 갱신 후에는 `repaired/snapshots/current.txt`가 가리키는 버전을 우선합니다. 갱신이 끝나면 페이지를 다시 여세요. 개인용 `ETF 뉴스 분석.html`에는 실제 자료가 포함되므로 외부에 공유하지 마세요.
