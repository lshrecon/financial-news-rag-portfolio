// The Python pipeline reads the same rule file in rate_events.py.
(() => {
  "use strict";
  const raw = /* RATE_RULES */null || require("./rate_rules.json");
  const banks = Object.entries(raw.banks).map(([key, pattern]) => [key, new RegExp(pattern)]);
  const actions = Object.entries(raw.actions).map(([key, pattern]) =>
    [key, new RegExp(raw.start + "(?:" + pattern + ")", "g")]);
  const rule = Object.fromEntries(Object.entries(raw).filter(([,v]) => typeof v === "string")
    .map(([k,v]) => [k, new RegExp(v)]));
  const clean = value => (value || "").normalize("NFKC").toLowerCase().replace(/[\s'"‘’“”`\[\]<>]/g, "");

  function bank(text) {
    const found = banks.filter(([,pattern]) => pattern.test(text));
    return found.length > 1 ? "other" : found[0]?.[0] || "unknown";
  }

  function phase(text, match) {
    const left = text.slice(Math.max(0,match.index-18),match.index);
    const end = match.index + match[0].length;
    const right = text.slice(end,end+42);
    const tail = right.split(rule.boundary)[0].replace(/^[,:·]+/,"");
    const lead = left.split(rule.boundary).at(-1);
    const clause = lead + match[0], urgent = rule.urgent.test(clause);
    if (rule.negative.test(tail) || rule.noCertainty.test(tail)) return "blocked";
    if (rule.reversed.test(tail)) return "reversal";
    if (rule.future.test(tail) || rule.prefixFuture.test(lead)) return "expected";
    if (right.startsWith("?")) return "blocked";
    if (rule.confirmed.test(tail) || rule.completedVerb.test(match[0]) || rule.measure.test(clause))
      return urgent ? "emergency" : "decision";
    if (urgent && !tail) return "emergency";
    if (rule.analyst.test(lead)) return "expected";
    if (rule.reaction.test(tail) && !["unknown","other"].includes(bank(text))) return "decision";
    return "unclear";
  }

  function events(text) {
    return actions.flatMap(([action,pattern]) =>
      Array.from(text.matchAll(pattern), match => [action,phase(text,match),match.index]))
      .sort((a,b) => a[2]-b[2]);
  }

  function classify(title, text) {
    title = clean(title);
    text = clean(text);
    if (title && text.startsWith(title)) text = text.slice(title.length);
    const head = events(title), body = events(text);
    let found = head.length ? head : body;
    if (!found.length) {
      const subject = title || text;
      if (!rule.retail.test(subject)) return null;
      return {action:subject.includes("인하") ? "cut" : subject.includes("인상") ? "hike" : "hold",
        kind:"unclear",bank:"other"};
    }
    const action = found[0][0];
    let actor = bank(title);
    if (actor === "unknown") actor = bank(text);
    if (head.length > 1 && ["decision","emergency"].includes(head[0][1]) &&
        head.slice(1).every(([,k]) => k === "expected")) found = head.slice(0,1);
    if (found.some(([a]) => a !== action)) return {action,kind:"unclear",bank:actor};
    const stages = list => new Set(list.filter(([a,k]) => a === action && k !== "unclear").map(([,k]) => k));
    let kinds = stages(found);
    if (!kinds.size && head.length) kinds = stages(body);
    const kind = kinds.size === 1 && !kinds.has("blocked") ? [...kinds][0] : "unclear";
    return {action,kind,bank:actor};
  }

  function compatible(reference, candidate) {
    return !reference || (reference.kind !== "unclear" && reference.bank !== "other" &&
      reference.action === candidate?.action && reference.kind === candidate.kind && reference.bank === candidate.bank);
  }
  window.rateEvents = {classify,compatible};
})();
