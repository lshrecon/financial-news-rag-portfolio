"use strict";
const assert = require("node:assert/strict");
global.window = {};
require("./web/search.js");
const suite = require("./evaluation/intent_cases.json");
const edges = require("./evaluation/intent_edges.json");
for (const c of suite.cases) {
  const input = {question:c.question,horizon:3,lookbackDays:c.initialDays ?? 7};
  assert.deepEqual(window.resolveIntent(input),
    {question:c.query,horizon:c.horizon,lookbackDays:c.lookbackDays},c.question);
  assert.equal(input.question,c.question);
}
for (const [question,query,lookbackDays,horizon] of edges.valid)
  assert.deepEqual(window.parseIntent(question),{query,lookbackDays,horizon},question);
for (const question of edges.invalid) assert.throws(()=>window.parseIntent(question),Error,question);

// A recent article about something else must not beat the older one on the right topic.
const data = {
  version:"test", news:[
    ["2025-10-22T15:00:00Z","유가 상승 XLE","","https://example.org/wanted"],
    ["2025-11-06T15:00:00Z","XLE 유가 하락, 금값 상승 5거래일","","https://example.org/wrong"]
  ], prices:{XLE:[21,22,23,24,27,28,29].map((day,i)=>{
    const date="2025-10-"+day;
    return [date,100+i,Date.parse(date+"T20:00:00Z")];
  })}
};
const p = {question:"최근 한 달 유가가 오른 뒤 XLE는 5거래일 후 어떻게 움직였어?",
  newsDate:"2025-11-07",priceDate:"2025-11-10",lookbackDays:7,horizon:1};
const result=window.searchArchive(data,p);
assert.equal(result.hits.length,1);
assert.equal(result.stocks[0].end_date,"2025-10-28");
assert.deepEqual(window.matchedTopics(p.question,result.hits[0].title),["유가","상승"]);
const manual=window.repriceArticle(data,p,result.hits[0],"XLE");
assert.equal(manual.end_date,result.stocks[0].end_date);
assert.equal(window.repriceArticle(data,{...p,question:"XLE"},result.hits[0],"XLE"),null);
assert.equal(window.searchArchive(data,{...p,question:"최근 7일 유가 상승 XLE"}).reason,"no_recent_match");
assert.throws(()=>window.searchArchive(data,{...p,question:"최근 5거래일 XLE"}));
console.log("Korean intent, direction, lookback, price horizon and manual selection passed");
