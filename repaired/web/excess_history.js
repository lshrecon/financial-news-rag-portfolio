/* A bar represents one non-overlapping window. Keep its source row index:
   the article list stays chronological when the distribution is sorted. */
window.createExcessHistory = function(format) {
  "use strict";
  const {esc,dot,pct,pp}=format;
  const {validPair,excessDistribution}=window.historyStats;
  const group=v=>v>0?"above":v<0?"below":"equal";
  const percent=v=>Number(v.toFixed(1))+"%";
  const ordered=rows=>rows.map((row,index)=>({row,index})).filter(item=>validPair(item.row))
    .sort((a,b)=>a.row.excess_pp-b.row.excess_pp || b.row.start_date.localeCompare(a.row.start_date));
  const range=row=>dot(row.start_date)+" – "+dot(row.end_date);
  const describe=(ticker,row)=>`${range(row)} · ${ticker} ${pct(row.pct_change)} · SPY ${pct(row.spy_pct)} · 차이 ${pp(row.excess_pp)}`;

  function panel(stock,days,report=false) {
    const {ticker,historical_evidence:rows=[]}=stock;
    if(ticker==="SPY" || !rows.length)return "";
    const d=excessDistribution(rows);
    const heading=`<div class="exHeading"><h4>SPY 대비 초과수익률 분포</h4>
      <span>전체 ${d.total}개 중 ${d.n}개 비교</span></div>`;
    if(!d.n)return `<div class="exHistory">${heading}
      <p class="exNote">같은 거래일의 SPY 가격을 확인할 수 없어 비교를 보류했어요. 위의 ${esc(ticker)} 수익률 통계는 그대로 볼 수 있어요.</p></div>`;
    const counts=[["above","SPY보다 높음"],["equal","같음"],["below","SPY보다 낮음"]]
      .map(([key,label])=>`<div class="exCount ${key}"><span>${label}</span>
        <b>${d[key]}개</b><span>${percent(d[key+"_pct"])}</span></div>`).join("");
    const metrics=[["평균",d.mean_pp],["중앙값",d.median_pp],["최저",d.min_pp],["최고",d.max_pp]]
      .map(([label,value])=>`<div><dt>${label}</dt><dd class="${group(value)}">${pp(value)}</dd></div>`).join("");
    const sorted=ordered(rows);
    const bound=Math.max(.01,Math.ceil(Math.max(Math.abs(d.min_pp),Math.abs(d.max_pp))*100)/100);
    const bars=sorted.map(({row,index},i)=>{
      const v=row.excess_pp, caption=esc(describe(ticker,row));
      const attributes=`class="exBar ${group(v)}" aria-label="${caption}" title="${caption}"`;
      const mark=`<span style="height:${Math.abs(v)/bound*50}%"></span>`;
      return report ? `<a ${attributes} href="#case-${esc(ticker)}-${index}">${mark}</a>` :
        `<button type="button" ${attributes} data-rank="${i}" tabindex="-1">${mark}</button>`;
    }).join("");
    const footer=report ? '<div class="exHint">막대를 누르면 아래에서 해당 구간의 기사와 수익률을 확인할 수 있어요.</div>' :
      `<div class="exExplore">
        <div class="exSelection" aria-live="polite" aria-atomic="true"></div>
        <div class="exNav"><button type="button" data-step="-1" aria-label="이전 막대">‹</button>
          <button type="button" data-step="1" aria-label="다음 막대">›</button>
          <button type="button" class="exSource">기사 보기</button></div>
       </div>`;
    // If both samples coincide the existing absolute-return warning covers both.
    const notes=[];
    if(d.excluded){
      notes.push(`SPY 가격을 같은 거래일로 맞출 수 없는 ${d.excluded}개 구간은 이 비교에서 제외했어요.`);
      if(d.small_sample)notes.push("비교 표본이 10개 미만이라 한두 사례에 따라 비율이 크게 달라질 수 있어요.");
      if(d.concentrated)notes.push(`비교한 ${d.n}개 중 ${d.peak_n}개가 ${esc(d.peak_month)}에 시작해 시기가 편중됐어요.`);
    }
    return `<div class="exHistory">
      ${heading}
      <p class="exIntro">각 기사가 나온 뒤 ${days}거래일 동안의 ${esc(ticker)} 수익률에서 같은 기간 SPY 수익률을 뺐어요.</p>
      <div class="exLayout">
        <div class="exSummary"><div class="exCounts">${counts}</div><dl class="exMeasures">${metrics}</dl></div>
        <div class="exChart">
          <div class="exCaption">구간별 차이 <span>낮은 순 · 막대 하나당 한 구간</span></div>
          <div class="exPlot">
           <div class="exAxis" aria-hidden="true"><span>+${bound}%p</span><span>0</span><span>−${bound}%p</span></div>
           <div class="exBars" role="group" aria-label="초과수익률이 낮은 순서로 정렬한 과거 구간">${bars}</div>
          </div>
          ${footer}
        </div>
      </div>
      ${notes.length?`<p class="exNote">${notes.join(" ")}</p>`:""}
    </div>`;
  }

  function bind(root,stock,openArticle) {
    const el=root.querySelector(".exHistory");
    if(!el || !el.querySelector(".exExplore"))return;
    const items=ordered(stock.historical_evidence);
    const bars=[...el.querySelectorAll(".exBar")], steps=el.querySelectorAll("[data-step]");
    const selected=el.querySelector(".exSelection");
    let active=-1;
    function select(i,focus=false){
      if(i<0 || i>=items.length)return;
      if(active!==i){
        if(active>=0){
          bars[active].removeAttribute("aria-current");
          bars[active].tabIndex=-1;
        }
        active=i;
        const {row}=items[i];
        bars[i].setAttribute("aria-current","true");
        bars[i].tabIndex=0;
        selected.innerHTML=`<b>${esc(range(row))}</b> <strong class="${group(row.excess_pp)}">${pp(row.excess_pp)}</strong>
          <span>${esc(stock.ticker)} ${pct(row.pct_change)} · SPY ${pct(row.spy_pct)}</span>`;
        steps[0].disabled=i===0;
        steps[1].disabled=i===items.length-1;
      }
      if(focus)bars[i].focus({preventScroll:true});
    }
    bars.forEach((bar,i)=>{
      bar.onclick=bar.onfocus=()=>select(i);
      bar.onkeydown=e=>{
        const to={ArrowLeft:i-1,ArrowRight:i+1,Home:0,End:bars.length-1};
        if(!Object.hasOwn(to,e.key))return;
        e.preventDefault();
        select(to[e.key],true);
      };
    });
    for(const b of steps)b.onclick=()=>select(active+Number(b.dataset.step));
    el.querySelector(".exSource").onclick=()=>openArticle(items[active].index);
    // Default to the most recent valid window, independent of its sign.
    const newest=Math.min(...items.map(item=>item.index));
    select(items.findIndex(item=>item.index===newest));
  }
  return {panel,bind,ordered};
};
