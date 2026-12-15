"use strict";
const assert = require("node:assert/strict");
global.window = {};
require("./web/history_stats.js");
require("./web/excess_history.js");
const {compareSpy, excessDistribution, validPair} = window.historyStats;
const {panel, ordered} = window.createExcessHistory({
  esc:String, dot:String, pct:x=>x+"%", pp:x=>x+"%p"
});

const row = (month,change,spy) => ({
  start_date:"2026-"+month+"-01",end_date:"2026-"+month+"-03",
  pct_change:change,spy_pct:spy,excess_pp:spy===null?null:change-spy
});
const missing = row("06",2,null);
const examples = [missing,row("04",1,4),row("04",1,1),row("03",-1,-3),row("03",4,0)];
const original = structuredClone(examples);
assert.deepEqual(excessDistribution(examples), {
  total:5,n:4,excluded:1,above:2,equal:1,below:1,above_pct:50,equal_pct:25,below_pct:25,
  mean_pp:.75,median_pp:1,min_pp:-3,max_pp:4,small_sample:true,
  peak_month:"2026-04",peak_n:2,concentrated:false
});
assert.equal(excessDistribution(examples.slice(1,4)).median_pp,0);
assert.equal(excessDistribution([row("04",.00001,0)]).above,1);
const invalid = [missing,{...examples[1],excess_pp:1},{...examples[2],spy_pct:NaN},
  {...examples[3],pct_change:Infinity},{...examples[4],excess_pp:"4"}];
assert(invalid.every(item=>!validPair(item)));
for(const list of [[],invalid]){
  const d = excessDistribution(list);
  assert.equal(d.n,0);
  assert.equal(d.excluded,list.length);
  for(const k of ["above_pct","equal_pct","below_pct","mean_pp","median_pp","min_pp","max_pp","peak_month"])
    assert.equal(d[k],null);
  assert(!d.small_sample && !d.concentrated);
}
const cluster = [...Array(8).fill(missing),...examples.slice(1),row("03",.02,0)];
assert.equal(excessDistribution(cluster).peak_month,"2026-03");
assert(excessDistribution(cluster).concentrated);
assert(!excessDistribution(Array(10).fill(examples[1])).small_sample);

// A matching start and end are insufficient when the sessions differ inside.
const QQQ = [1,2,3].map(i=>["2026-04-0"+i,100+i,i*1000]);
const SPY = QQQ.map(([date,,at],i)=>[date,100+2*i,at]);
const stock = {ticker:"QQQ",status:"complete",...row("04",1,4)};
const pair = compareSpy({QQQ,SPY},stock,2);
assert(Math.abs(pair.spyPct-4)<1e-10 && Math.abs(pair.excessPp+3)<1e-10);
for(const middle of [[],[SPY[1],SPY[1]],[[SPY[1][0],0,2000]],[[SPY[1][0],100,2001]],
  [[SPY[1][0],NaN,2000]],[["2026-04-01",100,2000]]]){
  const changed = [SPY[0],...middle,SPY[2]];
  assert.equal(compareSpy({QQQ,SPY:changed},stock,2),null);
  assert.equal(compareSpy({QQQ:changed,SPY},stock,2),null);
}
assert.equal(compareSpy({QQQ,SPY},{...stock,ticker:"SPY"},2),null);

// Sorting bars must preserve the original article index, even with ties and gaps.
const historical_evidence = [examples[3],missing,examples[1],row("05",1,1),examples[2]];
const view = {ticker:"QQQ",historical_evidence};
assert.deepEqual(ordered(historical_evidence).map(x=>x.index),[2,3,4,0]);
const report = panel(view,2,true);
assert.deepEqual([...report.matchAll(/href="#case-QQQ-(\d+)"/g)].map(m=>Number(m[1])),[2,3,4,0]);
assert(!report.includes("<button"));
assert(report.includes("전체 5개 중 4개 비교") && report.includes("10개 미만"));
assert(panel({...view,historical_evidence:cluster},2).includes("2026-03"));
assert.equal(panel({...view,ticker:"SPY"},2),"");
assert.equal(panel({...view,historical_evidence:[]},2),"");
const noPairs = panel({...view,historical_evidence:invalid},2);
assert(noPairs.includes("비교를 보류") && !/exBar|NaN|Infinity|undefined|0%/.test(noPairs));
assert.deepEqual(examples,original);
console.log("Historical excess distribution, session alignment and report links OK");
