// Run with node test_search.js. No browser, model or network needed.
"use strict";
const assert = require("node:assert/strict");
global.window = {};
require("./web/search.js");

const params = {question:"QQQ", newsDate:"2024-11-15", priceDate:"2024-11-15", horizon:3};
const story = (date, title, id) => [date, title, "나스닥", "https://example.org/" + id];
const search = news => window.searchArchive({news, prices:{}}, params);
const title = "가상 증시 소식…나스닥 모의 지수 1%↓";
const original = story("2024-11-14T23:56:00Z", title, "first");
const copy = story("2024-11-14T21:54:00Z", title, "copy");
const others = Array.from({length:11}, (_, i) =>
  story("2024-11-01T15:00:00Z", "나스닥 관련 소식 " + i, i));
const result = search([original, copy, ...others]);
assert.equal(result.count, 12);
assert.equal(result.hits.length, 12);
assert.equal(result.hits.filter(h => h.title === title).length, 1);
assert.ok(result.hits.some(h => h.url === original[3]));

// 01:00 UTC still belongs to the previous New York day. 05:00 UTC is midnight.
const nextDay = "2024-11-15T05:00:00Z";
const cases = [
  original,
  story("2024-11-15T01:00:00Z", title.replace("…", " ... "), "quoted"),
  story(nextDay, title, "tomorrow"),
  story(nextDay, title.replace("↓", "↑"), "up"),
  story(nextDay, "나스닥 제목 수정", "up"),
  story(nextDay, "", "untitled1"),
  story(nextDay, "", "untitled2"),
];
assert.equal(search(cases).hits.length, 5);
assert.equal(search([original, copy]).hits.length, 1);
assert.equal(search([original, cases[1]]).hits.length, 1);
assert.equal(search([original, cases[2]]).hits.length, 2);
assert.equal(search([cases[2], cases[3]]).hits.length, 2);
console.log("Browser search deduplication passed");

const rows = (...titles) => titles.map((title, i) => [nextDay, title, "", "https://example.org/" + i]);
const ask = (question, news) => window.searchArchive({news, prices:{}}, {...params, question});
const articles = rows("나스닥 상승", "금리인하에 나스닥 강세", "분배금 공시", "착륙 후 나스닥 반등",
  "나스닥 금리 인상, 통신비 동결", "나스닥, 연준이 기준금리를 25bp 인하했다");
for (const question of ["QQQ 분배금", "QQQ 화성탐사선 착륙", "QQQ 금리 동결", "QQQ 금리동결"]) {
  const result = ask(question, articles);
  assert.equal(result.reason, "no_topic_match", question);
  assert.equal(result.count, 0);
  assert.deepEqual(result.hits, []);
  assert.deepEqual(result.stocks, []);
}
assert.equal(ask("QQQ ETF 관련 최신 뉴스를 알려줘", articles).count, 5);
assert.equal(ask("QQQ", articles).count, 5);
for (const question of ["금리 인하 나스닥 QQQ ETF", "금리 인하 이후 QQQ는 어떻게 움직였어?", "QQQ 금리인하"]) {
  const result = ask(question, articles);
  assert.equal(result.count, 2, question);
  assert.ok(result.hits.every(h => h.tickers.includes("QQQ")));
  assert.ok(result.hits.every(h => window.matchedTopics(question, h.text).includes("금리 인하")));
}
assert.equal(ask("QQQ 금리 동결", rows("나스닥, 기준금리를 동결")).count, 1);
assert.equal(ask("QQQ 분배금은?", rows("QQQ의 분배금 발표")).count, 1);
assert.equal(ask("QQQ 화성탐사선 착륙", rows("화성탐사선이 착륙한 날 나스닥은")).count, 1);
assert.equal(ask("원유 국제 유가 XLE", rows("국제 유가 상승", "원유 선물", "에너지", "유가 증권시장")).count, 2);
assert.equal(ask("반도체 기술주 XLK", rows("반도체 수출", "기술주 급등", "데이터센터")).count, 2);
assert.equal(ask("금값 상승 GLD", rows("금값 급등", "금가격 하락. 물가 상승", "국제금융시장 상승")).count, 1);

const metalNews = rows("국제금융센터", "국제 금융 동향", "낮은 가격의 현금 ETF", "골드만삭스",
  "실버산업", "금리", "국제금값 상승", "금 현물", "은 시세", "국제은값", "금·은 가격");
