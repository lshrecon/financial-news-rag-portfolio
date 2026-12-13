"use strict";
const assert = require("node:assert/strict");
global.window = {};
require("./web/search.js");

// Exercise both the evidence label and the search filter with the same text.
const cases = [
  ["비트코인 하락 BITO", "비트코인(BTC) 가격이 전일 대비 3.99% 하락했다",
    "비트코인 '장중 상승', COIN주가 하락 vs BITO 급락"],
  ["비트코인 하락 BITO", "비트코인 상승 후 반전…BTC는 장중 4.1%↓",
    "리플(XRP) 3.99% 하락…비트코인보다 하락폭 작아"],
  ["비트코인 하락 BITO", "리플 상승, 비트코인 하루 새 6% 급락", "비트코인 가격은 하락하지 않았다"],
  ["금값 상승 GLD", "급등한 국제 금값…국내 시세는?", "금가격 하락 물가 상승"],
  ["금값 상승 GLD", "금 선물 0.12%↑", "금값은 금리 상승과 달러 강세에 하락했다"],
  ["은값 하락 SLV", "금·은 가격 동향\n은값은 소폭 내려", "은값은 올랐다\n국제유가 급락"],
  ["원유 국제 유가 상승 XLE", "국제유가 6% 급등, 기술주 약세", "유가 하락에 힘입어 증시 상승"],
  ["원유 국제 유가 하락 XLE", "WTI 선물 전 거래일 대비 2.2% 하락", "원유 상승\n\n하락한 나스닥"],
];
for (const [question, yes, no] of cases) {
  const move = question.includes("상승") ? "상승" : "하락";
  assert(window.matchedTopics(question, yes).includes(move), yes);
  assert(!window.matchedTopics(question, no).includes(move), no);
  const news = [yes, no].map((title, i) => ["2025-04-06T12:00:00Z", title, "", "https://example.org/" + i]);
  const result = window.searchArchive({news, prices:{}}, {
    question, horizon:3, newsDate:"2025-04-06", priceDate:"2025-04-06", lookbackDays:7
  });
  assert.deepEqual(result.hits.map(h => h.title), [yes], question);
}
console.log("Asset-specific direction checks passed");
