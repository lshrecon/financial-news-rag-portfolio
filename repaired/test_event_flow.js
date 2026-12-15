"use strict";
const assert=require("node:assert/strict");
global.window={};
require("./web/event_flow.js");
require("./web/flow_plot.js");
const {analyze}=window.etfEventFlow;
const days=["2025-03-05","2025-03-06","2025-03-07","2025-03-10","2025-03-11","2025-03-12"];
// Friday and Monday close at different UTC hours, on either side of US DST.
const rows=values=>values.map((v,i)=>[days[i],v,Date.parse(days[i]+(i<3?"T21:00Z":"T20:00Z"))]);
const quotes=rows([100,110,120,90,150,135]);
const prices=(a,b=quotes)=>({prices:{QQQ:a,SPY:b}});
const params={newsDate:days[4],priceDate:days[5],horizon:1};
const event_at="2025-03-10T19:59:59Z";
function stock(time=event_at) {
  return {ticker:"QQQ",event_at:time,event_sources:[{date:time}],start_date:days[2],end_date:days[3],
    status:"complete",start_price:120,end_price:90,pct_change:-25};
}
const flow=(a=quotes,s=stock(),p=params)=>analyze(prices(a),p,s);
const a=flow();
assert.equal(a.direction,"up_then_down");
assert.deepEqual(a.points.map(p=>[p.offset,p.date,p.price]),[[-1,days[1],110],[0,days[2],120],[1,days[3],90]]);
assert.ok(Math.abs(a.pre.pct_change-100/11)<1e-10);
assert.equal(a.post.pct_change,-25);
assert.equal(flow(quotes,stock("2025-03-08T11:00Z")).baseline_date,days[2]);
assert.equal(flow(quotes,stock("2025-03-07T21:00Z")).baseline_date,days[2]);
const close={...stock("2025-03-10T20:00Z"),start_date:days[3],end_date:days[4],
  start_price:90,end_price:150,pct_change:(150/90-1)*100};
assert.equal(flow(quotes,close).direction,"down_then_up");
for(const [x,z,label] of [[100,140,"both_up"],[130,100,"both_down"],[120,120,"flat_both"],
    [120,110,"flat_before"],[100,120,"flat_after"],[120.00001,120.00001,"down_then_up"]]){
  assert.equal(flow(rows([90,x,120,z]),{...stock(),end_price:z,pct_change:(z/120-1)*100}).direction,label);
}
const trimmed=quotes.slice(2);
const short=analyze(prices(trimmed,trimmed),params,stock());
assert.equal(short.pre.status,"insufficient_history");
assert.equal(short.pre.pct_change,null);
assert.equal(short.post.pct_change,-25);
assert.equal(short.direction,null);
const waiting={ticker:"QQQ",event_at,event_sources:[{date:event_at}],status:"awaiting_observations",available_post_event_closes:1};
const earlier={newsDate:days[3],priceDate:days[3],horizon:2};
const b=flow(quotes,waiting,earlier);
assert.equal(b.pre.status,"complete");
assert.equal(b.post.status,"awaiting_observations");
assert.equal(b.direction,null);
assert.equal(b.post.pct_change,null);
assert.deepEqual(b.points.map(p=>p.offset),[-2,-1,0,1]);
assert.deepEqual(b,flow(rows([100,110,120,90,999,999]),waiting,earlier));
const noPrior={...waiting,status:"no_prior_close",event_at:"2025-03-05T20:59Z",available_post_event_closes:1};
noPrior.event_sources=[{date:noPrior.event_at}];
assert.equal(flow(quotes,noPrior).status,"no_prior_close");
assert.deepEqual(flow(quotes,noPrior).points,[]);
for(const s of [{...stock(),pct_change:25},{...stock(),event_sources:[{date:days[0]}]},
    {...stock(),start_date:days[0]},{...stock(),event_sources:[]}]){
  assert.equal(flow(quotes,s).status,"mismatch");
  assert.deepEqual(flow(quotes,s).points,[]);
}
const without=i=>quotes.filter((_,j)=>i!==j);
assert.equal(flow(without(1)).pre.status,"missing");
assert.equal(flow(without(1)).post.status,"complete");
assert.equal(flow([...quotes,quotes[1]]).pre.status,"invalid");
assert.equal(flow(rows([100,0,120,90])).pre.status,"invalid");
assert.equal(flow(rows([100,NaN,120,90])).pre.status,"invalid");
assert.equal(flow(without(2),{...stock(),start_date:days[1],start_price:110,pct_change:(90/110-1)*100}).status,"missing");
const gap=flow(without(3),{...stock(),end_date:days[4],end_price:150,pct_change:25});
assert.equal(gap.post.status,"missing");
assert.equal(gap.post.pct_change,null);
assert.equal(gap.points.at(-1).offset,0);
assert.equal(gap.direction,null);
const conflicting=quotes.map(([day,v,ms],i)=>[day,v,i===2?ms+1:ms]);
assert.equal(analyze(prices(quotes,conflicting),params,stock()).status,"mismatch");
const last=quotes.slice(2,3);
const single=analyze(prices(last,last),params,{...waiting,available_post_event_closes:0});

