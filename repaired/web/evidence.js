/* Check what the local archive supports. Never fetch or rate a publisher. */
(() => {
  "use strict";
  if (!window.relevanceTier) require("./search.js");
  if (!window.etfInsights) require("./insights.js");
  const {archiveURL, codeMentioned} = window;
  const ny = new Intl.DateTimeFormat("sv-SE", {timeZone:"America/New_York"});
  const indices = new WeakMap();
  const host = url => url ? new URL(url).hostname.replace(/^www\./,"").replace(/\.$/,"") : "";
  const portal = url => /(?:^|\.)naver\.com$|^naver\.me$/.test(host(url));

  function sameSource(a,b) {
    return !!a && !!b && a.title === b.title && Date.parse(a.date) === Date.parse(b.date) &&
      archiveURL(a.url) === archiveURL(b.url);
  }

  // Dates are cheap to index. Only parse URLs for rows at the requested instant.
  function findRow(rows,hit,saved) {
    if (!rows?.length || !saved) return null;
    if (!indices.has(rows)) {
      const index = new Map();
      for (const row of rows) {
        const time = Date.parse(row[0]);
        if (!index.has(time)) index.set(time,[]);
        index.get(time).push(row);
      }
      indices.set(rows,index);
    }
    const matches = (indices.get(rows).get(Date.parse(hit.date)) || [])
      .filter(row => row[1] === hit.title && archiveURL(row[3]) === saved);
    return matches.length === 1 ? matches[0] : null;
  }

  function sourceInfo(data,hit) {
    const saved = archiveURL(hit.url);
    const row = findRow(data.news,hit,saved);
    const recorded = row?.[4] === true ? saved : archiveURL(row?.[4]);
    const original = portal(recorded) ? "" : recorded;
    const href = original || saved;
    const kind = original ? "original" : !saved ? "missing" : portal(saved) ? "portal" : "saved";
    return {saved,original,href,host:host(href),kind,secondary:saved && saved !== href ? saved : "",
      savedPortal:portal(saved)};
  }

  function mention(ticker,hit) {
    const title = hit.title || "", text = hit.text || hit.summary || "";
    if (codeMentioned(ticker,title)) return "title";
    if (codeMentioned(ticker,text)) return "excerpt";
    if (ticker === "QQQ" && window.directTickers(title+"\n"+text).includes(ticker)) return "other_product";
    return "indirect";
  }

  // Independently reconcile dates, both prices and the signed change. This also
  // checks server responses against the archive used for the on-screen chart.
  function checkPrices(data,params,stock) {
    const time = Date.parse(stock.event_at), n = Number(params.horizon);
    const mismatch = {status:"mismatch"};
    if (!Number.isFinite(time) || !Number.isInteger(n) || n < 1 ||
        Date.parse(stock.event_sources?.[0]?.date) !== time ||
        ny.format(time) > params.newsDate || params.newsDate > params.priceDate) return mismatch;
    const rows = (data.prices[stock.ticker] || []).filter(([day,value,ms]) =>
      day <= params.priceDate && Number.isFinite(ms) && Number.isFinite(value) && value > 0
    ).sort((a,b) => a[2]-b[2]);
    const before = rows.findLastIndex(row => row[2] <= time);
    const available = Math.min(n,rows.length - before - 1);
    const expected = before < 0 ? "no_prior_close" : available < n ? "awaiting_observations" : "complete";
    if (stock.status !== expected) return mismatch;
    if (expected !== "complete") {
      if (stock.pct_change != null || (stock.available_post_event_closes != null &&
          stock.available_post_event_closes !== available)) return mismatch;
      return {status:expected,available};
    }
    const start = rows[before], end = rows[before+n];
    const agrees = (x,y) => Number.isFinite(x) && Math.abs(x-y) <= 1e-8;
    if (stock.start_date !== start[0] || stock.end_date !== end[0] ||
        !agrees(stock.start_price,start[1]) || !agrees(stock.end_price,end[1]) ||
        !agrees(stock.pct_change,(end[1]/start[1]-1)*100)) return mismatch;
    return {status:"verified",available};
  }

  function matchingReports(data,ticker,hit,pool,source) {
    const candidates = pool.slice(0,80).filter(h => !sameSource(h,hit) &&
      (h.tickers || window.articleTickers(h.title+"\n"+(h.text || ""))).includes(ticker));
    const [group] = window.etfInsights.groupStories([hit,...candidates]);
    const seen = new Set([source.href,source.saved]);
    const domains = new Set(source.original ? [source.host] : []);
    const others = [];
    for (const item of group.slice(1)) {
      const link = sourceInfo(data,item);
      if (!link.href || seen.has(link.href) || seen.has(link.saved)) continue;
      seen.add(link.href);
      seen.add(link.saved);
      if (link.original) domains.add(link.host);
      others.push(item);
    }
    return {others,domains:domains.size};
  }

  function review(data,params,result,stock) {
    const event = stock.event_sources[0], pool = result.relatedPool || result.hits || [];
    const hit = pool.find(h => sameSource(h,event)) || event;
    const source = sourceInfo(data,event), code = mention(stock.ticker,hit);
    const title = hit.title || "", body = hit.text || hit.summary || "";
    const text = body.startsWith(title) ? body : title + "\n" + body;
    const tier = window.relevanceTier(stock.ticker,title,text);
    return {source,code,weak:tier >= 3 || code === "other_product",
      topics:params.question ? window.matchedTopics(params.question,text) : [],
      prices:checkPrices(data,params,stock),
      history:window.historyStats.summarize(stock.historical_evidence || []),
      reports:matchingReports(data,stock.ticker,hit,pool,source)};
  }

  window.etfEvidence = {review,sourceInfo,mention,sameSource,checkPrices};
})();
