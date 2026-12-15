"use strict";
const assert = require("node:assert/strict");
global.window = {};
require("./web/evidence.js");
const {review,sourceInfo,sameSource,mention,checkPrices} = window.etfEvidence;
const date="2025-01-02T21:00:00Z", title="연준 발언에 나스닥 0.37%↓ 마감";
const url="https://fixture.naver.com/portal/test";
const origin="https://www.one.example/story?id=4&cat=2";
const hit={date,title,url,text:title+"\n\nQQQ",tickers:["QQQ"]};
const params={newsDate:"2025-01-02",priceDate:"2025-01-06",horizon:2};
const close=(day,price)=>[day,price,Date.parse(day+"T21:00Z")];
const data={
  news:[[date,title,"QQQ",url,origin]],
  prices:{QQQ:[close("2025-01-02",100),close("2025-01-03",120),close("2025-01-06",90),close("2025-01-07",111)]}
};
const stock={ticker:"QQQ",event_at:date,event_sources:[{date,title,url,summary:title}],
  status:"complete",start_date:"2025-01-02",end_date:"2025-01-06",start_price:100,end_price:90,pct_change:-10};
const info=sourceInfo(data,hit);
assert.equal(info.host,"one.example");
assert.equal(info.original,origin);
assert.equal(info.secondary,url);
assert.equal(info.savedPortal,true);
assert.equal(sourceInfo(data,{...hit,title:"다른 기사"}).kind,"portal");
assert.equal(sourceInfo(data,{...hit,url:"https://a.example/"}).kind,"saved");
assert.equal(sourceInfo(data,{...hit,date:"2025-01-02T21:00:01Z"}).kind,"portal");
assert.ok(sameSource(hit,{...hit,date:"2025-01-03T06:00:00+09:00"}));
assert.ok(!sameSource(hit,{...hit,title:"제목 변경"}));
assert.ok(!sameSource(hit,{...hit,url:origin}));
assert.ok(!sameSource(hit,{...hit,date:"2025-01-02T20:59:00Z"}));
assert.equal(sourceInfo({news:[...data.news,[date,title,"",url,"https://two.example/"]]},hit).kind,"portal");
const single=(saved,recorded)=>sourceInfo({news:[[date,title,"",saved,recorded]]},{...hit,url:saved});
assert.equal(single(origin,true).original,origin);
assert.equal(single(origin,true).secondary,"");
assert.equal(single(url,true).kind,"portal");
assert.equal(single("https://naver.com.example/").kind,"saved");
assert.equal(single("https://news.example/a%20b",null).kind,"saved");
assert.equal(single("https://news.example",true).original,"https://news.example/");
for (const bad of ["javascript:alert(1)","file:///a","https://@example.com","https://a:pass@host",
                   "https://bad host/","https://invalid:0","https://a\\b.com","https://host/<b>","https://%40host/"]) {
  assert.equal(single(bad,true).kind,"missing");
  assert.equal(single(url,bad).kind,"portal");
}
assert.equal(mention("QQQ",hit),"excerpt");
assert.equal(mention("QQQ",{title:"나스닥"}),"indirect");
assert.equal(mention("QQQ",{title:"UltraPro QQQ (TQQQ)"}),"other_product");
assert.equal(mention("QQQ",{title:"TQQQ와 QQQ 비교"}),"title");
assert.equal(mention("QQQ",{title:"UltraPro QQQ",text:"별도 상품 QQQ"}),"excerpt");
assert.equal(mention("TQQQ",{title:"UltraPro QQQ (TQQQ)"}),"title");

assert.equal(checkPrices(data,params,stock).status,"verified"); // exact close is observable
for (const corrupt of [{start_price:99},{end_price:100},{pct_change:10},{end_date:"2025-01-03"},
                       {start_date:"2024-12-31"},{event_at:"2025-01-02T20:00:00Z"}]) {
  assert.equal(checkPrices(data,params,{...stock,...corrupt}).status,"mismatch");
}
assert.equal(checkPrices(data,{...params,newsDate:"2025-01-01"},stock).status,"mismatch");
assert.equal(checkPrices(data,{...params,priceDate:"2025-01-03"},stock).status,"mismatch");
const pending={ticker:"QQQ",event_at:date,event_sources:[hit],status:"awaiting_observations",available_post_event_closes:1};
assert.deepEqual(checkPrices(data,{...params,priceDate:"2025-01-03"},pending),{status:"awaiting_observations",available:1});
assert.equal(checkPrices(data,{...params,priceDate:"2025-01-03"},{...pending,pct_change:0}).status,"mismatch");
const early="2025-01-02T20:59:59Z";
assert.equal(checkPrices(data,params,{ticker:"QQQ",event_at:early,event_sources:[{...hit,date:early}],
  status:"no_prior_close"}).status,"no_prior_close");

const further=[
  {...hit,title:"연준 · 나스닥 0.37% 하락",url:"https://two.example/a"},
  {...hit,title:"나스닥 0.37%↓ 연준",url:"https://fixture.naver.com/portal/other"},
  {...hit,title:"연준 · 나스닥 0.37% 상승",url:"https://three.example/a"},
  {...hit,title:"연준 · 나스닥 0.37% 하락",url:"https://three.example/b",tickers:["SPY"]},
  {...hit,title:"연준 · 나스닥 0.37% 하락",url:"https://three.example/c",date:"2025-01-03T05:00Z"}
];
const pool=[...further,hit];  // manual selection can move the anchor to the end
const full={...data,news:data.news.concat(further.map((h,i)=>[h.date,h.title,"",h.url,i===1?origin:true]))};
const history=Array.from({length:5},(_,i)=>({start_date:"2024-01-0"+(i+1),pct_change:2}));
const result=review(full,{...params,question:"최근 한 달 나스닥 QQQ"},{relatedPool:pool},{...stock,historical_evidence:history});
assert.deepEqual(result.topics,["나스닥"]);
assert.equal(result.history.n,5);
assert.ok(result.history.small_sample && result.history.concentrated);
assert.equal(result.code,"excerpt"); // the short summary did not include this mention
assert.deepEqual(result.reports.others,[further[0]]);
assert.equal(result.reports.domains,2);
const other={...hit,title:"울트라프로 QQQ",text:"울트라프로 QQQ"};
const weak=review(data,params,{hits:[other]},{...stock,event_sources:[other]});
assert.ok(weak.weak);
assert.equal(weak.history.n,0);
console.log("Article identity, link roles, ticker evidence, price reconciliation and comparison sources OK");
