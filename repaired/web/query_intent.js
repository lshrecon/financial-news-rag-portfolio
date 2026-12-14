// Query-only transformations. Shared with query_intent.py; never rewrite articles.
(() => {
  "use strict";
  const rules = /* INTENT_RULES */null || require("./intent_rules.json");
  const scopes = rules.scope.map(([days,pattern]) => [days,new RegExp(pattern,"g")]);
  const blocked = rules.blocked.map(([pattern,msg]) => [new RegExp(pattern),msg]);
  const invalid = rules.invalid.map(([pattern,msg]) => [new RegExp(pattern),msg]);
  const sessions = rules.horizon.map(pattern => new RegExp(pattern,"g"));
  const ambiguous = new RegExp(rules.ambiguous), news = new RegExp(rules.fallbackNews);
  const codes = /* INTENT_CODES */null || Object.keys(require("./ticker_rules.json"));
  const rewrites = rules.substitutions.map(([pattern,replacement]) =>
    [new RegExp(pattern.replace("{tickers}",codes.join("|")),"gi"),replacement]);

  window.parseIntent = function parseIntent(question) {
    let text = String(question || "").normalize("NFKC").trim();
    for (const [pattern,message] of blocked) if (pattern.test(text)) throw Error(message);
    let lookbackDays = null, horizon = null;
    for (const [days,pattern] of scopes) {
      const rest = text.replace(pattern," ");
      if (rest !== text) {
        if (lookbackDays !== null || /오늘|금일/.test(text)) throw Error(rules.scopeError);
        lookbackDays = days;
        text = rest;
      }
    }
    for (const [pattern,message] of invalid) if (pattern.test(text)) throw Error(message);
    for (const pattern of sessions) {
      text = text.replace(pattern, (match,digits) => {
        const value = Number(digits);
        if (!rules.allowed.includes(value) || (horizon !== null && horizon !== value))
          throw Error(rules.sessionError);
        horizon = value;
        // Keep the words before the number for the direction rules below.
        return match.slice(0,match.indexOf(digits))+" ";
      });
    }
    if (ambiguous.test(text)) throw Error(rules.sessionError);

    const generic = news.test(text);
    for (const [pattern,replacement] of rewrites) text = text.replace(pattern,replacement);
    let query = text.trim().replace(/\s+/g," ");
    if (generic && ["","오늘","금일","최근","최신"].includes(query)) query = (query+" 뉴스").trim();
    if (!query) throw Error(rules.missing);
    return {query,lookbackDays,horizon};
  };

  window.resolveIntent = function resolveIntent(params) {
    const intent = window.parseIntent(params.question);
    return {...params,question:intent.query,lookbackDays:intent.lookbackDays ?? params.lookbackDays,
      horizon:intent.horizon ?? params.horizon};
  };
})();
