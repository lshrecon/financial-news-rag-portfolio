"use strict";
const assert = require("node:assert/strict");
global.window = {};
require("./web/search.js");
const examples = require("./evaluation/examples.json");
assert.equal(new Set(examples.map(row => row[0])).size,13);
for (const [ticker,title,desc,expected] of examples) {
  assert.equal(window.relevanceTier(ticker,title,title+"\n\n"+desc),expected,title);
}
const params = {question:"QQQ",newsDate:"2025-11-07",priceDate:"2025-11-07",lookbackDays:7,horizon:3};
const row = (day,title,desc,no) => ["2025-11-0"+day+"T17:00:00Z",title,desc,"https://example.org/"+no];
const index = row(4,"나스닥100 지수 편입","미국 주식",0);
const lists = Array.from({length:85},(_,i)=>row(7,"거래대금 순위 "+i,"QQQ, SPY, XLK",i+1));
const data = {news:[...lists,index],prices:{QQQ:[],SPY:[],XLK:[]}};
for (const lookbackDays of [7,30]) {
  const r = window.searchArchive(data,{...params,lookbackDays});
  assert.equal(r.hits[0].title,index[1]);
  assert.equal(r.stocks[0].event_at,index[0]);
  assert.equal(r.relatedPool.length,80);
  assert.equal(window.repriceArticle(data,params,r.hits[1],"QQQ").event_at,lists[0][0]);
}
const wide = row(7,"미국 기술주 반등","XLK 5% 상승",100);
const narrow = row(5,"미국 반도체 기술주 반등","상승세",101);
const tick = window.searchArchive({...data,news:[wide,narrow]},{...params,question:"반도체 기술주 XLK"});
assert.equal(tick.hits[0].title,narrow[1]);
assert.equal(tick.stocks[0].event_at,narrow[0]);
console.log("13 ETF relevance tiers, topic priority, event selection, manual override passed");