for (const [question, ticker] of [["금 뉴스","GLD"], ["은 뉴스","SLV"], ["금","GLD"], ["은","SLV"]]) {
  const result = ask(question, metalNews);
  assert.equal(result.count, 3, question);
  assert.ok(result.hits.every(h => h.tickers.includes(ticker)));
}
// Generic finance, local healthcare and product promotions need a sector clue.
assert.deepEqual(window.articleTickers("국제금융 소식"), []);
assert.deepEqual(window.articleTickers("미국 은행주 상승"), ["XLF"]);
assert.deepEqual(window.articleTickers("충남 의료비 지원, 혁신기업과 맥도날드 행사"), []);
assert.deepEqual(window.articleTickers("헬스케어주로 매수세 이동"), ["XLV"]);
assert.deepEqual(window.articleTickers("미국 소매 판매"), ["XLY"]);
assert.deepEqual(window.articleTickers("TQQQ의 전망"), ["TQQQ"]);
for (const code of Object.keys(require("./web/ticker_rules.json"))) {
  assert.deepEqual(window.articleTickers(code + " ETF"), [code]);
}
assert.deepEqual(window.articleTickers("낮은 가격, 현금 ETF"), []);
assert.deepEqual(window.articleTickers("금·은 가격"), ["GLD", "SLV"]);
assert.deepEqual(window.articleTickers("gold, SILVER"), ["GLD", "SLV"]);
console.log("Topic matching and ETF aliases passed");

// A selected article replaces the original event. Its own timestamp controls
// price windows and the historical sample, including before/after close.
const close = (date, price) => [date, price, Date.parse(date + "T21:00:00Z")];
const quotes = [close("2024-11-15", 121), close("2024-11-14", 110), close("2024-11-13", 100),
                close("2024-10-02", 95), close("2024-10-01", 90)];
const data = {
  news:[
    story("2024-10-01T21:01:00Z", "나스닥 금리 인하 결정", "oct"),
    story("2024-10-02T21:01:00Z", "나스닥 관련 소식", "off-topic"),
    story("2024-11-14T20:59:00Z", "나스닥 금리인하 단행", "early"),
    story("2024-11-14T21:00:00Z", "나스닥 금리 인하 발표", "late")
  ],
  prices:{QQQ:quotes, GLD:quotes}
};
const query = {...params, question:"QQQ 금리 인하", horizon:1, lookbackDays:7};
const {hits, stocks} = window.searchArchive(data, query);
assert.equal(hits.length, 2);
assert.equal(stocks[0].start_price, 110);
const early = hits.find(h => h.url.endsWith("early"));
const late = hits.find(h => h.url.endsWith("late"));
assert.deepEqual(window.repriceArticle(data, query, late, "QQQ"), stocks[0]);
const selected = window.repriceArticle(data, query, early, "QQQ");
assert.equal(selected.start_price, 100);
assert.equal(selected.end_price, 110);
assert.ok(Math.abs(selected.pct_change - 10) < 1e-8);
assert.equal(selected.event_at, early.date);
assert.equal(selected.event_sources[0].url, early.url);
assert.equal(selected.historical_evidence[0].start_price, 90);
assert.equal(selected.historical_evidence[0].end_price, 95);
assert.equal(window.repriceArticle(data, query, early, "GLD"), null);
assert.equal(window.repriceArticle(data, query, {...early, date:"2024-11-16T14:00:00Z"}, "QQQ"), null);
assert.equal(window.repriceArticle(data, query, {...early, tickers:undefined}, "QQQ").start_price, 100);
const waiting = window.repriceArticle(data, {...query, horizon:2}, late, "QQQ");
assert.equal(waiting.status, "awaiting_observations");
assert.equal(waiting.available_post_event_closes, 1);
assert.equal(waiting.historical_evidence.length, 1);
assert.equal(waiting.historical_evidence[0].end_price, 100);
assert.equal(waiting.historical_evidence[0].sources[0].url, data.news[0][3]);
assert.equal(window.repriceArticle(data, query, {...early, date:data.news[0][0]}, "QQQ"), null);
const noFuture = window.repriceArticle(data, {...query, horizon:3}, early, "QQQ");
assert.deepEqual(noFuture.historical_evidence, []);
console.log("Article price windows and historical cutoffs passed");

// New York midnight changes UTC offset across both DST transitions.
for (const [newsDate, first] of [["2025-03-11","2025-03-05T05:00:00Z"],["2024-11-05","2024-10-30T04:00:00Z"]]) {
  const p = {...params, newsDate, priceDate:newsDate, lookbackDays:7};
  const inside = story(first, "QQQ ETF 편입", "first");
  const outside = story(new Date(Date.parse(first)-1).toISOString(), "QQQ 분배금 발표", "old");
  const recent = story(newsDate + "T15:00:00Z", "나스닥 지수 변동", "recent");
  const archive = {news:[outside, inside, recent], prices:{QQQ:[]}};
  const found = window.searchArchive(archive, p);
  assert.equal(found.count, 2);
  assert.equal(found.stocks[0].event_at, first);
  assert.equal(window.searchArchive(archive, {...p, lookbackDays:30}).count, 3);
  assert.equal(window.searchArchive(archive, {...p, question:"QQQ 분배금"}).reason,"no_recent_match");
  assert.throws(() => window.searchArchive(archive, {...p, lookbackDays:5}));
}
console.log("Recent windows and ETF mention priority passed");
