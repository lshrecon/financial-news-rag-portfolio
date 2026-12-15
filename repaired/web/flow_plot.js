/* The same SVG is used for the interactive plot and the script-free report. */
(() => {
  "use strict";
  function plot(flow,series,focus,W,H,interactive) {
    const n=flow.horizon_sessions, start=series.findIndex(row=>row.date===flow.baseline_date);
    const first=focus ? n-start : 0, slots=focus ? 2*n : Math.max(series.length-1,1);
    const left=6, right=W-58, top=36, bottom=H-25, spacing=(right-left)/slots;
    const x=i=>left+(first+i)*spacing;
    const values=series.map(row=>row.price), low=Math.min(...values), high=Math.max(...values);
    const gap=Math.max((high-low)*.1,high*.0002), lo=low-gap, hi=high+gap;
    const y=v=>bottom-(v-lo)/(hi-lo)*(bottom-top);
    const label=i=>series[i].date.slice(5).replace('-','.');
    const last=series.length-1, mid=x(start);
    let svg=`<svg viewBox="0 0 ${W} ${H}" aria-hidden="true">`;
    for(let i=0;i<4;i++){
      const value=lo+(hi-lo)*i/3;
      svg+=`<path d="M${left} ${y(value)}H${right}" fill="none" stroke="#dce4eb" stroke-dasharray="3 3"/>
        <text x="${W-1}" y="${y(value)+4}" font-size="11.5" text-anchor="end" fill="#5e7083">$${value.toFixed(high-low<4?2:1)}</text>`;
    }
    // Anchor the focused window in the middle even when only one side is available.
    function segment(a,b,color){
      if(b<=a)return;
      const line='M'+series.slice(a,b+1).map((p,i)=>x(a+i)+','+y(p.price)).join(' L');
      svg+=`<path d="${line} V${bottom} H${x(a)} Z" fill="${color}" fill-opacity=".07"/>
        <path d="${line}" fill="none" stroke="${color}" stroke-linejoin="round" stroke-linecap="round" stroke-width="2.5"/>`;
      for(let i=a;i<=b;i++){
        if(i===start || (!focus && i!==last) || (spacing<15 && i!==last && i!==0))continue;
        svg+=`<circle cx="${x(i)}" cy="${y(series[i].price)}" r="${i===last?4.8:3.4}" fill="${color}" stroke="white" stroke-width="1.6"/>`;
      }
    }
    segment(0,start,'#5867bb');
    segment(Math.max(0,start),last,'#008569');
    if(start>=0){
      const tx=Math.min(Math.max(mid-53,0),W-106);
      svg+=`<path d="M${mid} 25V${bottom}" stroke="#486379" stroke-width="1.25" stroke-dasharray="4 3"/>
        <rect x="${tx}" y="1" width="106" height="23" rx="6" fill="#edf1f5"/>
        <text x="${tx+53}" y="17" font-size="11.5" font-weight="600" text-anchor="middle" fill="#344b64">직전 종가 ${label(start)}</text>
        <circle cx="${mid}" cy="${y(series[start].price)}" r="4.2" fill="white" stroke="#344b64" stroke-width="2.4"/>`;
    }
    if(focus){
      for(const [missing,px,reason] of [[start===0,(left+mid)/2,'자료 부족'],
          [start===last,(right+mid)/2,flow.post.status==='awaiting_observations'?'관측 대기':'자료 부족']]){
        if(missing)svg+=`<text x="${px}" y="${(top+bottom)/2}" font-size="12" fill="#637385" text-anchor="middle">${reason}</text>`;
      }
    }
    const ticks=focus?[start,0,last,Math.round(start/2),Math.round((start+last)/2)]:[];
    if(!focus) {
      const count=Math.min(last, W<480?3:5);
      for(let i=0;i<=count;i++) ticks.push(Math.round(i*last/(count||1)));
    }
    const used=[];
    for(const i of ticks){
      const px=Math.max(18,x(i));
      if(used.some(t=>Math.abs(px-t)<45))continue;
      used.push(px);
      svg+=`<text x="${px}" y="${H-3}" fill="#5e7083" text-anchor="middle" font-size="11.5">${label(i)}</text>`;
    }
    if(interactive)svg+=`<g id="marker" visibility="hidden"><path d="M0 ${top}V${bottom}" stroke="#486379" stroke-dasharray="2 2"/><circle r="4.2" fill="#172a39" stroke="white" stroke-width="1.5"/></g>`;
    return {svg:svg+'</svg>',x,y,nearest:px=>Math.round((px-left)/spacing-first)};
  }

  function draw(el,flow,history,span){
    const W=el.clientWidth, H=el.clientHeight;
    if(!W || !H)return;
    const series=span ? history.slice(-span).map(([date,price])=>({date,price})) : flow.points;
    if(!series.length)return;
    const {svg,x,y,nearest}=plot(flow,series,!span,W,H,true);
    el.innerHTML=svg+'<div class="tip" id="tip" role="status" hidden></div>';
    const mark=el.querySelector('#marker'),tip=el.querySelector('#tip');
    let cursor=series.findIndex(row=>row.date===flow.baseline_date);
    if(cursor<0)cursor=series.length-1;
    function show(i){
      if(i<0 || i>=series.length)return hide();
      cursor=i;
      const row=series[i];
      mark.setAttribute('transform','translate('+x(i)+' 0)');
      mark.lastChild.setAttribute('cy',y(row.price));
      mark.setAttribute('visibility','visible');
      tip.hidden=false;
      tip.textContent=row.date.replaceAll('-','.')+' · $'+row.price.toFixed(2);
      tip.style.left=Math.max(0,Math.min(W-tip.offsetWidth,x(i)-tip.offsetWidth/2))+'px';
      tip.style.top=Math.max(0,y(row.price)-47)+'px';
    }
    function hide(){mark.setAttribute('visibility','hidden');tip.hidden=true}
    el.onpointermove=e=>show(nearest(e.clientX-el.getBoundingClientRect().left));
    el.onpointerleave=el.onblur=hide;
    el.onkeydown=e=>{
      if(e.key!=='ArrowLeft' && e.key!=='ArrowRight')return;
      e.preventDefault();
      show(Math.min(series.length-1,Math.max(0,cursor+(e.key==='ArrowLeft'?-1:1))));
    };
  }
  window.etfFlowPlot={draw,report:flow=>plot(flow,flow.points,true,560,195,false).svg};
})();
