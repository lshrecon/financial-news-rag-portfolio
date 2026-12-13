"use strict";
const assert = require("node:assert/strict");
global.window = {};
require("./web/search.js");
const {classify,compatible} = window.rateEvents;
const cases = require("./evaluation/rate_cases.json");
for (const [title,text,action,kind,bank] of cases) {
  const expected = action ? {action,kind,bank} : null;
  assert.deepEqual(classify(title,text),expected,title);
  assert.deepEqual(classify(title,title+"\n\n"+text),expected,title);
  for (const [,,a,k,b] of cases) {
    const other = a ? {action:a,kind:k,bank:b} : null;
    const valid = !expected || (kind !== "unclear" && bank !== "other" && action===a && kind===k && bank===b);
    assert.equal(compatible(expected,other),valid,title);
  }
}

const params = {question:"QQQ 금리 인하", newsDate:"2025-11-07", priceDate:"2025-11-10", horizon:1, lookbackDays:7};
const prices = {QQQ:Array.from({length:85},(_,i)=>{
  const close = Date.parse("2025-08-20T20:00:00Z")+i*86400000;
  return [new Date(close).toISOString().slice(0,10),100+i,close];
})};
const news = [
  ["11-07","연준 금리 인하 기대"],
  ["11-07","연준 금리 인하 단행"],
  ["11-06","연준 금리 인하 기대 후퇴"],
  ["11-05","연준 금리 긴급 인하 결정"],
  ["11-04","연준 금리 인하"],
  ["10-28","연준 금리 인하 기대 확산"], // less than 30 days before the reference
  ["09-25","한국은행 금리 인하 기대"],
  ["09-24","연준 금리 인하 기대 후퇴 지속"],
  ["09-23","연준 금리 인하 결정"],
  ["09-22","금리 인하 기대"],
  ["09-19","연준 금리 인하 가능성"],
  ["09-18","연준 금리 긴급 인하 단행"],
  ["09-17","연준 금리 인하 요구"],
].map(([day,title],i)=>["2025-"+day+"T16:00:00Z","QQQ "+title,"","https://example.org/"+i]);
const data = {news,prices};
const result = window.searchArchive(data,params);
assert.equal(result.hits.length,5);
const stock = result.stocks[0];
assert.equal(stock.event_sources.length,1); // conflicting news at the same timestamp
const check = (s,kind,ids)=>{
  assert.equal(s.event_class.kind,kind);
  assert.deepEqual(s.historical_evidence.flatMap(h=>h.sources.map(r=>r.title)),ids.map(i=>news[i][1]));
  for (const row of s.historical_evidence) assert.deepEqual(row.event_class,s.event_class);
};
const groups = [["expected",[10,12]],["decision",[8]],["reversal",[7]],["emergency",[11]],["unclear",[]]];
check(stock,...groups[news.findIndex(n=>n[1]===stock.event_sources[0].title)]);
for (const [index,[kind,ids]] of groups.entries()){
  const hit = result.hits.find(h=>h.title===news[index][1]);
  check(window.repriceArticle(data,params,hit,"QQQ"),kind,ids);
}
const noMatch = window.searchArchive({news:news.filter((_,i)=>[0,5,6,7,8,9,11].includes(i)),prices},params);
check(noMatch.stocks[0],"expected",[]);
console.log(cases.length+" rate cases and historical selection passed");
