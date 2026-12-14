// Compare natural questions with explicit controls on the packaged synthetic demo only.
"use strict";
const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const suite = require("./intent_cases.json");
global.window = {};
require("../web/search.js");

const html = fs.readFileSync(path.join(__dirname, "../../demo/etf-lens.html"), "utf8");
const data = JSON.parse(html.match(/id="archive">([^<]+)<\/script>/)[1]);
assert.equal(data.version, "synthetic");
assert.ok(data.news.every(row => row[2].includes("[가상]") && !row[3]));
assert.equal(suite.cases.length, 16);

function run(question, lookbackDays, horizon) {
  window.clearArchiveSearch(data);
  return window.searchArchive(data, {question, lookbackDays, horizon, mode:"fast",
    newsDate:suite.newsDate, priceDate:suite.priceDate});
}

let empty = 0;
for (const c of suite.cases) {
  const actual = run(c.question, c.initialDays ?? 7, 3);
  const expected = run(c.query, c.lookbackDays, c.horizon);
  assert.deepEqual(actual, expected, c.question);
  assert.equal(actual.hits.length > 0, c.expectHits, c.question);
  if (!actual.hits.length) empty++;
  console.log(c.question, "→", c.query, c.lookbackDays || "전체", c.horizon,
    "·", actual.hits.length, "·", actual.stocks.map(s => s.ticker).join(","));
}
assert.ok(empty > 0 && empty < suite.cases.length);
console.log({version:data.version, matched:suite.cases.length, empty});
