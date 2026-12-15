// Descriptive statistics on the selected windows. Mirror history_stats.py.
(() => {
  "use strict";
  function compareSpy(prices, stock, horizon) {
    const ticker = stock?.ticker?.trim().toUpperCase();
    if (stock?.status !== "complete" || !ticker || ticker === "SPY" ||
        !Number.isFinite(stock.pct_change) || !Array.isArray(prices?.SPY)) return null;
    const {start_date, end_date} = stock;
    if (!start_date || !end_date || start_date >= end_date) return null;
    // Legacy callers can supply just the endpoint quotes. Historical comparisons
    // also require every intervening session, including the same close instant.
    const windowRows = code => (prices[code] || []).filter(([day]) =>
      day>=start_date && day<=end_date).sort((a,b)=>a[0].localeCompare(b[0]));
    const spy = windowRows("SPY");
    if (spy.length<2 || spy[0][0]!==start_date || spy.at(-1)[0]!==end_date ||
        spy[1][0]===start_date || spy.at(-2)[0]===end_date) return null;
    if (horizon != null) {
      const target = windowRows(ticker);
      if (spy.length!==horizon+1 || target.length!==spy.length ||
          spy.some(([day,price,at],i)=>day!==target[i][0] || at!==target[i][2] ||
            !Number.isFinite(at) || !Number.isFinite(price) || price<=0 ||
            !Number.isFinite(target[i][1]) || target[i][1]<=0 ||
            (i>0 && (day===spy[i-1][0] || at<=spy[i-1][2])))) return null;
    }
    const start=spy[0][1], end=spy.at(-1)[1];
    if (![start, end].every(value => Number.isFinite(value) && value > 0)) return null;
    const spyPct = (end / start - 1) * 100;
    const excessPp=stock.pct_change-spyPct;
    return Number.isFinite(excessPp) ? {spyPct,excessPp} : null;
  }

  const mean = xs => xs.length ? xs.reduce((sum,x) => sum+x,0)/xs.length : null;

  function distribution(rows,field,extra={}) {
    const returns = rows.map(row=>row[field]).sort((a,b)=>a-b);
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
      ...extra,
      // UI cautions, not statistical significance thresholds.
      small_sample:n>0 && n<10,peak_month,peak_n,concentrated:n>=5 && peak_n*2>=n
    };
  }

  function summarize(rows) {
    const excess=rows.map(row=>row.excess_pp).filter(Number.isFinite);
    return distribution(rows,"pct_change",{spy_n:excess.length,mean_excess_pp:mean(excess)});
  }

  function validPair(row) {
    return [row.pct_change,row.spy_pct,row.excess_pp].every(Number.isFinite) &&
      Math.abs(row.excess_pp-(row.pct_change-row.spy_pct))<=1e-8;
  }

  function excessDistribution(rows) {
    const d=distribution(rows.filter(validPair),"excess_pp");
    return {total:rows.length,n:d.n,excluded:rows.length-d.n,
      above:d.up,equal:d.flat,below:d.down,
      above_pct:d.up_pct,equal_pct:d.flat_pct,below_pct:d.down_pct,
      mean_pp:d.mean_pct,median_pp:d.median_pct,min_pp:d.min_pct,max_pp:d.max_pct,
      small_sample:d.small_sample,peak_month:d.peak_month,peak_n:d.peak_n,concentrated:d.concentrated};
  }
  window.historyStats = {compareSpy,summarize,validPair,excessDistribution};
})();
