/* Display helpers only. Preserve the ranked sources and measured event windows. */
(() => {
  "use strict";
  const nyDay = new Intl.DateTimeFormat("sv-SE", {
    timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit"
  });
  const instrument = "나스닥|다우|s&p500|코스피|코스닥|비트코인|금값|엔비디아|테슬라";
  const subject = `(${instrument})(?:종합)?(?:지수)?(?:이|가|은|는)?`;
  const move = new RegExp(subject + /,?([+−-]?)(\d+(?:\.\d+)?)%(↑|↓|상승|하락|급등|급락|폭등|폭락)?/.source);
  const first = /(?:사상|역대)?첫(\d+(?:\.\d+)?(?:만|천)?(?:선|달러|원|시대))/.source;
  const milestone = new RegExp(subject + first);
  const reversed = new RegExp(first + "(?:지붕|고지)?(?:뚫은|돌파한|넘은)" + subject);
  const topics = /파월|연준|금리인하|금리인상|금리동결|트럼프|관세|빅테크|인플레|고용지표|차익실현|추수감사절|반도체|실적|cpi|ppi|fomc/g;

  // Repeated descriptions and general terms like 뉴욕증시 are weak evidence.
  // Only compare a specific instrument and figure linked directly in the title.
  function signature(hit) {
    const time = Date.parse(hit.date);
    if (!Number.isFinite(time) || !hit.title) return null;
    const day = nyDay.format(time);
    const title = hit.title.normalize("NFKC").toLowerCase().replace(/[\s'‘’"“”]+/g, "");
    if (/장중|장초반|개장|출발|선물|시간외|예상|가능성/.test(title)) return null;
    if (!title.includes("%")) {
      if (/하락|급락|폭락|하회|붕괴|아래|이탈|실패|도전|돌파전망|↓/.test(title)) return null;
      const forward = milestone.exec(title);
      const match = forward || reversed.exec(title);
      if (!match) return null;
      const asset = forward ? match[1] : match[2];
      const level = forward ? match[2] : match[1];
      return {key:[day, asset, level].join("/"), topics:["첫"]};
    }
    if (title.indexOf("%") !== title.lastIndexOf("%")) return null;
    const match = move.exec(title);
    if (!match) return null;
    const [, asset, sign, pct, direction] = match;
    const up = sign === "+" || /↑|상승|급등|폭등/.test(direction);
    const down = /[-−]/.test(sign) || /↓|하락|급락|폭락/.test(direction);
    const cues = title.match(topics);
    if (!cues || up === down) return null;
    return {key:[day, asset, pct, up ? "+" : "-"].join("/"), topics:cues};
  }

  function groupStories(hits) {
    const groups = [];
    for (const hit of hits) {
      const event = signature(hit);
      const group = event && groups.find(g => g.key === event.key &&
        g.topics.some(topic => event.topics.includes(topic)));
      if (group) {
        group.hits.push(hit);
        // Keep a shared cue across every headline to avoid chains of weak matches.
        group.topics = group.topics.filter(topic => event.topics.includes(topic));
      } else {
        groups.push({...event, hits:[hit]});
      }
    }
    return groups.map(group => group.hits);
  }

  if (!window.historyStats) require("./history_stats.js");
  const {compareSpy} = window.historyStats;

  // Diversify the list only after automatic event selection and price calculations.
  // Both search engines supply the original hits as the prefix of the ranked pool.
  function spreadDates({hits, relatedPool, stocks = []}) {
    const limit = hits.length;
    if (limit <= 3 || !relatedPool || relatedPool.length <= limit) return hits;
    const pool = hits.concat(relatedPool.slice(limit, 80));
    const dates = pool.map(h => Date.parse(h.date));
    if (!dates.every(Number.isFinite)) return hits;
    const days = dates.map(ms => nyDay.format(ms));
    const events = stocks.flatMap(s => s.event_sources || []);
    const chosen = new Set(), counts = new Map();
    function take(i) {
      chosen.add(i);
      counts.set(days[i], (counts.get(days[i]) || 0) + 1);
    }
    hits.forEach((hit, i) => {
      if (i < 3 || events.some(ev => hit.url && ev.url ? hit.url === ev.url :
          hit.title === ev.title && dates[i] === Date.parse(ev.date))) take(i);
    });
    for (let i = 0; i < pool.length && chosen.size < limit; i++) {
      if (!chosen.has(i) && (counts.get(days[i]) || 0) < 2) take(i);
    }
    // If few dates are available, restore the strongest remaining rows.
    for (let i = 0; i < limit && chosen.size < limit; i++) {
      if (!chosen.has(i)) take(i);
    }
    const original = new Map();
    for (const day of days.slice(0, limit)) original.set(day, (original.get(day) || 0) + 1);
    if (counts.size < original.size ||
        (counts.size === original.size && Math.max(...counts.values()) >= Math.max(...original.values()))) {
      return hits;
    }
    return pool.filter((_, i) => chosen.has(i));
  }

  window.etfInsights = {groupStories, compareSpy, spreadDates};
})();
