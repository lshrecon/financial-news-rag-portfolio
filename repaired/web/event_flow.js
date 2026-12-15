/* Symmetric windows around the last observed close at publication. */
(() => {
  "use strict";
  if (!window.etfEvidence) require("./evidence.js");

  const empty = status => ({status,start_date:null,end_date:null,start_price:null,end_price:null,pct_change:null});

  function direction(a,b) {
    if (a == null || b == null) return null;
    if (a === 0) return b === 0 ? "flat_both" : "flat_before";
    if (b === 0) return "flat_after";
    if (a > 0) return b > 0 ? "both_up" : "up_then_down";
    return b > 0 ? "down_then_up" : "both_down";
  }

  function priceFlow(data,params,stock) {
    const {ticker,event_at} = stock, n = Number(params.horizon), time = Date.parse(event_at);
    const result = {ticker,event_at,horizon_sessions:n,status:"mismatch",baseline_date:null,baseline_price:null,
      pre:empty("unavailable"),post:empty("unavailable"),available_pre_sessions:0,available_post_closes:0,
      direction:null,points:[]};
    if (!data.prices[ticker]?.length && stock.status === "no_prices") return {...result,status:"missing"};
    const check = window.etfEvidence.checkPrices(data,params,stock);
    if (check.status === "mismatch" || stock.event_sources.some(s => Date.parse(s.date) !== time)) return result;
    if (check.status !== "verified" && ["start_date","end_date","start_price","end_price","n_points"]
      .some(k => stock[k] != null)) return result;
    if (check.status === "no_prior_close") return {...result,status:"no_prior_close"};

    // Other ETFs supply session dates only. Don't skip a missing or duplicate quote.
    const sessions = new Map(), quotes = new Map(), conflicts = new Set();
    for (const [code,rows] of Object.entries(data.prices)) {
      for (const [date,price,ms] of rows) {
        if (date > params.priceDate || !Number.isFinite(ms)) continue;
        if (sessions.has(date) && sessions.get(date) !== ms) conflicts.add(date);
        if (!sessions.has(date) || code === ticker) sessions.set(date,ms);
        if (code === ticker) quotes.set(date,quotes.has(date) ? null : price);
      }
    }
    const dates = Array.from(sessions.keys()).sort();
    const at = dates.findLastIndex(date => sessions.get(date) <= time);
    const point = offset => {
      const date = dates[at+offset], price = quotes.get(date);
      return !conflicts.has(date) && Number.isFinite(price) && price > 0 ? {date,price,offset} : null;
    };
    if (!quotes.has(dates[at])) return {...result,status:"missing"};
    const baseline = point(0);
    if (!baseline) return result;

    function side(step,points) {
      for (let i=1;i<=n;i++) {
        const date = dates[at+step*i];
        if (!date) return empty(step < 0 ? "insufficient_history" : "awaiting_observations");
        if (!quotes.has(date)) return empty("missing");
        const next = point(step*i);
        if (!next) return empty("invalid");
        points.push(next);
      }
      const [start,end] = step < 0 ? [points.at(-1),baseline] : [baseline,points.at(-1)];
      const pct_change = (end.price/start.price-1)*100;
      if (!Number.isFinite(pct_change)) return empty("invalid");
      return {status:"complete",start_date:start.date,end_date:end.date,start_price:start.price,
        end_price:end.price,pct_change};
    }
    const earlier = [], later = [], pre = side(-1,earlier), post = side(1,later);
    return {...result,status:post.status === "invalid" ? "mismatch" : post.status,
      baseline_date:baseline.date,baseline_price:baseline.price,pre,post,
      available_pre_sessions:earlier.length,available_post_closes:later.length,
      points:[...earlier.reverse(),baseline,...later],direction:direction(pre.pct_change,post.pct_change)};
  }
  // Use the selected article's exact sessions for both sides. A missing SPY
  // quote suppresses only the affected comparison, never the ETF return.
  function benchmark(flow,rows,cutoff) {
    const spy = new Map();
    if (flow.ticker !== "SPY") {
      for (const [date,price,ms] of rows || []) {
        if (date > cutoff) continue;
        const valid = Number.isFinite(ms) && Number.isFinite(price) && price>0;
        spy.set(date, valid && !spy.has(date) ? price : null);
      }
    }
    const absent = status => ({status,prices:[],pct_change:null,excess_pp:null});
    function compare(side) {
      if (flow.ticker === "SPY") return absent("self");
      if (side.status !== "complete") return absent("unavailable");
      const dates = flow.points.filter(p=>p.date>=side.start_date && p.date<=side.end_date);
      if (dates.some(p=>!spy.has(p.date))) return absent("missing");
      const prices = dates.map(p=>spy.get(p.date));
      if (prices.some(v=>v===null)) return absent("invalid");
      const pct_change = (prices.at(-1)/prices[0]-1)*100;
      const excess_pp = side.pct_change-pct_change;
      if (!Number.isFinite(excess_pp)) return absent("invalid");
      return {status:"complete",prices,pct_change,excess_pp};
    }
    return {ticker:"SPY",pre:compare(flow.pre),post:compare(flow.post)};
  }

  function analyze(data,params,stock) {
    const flow = priceFlow(data,params,stock);
    flow.benchmark = benchmark(flow,data.prices.SPY,params.priceDate);
    return flow;
  }
  window.etfEventFlow = {analyze};
})();
