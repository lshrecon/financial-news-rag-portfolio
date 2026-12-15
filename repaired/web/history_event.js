// Shared, ordered title rules for the historical sample only. Rate events keep
// their existing central-bank, action and decision/expectation checks.
(() => {
  "use strict";
  if (!window.rateEvents) require("./rate_events.js");
  const {terms,rules,excerpt,turn} = /* HISTORY_EVENT_RULES */null || require("./history_event_rules.json");
  function resolve(pattern,stack=[]) {
    return pattern.replace(/@([A-Z_]+)/g, (_,name)=>{
      if (stack.includes(name) || !Object.hasOwn(terms,name)) throw new Error("Invalid event term: "+name);
      return "(?:"+resolve(terms[name],[...stack,name])+")";
    });
  }
  const compile = pattern => new RegExp(resolve(pattern),"u");
  const entries = rules.map(({id,label,tickers,pattern,exclude})=>({
    event:Object.freeze({id,label}), tickers, match:compile(pattern), skip:exclude && compile(exclude)
  }));
  const byTicker = new Map();
  function headlineEvent(title,ticker,rate,turns) {
    if (rate || !title) return null;
    ticker=(ticker || "").trim().toUpperCase();
    if (!byTicker.has(ticker)) {
      byTicker.set(ticker,entries.filter(rule=>!rule.tickers || rule.tickers.includes(ticker)));
    }
    const value=title.normalize("NFKC").toLowerCase().trim().replace(/\s+/g," ");
    const selected=byTicker.get(ticker).find(rule=>rule.match.test(value) && !rule.skip?.test(value));
    const candidates=subjects.get(ticker);
    if(turns && candidates && (!selected || candidates.some(r=>r.event===selected.event))){
      const result=turnMatch(value,candidates,"titleEnd");
      if(result){
        if(!result.event || conflicts.some(pair=>pair.every(rx=>rx.test(value))))return false;
        return result.event;
      }
    }
    return selected?.event || null;
  }
  window.historyEvent = (title,ticker,rate=null,turns=true) => headlineEvent(title,ticker,rate,turns) || null;
  // Match a complete factual clause in the lead, independently of the headline.
  const stop=compile(excerpt.stop), avoid=compile(excerpt.avoid), uncertain=compile(excerpt.uncertain);
  const conflicts=excerpt.conflicts.map(pair=>pair.map(compile));
  const subjects=new Map(),multi=excerpt.multi;
  const asset="(?:"+[...Object.values(excerpt.subjects),multi.peer].join("|")+")(?:\\s*지수)?";
  const mentions=new RegExp(resolve(asset),"gu"), separator=compile(multi.separator);
  const globalGuard=compile(multi.globalGuard),contrast=compile(multi.contrast),period=compile(multi.period);
  const globalContext=key=>new RegExp(resolve(excerpt.context[key].replaceAll("{asset}",asset)),"gu");
  const question=globalContext("question"),background=globalContext("background");
  const resolved=globalContext("resolved"),caution=compile(excerpt.context.caution);
  const shared={};
  for(const dir of ["up","down"]){
    const delta=excerpt.delta[dir],percent=delta.replace("@MEASURE","@NUM\\s*%");
    const group=(multi.list+"|"+multi.percent).replaceAll("{asset}",asset).replaceAll("{percent}",percent);
    const gap=excerpt.gap.replaceAll("{delta}",delta);
    const ending=`(?:${excerpt[dir]}|${multi[dir]})${excerpt.boundary}`;
    shared[dir]=new RegExp(resolve(`(?:${group})${gap}${ending}`),"gu");
  }
  for(const {event,tickers} of entries) {
    const parts=event.id.match(/^(.+)_(up|down)$/);
    const subject=parts && excerpt.subjects[parts[1]];
    if(!subject)continue;
    const direction=parts[2],gap=excerpt.gap.replaceAll("{delta}",excerpt.delta[direction]);
    const peer=`(?!(?:${subject}))${asset}`, nested=multi.nested.replaceAll("{peer}",peer);
    const rule={event,direction,subject:compile(subject),mentions:new RegExp(resolve(subject),"gu"),shared:shared[direction],
      fact:compile(`(?:${subject})${gap}(?:${excerpt[direction]})${excerpt.boundary}`),
      clause:compile(`(?:${subject})(?:\\s*${nested})?${gap}(?:${excerpt[direction]}|${multi[direction]})${excerpt.boundary}`)};
    for(const ticker of tickers) {
      if(!subjects.has(ticker))subjects.set(ticker,[]);
      subjects.get(ticker).push(rule);
    }
  }
  const trigger=compile(turn.trigger),block=compile(turn.block),tailRisk=compile(turn.tailRisk);
  const intraday=compile(turn.intraday);
  const movement={};
  for(const [dir,prior,final] of [["up","priorDown","finalUp"],["down","priorUp","finalDown"]]){
    const start=turn.start+turn.priorValue+turn[prior];
    const bridge="(?:"+turn.strong+"|"+turn.weak+")";
    const attempt=compile("^"+start+bridge+turn.scale+turn.priorValue+turn.possible);
    const earlier=dir==="up"?"down":"up";
    const signedStart=turn.start+"(?:"+excerpt.delta[earlier]+"\\s*)?"+turn[prior];
    const result=turn.scale+"(?:"+excerpt.delta[dir]+"\\s*)?"+turn[final];
    const move="(?:"+turn.strong+")"+result+"(?:"+turn.close+")?|(?:"+turn.weak+")"+result+turn.close;
    movement[dir]={attempt};
    for(const end of ["titleEnd","leadEnd"]){
      movement[dir][end]=compile("^"+signedStart+"(?:"+move+")"+turn[end]);
    }
  }
  // A recognized but ambiguous turn must not fall back to the earlier move.
  function turnMatch(text,candidates,ending){
    if(!trigger.test(text))return null;
    const subjects=Array.from(text.matchAll(candidates[0].mentions));
    for(const subject of subjects){
      const from=subject.index+subject[0].length, rest=text.slice(from);
      for(const {event,direction} of candidates){
        const patterns=movement[direction];
        if(!patterns.attempt.test(rest))continue;
        const match=patterns[ending].exec(rest);
        if(!match || subjects.length!==1 || block.test(text) ||
            (intraday.test(text) && !match[0].includes("마감")) || tailRisk.test(rest.slice(match[0].length))){
          return {event:null};
        }
        return {event,start:subject.index,end:from+match[0].length};
      }
    }
    return null;
  }
  function blockedHeadline(headline,target){
    if(!avoid.test(headline))return uncertain.test(headline);
    if(caution.test(headline) || uncertain.test(headline))return true;
    const guard=headline.replace(question," ").replace(background,match=>{
      const topic=match.replace(/([금은])\s*etf/gu,"$1값 etf");
      if(target.test(topic))return match;
      if(topic.includes("증시") && target.test("나스닥 다우 s&p500"))return match;
      if(topic.includes("화폐") && target.test("비트코인"))return match;
      return " ";
    });
    return avoid.test(guard);
  }
  function leadClauses(lead,target){
    const marks=Array.from(lead.matchAll(mentions));
    if(marks.length<2 || marks.every(m=>target.test(m[0])))return {parts:[[0,lead]],mixed:false};
    if(globalGuard.test(lead))return {parts:[],mixed:true};
    const cuts=[0];
    for(let i=1;i<marks.length;i++){
      const prev=marks[i-1],next=marks[i];
      if(separator.test(lead.slice(prev.index+prev[0].length,next.index)))cuts.push(next.index);
    }
    return {parts:cuts.map((start,i)=>[start,lead.slice(start,cuts[i+1])]),mixed:true};
  }
  window.resolveHistoryEvent=function(title,text,ticker,rate=null,turns=true){
    title=(title || "").trim();
    if(rate || !title)return null;
    ticker=(ticker || "").trim().toUpperCase();
    const explicit=headlineEvent(title,ticker,rate,turns);
    if(explicit===false)return null;
    if(explicit || !subjects.has(ticker))return explicit;
    text=(text || "").trim();
    const body=text.startsWith(title+"\n") || text.startsWith(title+"\r") ? text.slice(title.length).trim() : text;
    if(!body || body===title)return null;
    const headline=title.normalize("NFKC").toLowerCase().replace(/\s+/g," ");
    const prefix=Array.from(body.slice(0,484)).slice(0,242).join("");
    const normalized=prefix.normalize("NFKC"),first=normalized.split(stop,1)[0];
    if(Array.from(first).length>240)return null;
    const original=first.trim().replace(/\s+/g," "),lead=original.toLowerCase();
    const candidates=subjects.get(ticker),target=candidates[0].subject;
    if(!lead || normalized[first.length]==="?" || blockedHeadline(headline,target))return null;
    if(conflicts.some(pair=>pair.every(rx=>rx.test(headline)||rx.test(lead))))return null;
    if(!target.test(headline) || !target.test(lead))return null;
    const reversal=turns && turnMatch(lead,candidates,"leadEnd");
    if(reversal){
      const {event,start,end}=reversal;
      if(!event || block.test(headline) || avoid.test(lead.slice(0,start)+lead.slice(end))
          || window.rateEvents.classify(title,text))return null;
      const evidence=(original.length===lead.length?original:lead).slice(start,end).trim();
      return {...event,basis:"excerpt",evidence};
    }
    const {parts,mixed}=leadClauses(lead,target);
    if(mixed && period.test(headline) && !period.test(lead))return null;
    let found=null;
    for(const [start,part] of parts){
      if(!target.test(part))continue;
      const guard=start+part.length<lead.length ? part.replace(contrast,"") : part;
      if(avoid.test(guard) || uncertain.test(guard.replace(resolved,"")))return null;
      for(const {event,fact,clause,shared} of candidates){
        const common=mixed && Array.from(part.matchAll(shared)).find(m=>target.test(m[0]));
        const match=common || (mixed ? clause : fact).exec(part);
        if(!match)continue;
        if(found && found.id!==event.id)return null;
        const offset=start+match.index;
        const evidence=original.length===lead.length ? original.slice(offset,offset+match[0].length) : match[0];
        found={...event,basis:"excerpt",evidence:evidence.trim()};
      }
    }
    return found && !window.rateEvents.classify(title,text) ? found : null;
  };
})();
