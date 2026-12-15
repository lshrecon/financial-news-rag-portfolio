/* Portable, network-free search. The notebook runs separately in server mode.
   News rows are [published ISO, title, description, URL, original URL or true if same]. Daily prices are
   [NY trading date, adjusted close, close instant in UTC milliseconds]. */
(() => {
  "use strict";
  if (!window.rateEvents) require("./rate_events.js");
  if (!window.historyStats) require("./history_stats.js");
  if (!window.historyEvent) require("./history_event.js");
  if (!window.parseIntent) require("./query_intent.js");
  const MAX_HISTORY = 30;
  const {classify,compatible} = window.rateEvents;
  const eventTypes = new WeakMap();
  function eventType(doc) {
    if (!eventTypes.has(doc)) eventTypes.set(doc,classify(doc.title,doc.text));
    return eventTypes.get(doc);
  }
  // Article-specific cache: identical titles can have different leads.
  const headlineEvents = new WeakMap();
  function headlineEvent(doc,ticker) {
    if (!headlineEvents.has(doc)) headlineEvents.set(doc,new Map());
    const byTicker = headlineEvents.get(doc);
    if (!byTicker.has(ticker)) byTicker.set(ticker,window.resolveHistoryEvent(doc.title,doc.text,ticker));
    return byTicker.get(ticker);
  }
  const DAY = 86400000, HOUR = 3600000;
  const nyHour = new Intl.DateTimeFormat("en-US", {
    timeZone: "America/New_York", hour: "2-digit", hourCycle: "h23"
  });
  const nyDay = new Intl.DateTimeFormat("sv-SE", {
    timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit"
  });

  // Mirror source_evidence.headline_key. Keep numeric signs, decimals and direction arrows.
  function headlineKey(doc) {
    const title = doc.title.normalize("NFKC").toLowerCase().replace(/[\s\u200b\ufeff'"‘’“”]+|\.{3,}/g, "");
    return title ? nyDay.format(doc.time) + "\n" + title : null;
  }

  function endOfDayNY(day) {
    const start = Date.parse(day + "T00:00:00Z");
    if (!Number.isFinite(start) || new Date(start).toISOString().slice(0, 10) !== day) {
      throw new Error("날짜를 확인해 주세요.");
    }
    // At 05:00 UTC on the next day it is either 00:00 or 01:00 in New York.
    const next = start + DAY + 5 * HOUR;
    return next - Number(nyHour.format(next)) * HOUR - 1;
  }

  // Require a metal context in articles. "국제금융", "현금 ETF", "낮은 가격"
  // and "골드만삭스" are not evidence for a precious metal.
  const bareMetal = /(?<![가-힣a-z0-9])(?:국제\s*)?(금|은|골드|실버)(?![가-힣a-z0-9])/gi;
  const isGold = metal => metal === "금" || metal === "골드";

  // The standalone builder embeds the same rules that the Python pipeline reads.
  const sharedRules = /* TICKER_RULES */null || require("./ticker_rules.json");
  const known = Object.keys(sharedRules);
  const aliases = Object.fromEntries(known.map(t => [t, new RegExp(sharedRules[t], "i")]));
  const direct = text => new Set(text.toUpperCase().match(/(?<![A-Z0-9])[A-Z][A-Z0-9]*/g) || []);
  const links = text => {
    const exact = direct(text);
    return known.filter(t => exact.has(t) || aliases[t].test(text));
  };
  window.articleTickers = links;
  // Selection order follows the question. Search ranking keeps its existing ticker order.
  window.orderedTickers = text => [...direct(text)].filter(t => known.includes(t));
  window.directTickers = text => {
    const exact = direct(text);
    return known.filter(t => exact.has(t));
  };

  // Keep the order in sync with relevance.py. Eligibility is checked first.
  const rules = /* RELEVANCE_RULES */null || require("./relevance_rules.json");
  const primary = Object.fromEntries(known.map(t => [t, new RegExp(rules.primary[t], "i")]));
  const codes = Object.fromEntries(known.map(t => [t, new RegExp("(?<![a-z0-9])"+t+"(?![a-z0-9])", "i")]));
  const clues = Object.fromEntries(Object.entries(rules).filter(([k]) => k !== "primary")
    .map(([k,v]) => [k, new RegExp(v, k === "otherProduct" ? "gi" : "i")]));
  // Attribution only. Keep the existing candidate set and ranking stable.
  window.codeMentioned = (ticker, text) => known.includes(ticker) &&
    codes[ticker].test(ticker === "QQQ" ? text.replace(clues.otherProduct, " ") : text);
  function relevanceTier(ticker, title = "", text = "") {
    if (!known.includes(ticker)) return 4;
    if (ticker === "QQQ") {
      title = title.replace(clues.otherProduct, " ");
      text = text.replace(clues.otherProduct, " ");
    }
    const code = codes[ticker], listed = clues.list.test(title), mentioned = code.test(text);
    const subject = code.exec(title);
    if (subject && (!listed || clues.rankedSubject.test(title.slice(subject.index + subject[0].length)))) return 0;
    if (!mentioned && /ETF/i.test(title) && clues.localFund.test(text)) return 4;
    if (!mentioned && clues.noise.test(text)) return 4;
    if (clues.away.test(title)) {
      const americanBanks = ticker === "XLF" && /(?:미국|美)[^.!?…\n]{0,18}(?:은행주|금융주|보험주)/.test(text);
      return mentioned || americanBanks ? 2 : 4;
    }
    if (primary[ticker].test(title) && !listed) return 1;
    if (mentioned && !listed && !clues.list.test(text)) {
      for (const m of text.matchAll(new RegExp(code.source, "gi"))) {
        const start = m.index + m[0].length;
        const context = text.slice(start, start + 56);
        if (!window.directTickers(context).some(t => t !== ticker) && clues.metric.test(context)) return 1;
      }
    }
    if (links(title).includes(ticker)) return 2;
    if (clues.us.test(title) && !listed && links(text).includes(ticker)) return 2;
    return 3;
  }
  window.relevanceTier = relevanceTier;

  // Pack the three sort keys in relevance.priority_key as successive digits.
  function priorityKey(ticker, doc, topics) {
    const tier = relevanceTier(ticker, doc.title, doc.text);
    let specific = 0;
    if (topics.includes("반도체") && topics.includes("기술주")) {
      specific = 2 * Number(!matchesTopic(doc.text, ["반도체"])) +
        Number(!matchesTopic(doc.text, ["기술주"]));
    }
    return tier*100 + specific*10 + Number(tier === 1 && !codes[ticker].test(doc.text));
  }

  // Keep topic evidence separate from BM25. A high score for @QQQ alone
  // must never answer a question about its distributions. See topic_match.py.
  const ignored = new Set([...known.map(t => t.toLowerCase()), ...(
    "etf etfs news price impact on of and the for about " +
    "뉴스 기사 소식 이슈 최근 최신 오늘 금일 요즘 주요 이번 지금 현재 국제 관련 관련된 관한 대한 " +
    "대해 대해서 경우 이후 전후 직후 영향 반응 가격 주가 주식 지수 변동 변화 수익률 분석 비교 " +
    "내용 설명 정리 요약 결과 어떤 어떻게 얼마나 무슨 왜 그리고 알려 줘 주세요 해줘 해주세요 " +
    "동향 추이 흐름 변동률 시세 얼마 일이 뭐야 줬어 미친 미치는 준 주는 받은 받는").split(" ")]);
  const requestWords = /^(?:알려|보여|찾아|검색해|설명해|분석해|정리해|요약해|비교해|영향받|살펴봐|움직|변했|반응했|미쳤|어땠|줬|있었|있나요|있을|있는지|얼마)/;
  const suffix = /(?:에서는|에서|으로|에는|까지|에게|이나|에도|[을를이가은는의에도와과로])$/;
  const keywords = new Map(Object.entries({
    nasdaq:"나스닥", ndx:"나스닥", 나스닥지수:"나스닥",
    기준금리:"금리", 정책금리:"금리", 국제유가:"유가",
    btc:"비트코인", bitcoin:"비트코인", gold:"금값", silver:"은값",
    금가격:"금값", 은가격:"은값", 국제금값:"금값", 국제은값:"은값", 금시세:"금값", 은시세:"은값"
  }));
  const rate = "금리[를가는의]?[\\s,·]*(?:(?:긴급|전격|추가|연속|또|재차|\\d+(?:\\.\\d+)?(?:%p?|bp|차례|회|연속)?)\\s*){0,3}";
  const patterns = new Map(Object.entries({
    금리인하:new RegExp(rate + "(?:인하|낮춰|내린)"), 금리인상:new RegExp(rate + "(?:인상|올린)"),
    금리동결:new RegExp(rate + "동결"), 금값:aliases.GLD, 은값:aliases.SLV,
    나스닥:/나스닥|(?<![a-z0-9])(?:nasdaq|ndx|t?qqq)(?![a-z0-9])/,
    sp500:/에스앤피|에스피500|s\s*&\s*p|sp\s*500|spx/,
    원유:/원유|브렌트|wti|brent|(?<![a-z])oil(?![a-z])/,
    유가:/(?:국제|(?<![가-힣]))유가(?!\s*증권|족)/,
    비트코인:/비트코인|bitcoin|(?<![a-z])btc(?![a-z])/,
    반도체:/반도체|semiconductor/, 기술주:/기술주|테크주|빅테크|정보기술/,
    상승:/상승|급등|폭등|강세|오르|올랐|올라|오른|↑/,
    하락:/하락|급락|폭락|약세|내렸|내려|내린|떨어졌|떨어진|↓/
  }));
  const pairs = [["원유","유가"], ["반도체","기술주"]];

  function topicTerms(question) {
    const text = question.normalize("NFKC").toLowerCase()
      .replace(bareMetal, (_, m) => isGold(m) ? "금값" : "은값")
      .replace(/s\s*&\s*p\s*500/g, " sp500 ")
      .replace(/(?:기준|정책)?금리[를가는의]?\s*(인하|인상|동결)/g, " 금리$1 ")
      .replace(/(상승|하락)(?:하|할|했|한)[가-힣]*/g, "$1");
    const terms = new Set();
    for (let word of text.match(/[a-z]+\d*|[가-힣]+/g) || []) {
      if (word.length > 2 && !keywords.has(word) && !ignored.has(word)) word = word.replace(suffix, "");
      const term = keywords.get(word) || word;
      if (term.length > 1 && !ignored.has(term) && !requestWords.test(term)) terms.add(term);
    }
    return [...terms];
  }
  // Mirror topic_match.py. Only price expressions may intervene between an
  // asset and its movement, so e.g. "비트코인 상승, 리플 하락" has one BTC direction.
  const assets = [["금값"], ["은값"], ["비트코인"], ["원유", "유가"]];
  const subjects = new Map(assets.flat().map(t => [t, new RegExp(patterns.get(t).source, "gi")]));
  const priceToken = new RegExp(
    "^(?:[ \\t,'\"‘’“”():%+~-]|[0-9]+(?:[.,][0-9]+)*" +
    "|가격|시세|현물|선물|종가|기준|거래일|전일|전날|전주|대비|하루|장중|연속|사상|추가|다시|새" +
    "|첫|발표 직후|개월|전부터|고점서|고점 대비|전 거래일|소폭|큰 폭으로|큰 폭|크게|최대|약|가까이" +
    "|달러|만|원|주|일|시간|동안|까지|대로|대|(?!은값)[은는이가의도값])");
  const beforeAsset = {상승:/(?:급등한|폭등한|상승한|오른)[ \t]*$/, 하락:/(?:급락한|폭락한|하락한|내린|떨어진)[ \t]*$/};
  const negative = /^[ \t]*(?:하?지[ \t]*(?:않|못)|없이|[은는이]?[ \t]*아니)/;
  const moves = new Map(["상승","하락"].map(t => [t, new RegExp("^(?:" + patterns.get(t).source + ")")]));
  function linkedMove(text, asset, move) {
    for (const hit of text.matchAll(subjects.get(asset))) {
      if (beforeAsset[move].test(text.slice(Math.max(0, hit.index - 14), hit.index))) return true;
      const start = hit.index + hit[0].length;
      let pos = start;
      while (pos - start <= 48) {
        const rest = text.slice(pos);
        const action = moves.get(move).exec(rest);
        if (action && !negative.test(rest.slice(action[0].length))) return true;
        const token = priceToken.exec(rest);
        if (!token) break;
        pos += token[0].length;
      }
    }
    return false;
  }
  function topicEvidence(text, terms) {
    const normalized = text.normalize("NFKC").toLowerCase();
    return terms.filter(t => {
      if (t === "상승" || t === "하락") {
        for (const group of assets) {
          const named = group.filter(asset => terms.includes(asset));
          if (named.length && !named.some(asset => linkedMove(normalized, asset, t))) return false;
        }
      }
      return patterns.has(t) ? patterns.get(t).test(normalized) : normalized.includes(t);
    });
  }
  function matchesTopic(text, terms) {
    if (!terms.length) return true;
    const matched = topicEvidence(text, terms);
    return terms.every(t => matched.includes(t) ||
      pairs.some(pair => pair.includes(t) && pair.some(other => matched.includes(other))));
  }
  window.matchedTopics = (question, text) => topicEvidence(text, topicTerms(window.parseIntent(question).query))
    .map(t => t.replace(/^금리(인하|동결|인상)$/, "금리 $1"));

  // The Python history ranker reads the same normalized word boundaries.
  const wordRules = /* WORD_RULES */null || require("./word_rules.json");
  const stop = new Set(wordRules.stop.split(" "));
  const indexName = new RegExp(wordRules.sp500, "g"), keyword = new RegExp(wordRules.split, "g");
  const tokenPattern = new RegExp(wordRules.tokens, "g"), ending = new RegExp(wordRules.ending);
  function words(text) {
    const normalized = text.toLowerCase().replace(indexName, " sp500 ").replace(keyword, " $1 ");
    const result = [];
    for (let token of normalized.match(tokenPattern) || []) {
      if (token.length > 2 && /[가-힣]$/.test(token)) {
        token = token.replace(ending, "");
      }
      if (token.length > 1 && !stop.has(token)) result.push(token);
    }
    return result;
  }

  function safeUrl(raw) {
    if (typeof raw !== "string" || /[\s\x00-\x1f\x7f\\<>"\x60]/.test(raw)) return "";
    const host = /^https?:\/\/([^/?#]+)/i.exec(raw);
    if (!host || /[@%]/.test(host[1])) return "";
    try {
      const url = new URL(raw);
      return url.username || url.password || url.port === "0" ? "" : url.href;
    } catch { return ""; }
  }

  window.archiveURL = safeUrl;
  function article(date, time, title, text, link, tickers = links(text)) {
    const url = safeUrl(link);
    return {date, time, title, text, url, tickers, tokens:null,
      key:url || (date + "\n" + text)};
  }

  // Delay tokenization until a row actually enters a ranking corpus.
  // Document frequencies still belong to that exact time/ticker/topic slice.
  function tokensOf(doc) {
    if (!doc.tokens) {
      doc.tokens = words(doc.text);
      for (const t of doc.tickers) doc.tokens.push("@" + t);
    }
    return doc.tokens;
  }

  // Each embedded archive is immutable. Reuse the tokenized rows across searches.
  const prepared = new WeakMap();
  function prepare(data, cutoff) {
    const docs = [];
    for (const row of data.news) {
      const cached = prepared.get(row);
      if (cached) {
        if (cached.time <= cutoff) docs.push(cached);
        continue;
      }
      const [date, name, desc, link] = row;
      const time = Date.parse(date);
      if (!Number.isFinite(time) || time > cutoff) continue;
      const title = String(name || "").trim(), body = String(desc || "").trim();
      if (!title && !body) continue;
      const text = (title + "\n\n" + body).trim();
      const doc = article(date, time, title, text, link);
      prepared.set(row, doc);
      docs.push(doc);
    }
    return docs;
  }

  // BM25 with positive IDF. Fit the document frequencies only on visible rows.
  function rank(corpus, terms, limit, prefer = [], topics = [], includeUnmatched = false) {
    if (!corpus.length || (!terms.size && !includeUnmatched)) return [];
    const frequency = new Map(), matches = [];
    let length = 0;
    for (const doc of corpus) {
      const tokens = tokensOf(doc);
      length += tokens.length;
      let counts;
      for (const token of tokens) {
        if (!terms.has(token)) continue;
        if (!counts) counts = new Map();
        if (!counts.has(token)) frequency.set(token, (frequency.get(token) || 0) + 1);
        counts.set(token, (counts.get(token) || 0) + 1);
      }
      // A confirmed event may have a translated title without a single
      // shared token. Rank it after lexical hits, never widen the event.
      if (counts || includeUnmatched) matches.push({doc, counts:counts || new Map()});
    }
    const avg = length / corpus.length || 1;
    const idf = new Map();
    for (const [term, n] of frequency) idf.set(term, Math.log((corpus.length + 1) / (n + 0.5)));
    for (const row of matches) {
      const k = 1.5 * (0.25 + 0.75 * row.doc.tokens.length / avg);
      row.score = 0;
      for (const [term, count] of row.counts) row.score += idf.get(term) * count * 2.5 / (count + k);
    }
    for (const row of matches) {
      row.priority = 0;
      if (prefer.length) {
        const d = row.doc;
        row.priority = Math.min(...prefer.filter(t => d.tickers.includes(t))
          .map(t => priorityKey(t, d, topics)));
      }
    }
    matches.sort((a, b) => a.priority - b.priority || b.score - a.score || b.doc.time - a.doc.time);
    const seen = new Set(), headlines = new Set(), out = [];
    for (const row of matches) {
      if (seen.has(row.doc.key)) continue;
      const headline = headlineKey(row.doc);
      if (headline && headlines.has(headline)) continue;
      seen.add(row.doc.key);
      if (headline) headlines.add(headline);
      out.push(row);
      if (out.length === limit) break;
    }
    return out;
  }

  function source(doc, evidence) {
    return {title:doc.title, date:doc.date, url:doc.url, summary:doc.text.slice(0, 400),
      ...(evidence?.basis==="excerpt" ? {event_evidence:evidence.evidence} : {})};
  }

  function measure(prices, time, cutoff, horizon) {
    let before = -1, available = 0;
    for (let i = 0; i < prices.length; i++) {
      if (prices[i][2] > cutoff) break;
      if (prices[i][2] <= time) before = i;
      else if (++available === horizon) break;
    }
    if (before < 0) return {status: "no_prior_close", available_post_event_closes:available};
    if (available < horizon) return {status: "awaiting_observations", available_post_event_closes:available};
    const start = prices[before], end = prices[before + horizon];
    return {status: "complete", start_date:start[0], end_date:end[0],
      start_price:start[1], end_price:end[1], pct_change:(end[1] / start[1] - 1) * 100,
      available_post_event_closes:available};
  }

  function matchesHeadline(doc,ticker,headline) {
    // An incidental rate mention in a snippet should not override an
    // explicit matching headline. The primary's rate classifier is unchanged.
    return headlineEvent(doc,ticker)?.id === headline.id && !classify(doc.title,doc.title);
  }
  function history(ticker, docs, events, prices, horizon, topics, reference, headline) {
    if (reference && !compatible(reference,reference)) return [];
    const eventTime = events[0].time;
    const prior = docs.filter(d => d.time <= eventTime - 30 * DAY &&
      d.tickers.includes(ticker) && matchesTopic(d.text, topics) &&
      (!reference || compatible(reference,eventType(d))) &&
      (!headline || matchesHeadline(d,ticker,headline)));
    const terms = new Set(events.flatMap(d => tokensOf(d).filter(t => !t.startsWith("@"))));
    const groups = new Map();
    const pastSource = doc => source(doc,headline && headlineEvent(doc,ticker));
    for (const {doc} of rank(prior, terms, prior.length, [], [], !!headline)) {
      const row = measure(prices, doc.time, eventTime, horizon);
      if (row.status !== "complete") continue;
      const key = row.start_date + "/" + row.end_date;
      if (groups.has(key)) {
        groups.get(key).sources.push(pastSource(doc));
        continue;
      }
      // Price returns cover (start, end]. Two windows can share one boundary
      // close, but must never count the same daily price change twice.
      const overlaps = [...groups.values()].some(other =>
        row.start_date < other.end_date && other.start_date < row.end_date);
      if (overlaps) continue;
      groups.set(key, {...row, event_class:reference ? eventType(doc) : null, sources:[pastSource(doc)]});
      if (groups.size === MAX_HISTORY) break;
    }
    return [...groups.values()].sort((a,b) => b.end_date.localeCompare(a.end_date));
  }

  function bounds(params) {
    const until = endOfDayNY(params.newsDate), cutoff = endOfDayNY(params.priceDate);
    if (until > cutoff) throw new Error("기사 검색일이 가격 확인일보다 늦습니다.");
    const horizon = Number(params.horizon);
    if (!Number.isInteger(horizon) || horizon < 1) throw new Error("거래일 수를 확인해 주세요.");
    const lookback = params.lookbackDays ?? 0;
    if (![0,7,30].includes(lookback)) throw new Error("뉴스 검색 기간을 확인해 주세요.");
    // Count calendar days in New York. DST transitions do not occur at midnight.
    const dayBefore = new Date(Date.parse(params.newsDate) - lookback * DAY).toISOString().slice(0,10);
    const lower = lookback ? endOfDayNY(dayBefore) + 1 : -Infinity;
    const today = /오늘|금일/.test(params.question) ?
      Math.floor((until + 9 * HOUR) / DAY) * DAY - 9 * HOUR : -Infinity;
    return {until, cutoff, horizon, since:Math.max(lower, today), lookback};
  }

  function stockFor(allPrices, ticker, docs, events, cutoff, horizon, topics) {
    const prices = allPrices[ticker].filter(p => Number.isFinite(p[1]) && p[1] > 0 &&
      Number.isFinite(p[2]) && p[2] <= cutoff).sort((a,b) => a[2] - b[2]);
    const current = measure(prices, events[0].time, cutoff, horizon);
    const reference = eventType(events[0]);
    const headline = reference ? null : headlineEvent(events[0],ticker);
    // Do not let an unrelated story syndicated at the same instant change the query.
    const selected = events.filter((doc,i) => i === 0 || (reference ?
      compatible(reference,eventType(doc)) :
      headline ? matchesHeadline(doc,ticker,headline) : !eventType(doc) && !headlineEvent(doc,ticker)));
    const rows = history(ticker, docs, selected, prices, horizon, topics, reference, headline);
    if (rows.length) {
      const observed = {[ticker]:allPrices[ticker].filter(p=>p[2]<=events[0].time),
        SPY:allPrices.SPY?.filter(p=>p[2]<=events[0].time)};
      for (const row of rows) {
        const pair = window.historyStats.compareSpy(observed,{ticker,...row},horizon);
        row.spy_pct = pair?.spyPct ?? null;
        row.excess_pp = pair?.excessPp ?? null;
      }
    }
    const sources=selected.map(doc=>source(doc,headline && headlineEvent(doc,ticker)));
    return {ticker, ...current, event_at:events[0].date, event_sources:sources, event_class:reference,
      history_event:headline,
      historical_evidence:rows, historical_stats:window.historyStats.summarize(rows)};
  }

  window.repriceArticle = function repriceArticle(data, params, hit, ticker) {
    params = window.resolveIntent(params);
    const {until, cutoff, horizon, since} = bounds(params);
    const time = Date.parse(hit.date);
    if (!Number.isFinite(time) || time < since || time > until || !Array.isArray(data.prices[ticker])) return null;
    const title = hit._missing_title ? "" : String(hit.title || "").trim();
    const body = String(hit.text || "").trim();
    const text = body.startsWith(title) ? body : (title + "\n\n" + body).trim();
    const tickers = Array.isArray(hit.tickers) ? hit.tickers : links(text);
    if (!tickers.includes(ticker)) return null;
    const event = article(hit.date, time, title, text, hit.url, tickers);
    const docs = prepare(data, time - 30 * DAY);
    return stockFor(data.prices, ticker, docs, [event], cutoff, horizon, topicTerms(params.question));
  };

  // A loaded HTML snapshot is immutable. Keep only the 12 most recently used
  // automatic results, never a manual article selection or a failed request.
  const searches = new WeakMap();
  window.clearArchiveSearch = data => searches.delete(data);
  window.searchArchive = function searchArchive(data, params) {
    params = window.resolveIntent(params);
    const question = params.question;
    const range = bounds(params);
    if (!data.version || typeof structuredClone !== "function") return search(data, question, range);
    let cache = searches.get(data);
    if (!cache || cache.version !== data.version || cache.news !== data.news || cache.prices !== data.prices) {
      cache = {version:data.version, news:data.news, prices:data.prices, results:new Map()};
      searches.set(data, cache);
    }
    const {until, cutoff, horizon, since, lookback} = range;
    const key = JSON.stringify([question,until,cutoff,horizon,since,lookback,params.mode ?? "fast"]);
    const results = cache.results;
    let result = results.get(key);
    if (result) results.delete(key);
    else result = search(data, question, range);
    results.set(key, result);
    if (results.size > 12) results.delete(results.keys().next().value);
    return structuredClone(result);
  };

  function search(data, question, {until, cutoff, horizon, since, lookback}) {
    const explicit = direct(question);
    let requested = known.filter(t => explicit.has(t));
    // A typed ticker is the strongest constraint. Otherwise resolve index
    // names, including English names that occur only in translated articles.
    if (!requested.length) {
      const inferred = new Set(links(question));
      for (const [,metal] of question.matchAll(bareMetal)) inferred.add(isGold(metal) ? "GLD" : "SLV");
      requested = [...inferred];
    }
    const terms = new Set(words(question));
    for (const t of requested) terms.add("@" + t);
    if (!terms.size && /뉴스|기사|경제/.test(question)) terms.add("경제");
    const docs = prepare(data, until);
    const visible = docs.filter(d => d.time >= since &&
      (!requested.length || requested.some(t => d.tickers.includes(t))));
    const topics = topicTerms(question);
    const relevant = visible.filter(d => matchesTopic(d.text, topics));
    const ranked = rank(relevant, terms, 80, lookback ? requested : [], topics);
    const top = ranked.slice(0, 12);
    const relatedPool = ranked.map(({doc, score}) => ({title:doc.title, text:doc.text, url:doc.url, date:doc.date,
      tickers:doc.tickers, score}));
    const hits = relatedPool.slice(0, top.length);
    const stocks = [];
    const targets = requested.length ? requested : [...new Set(top.flatMap(r => r.doc.tickers))];
    for (const ticker of targets) {
      const related = top.filter(r => r.doc.tickers.includes(ticker));
      if (!related.length || !Array.isArray(data.prices[ticker])) continue;
      const priorities = related.map(({doc}) => lookback ?
        priorityKey(ticker, doc, topics) : Number(!links(doc.title).includes(ticker)));
      const best = Math.min(...priorities);
      const candidates = related.filter((_,i) => priorities[i] === best);
      const time = Math.max(...candidates.map(r => r.doc.time));
      const events = candidates.filter(r => r.doc.time === time).map(r => r.doc);
      stocks.push(stockFor(data.prices, ticker, docs, events, cutoff, horizon, topics));
    }
    const result = {hits, stocks, count:ranked.length, answer:"", mode:"fast"};
    if (relatedPool.length > hits.length) result.relatedPool = relatedPool;
    if (topics.length && visible.length && !relevant.length) result.reason = "no_topic_match";
    if (lookback && !hits.length) result.reason = "no_recent_match";
    return result;
  }
})();
