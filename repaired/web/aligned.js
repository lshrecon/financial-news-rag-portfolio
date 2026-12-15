/* Multi-ETF comparison. A single anchor article defines every price window.
   Do not use the other tickers' independently selected articles or re-run search. */
(() => {
  "use strict";
  if (!window.etfEvidence) require("./evidence.js");

  function requested(params) {
    // "SPY 대비" names the benchmark, not a second article to select.
    return params.question ? window.orderedTickers(window.parseIntent(params.question).query) : [];
  }

  function members(params,result,extra=[]) {
    // A user can ask for a price comparison even if a peer has no ranked article.
    return [...new Set([...requested(params),
      ...result.stocks.map(s => s.ticker),...extra])].sort();
  }

  function initialIndex(params,result) {
    for (const ticker of requested(params)) {
      const index = result.stocks.findIndex(s=>s.ticker===ticker);
      if (index !== -1) return index;
    }
    return 0;
  }

  function priceRows(prices,ticker,first,last) {
    return (prices[ticker] || []).filter(([day]) => day >= first && day <= last)
      .sort((a,b) => a[0].localeCompare(b[0]));
  }

  function integrity(rows,first,last) {
    if (rows.some(([day,price,at],i) => !Number.isFinite(price) || price <= 0 ||
        !Number.isFinite(at) || (i > 0 && (rows[i-1][0] === day || rows[i-1][2] >= at)))) return "invalid";
    if (!rows.length || rows[0][0] !== first || rows.at(-1)[0] !== last) return "missing";
    return "complete";
  }

  function rowFor(prices,ticker,reference,baseReturn) {
    const rows = priceRows(prices,ticker,reference[0][0],reference.at(-1)[0]);
    let status = integrity(rows,reference[0][0],reference.at(-1)[0]);
    if (status === "complete" && (rows.length !== reference.length ||
        rows.some(([day,,at],i) => day !== reference[i][0] || at !== reference[i][2]))) {
      status = "misaligned";
    }
    if (status === "complete") {
      const start_price = rows[0][1], end_price = rows.at(-1)[1];
      const pct_change = (end_price/start_price-1)*100;
      const difference_pp = pct_change - baseReturn;
      if (Number.isFinite(difference_pp)) {
        return {ticker,status,start_price,end_price,pct_change,difference_pp};
      }
      status = "invalid";
    }
    return {ticker,status,start_price:null,end_price:null,pct_change:null,difference_pp:null};
  }

  function compare(data,params,result,stock,extra=[]) {
    const anchor = stock.ticker;
    const peers = members(params,result,extra).filter(t => t !== anchor);
    if (!peers.length) return null;
    const horizon_sessions = Number(params.horizon);
    const base = {anchor,event_at:stock.event_at,as_of:params.priceDate,horizon_sessions,rows:[]};
    const check = window.etfEvidence.checkPrices(data,params,stock);
    if (check.status !== "verified") return {...base,status:check.status};
    const {start_date,end_date} = stock;
    const reference = priceRows(data.prices,anchor,start_date,end_date);
    if (integrity(reference,start_date,end_date) !== "complete" ||
        reference.length !== horizon_sessions + 1 || end_date > params.priceDate) {
      return {...base,status:"mismatch"};
    }
    const pct_change = (reference.at(-1)[1] / reference[0][1] - 1) * 100;
    const first = {ticker:anchor,status:"complete",start_price:reference[0][1],
      end_price:reference.at(-1)[1],pct_change,difference_pp:0};
    return {...base,status:"complete",start_date,end_date,session_dates:reference.map(r=>r[0]),
      rows:[first,...peers.map(t => rowFor(data.prices,t,reference,pct_change))]};
  }

  window.etfAligned = {members,compare,initialIndex};
})();
