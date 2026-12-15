/* Each side starts at 0%. Share a vertical scale, never join the two baselines. */
(() => {
  "use strict";
  const seriesColor="#007d69", spyColor="#6155aa";
  const title={pre:"발표 전",post:"발표 후"};
  function series(flow,key) {
    const ref=flow.benchmark[key], side=flow[key];
    if(ref.status!=="complete")return [];
    return flow.points.filter(p=>p.date>=side.start_date && p.date<=side.end_date).map((p,i)=>{
      const etf=(p.price/side.start_price-1)*100;
      const spy=(ref.prices[i]/ref.prices[0]-1)*100;
      return {date:p.date,etf,spy,excess:etf-spy};
    });
  }

  function plot(flow,width,height) {
    const panels=["pre","post"].map(key=>({key,points:series(flow,key)}));
    const values=panels.flatMap(p=>p.points.flatMap(row=>[row.etf,row.spy]));
    const high=Math.max(0,...values),low=Math.min(0,...values);
    const left=width<350?41:49, gap=width<350?12:25, right=6, top=33, bottom=height-27;
    const w=(width-left-right-gap)/2;
    // Round grid increments outwards so that zero is always a labelled tick.
    const target=Math.max(high-low,0.04)/4;
    const unit=10**Math.floor(Math.log10(target));
    const step=unit*[1,2,2.5,5,10].find(k=>unit*k>=target);
    const min=low===high?-1:Math.floor(low/step), max=low===high?1:Math.ceil(high/step);
    const digits=Math.min(4, Math.max(0,-Math.floor(Math.log10(step)))+(step/unit===2.5?1:0));
    const y=v=>top+(max-v/step)*(bottom-top)/(max-min);
    const ticks=[], parts=[`<svg viewBox="0 0 ${width} ${height}" aria-hidden="true">`];
    const text=(x,y,label,anchor="middle",color="#56687b",weight=450)=>
      `<text x="${x}" y="${y}" font-size="11" text-anchor="${anchor}" fill="${color}" font-weight="${weight}">${label}</text>`;
    for(let j=min;j<=max;j++) {
      const v=j*step;
      parts.push(text(left-6,y(v)+4,(j===0?"0":v.toFixed(digits))+"%","end"));
    }
    panels.forEach(({key,points},index)=>{
      const x0=left+index*(w+gap),center=x0+w/2;
      parts.push(text(center,16,title[key]+" "+flow.horizon_sessions+"거래일","middle","#374f67",650));
      if(!points.length) {
        const reason=flow[key].status==="awaiting_observations"?"관측 대기":"비교 자료 부족";
        parts.push(`<rect x="${x0}" y="${top-5}" width="${w}" height="${bottom-top+10}" fill="#f5f7f9" rx="6"/>`,
          text(center,(bottom+top)/2+4,reason));
        return;
      }
      for(let j=min;j<=max;j++) {
        parts.push(`<path d="M${x0} ${y(j*step)}h${w}" stroke="${j?'#dfe6eb':'#a8b5c3'}" stroke-dasharray="${j?'3 3':'none'}"/>`);
      }
      const x=i=>x0+w*i/(points.length-1);
      const date=row=>row.date.slice(5).replace("-",".");
      parts.push(text(x0,height-5,date(points[0]),"start"),text(x0+w,height-5,date(points.at(-1)),"end"));
      for(const [field,color] of [["etf",seriesColor],["spy",spyColor]]) {
        const path=points.map((r,i)=>x(i)+","+y(r[field])).join(" L");
        parts.push(`<path d="M${path}" stroke="${color}" stroke-width="2.4" stroke-linejoin="round" stroke-linecap="round" fill="none"${field==="spy"?' stroke-dasharray="5 5"':''}/>`);
        const off=points.at(-1)[field];
        parts.push(`<circle cx="${x0+w}" cy="${y(off)}" r="3.5" fill="${color}" stroke="white" stroke-width="1.4"/>`);
      }
      points.forEach((row,i)=>ticks.push({...row,x:x(i),key,from:x0,to:x0+w}));
    });
    return {svg:parts.join("")+"</svg>",ticks};
  }

  function draw(el,flow) {
    const W=el.clientWidth, H=el.clientHeight;
    if(!W || !H)return;
    const {svg,ticks}=plot(flow,W,H);
    el.innerHTML=svg+'<div class="spyCursor" hidden></div><div class="tip spyTip" role="status" hidden></div>';
    const mark=el.querySelector(".spyCursor"),tip=el.querySelector(".spyTip");
    const signed=n=>(n>0?"+":"")+n.toFixed(2)+"%";
    let cursor=-1;
    function show(i){
      cursor=i;
      const row=ticks[i];
      mark.hidden=tip.hidden=false;
      mark.style.left=row.x+"px";
      tip.textContent=title[row.key]+" · "+row.date.replaceAll("-",".")+"\n"+flow.ticker+" "+signed(row.etf)+
        "   SPY "+signed(row.spy)+"\nSPY 대비 "+signed(row.excess)+"p";
      tip.style.left=Math.max(0,Math.min(W-tip.offsetWidth,row.x>W/2?row.x-tip.offsetWidth-8:row.x+8))+"px";
    }
    function hide(){mark.hidden=tip.hidden=true}
    el.onpointermove=e=>{
      const px=e.clientX-el.getBoundingClientRect().left;
      let best=-1;
      ticks.forEach((row,i)=>{
        if(px>=row.from-4 && px<=row.to+4 && (best<0 || Math.abs(row.x-px)<Math.abs(ticks[best].x-px)))best=i;
      });
      if(best<0)hide();else show(best);
    };
    el.onpointerleave=el.onblur=hide;
    el.onkeydown=e=>{
      if(!ticks.length || !["ArrowLeft","ArrowRight"].includes(e.key))return;
      e.preventDefault();
      const step=e.key==="ArrowLeft"?-1:1;
      show(cursor<0 ? (step<0?ticks.length-1:0) : Math.max(0,Math.min(ticks.length-1,cursor+step)));
    };
  }
  window.etfBenchmarkPlot={draw,series,report:flow=>plot(flow,580,202).svg};
})();
