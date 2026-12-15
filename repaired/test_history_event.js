"use strict";
const assert = require("node:assert/strict");
global.window = {};
require("./web/search.js");

const classify = (title,ticker="QQQ",rate=null)=>window.historyEvent(title,ticker,rate)?.id ?? null;
const rules = require("./web/history_event_rules.json").rules;
for(const [ticker,title,body,expected,basis] of require("./evaluation/event_turn_cases.json")){
  const event=window.resolveHistoryEvent(title,title+"\n\n"+body,ticker);
  assert.deepEqual(event,window.resolveHistoryEvent(title,body,ticker));
  assert.equal(event?.id??null,expected,ticker+" "+title+" "+body);
  assert.equal(event ? event.basis??"title" : null,basis);
  if(basis==="excerpt")assert.ok(event.evidence && body.includes(event.evidence));
  else assert.equal(classify(title,ticker),expected);
}
const mixedTurn="다우 급락 딛고 반등…나스닥 1.4% 하락";
assert.equal(window.resolveHistoryEvent(mixedTurn,"","DIA",null,false).id,"dow_down");
assert.equal(classify(mixedTurn,"DIA"),"dow_up");
assert.equal(classify(mixedTurn,"DIA",{kind:"expected"}),null);
assert.equal(classify("미국 CPI 발표, "+mixedTurn,"DIA"),"cpi");
assert.equal(new Set(rules.map(x=>x.id)).size,rules.length);
for(const [ticker,title,expected] of require("./evaluation/event_development_cases.json")) {
  assert.equal(classify(title,ticker),expected,ticker+" "+title);
}
for(const [ticker,title,expected] of [
  ["qqq","나스닥１００  지수 신규 편입","nasdaq_membership"],
  ["QQQ","나스닥100 편입 불발",null],
  ["QQQ","나스닥100 편입 가능성",null],
  ["QQQ","S&P 500 편입, 나스닥 상장",null],
  ["SPY","S&P 500 편입, 나스닥 상장","sp_membership"],
  ["QQQ","미국 ＣＰＩ 발표","cpi"],
  ["QQQ","미국 생산자물가지수 발표","ppi"],
  ["QQQ","나스닥 상승, 테슬라 급락","nasdaq_up"],
  ["QQQ","Nasdaq-100 drops 1.3%","nasdaq_down"],
  ["QQQ","나스닥 하락하지 않았다",null],
  ["QQQ","나스닥 하락 전망",null],
  ["BITO","비트코인 장중 상승 vs BITO 급락","bito_down"],
  ["BITO","BITCOIN · BITO · ETH 장중 급락","bito_down"],
  ["BITO","금 ETF 약 150억원·비트코인 ETF 약 31억원 순유출","bito_outflow"],
  ["BITO","모의 비트코인 ETF, 5일 연속 순유입","bito_inflow"],
  ["BITO","가상 XRP ETF, 6월 둘째 주 순유출",null],
  ["BITO","비트코인 ETF 서 '대탈출'…2주간 50억원 유출","bito_outflow"],
  ["GLD","금 ETF 순유입, 비트코인 ETF 순유출","gld_inflow"],
  ["BITO","금 ETF 순유입, 비트코인 ETF 순유출","bito_outflow"],
  ["SPY","미국 S&P500 ETF 거래량…KODEX S&P500 38%↑",null],
  ["SLV","은값, 급락 뒤 7% 반등",null],
  ["ARKK","캐시 우드 엔비디아 추가 매입","ark_nvidia_buy"],
  ["GLD","금값 상승, 은값 급락","gold_up"],
  ["SLV","금값 상승, 은값 급락","silver_down"],
  ["GLD","금 ETF 순자산 하락",null],
  ["GLD","은값 급락…금은?",null],
  ["GLD","금 9%·은 26% 급락","gold_down"],
  ["XLE","유가증권 하락",null],
  ["XLE","국제유가 6% 급락","oil_down"],
  ["XLE","OPEC 감산 중단",null],
  ["XLE","OPEC 감산","oil_output_cut"],
  ["XLF","금융주 하락에 뉴욕증시 약세","financials_down"],
  ["ARKK","아크 인베스트, 스페이스X 지분 첫 매도","ark_spacex_sell"],
  ["ARKK","캐시 우드, 테슬라 팔고 스페이스X 매수","ark_spacex_buy"],
  ["ARKK","캐시 우드, 스페이스X 강세 속 테슬라 매수","ark_tesla_buy"]
])assert.equal(classify(title,ticker),expected,title);
assert.equal(classify("QQQ CPI", "QQQ", {kind:"decision"}),null);

