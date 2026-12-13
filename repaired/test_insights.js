// Run with node test_insights.js. No DOM, model or network needed.
"use strict";
const assert = require("node:assert/strict");
global.window = {};
require("./web/insights.js");
const {groupStories, compareSpy} = window.etfInsights;

// Day diversity is presentation-only. Never drop a ticker's automatic source or alter scores.
for (const [day, midnight] of [["2025-01-15", "05"], ["2025-07-15", "04"]]) {
  const boundary = Date.parse(day + "T" + midnight + ":00:00Z");
  const makeHit = (i, when) => ({url:"https://news.example/" + i, date:new Date(when).toISOString(),
    title:"시장 " + i, score:1 - i/100});
  const top = Array.from({length:12}, (_, i) => makeHit(i, boundary-1));
  const tail = Array.from({length:16}, (_, i) => makeHit(i+12, boundary + 86400000 * Math.floor(i/4)));
  const result = {hits:top, relatedPool:[...top, ...tail],
    stocks:[{event_sources:[top[9]]}, {event_sources:[top[7]]}]};
  const original = JSON.stringify(result);
  const spread = window.etfInsights.spreadDates(result);
  assert.deepEqual(spread.map(h=>h.title), [0,1,2,7,9,12,13,16,17,20,21,24].map(i=>"시장 " + i));
  assert.equal(JSON.stringify(result),original);
  assert.equal(window.etfInsights.spreadDates({...result, relatedPool:top}), top);
  assert.equal(window.etfInsights.spreadDates({...result, relatedPool:[...top,makeHit(27,boundary-2)]}), top);
  const short = window.etfInsights.spreadDates({...result,relatedPool:[...top,tail[0]]});
  assert.equal(short.length, 12);
  assert.equal(short.at(-1), tail[0]);
  assert.equal(short[10], top[10]);
}
console.log("NY day diversity, pinned evidence and relevance fallback passed");

const november = "2024-11-14T22:24:00+00:00";
const story = (title, date = november) => Object.freeze({title, date, text:"같은 기사 발췌"});
const record = story("나스닥 사상 첫 2만선…금리인하 기대에 빅테크 랠리 [뉴욕증시 브리핑...", "2024-12-11T22:10:00Z");
const record2 = story("[뉴욕증시]사상 첫 2만선 지붕 뚫은 나스닥…금리인하 전망에 '빅테크 ...", "2024-12-11T21:42:00Z");
const fall = story("뉴욕증시, 파월 '금리인하 속도조절' 발언에 하락…나스닥 0.64%↓");
const fall2 = story("뉴욕증시, 파월도 인정한 인플레 불안…나스닥 0.64%↓ 마감", "2024-11-14T23:56:00Z");
const other = story("트럼프 트레이드 식고 파월 의장 발언에 다우 나스닥 휘청");
const hits = Object.freeze([record, fall, other, fall2, record2]);
const groups = groupStories(hits);
assert.deepEqual(groups, [[record, record2], [fall, fall2], [other]]);
assert.deepEqual(groupStories([]), []);
for (const hit of hits) assert.equal(groups.flat().filter(h => h === hit).length, 1);

// Real midnight boundaries in both New York standard and daylight time.
for (const [day, midnight] of [["2024-11-15", "05"], ["2025-07-09", "04"]]) {
  const boundary = Date.parse(day + "T" + midnight + ":00:00Z");
  const a = story(fall.title, new Date(boundary - 6 * 3600000).toISOString());
  const b = story("파월 발언에 나스닥 지수 -0.64%", new Date(boundary - 1).toISOString());
  const c = story(fall2.title, new Date(boundary).toISOString());
  assert.deepEqual(groupStories([a, b, c]), [[a, b], [c]]);
}
for (const title of [
  "파월 발언에 나스닥 0.64%↑", "파월 발언에 나스닥 0.64% 상승",
  "파월 발언에 나스닥 +0.64%", "파월 발언에 나스닥 0.64%",
  "파월 발언에 나스닥 0.65%↓", "파월 발언에 다우 0.64%↓",
  "뉴욕증시, 관세 불안에 나스닥 0.64%↓", "파월 발언에 장중 나스닥 0.64%↓",
  "파월 발언에 나스닥 0.64%↓ 다우 0.7%↑", ""
]) assert.equal(groupStories([fall, story(title)]).length, 2, title);
for (const title of ["나스닥 2만선 붕괴", "나스닥 사상 첫 2만선 돌파 실패", "나스닥 첫 2만선 이탈",
                     "나스닥 사상 첫 2만선 돌파 전망", "코스피 첫 2만선", "나스닥 사상 첫 3만선"]) {
  assert.equal(groupStories([record, story(title, record.date)]).length, 2, title);
}
assert.equal(groupStories([fall, story(fall2.title, "invalid")]).length, 2);
const ppi = story("PPI에 나스닥 0.64%↓");
const bridge = story("파월·PPI에 나스닥 0.64%↓");
assert.deepEqual(groupStories([fall, bridge, ppi]), [[fall, bridge], [ppi]]);

const stock = {ticker:"QQQ", status:"complete", start_date:"2025-09-19", end_date:"2025-09-24", pct_change:-0.4269512831834854};
const start = [stock.start_date, 663.7000122070312], end = [stock.end_date, 661.0999755859375];
const mid = ["2025-09-22", 700];
const prices = {SPY:[end, mid, start]};
const {spyPct, excessPp} = compareSpy(prices, stock);
assert.ok(Math.abs(spyPct - (end[1] / start[1] - 1) * 100) < 1e-10);
assert.ok(Math.abs(excessPp - (stock.pct_change - spyPct)) < 1e-10);
assert.deepEqual(compareSpy({SPY:[[start[0], 100], [end[0], 125]]}, {...stock, pct_change:0}),
  {spyPct:25, excessPp:-25});
for (const change of [
  {ticker:"SPY"}, {ticker:" spy "}, {status:"awaiting_observations"}, {status:"no_prior_close"},
  {pct_change:null}, {pct_change:NaN}, {end_date:start[0]}, {start_date:end[0], end_date:start[0]}
]) assert.equal(compareSpy(prices, {...stock, ...change}), null);
for (const SPY of [
  undefined, [], [mid, end], [start, mid], [start, start, end], [[start[0], 0], end],
  [start, [end[0], -5]], [start, [end[0], Infinity]], [[start[0], NaN], end]
]) assert.equal(compareSpy({SPY}, stock), null);
console.log("Story grouping and same-session SPY comparison passed");