// Two sessions on each side of the Friday close. A reversed SPY tape must
// still line up with the selected ETF's dates, including Monday after DST.
const two={...stock(),end_date:days[4],end_price:150,pct_change:25};
const compare=spy=>analyze(prices(quotes,spy),{...params,horizon:2},two);
const spy=rows([100,110,125,140,150,160]);
const paired=compare([...spy].reverse());
const absent=status=>({status,prices:[],pct_change:null,excess_pp:null});
assert.equal(paired.benchmark.ticker,"SPY");
for (const [key,values,change,difference] of [["pre",[100,110,125],25,-5],["post",[125,140,150],20,5]]) {
  const side=paired.benchmark[key];
  assert.equal(side.status,"complete");
  assert.deepEqual(side.prices,values);
  assert.ok(Math.abs(side.pct_change-change)<1e-10);
  assert.ok(Math.abs(side.excess_pp-difference)<1e-10);
}
// Both fell by 1.00% on screen. Subtracting before rounding yields +0.007pp.
const precise=analyze(prices(rows([100,100,99.004,99.004]),rows([100,100,98.997,98.997])),
  params,{...stock(),start_price:99.004,end_price:99.004,pct_change:0});
assert.ok(Math.abs(precise.benchmark.pre.excess_pp-0.007)<1e-10);
assert.equal(precise.benchmark.post.excess_pp,0);
assert.equal(a.benchmark.post.excess_pp,0);
assert.deepEqual(short.benchmark.pre,absent("unavailable"));
assert.deepEqual(short.benchmark.post,a.benchmark.post);
assert.deepEqual(b.benchmark.pre.prices,[100,110,120]);
assert.deepEqual(b.benchmark.post,absent("unavailable"));
assert.deepEqual(analyze(prices(quotes,rows([100,110,120,90,0,999])),earlier,waiting),b);
for (const [bad,key,status] of [
  [spy.filter((_,i)=>i!==1),"pre","missing"],[spy.filter((_,i)=>i!==3),"post","missing"],
  [[...spy,spy[3]],"post","invalid"],[rows([100,-1,125,140,150]),"pre","invalid"],
  [rows([100,110,125,NaN,150]),"post","invalid"]
]) {
  const item=compare(bad), other=key==="pre"?"post":"pre";
  assert.deepEqual(item.benchmark[key],absent(status));
  assert.deepEqual(item.benchmark[other],paired.benchmark[other]);
  assert.deepEqual(item[key],paired[key]);
}
for (const [item,status] of [
  [compare(without(2)),"missing"],[compare([...spy,spy[2]]),"invalid"],
  [analyze({prices:{QQQ:quotes}},params,stock()),"missing"],
  [flow(quotes,{...stock(),ticker:"SPY"}),"self"],[flow(quotes,noPrior),"unavailable"]
]) {
  assert.deepEqual(item.benchmark,{ticker:"SPY",pre:absent(status),post:absent(status)});
}

for(const result of [a,b,short,gap,single]){
  const svg=window.etfFlowPlot.report(result);
  assert(!/NaN|undefined|Infinity|<script/.test(svg));
  assert(svg.includes("직전 종가"));
}
console.log("event flow: daily windows, partial sides, cutoff, DST, direction, gaps, SPY, SVG OK");