const resolve = window.resolveHistoryEvent;
const excerptCases = [...require("./evaluation/event_excerpt_cases.json"),
  ...require("./evaluation/event_excerpt_cases18.json"),
  ...require("./evaluation/event_excerpt_cases19.json"),
  ...require("./evaluation/event_excerpt_cases20.json")];
for (const [ticker,title,body,expected,basis] of excerptCases) {
  const context = [ticker,title,body].join(" | ");
  const event = resolve(title,body,ticker);
  assert.deepEqual(resolve(title,title+"\n\n"+body,ticker),event,context);
  assert.equal(event?.id ?? null,expected,context);
  assert.equal(event ? event.basis ?? "title" : null,basis,context);
  if (basis==="excerpt") {
    assert.equal(window.historyEvent(title,ticker),null,context);
    assert.ok(event.evidence && body.includes(event.evidence),context);
  } else {
    assert.deepEqual(event,window.historyEvent(title,ticker),context);
    assert.ok(!event || !Object.hasOwn(event,"evidence"),context);
  }
}

const metals = "금값과 은값 마감 시세";
const mixed = "금값이 1% 올랐으며 은값은 2% 내렸다.";
assert.equal(resolve(metals,mixed,"GLD").id,"gold_up");
assert.equal(resolve(metals,mixed,"SLV").id,"silver_down");

const market = "QQQ 나스닥 마감";
const gain = "나스닥은 2% 올랐다";
const loss = "나스닥은 3% 하락했다";
// Count Unicode characters, and never accept a fact cut out of a longer word.
const fullLead = "📈".repeat(240-gain.length)+gain;
assert.equal(resolve(market,fullLead+".","QQQ").evidence,gain);
assert.equal(resolve(market,fullLead+"가 하락했다.","QQQ"),null);
assert.equal(resolve("",gain,"QQQ"),null);
assert.equal(resolve(market,"첫 문장이다. "+gain+".","QQQ"),null);
for (const [body,id] of [[gain,"nasdaq_up"],[loss,"nasdaq_down"],[gain,"nasdaq_up"]]) {
  const event = resolve(market,body+".","QQQ");
  assert.equal(event.id,id);
  assert.equal(event.evidence,body);
}
const rateBody = gain+". 연준 금리 인하 기대";
const rate = window.rateEvents.classify(market,rateBody);
assert.equal(rate.kind,"expected");
assert.equal(resolve("QQQ 나스닥 상승",rateBody,"QQQ",rate),null);
assert.equal(resolve(market,gain,"QQQ",rate),null);
assert.equal(resolve(market,rateBody,"QQQ"),null);

const stamp=day=>"2025-"+day+"T21:00:00Z";
const doc=(day,title,id,body="")=>[stamp(day),title,body,"https://example.org/"+id];
const quotes=["06-02","06-03","06-04","06-05","06-06","09-02","09-03"].map((d,i)=>
  ["2025-"+d,100+i,Date.parse(stamp(d))]);
