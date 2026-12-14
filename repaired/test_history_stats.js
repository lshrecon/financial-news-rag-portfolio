"use strict";
const assert = require("node:assert/strict");
global.window = {};
require("./web/search.js");
const {summarize} = window.historyStats;
const none = summarize([]);
assert.deepEqual(none, {
  n:0, up:0, down:0, flat:0, up_pct:null, down_pct:null, flat_pct:null,
  mean_pct:null, median_pct:null, min_pct:null, max_pct:null, spy_n:0,
  mean_excess_pp:null, small_sample:false, peak_month:null, peak_n:0, concentrated:false
});

const row = (month, pct_change, excess_pp=null) =>
  ({start_date:"2025-"+month+"-03",pct_change,excess_pp});
const mixed = [row("03",-9,0),row("04",0),row("05",-1),row("05",2,3)];
assert.deepEqual(summarize(mixed), {
  n:4, up:1, down:2, flat:1, up_pct:25, down_pct:50, flat_pct:25,
  mean_pct:-2, median_pct:-0.5, min_pct:-9, max_pct:2, spy_n:2,
  mean_excess_pp:1.5, small_sample:true, peak_month:"2025-05", peak_n:2, concentrated:false
});
const clustered = mixed.concat(row("05",7));
assert.equal(summarize(clustered).median_pct,0);
assert.equal(summarize(clustered).concentrated,true);
const tie = Array.from({length:10},(_,i)=>row(i<5?"09":"08",3));
assert.equal(summarize(tie).small_sample,false);
assert.equal(summarize(tie.slice(1)).small_sample,true);
assert.equal(summarize(tie).concentrated,true);
assert.equal(summarize(tie).peak_month,"2025-09");
assert.equal(summarize(tie).min_pct,3);
assert.equal(summarize(tie.concat(row("01",3))).concentrated,false);

// Synthetic sequence. Explicit timestamps keep this test independent of a calendar.
const stamp = i=>Date.parse("2025-01-01T21:00:00Z")+i*86400000;
const iso = i=>new Date(stamp(i)).toISOString();
const day = i=>iso(i).slice(0,10);
const story = (i,title)=>[iso(i),"QQQ "+title,"","https://example.org/"+i+"/"+encodeURIComponent(title)];
const q = Array.from({length:170},(_,i)=>[day(i),100+i,stamp(i)]);
const spy = q.map(([d,,t])=>[d,200,t]);
const current = story(169,"반도체 경쟁력 확대");
const params = {question:"QQQ",newsDate:day(169),priceDate:day(169),lookbackDays:7,horizon:3};
const analyze = (past, SPY=spy) => window.searchArchive(
  {news:[current,...past],prices:{QQQ:q,SPY}},params).stocks[0];

// The most relevant window wins even when a partial overlap has a later start.
// Quotes at 10,13 and 16 form two adjacent three-session intervals.
const news = [story(10,"반도체 경쟁력 확대"),story(10,"반도체 전망"),
  story(11,"증시"),story(13,"시황"),story(140,"반도체 경쟁력 확대")];
const sample = analyze(news,spy.filter(([d])=>d!==day(16)));
assert.equal(sample.status,"awaiting_observations");
assert.deepEqual(sample.historical_evidence.map(r=>r.start_date),[day(13),day(10)]);
assert.equal(sample.historical_evidence[1].sources.length,2);
assert.equal(sample.historical_evidence[0].excess_pp,null);
assert.equal(sample.historical_stats.n,2);
assert.equal(sample.historical_stats.spy_n,1);
assert.equal(sample.historical_stats.mean_excess_pp,sample.historical_evidence[1].pct_change);
assert.equal(analyze(news,[]).historical_stats.mean_excess_pp,null);
assert.equal(analyze(news,[...spy,spy[13]]).historical_stats.spy_n,0);
assert.equal(analyze(news,spy.map(([d,p,t])=>[d,p,stamp(175)])).historical_stats.spy_n,0);

// A long run of duplicates must not exhaust the budget before 30 valid windows.
const dense = Array.from({length:40},(_,i)=>story(120,"반도체 경쟁력 확대 " + (100+i)));
const more = Array.from({length:36},(_,i)=>story(i*3,"증시 소식"));
const full = analyze([...dense,...more]);
assert.equal(full.historical_stats.n,30);
assert.equal(full.historical_evidence[0].sources.length,40);
assert.equal(full.historical_stats.spy_n,30);
assert.equal(full.historical_stats.up,30);
assert.equal(full.historical_stats.down,0);
const manual = window.repriceArticle({news:[...dense,...more],prices:{QQQ:q,SPY:spy}},params,
  {date:current[0],title:current[1],url:current[3]},"QQQ");
assert.deepEqual(full.historical_stats,manual.historical_stats);
console.log("Historical summary, overlaps, sample warnings, sparse SPY and selection passed");
