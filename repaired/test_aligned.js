"use strict";
const assert = require("node:assert/strict");
global.window = {};
require("./web/aligned.js");
const {compare,members,initialIndex} = window.etfAligned;

// A weekend and a NY daylight-saving transition separate the first two closes.
const days = ["2025-03-07","2025-03-10","2025-03-11","2025-03-12"];
const close = (price,i) => [days[i],price,Date.parse(days[i]+(i?"T20:00Z":"T21:00Z"))];
const quotes = values => values.map(close);
const QQQ = quotes([100,99,110,90]);
const SPY = quotes([200,220,210,240]);
const data = {prices:{QQQ,SPY,GLD:quotes([10,12,13,999])}};
const event_at = new Date(QQQ[0][2]).toISOString();
const stock = {ticker:"QQQ",event_at,event_sources:[{date:event_at}],status:"complete",
  start_date:days[0],end_date:days[2],start_price:100,end_price:110,pct_change:10};
const other = {ticker:"SPY",status:"complete",start_date:days[1],end_date:days[3],pct_change:9.09};
const result = {stocks:[stock,other]};
const p = {question:"최근 한 달 QQQ와 SPY 비교",horizon:2,newsDate:days[0],priceDate:days[3]};
const frozen = JSON.stringify({data,p,result});
const table = compare(data,p,result,stock);
assert.equal(table.status,"complete");
assert.deepEqual(table.session_dates,days.slice(0,3));
assert.deepEqual(table.rows.map(row=>row.ticker),["QQQ","SPY"]);
assert.equal(table.rows[0].difference_pp,0);
assert.equal(table.rows[1].end_price,210);
assert.ok(Math.abs(table.rows[1].pct_change-5)<1e-8);
assert.ok(Math.abs(table.rows[1].difference_pp+5)<1e-8);
assert.equal(JSON.stringify({data,p,result}),frozen);

// A price-only peer needs no article. Manual additions don't change search results.
const single={stocks:[stock]};
assert.deepEqual(compare(data,p,single,stock),table);
assert.equal(compare(data,{...p,question:"qqq"},single,stock),null);
const extra=compare(data,p,single,stock,["GLD","QQQ","GLD"]);
assert.deepEqual(extra.rows.map(row=>row.ticker),["QQQ","GLD","SPY"]);
assert.ok(Math.abs(extra.rows[1].difference_pp-20)<1e-8);
assert.equal(extra.rows[1].end_price,13);
assert.deepEqual(compare(data,p,single,stock),table);
assert.deepEqual(members({question:"TQQQ, ＳＰＹ, QQQX, abc"},single),["QQQ","SPY","TQQQ"]);
assert.equal(initialIndex({question:"SPY와 QQQ"},result),1);
assert.deepEqual(members({question:"SPY 대비 QQQ 3거래일 초과수익률"},single),["QQQ"]);
assert.equal(initialIndex({question:"SPY 대비 QQQ 3거래일 초과수익률"},result),0);
assert.equal(initialIndex({question:"TQQQ SPY QQQ"},result),1);
assert.equal(initialIndex({question:"나스닥"},result),0);

for (const [prices,status] of [
  [undefined,"missing"], [SPY.slice(1),"missing"], [[SPY[0],SPY[1],SPY[3]],"missing"],
  [[SPY[0],SPY[2]],"misaligned"], [[SPY[0],[days[1],220,SPY[1][2]-1],SPY[2]],"misaligned"],
  [[...SPY,SPY[1]],"invalid"], [quotes([200,0,210]),"invalid"],
  [quotes([200,NaN,210]),"invalid"], [quotes([200,220,Infinity]),"invalid"]
]) {
  const modified = {prices:{...data.prices,SPY:prices}};
  const c = compare(modified,p,result,stock,["GLD"]);
  assert.equal(c.status,"complete");
  assert.equal(c.rows[1].status,"complete");
  assert.deepEqual(c.rows[2],{ticker:"SPY",status,start_price:null,end_price:null,pct_change:null,difference_pp:null});
}
assert.deepEqual(compare({prices:{QQQ,SPY:[...SPY].reverse()}},p,result,stock),table);
for (const bad of [{pct_change:11},{end_date:days[3]},{event_sources:[{date:days[2]}]}]) {
  const c=compare(data,p,result,{...stock,...bad});
  assert.equal(c.status,"mismatch");
  assert.deepEqual(c.rows,[]);
}
const held = {ticker:"QQQ",event_at,event_sources:stock.event_sources,status:"awaiting_observations",
  available_post_event_closes:1};
const pending=compare(data,{...p,priceDate:days[1]},result,held);
assert.equal(pending.status,"awaiting_observations");
assert.deepEqual(pending.rows,[]);
const early = new Date(QQQ[0][2]-1).toISOString();
const before = {...held,event_at:early,event_sources:[{date:early}],status:"no_prior_close",available_post_event_closes:2};
assert.equal(compare(data,p,result,before).status,"no_prior_close");
assert.equal(compare(data,{...p,priceDate:days[1]},result,stock).status,"mismatch");
console.log("Aligned returns, code order, extra peers, missing sessions, DST and observation cutoffs OK");