const params={question:"QQQ",newsDate:"2025-09-03",priceDate:"2025-09-03",lookbackDays:7,horizon:1};
const primary=doc("09-02","QQQ 미국 CPI 발표","current");
const other=doc("09-02","QQQ 미국 PPI 발표","other");
const article=([date,title,body,url])=>({date,title,text:body,url,tickers:["QQQ"]});
const old=[
  doc("06-02","QQQ 미국 CPI 발표","a"),
  doc("06-02","QQQ PPI 발표","b","미국 CPI 발표"),
  doc("06-03","QQQ 미국 PPI 발표","c"),
  doc("06-04","나스닥 소비자물가지수 소식","d","연준 금리 인하 전망"),
  doc("06-05","QQQ CPI와 연준 금리 인하 전망","e")
];
const data={news:[primary,other,...old],prices:{QQQ:quotes,SPY:quotes}};
const reprice=(hit,source=data)=>window.repriceArticle(source,params,article(hit),"QQQ");
const ids=stock=>stock.historical_evidence.flatMap(row=>row.sources.map(s=>s.url.split("/").pop())).sort();
const first=reprice(primary);
assert.equal(first.history_event.id,"cpi");
assert.deepEqual(ids(first),["a","d"]); // No shared word required for an exact, translated event.
assert.deepEqual(ids(reprice(other)),["b","c"]);
assert.equal(reprice(primary,{...data,news:[primary,old[1]]}).historical_stats.n,0);
assert.equal(reprice(doc("09-02","QQQ 시황","f")).history_event,null);
const auto=window.searchArchive(data,params).stocks[0];
assert.equal(auto.event_sources.length,1);
assert.deepEqual(ids(auto),auto.history_event.id==="cpi"?["a","d"]:["b","c"]);
assert.deepEqual(ids(first),["a","d"]); // Direct selection left the automatic result isolated.
const index = reprice(doc("09-02","나스닥100 '뚝'…반도체주 약세","index"), {
  prices:data.prices,
  news:[
    doc("06-02","나스닥종합지수 1% 넘게 빠져","spot","QQQ"),
    doc("06-03","나스닥100 선물 2% 급락","future","QQQ"),
    doc("06-04","나스닥지수 보합 속 반도체주 약세","sector","QQQ"),
    doc("06-05","나스닥 0.7% 상승","opposite","QQQ")
  ]
});
assert.equal(index.history_event.id,"nasdaq_down");
assert.deepEqual(ids(index),["spot"]);

// Each selected source must carry its own lead, including when titles repeat.
const peer = "나스닥은 전일 대비 1% 상승했다";
const past = "나스닥은 0.8% 올랐다";
const archive = {prices:data.prices,news:[
  doc("09-02",market,"main",gain+"."),
  doc("09-02","QQQ 나스닥 장중 시세","peer",peer+"."),
  doc("09-02","QQQ 나스닥 장중 거래 동향","other",loss+"."),
  doc("06-02",market,"prior",past+"."),
  doc("06-03",market,"decline",loss+"."),
  doc("06-04","QQQ 나스닥 상승","headline",loss+"."),
  doc("06-05",market,"rates",rateBody)
]};
const stock = window.searchArchive(archive,params).stocks[0];
assert.equal(stock.history_event.id,"nasdaq_up");
assert.equal(stock.history_event.basis,"excerpt");
assert.deepEqual(stock.event_sources.map(s=>s.event_evidence),[gain,peer]);
assert.deepEqual(ids(stock),["headline","prior"]);
const historical = stock.historical_evidence.flatMap(row=>row.sources);
assert.equal(historical.find(s=>s.title===market).event_evidence,past);
assert.ok(!Object.hasOwn(historical.find(s=>s.title!==market),"event_evidence"));
const selected = reprice(doc("09-02",market,"manual",loss+"."),archive);
assert.equal(selected.history_event.id,"nasdaq_down");
assert.deepEqual(ids(selected),["decline"]);
assert.equal(selected.event_sources[0].event_evidence,loss);

// The very same selected article must not leak its other index's direction or proof.
const dualTitle = "QQQ 나스닥과 SPY S&P500 거래 동향";
const duo = doc("09-02",dualTitle,"dual","나스닥은 1% 올랐지만 S&P500은 0.5% 하락했다.");
const dualArchive={prices:data.prices,news:[duo,
  doc("06-02",dualTitle,"up","나스닥과 S&P500이 모두 올랐다."),
  doc("06-03",dualTitle,"down","나스닥과 S&P500이 모두 내렸다.")
]};
for(const [ticker,id,proof,prior] of [
  ["QQQ","nasdaq_up","나스닥은 1% 올랐지만","up"],
  ["SPY","sp500_down","S&P500은 0.5% 하락했다","down"]
]){
  const result=window.repriceArticle(dualArchive,{...params,question:ticker},
    {...article(duo),tickers:["QQQ","SPY"]},ticker);
  assert.equal(result.history_event.id,id);
  assert.equal(result.event_sources[0].event_evidence,proof);
  assert.deepEqual(ids(result),[prior]);
}
console.log("Historical title and excerpt rules, per-source evidence, tied sources and manual selection OK");
