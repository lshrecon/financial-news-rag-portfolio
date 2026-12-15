"use strict";
const assert=require("node:assert/strict");
global.window={};
require("./web/benchmark_plot.js");
const {series,report}=window.etfBenchmarkPlot;

const days=["2026-12-03","2026-12-04","2026-12-07","2026-12-08","2026-12-09"];
const build=(prices,spy)=>{
  const flow={ticker:"QQQ",horizon_sessions:2,benchmark:{ticker:"SPY"},
    points:days.map((date,i)=>({date,offset:i-2,price:prices[i]}))};
  for(const [key,start] of [["pre",0],["post",2]]){
    const end=start+2;
    const pct_change=(prices[end]/prices[start]-1)*100;
    flow[key]={status:"complete",start_date:days[start],end_date:days[end],start_price:prices[start],pct_change};
    const ref=(spy[end]/spy[start]-1)*100;
    flow.benchmark[key]={status:"complete",prices:spy.slice(start,end+1),pct_change:ref,excess_pp:pct_change-ref};
  }
  return flow;
};
const flow=build([100,90,80,70,60],[200,180,160,120,100]);
for(const key of ["pre","post"]){
  const rows=series(flow,key);
  assert.equal(rows.length,3);
  assert.deepEqual(rows[0],{date:flow[key].start_date,etf:0,spy:0,excess:0});
  const last=rows.at(-1);
  assert.equal(last.date,flow[key].end_date);
  assert.equal(last.etf,flow[key].pct_change);
  assert.equal(last.spy,flow.benchmark[key].pct_change);
  assert.equal(last.excess,flow.benchmark[key].excess_pp);
}
assert.equal(series(flow,"post")[1].excess,12.5);
assert.equal(series(flow,"post").at(-1).excess,12.5);
assert.equal(series(flow,"pre").at(-1).excess,0);
const unavailable={status:"unavailable",prices:[],pct_change:null,excess_pp:null};
const partial={...flow,post:{status:"awaiting_observations"},benchmark:{...flow.benchmark,post:unavailable}};
assert.deepEqual(series(partial,"post"),[]);
assert.equal(series(partial,"pre").length,3);
assert(report(partial).includes("관측 대기"));
const gap={...flow,benchmark:{...flow.benchmark,pre:{...unavailable,status:"missing"}}};
assert(report(gap).includes("비교 자료 부족"));
assert.deepEqual(series(gap,"pre"),[]);
assert.deepEqual(series(gap,"post"),series(flow,"post"));
const flat=build(Array(5).fill(100),Array(5).fill(10));
for(const item of [flow,flat,partial,gap,build([1,2,3,4,5],[5,4,3,2,1])]){
  const snapshot=JSON.stringify(item),svg=report(item);
  assert(!/NaN|Infinity|undefined|<script/.test(svg));
  assert(svg.includes("0%") && svg.includes("발표 전") && svg.includes("발표 후"));
  assert.equal(JSON.stringify(item),snapshot);
}
console.log("SPY cumulative charts: start resets, daily gaps, final returns and partial windows OK");
