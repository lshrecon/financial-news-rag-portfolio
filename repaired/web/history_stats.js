// Descriptive statistics on the selected windows. Mirror history_stats.py.
(() => {
  "use strict";
  function compareSpy(prices, stock) {
    const ticker = stock?.ticker?.trim().toUpperCase();
    if (stock?.status !== "complete" || !ticker || ticker === "SPY" ||
        !Number.isFinite(stock.pct_change) || !Array.isArray(prices?.SPY)) return null;
    const {start_date, end_date} = stock;
    if (!start_date || !end_date || start_date >= end_date) return null;
    // SPY rows contain [NY session date, adjusted close, close timestamp].
    // Never substitute a neighboring session for an absent endpoint.
    const close = day => {
      const rows = prices.SPY.filter(row => row[0] === day);
      return rows.length === 1 ? rows[0][1] : null;
    };
    const start = close(start_date), end = close(end_date);
    if (![start, end].every(value => Number.isFinite(value) && value > 0)) return null;
    const spyPct = (end / start - 1) * 100;
    return {spyPct, excessPp:stock.pct_change - spyPct};
  }

  const mean = xs => xs.length ? xs.reduce((sum,x) => sum+x,0)/xs.length : null;

  function summarize(rows) {
    const returns = rows.map(row=>row.pct_change).sort((a,b)=>a-b);
    const excess = rows.map(row=>row.excess_pp).filter(Number.isFinite);
    const n = returns.length, mid = Math.floor(n/2);
    const up = returns.filter(x=>x>0).length, down = returns.filter(x=>x<0).length;
    const flat = n-up-down;
    const share = count => n ? count*100/n : null;

    const months = new Map();
    let peak_month = null, peak_n = 0;
    for (const row of rows) {
      const month = row.start_date.slice(0,7);
      const count = (months.get(month)||0)+1;
      months.set(month,count);
      if (count>peak_n || (count===peak_n && month>peak_month)) {
        peak_n=count;
        peak_month=month;
      }
    }
    return {
      n,up,down,flat,up_pct:share(up),down_pct:share(down),flat_pct:share(flat),
      mean_pct:mean(returns),median_pct:n ? (n%2 ? returns[mid] : (returns[mid-1]+returns[mid])/2) : null,
      min_pct:returns[0] ?? null,max_pct:returns.at(-1) ?? null,
      spy_n:excess.length,mean_excess_pp:mean(excess),
      // UI cautions, not statistical significance thresholds.
      small_sample:n>0 && n<10,peak_month,peak_n,concentrated:n>=5 && peak_n*2>=n
    };
  }

  window.historyStats = {compareSpy,summarize};
})();
