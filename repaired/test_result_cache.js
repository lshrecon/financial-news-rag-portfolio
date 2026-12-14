// node test_result_cache.js. Synthetic archive, no network.
"use strict";
const assert = require("node:assert/strict");
global.window = {};
require("./web/search.js");

const event = ["2026-10-05T13:00:00Z","QQQ 나스닥","반도체 소식",""];
const other = ["2026-10-06T13:00:00Z","QQQ 나스닥 다음날","주가 상승",""];
const prices = [2,5,6,7,8,9].map((n,i) => {
  const d = "2026-10-0" + n;
  return [d,100+i,Date.parse(d+"T20:00:00Z")];
});
const params = {question:"QQQ",newsDate:"2026-10-05",priceDate:"2026-10-09",
                horizon:3,lookbackDays:7,mode:"fast"};
let reads = 0;
function observed(series) {
  return new Proxy(series, {get(target, prop, receiver) {
    if (prop === "filter") reads++;
    return Reflect.get(target,prop,receiver);
  }});
}
const data = {version:"a",news:[event,other],prices:{QQQ:observed(prices)}};
const find = (changes={}) => window.searchArchive(data,{...params,...changes});
const original = find();
assert.equal(original.stocks[0].status,"complete");
assert.equal(original.hits.length,1);
const saved = structuredClone(original);
original.stocks[0].event_sources[0].title = "manual";
original.hits[0].tickers.length = 0;
assert.deepEqual(find({question:" QQQ "}),saved);
assert.equal(reads,1);
for (const [name, value] of Object.entries({newsDate:"2026-10-06",priceDate:"2026-10-08",
                                           horizon:1,lookbackDays:30,mode:"alternate",question:"QQQ 나스닥"})) {
  const n = reads, result = find({[name]:value});
  assert.equal(reads,n+1,name);
  assert.deepEqual(find({[name]:value}),result);
  assert.equal(reads,n+1);
  if (name==="newsDate") assert.equal(result.hits.length,2);
}
assert.throws(()=>find({horizon:0}));
assert.throws(()=>find({lookbackDays:1}));
assert.throws(()=>find({newsDate:"2026-10-10"}));
assert.deepEqual(find(),saved);

let n = reads;
data.version = "b";
find();
assert.equal(reads,++n);
data.prices = {QQQ:observed(prices.map(([d,p,t])=>[d,p*2,t]))};
assert.equal(find().stocks[0].start_price,200);
assert.equal(reads,++n);
data.news = [other];
assert.equal(find().hits.length,0);
data.news = [event,other];
find();
assert.equal(reads,++n);
window.clearArchiveSearch(data);
find();
assert.equal(reads,++n);

// Fill the remaining 11 slots. Access the oldest to promote it, then add one.
for (let i=4; i<=14; i++) find({horizon:i});
n=reads;
find();
assert.equal(reads,n);
find({horizon:15});
assert.equal(reads,++n);
find();
assert.equal(reads,n);
find({horizon:4});
assert.equal(reads,++n);

const unversioned = {news:data.news,prices:data.prices};
window.searchArchive(unversioned,params);
window.searchArchive(unversioned,params);
assert.equal(reads,n+2);
console.log("Browser cache isolation, version, key, invalidation and LRU passed");
