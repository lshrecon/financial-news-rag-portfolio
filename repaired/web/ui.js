(() => {
'use strict';
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const paths = {
  search:'M20.5 20.5 16 16 M18 10.6a7.4 7.4 0 1 1-14.8 0a7.4 7.4 0 1 1 14.8 0',
  help:'M22 12a10 10 0 1 1-20 0a10 10 0 1 1 20 0 M9 9a3 3 0 1 1 4.6 2.5Q12 12.5 12 14 M12 17v.2',
  arrow:'M4 12h16m-7-7 7 7-7 7', close:'M6 6l12 12M6 18 18 6',
  database:'M21 5.5c0 4.7-18 4.7-18 0s18-4.7 18 0v13c0 4.7-18 4.7-18 0v-13M3 12c0 4.7 18 4.7 18 0',
  clock:'M3 5v5h5 M3.5 9a9 9 0 1 1 .3 7 M12 7v5l3.5 2',
  calendar:'M5 5h14a2 2 0 0 1 2 2v12a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V7a2 2 0 0 1 2-2 M3 10h18M8 3v5M16 3v5',
  settings:'M3 7h4m5 0h9M3 17h9m5 0h4 M12 7a2.5 2.5 0 1 1-5 0a2.5 2.5 0 1 1 5 0 M17 17a2.5 2.5 0 1 1-5 0a2.5 2.5 0 1 1 5 0',
  download:'M12 3v12m-5-5 5 5 5-5 M4 15v4a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-4',
  news:'M5 21h14a2 2 0 0 0 2-2V4H7v15a2 2 0 0 1-4 0V8h4 M11 8h6M11 12h6M11 16h4',
  external:'M14 4h6v6m0-6L10 14M9 5H5v14h14v-4',chevron:'m9 6 6 6-6 6',down:'m6 9 6 6 6-6',
  chart:'M3 18h18M4 14l5-5 4 3 7-7M15 5h5v5',
  file:'M5 3h9l5 5v13H5zM14 3v6h5m-10 4h6m-6 4h4',
};
const ico = name=>`<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${paths[name]}"/></svg>`;
document.querySelectorAll('[data-icon]').forEach(n=>n.insertAdjacentHTML('afterbegin',ico(n.dataset.icon)));
const data = JSON.parse($('archive').textContent);
$('archive').remove();
const synthetic = data.version === 'synthetic';
$('synthetic').hidden = !synthetic;
const connected = location.protocol === 'http:' && location.hostname === '127.0.0.1';
const money = n=>Number(n).toLocaleString('en-US',{minimumFractionDigits:2,maximumFractionDigits:2});
const pct = n=>(n>0?'+':n<0?'−':'')+money(Math.abs(n))+'%';
const tone = n=>n>0?'up':n<0?'down':'';
const dot = iso=>(iso||'').slice(0,10).replaceAll('-','.');
const short = iso=>dot(iso).slice(5);
const nyFormat = new Intl.DateTimeFormat('sv-SE',{timeZone:'America/New_York',year:'numeric',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit'});
const ny = stamp=>nyFormat.format(new Date(stamp));
const nyDay=stamp=>ny(stamp).slice(0,10);
const firstDay=nyDay(data.news[0][0]);
const lastNews=nyDay(data.news.at(-1)[0]);
const lastDay=Object.values(data.prices).map(a=>a.at(-1)[0]).sort().at(-1);
const nums = data.news.length.toLocaleString('ko-KR'), funds=Object.keys(data.profiles);
const options=[['한 달 · QQQ 5거래일','최근 한 달 QQQ 뉴스 이후 5거래일 수익률은?'],['금리 인하 · QQQ','금리 인하 나스닥 QQQ ETF'],['국제 유가 · XLE','원유 국제 유가 XLE'],['금값 · GLD','금값 상승 GLD'],['반도체 · XLK','반도체 기술주 XLK']];
let selection=0, horizon=3, span=22, priceDate=lastDay, mode='fast', task=0, lookbackDays=7;
const periodText=p=>/오늘|금일/.test(p.question)?'오늘 · 한국 시간':p.lookbackDays?'최근 '+p.lookbackDays+'일':'전체 기간';
let current = { example:true };
let recent=[], expandedSources=false, grouped=true, useSpread=true;
// A newly fetched article may not have any subsequent closes yet.
const lastObservation=lastDay>lastNews?lastDay:lastNews;
function safeURL(url) {
 try {const u=new URL(url);if(['http:','https:'].includes(u.protocol)&&!u.username&&!u.password)return u;}catch{}
}
function titleLink(h){
 const url=safeURL(h.url), title=esc(h.title||'제목 미확인');
 return url? `<a class="link" rel="noopener noreferrer" target="_blank" href="${esc(url.href)}">${title}${ico('external')}</a>`:`<span class="title">${title}</span>`;
}
const domain = url=>safeURL(url)?.hostname.replace(/^www\./,'') || (synthetic?'합성 데이터':'주소 미확인');
function article(h) {
 const text=(h.summary||h.text||'').trim();
 const desc=text.startsWith(h.title)?text.slice(h.title.length).trim():text;
 return `<div class="article">${titleLink(h)}<div class="mini">${dot(ny(h.date))} · ${esc(domain(h.url))}</div>${desc?'<div class="bodytext">'+esc(desc)+'</div>':''}</div>`;
}
function modal(title,body) {
 $('modalTitle').textContent=title;
 $('modalBody').innerHTML=body;
 if(!$('dialog').open)$('dialog').showModal();
 $('dialog').scrollTop=0;
}
const closeModal=()=>$('dialog').close();
$('dismiss').onclick=closeModal;
$('dialog').onclick=e=>{if(e.target===$('dialog')) {
 const r=e.target.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)closeModal();
}};
function newsGapDetails(){
 // Compare New York calendar dates as UTC day numbers so DST never changes the day count.
 const dayNumber=iso=>Date.parse(iso)/86400000;
 const label=day=>dot(new Date(day*86400000).toISOString());
 const first=dayNumber(firstDay), last=dayNumber(lastNews);
 const daily=new Map();
 for(const [stamp] of data.news){
  const day=dayNumber(nyDay(stamp));
  daily.set(day,(daily.get(day)||0)+1);
 }
 // Walk calendar days, including unrepresented days and months, exactly once.
 const months=[], gaps=[];
 let previous=first, missing=0, longest, sparse=0;
 for(let day=first;day<=last;day++){
  const key=label(day).slice(0,7);
  if(months.at(-1)?.key!==key)months.push({key,articles:0,days:0,low:0});
  const month=months.at(-1), n=daily.get(day)||0;
  month.days++;
  month.articles+=n;
  if(n<10)month.low++;
  if(!n)continue;
  if(n<=2)sparse++;
  const count=day-previous-1;
  if(count>0){
   const dates=count===1?label(previous+1):`${label(previous+1)} ~ ${label(day-1)}`;
   const gap={dates,count};
   gaps.push(gap);
   missing+=count;
   if(!longest || count>longest.count)longest=gap;
  }
  previous=day;
 }
 const total=last-first+1;
 months.reverse();
 const top=[...months].sort((a,b)=>b.articles-a.articles).slice(0,2);
 const share=(100*top.reduce((sum,m)=>sum+m.articles,0)/data.news.length).toFixed(1);
 return `<div class="newsGaps">
 <div>전체 ${total.toLocaleString('ko-KR')}일 중 <b>저장된 기사가 없는 날 ${missing.toLocaleString('ko-KR')}일</b></div>
 <div>기사가 1~2건인 날 ${sparse.toLocaleString('ko-KR')}일</div>
 ${longest?`<div>최장 ${longest.count}일 · ${longest.dates}</div>
 <details><summary>공백 구간 ${gaps.length}개 보기</summary>
 <ul>${gaps.map(g=>`<li><span>${g.dates}</span><b>${g.count}일</b></li>`).join('')}</ul></details>`:''}
 ${top.length===2?`<div class="monthShare">기사 수 상위 두 달 <b>${top.map(m=>m.key).join(' · ')}</b><br>전체 수록 기사의 <b>${share}%</b></div>`:''}
 <div class="mini">시기마다 수집량이 달라 기사 수만으로 시장의 관심도를 비교하기 어려워요.</div>
 <details><summary>월별 수집 현황 보기</summary>
 <div class="mini">주말과 기사가 없는 날도 포함해요. 첫 달과 마지막 달은 수록 기간에 해당하는 날짜만 집계해요.</div>
 <div class="newsMonths" tabindex="0" role="region" aria-label="월별 수집 현황">
 <table aria-label="뉴욕 기준 월별 기사 수와 하루 10건 미만인 날">
 <thead><tr><th scope="col">연월</th><th scope="col">기사 수</th><th scope="col">10건 미만</th><th scope="col">기간</th></tr></thead>
 <tbody>${months.map(m=>`<tr><th scope="row">${m.key}</th><td>${m.articles.toLocaleString('ko-KR')}</td><td>${m.low}일</td><td>${m.days}일</td></tr>`).join('')}</tbody>
 </table></div></details>
 </div>`;
}
let gapDetails;
let coverageTable;
function fundCoverage(){
 const tally=Object.fromEntries(funds.map(t=>[t,{count:0,latest:''}]));
 for(const [date,title,desc] of data.news){
  for(const t of window.directTickers(title+'\n'+desc)){
   if(!tally[t])continue;
   tally[t].count++;
   tally[t].latest=nyDay(date);
  }
 }
 return `<div class="newsMonths fundTable"><table aria-label="종목별 수록 정보"><thead><tr><th>ETF</th><th>수정 종가</th><th>코드 언급</th><th>최근 언급</th></tr></thead>
 <tbody>${funds.slice().sort().map(t=>`<tr><th scope="row"><button type="button" title="${esc(data.profiles[t])} 검색" data-ticker="${esc(t)}">${esc(t)}</button></th><td>${data.prices[t].length}일</td><td>${tally[t].count.toLocaleString('ko-KR')}건</td><td>${dot(tally[t].latest)||'—'}</td></tr>`).join('')}</tbody></table></div>`;
}
$('funds').onclick=()=>{
 coverageTable??=fundCoverage();
 modal('ETF별 수록 현황',`<p>종목 코드를 누르면 현재 설정으로 검색해요.</p>${coverageTable}
 <p class="mini">전체 기간의 기사 제목과 발췌문에서 종목별로 코드를 센 결과예요. 기사 한 건에 여러 종목이 있으면 각각 한 번씩 세요. 날짜는 뉴욕 기준이에요.</p>
 <p class="mini">검색 결과에는 코드 언급 없이 지수·업종·자산으로 연결한 기사도 포함돼요.</p>`);
 wireTickers();
};
function wireTickers(){
 $('modalBody').querySelectorAll('[data-ticker]').forEach(b=>b.onclick=()=>{closeModal();setQuestion(b.dataset.ticker)});
}
$('coverage').append(`뉴스 ${dot(lastNews)} · 종가 ${dot(lastDay)}`);
$('coverage').title='자료 범위와 갱신 방법 보기';
$('foot').textContent=(connected?'로컬 Python 연결':'브라우저 로컬 분석')+(synthetic?' · 합성 데이터':' · 과거 데이터');
$('coverage').onclick=()=>{
 gapDetails??=newsGapDetails();
 modal('수록 데이터',`<p>이 페이지에 저장된 뉴스와 수정 종가를 사용해요.</p>
 <h3>뉴스 ${nums}건</h3><p>${dot(firstDay)} ~ ${dot(lastNews)} · 미국 뉴욕 시간</p>
 ${gapDetails}
 <h3>ETF ${funds.length}종 수정 종가</h3><p>${dot(data.prices.QQQ[0][0])} ~ ${dot(lastDay)} · 미국 거래일</p>
 ${synthetic?'<h3>데모 데이터</h3><p>가상 기사와 임의로 생성한 평일 가격을 사용해요. 실제 기사의 원문 링크와 실시간 갱신은 제공하지 않아요.</p>':'<h3>새 자료 가져오기</h3><p>실제 자료는 저장소 루트에서 python repaired/update_data.py --source all 명령으로 갱신할 수 있어요. 인터넷과 별도 API 키가 필요해요.</p>'}
 <button id="lastDates" class="wide">수록된 최신 날짜로 설정하기</button>
 <h3>종목 선택</h3><div class="tickerGrid">${funds.map(t=>`<button title="${esc(data.profiles[t])}" data-ticker="${esc(t)}">${esc(t)}</button>`).join('')}</div>`);
 $('lastDates').onclick=()=>{closeModal();$('cutoff').value=lastNews;priceDate=lastObservation;dirty();$('query').focus()};
 wireTickers();
};
$('guide').onclick=()=>{
 modal('사용 방법',`<h3>1. 질문이나 종목을 입력하세요</h3><p>“금리 인하 이후 QQQ는 어떻게 움직였어?”처럼 키워드와 티커를 함께 쓰면 종목을 좁힐 수 있어요. 예시를 누르면 바로 분석해요.</p>
 <p>‘최근 한 달 QQQ 뉴스 이후 5거래일 수익률은?’처럼 물어보세요. ‘최근 일주일’은 7일, ‘최근 한 달’은 30일로 계산해요. 검색창 아래에서 적용될 검색어와 기간을 확인하세요. 질문을 쓴 뒤 버튼으로 기간을 바꾸면 직접 고른 값이 우선해요.</p>
 <h3>2. 기준일과 거래일 수를 정하세요</h3><p>뉴스 기준일은 뉴욕 시간으로 해당 날짜까지 기사를 검색한다는 뜻이에요. ‘오늘’은 기준일 마감 시각에 해당하는 한국 날짜를 가리켜요. 분석 설정에서 가격 관측 마감일도 조절할 수 있어요.</p>
 <h3>3. 최근 기사와 과거 사례를 구분하세요</h3><p>기준일을 포함해 최근 7일, 30일 또는 전체 기간을 선택해요. 최근 검색에서는 종목을 자세히 다루거나 기초자산과 밀접한 기사를 우선해요. 매수 순위 등에 코드만 등장하면 순위가 낮아질 수 있어요. 과거 유사 사례는 뉴스 범위 밖의 자료도 찾아요.</p>
 <p>기사 직전 종가부터 선택한 거래일 수만큼 지난 종가까지 비교해요. 뉴욕 16시 마감을 가정하며 조기 폐장이나 누락된 거래일을 보정하지 않아요.</p>
 <p>관련 기사가 한 날짜에 몰리면 상위 3건과 기준 기사를 유지하고 나머지는 뉴욕 기준 하루 2건까지 우선 보여줘요. 다른 날짜의 후보가 부족하면 같은 날 기사로 채워요. 관련도순으로 바꿔도 기준 기사와 계산값은 유지돼요.</p>
 <h3>4. 기준 기사를 직접 바꿔 보세요</h3><p>관련 기사에서 ‘기준으로 선택’을 누르면 그 기사 시점으로 차트와 과거 사례를 다시 계산해요. ‘자동 선택으로’로 되돌릴 수 있어요. 같은 날짜에 지수와 주요 수치가 일치하는 일부 보도는 묶어서 표시해요.</p>
 <h3>5. 과거 유사 사례를 확인하세요</h3><p>기준 기사보다 30일 이상 앞선 기사를 관련도순으로 살펴봐요. 기준 기사가 나올 때까지 가격 관측이 끝난 구간 중 수익률 계산 기간이 겹치지 않는 구간을 최대 30개 골라요. 한 구간의 마지막 종가가 다음 구간의 시작 종가가 될 수 있어요.</p>
 <p>선택한 구간을 최신순으로 정렬해요. 날짜를 누르면 해당 기간의 수익률과 근거 기사를 볼 수 있어요. 같은 구간의 보도가 여러 건이어도 통계에서는 한 번만 세요.</p>
 <p>과거 사례는 기사에 등장한 표현을 바탕으로 찾아요. 종목 코드만 검색하면 서로 다른 주제의 기사가 섞일 수 있어요. 가격 구간이 겹치지 않아도 여러 기사가 한 사건을 다룰 수 있어요.</p>
 <p>금리 기사에서는 인하·인상·동결을 구분하고, 시장의 기대와 기대 후퇴, 실제 결정, 긴급 결정을 나눠요. 같은 중앙은행 분류와 같은 유형의 사례끼리만 비교해요. 중앙은행을 확인하지 못한 기사는 미확인 기사끼리만 비교해요. 제목과 발췌문을 바탕으로 추정하므로 원문을 확인해 주세요.</p>
 <h3>6. 통계를 읽는 방법</h3><p>평균과 중앙값, 최저와 최고는 각 구간의 시작과 끝 종가로 계산한 수익률을 요약해요. SPY 대비 평균은 같은 두 날짜의 SPY 가격이 있는 구간에서 ETF 수익률과 SPY 수익률의 차이를 평균한 값이에요.</p>
 <p>구간이 10개 미만이거나, 5개 이상이면서 절반 이상이 같은 달에 시작하면 주의 문구를 표시해요. 이 기준은 표본의 한계를 알리는 참고 기준이에요. 관련도에 따라 고른 사례의 상승 비율을 미래의 상승 확률로 해석하기는 어려워요.</p>
 <h3>분석 방식</h3><p>${connected?'로컬 Python 분석을 선택하면 LangGraph로 검색해요.':'이 HTML은 브라우저에서 BM25로 검색해요. Python 분석은 저장소의 README를 참고하세요.'} BGE 정밀 분석에는 별도 모델이 필요해요.</p>
 <button class="primary" id="sample">최신 수록일로 QQQ 분석하기</button>`);
 $('sample').onclick=()=>{closeModal();reset()};
};
// Keep manual choices separate so a period in one question doesn't leak to the next.
const preferred={lookbackDays:7,horizon:3};
function setScope(n) {
 lookbackDays=n;
 $('scope').innerHTML=[7,30,0].map(i=>`<button type="button" class="${n===i?'selected':''}" aria-pressed="${n===i}" data-window="${i}">${i?'최근 '+i+'일':'전체'}</button>`).join('');
 $('scope').querySelectorAll('button').forEach(b=>b.onclick=()=>{preferred.lookbackDays=+b.dataset.window;setScope(preferred.lookbackDays);dirty()});
}
function setHorizon(n) {
 horizon=n;
 $('horizon').innerHTML=[1,3,5,10].map(i=>`<button type="button" class="${n===i?'selected':''}" aria-pressed="${i===n}" aria-label="${i}거래일" data-days="${i}">${i}일</button>`).join('');
 $('horizon').querySelectorAll('button').forEach(b=>b.onclick=()=>{preferred.horizon=+b.dataset.days;setHorizon(preferred.horizon);dirty()});
}
function setMode(next){
 mode=next;
 $('options').innerHTML=ico('settings')+(mode==='bge'?'정밀 분석 · 설정':mode==='graph'?'Python · 설정':'분석 설정');
}
$('cutoff').min=firstDay;
$('cutoff').max=lastNews;
$('options').onclick=()=>{
 modal('분석 설정',`<form id="settingsForm"><h3>분석 방식</h3>
 <label class="choice"><input type="radio" name="mode" value="fast" ${mode==='fast'?'checked':''}><span><b>빠른 분석</b><span class="mini">브라우저 안에서 키워드와 종가로 바로 계산해요.</span></span></label>
 ${connected?`<label class="choice"><input type="radio" name="mode" value="graph" ${mode==='graph'?'checked':''}><span><b>Python 분석 · LangGraph</b><span class="mini">기존 노트북의 BM25와 검색 순위 결합 방식을 사용해요.</span></span></label>`:''}
 <label class="choice"><input type="radio" name="mode" value="bge" ${mode==='bge'?'checked':''} ${connected?'':'disabled'}><span><b>정밀 분석 · BGE-M3</b><span class="mini">${connected?'질문과 기사를 다시 비교해 순위를 매겨요. 첫 분석에는 약 1~3분 걸릴 수 있어요.':'Python 서버와 로컬 모델이 필요해요.'}</span></span></label>
 <h3><label for="endDay">가격 관측 마감일</label></h3>
 <input class="wide" type="date" id="endDay" value="${priceDate}" min="${$('cutoff').value||firstDay}" max="${lastObservation}" required>
 <p class="mini">마지막으로 수록된 종가는 ${dot(lastDay)} 기준이에요. 이보다 늦은 날짜를 선택해도 이후 가격은 추정하지 않아요.</p>
 <button class="primary" type="submit">설정 적용</button></form>`);
 $('settingsForm').onsubmit=e=>{
  e.preventDefault();priceDate=$('endDay').value;setMode(new FormData(e.target).get('mode'));closeModal();dirty();
 };
};
$('suggest').insertAdjacentHTML('beforeend',options.map(([label],i)=>`<button data-example="${i}">${label}</button>`).join(''));
$('suggest').querySelectorAll('[data-example]').forEach((btn,i)=>btn.onclick=()=>setQuestion(options[i][1]));
function overrides(intent,p){
 return (intent.lookbackDays!==null && intent.lookbackDays!==p.lookbackDays) ||
        (intent.horizon!==null && intent.horizon!==p.horizon);
}
function searchParams(p){
 const intent=window.parseIntent(p.question);
 return overrides(intent,p)?{...p,question:intent.query}:p;
}
function previewIntent(edit=false){
 const question=$('query').value.trim(), line=$('intent');
 let intent,problem;
 try{if(question)intent=window.parseIntent(question)}catch(e){problem=e.message}
 if(edit){
  const days=intent?.lookbackDays??preferred.lookbackDays, n=intent?.horizon??preferred.horizon;
  if(lookbackDays!==days)setScope(days);
  if(horizon!==n)setHorizon(n);
 }
 line.className=problem?'error':'';
 line.hidden=!problem && (!intent || (intent.query===question && intent.lookbackDays===null && intent.horizon===null));
 if(problem){line.textContent=problem;return false}
 if(!line.hidden){
  const values={question,lookbackDays,horizon};
  line.textContent='검색어  '+intent.query+'  ·  뉴스 '+periodText(values)+'  ·  기사 이후 '+horizon+'거래일'+
    (overrides(intent,values)?'  ·  직접 선택한 기간 적용':'');
 }
 return true;
}
function editQuestion(){showMessage('');dirty(true)}
function setQuestion(s){$('query').value=s;editQuestion();$('search').requestSubmit()}
$('clear').onclick=()=>{$('query').value='';$('query').focus();editQuestion()};
$('query').oninput=editQuestion;
$('cutoff').oninput=()=>{
 if($('cutoff').value>priceDate && $('cutoff').value<=lastNews)priceDate=$('cutoff').value;
 dirty();
};
function dirty(edit=false){
 previewIntent(edit);
 $('query').setCustomValidity('');
 $('clear').hidden=!$('query').value;
 $('original').hidden=false;
 $('original').textContent='현재 표시된 결과 · '+current.params.question+' · '+dot(current.params.newsDate)+' 기준 · '+periodText(current.params)+' · '+current.params.horizon+'거래일';
}
function showMessage(txt,err=false){
 $('message').hidden=!txt;
 $('message').className=err?'error':'';
 $('message').innerHTML=(err?'':'<span class="spinner"></span>')+esc(txt);
}
function controls(params){
 $('query').value=params.question;$('clear').hidden=false;$('cutoff').value=params.newsDate;
 setScope(params.lookbackDays??0);setHorizon(params.horizon);priceDate=params.priceDate;setMode(connected?params.mode:'fast');
 $('query').setCustomValidity('');$('original').hidden=true;
 previewIntent();
}
function busy(value){
 $('search').querySelectorAll('input,button').forEach(el=>el.disabled=value);
 document.querySelectorAll('#suggest button, #guide, #home, #history, #coverage').forEach(el=>el.disabled=value);
 $('output').setAttribute('aria-busy',String(value));
}
$('search').onsubmit=async e=>{
 e.preventDefault();
 const params={question:$('query').value.trim(),newsDate:$('cutoff').value,priceDate,horizon,mode,lookbackDays};
 if(!params.question){$('query').setCustomValidity('질문이나 검색어를 입력해 주세요.');$('query').reportValidity();return}
 if(!previewIntent()){$('query').focus();return}
 const request=searchParams(params);
 if(params.newsDate>params.priceDate){showMessage('뉴스 기준일이 가격 관측 마감일보다 늦어요. 분석 설정에서 가격 마감일을 바꿔 주세요.',true);dirty();return}
 const id=++task;
 dirty();
 busy(true);
 showMessage(mode==='bge'?'PC에서 BGE 모델로 기사 순위를 매기고 있어요. 처음에는 1~3분 정도 걸릴 수 있어요.':'저장된 기사와 종가를 비교하고 있어요.');
 try{
  let result;
  // Yield once so the UI can update without a fixed delay on cache hits.
  await new Promise(r=>setTimeout(r,0));
  if(connected && mode!=='fast'){
   const response=await fetch('/api/analyze',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({...request,version:data.version,mode:mode==='graph'?'fast':'bge'})});
   const payload=await response.json();
   if(!response.ok)throw Error(payload.error||'분석을 완료하지 못했어요.');
   result={...payload,mode};
  }else result=window.searchArchive(data,request);
  if(id!==task)return;
  present({params,result});
  const key=JSON.stringify(params);
  recent=[current,...recent.filter(view=>JSON.stringify(view.params)!==key)].slice(0,12);
  showMessage('');
 }catch(err){
  dirty();showMessage(connected&&err instanceof TypeError?'PC 분석 서버와 연결이 끊겼어요. Python 서버를 다시 시작해 주세요.':err.message||'분석 중 문제가 생겼어요.',true)
 }finally{if(id===task)busy(false)}
};
$('history').onclick=()=>{
 const serverNote=connected?'<p>Python·BGE 결과는 이 PC의 실행 중인 서버에서 여러 탭이 함께 사용해요. 기록을 지우면 서버에 임시 저장한 결과도 삭제해요.</p>':'';
 modal('분석 기록','<p>이 탭에서 실행한 최근 12개 조건을 보관해요. 같은 조건은 결과를 다시 사용해요. 새로고침하거나 탭을 닫으면 탭 기록이 지워져요.</p>'+serverNote+
 (recent.length?recent.map(({params:p,result:r},i)=>`<button class="record" data-record="${i}"><b>${esc(p.question)}</b><span class="mini">${dot(p.newsDate)} 기준 · ${periodText(p)} · ${p.horizon}거래일 · ${r.mode==='bge'?'정밀':r.mode==='graph'?'Python':'빠른'} 분석</span></button>`).join(''):'<p>아직 분석 기록이 없어요.</p>')+
 (recent.length||connected?'<div class="actions"><button id="forget" class="nav">기록 지우기</button></div>':''));
 if($('forget'))$('forget').onclick=async e=>{
  const button=e.currentTarget;
  recent=[];
  window.clearArchiveSearch(data);
  if(!connected){closeModal();return}
  button.disabled=true;
  $('modalBody').querySelectorAll('[data-record]').forEach(b=>b.remove());
  try{
   const response=await fetch('/api/clear-cache',{method:'POST',headers:{'Content-Type':'application/json'},body:'{}'});
   if(!response.ok||!(await response.json()).cleared)throw Error();
   if(button.isConnected)closeModal();
  }catch{
   if(button.isConnected){
    button.disabled=false;
    button.textContent='서버 기록 삭제 다시 시도';
    if(!$('clearError'))button.parentElement.insertAdjacentHTML('beforebegin','<p id="clearError" role="alert">탭 기록은 지웠지만 서버 기록 삭제를 확인하지 못했어요. 다시 시도하거나 서버를 종료해 주세요.</p>');
   }
  }
 };
 document.querySelectorAll('[data-record]').forEach(b=>b.onclick=()=>{closeModal();present(recent[+b.dataset.record]);showMessage('')});
};

function plotGraph(){
 const el=$('plot'); if(!el)return;
 const stock=current.result.stocks[selection];
 const series=data.prices[stock.ticker].filter(row=>row[0]<=(stock.end_date||current.params.priceDate)).slice(-span);
 const W=el.clientWidth,H=el.clientHeight;
 if(!W||series.length<2)return;
 const left=6,y0=37,right=W-57,bottom=H-25;
 const low=Math.min(...series.map(p=>p[1])),high=Math.max(...series.map(p=>p[1]));
 const gap=Math.max((high-low)*.1,high*.0002),lo=low-gap,hi=high+gap;
 const x=i=>left+i*(right-left)/(series.length-1);
 const y=v=>bottom-(v-lo)/(hi-lo)*(bottom-y0);
 const start=series.findIndex(p=>p[0]===stock.start_date), sx=isComplete(stock)?x(Math.max(start,0)):right;
 const point=i=>x(i).toFixed(2)+','+y(series[i][1]).toFixed(2);
 const path='M'+series.map((_,i)=>point(i)).join(' L');
 let svg=`<svg viewBox="0 0 ${W} ${H}" aria-hidden="true"><defs><linearGradient id="area" x2="0%" y2="100%"><stop stop-color="#13af85" stop-opacity=".23"/><stop offset="100%" stop-color="#13af85" stop-opacity=".02"/></linearGradient></defs>`;
 for(let i=0;i<4;i++){
  const value=lo+(hi-lo)*i/3;
  svg+=`<path d="M${left} ${y(value)}H${right}" fill="none" stroke="#e2e9eb" stroke-dasharray="3 3"/><text x="${W-1}" y="${y(value)+4}" font-size="11.5" text-anchor="end" fill="#718191">$${value.toFixed(high-low<4?2:1)}</text>`;
 }
 const ticks=Math.min(series.length,W<480?4:6);
 for(let i=0;i<ticks;i++){
  const at=Math.round(i*(series.length-1)/(ticks-1));
  svg+=`<text x="${x(at)}" y="${H-3}" fill="#718191" text-anchor="${i?'middle':'start'}" font-size="11.5">${short(series[at][0])}</text>`;
 }
 svg+=`<rect x="${sx}" width="${right-sx}" y="${y0-6}" height="${bottom-y0+6}" fill="#e3f6ee"/>
 <path d="${path} L${right},${bottom} H${left} Z" fill="url(#area)"/>
 <path d="${path}" fill="none" stroke="#008767" stroke-linejoin="round" stroke-linecap="round" stroke-width="2.45"/>`;
 if(start>=0){
  const tx=Math.min(Math.max(sx-52,0),W-105);
  svg+=`<path d="M${sx} 25V${bottom}" stroke="#168b73" stroke-width="1.25" stroke-dasharray="4 3"/>
  <rect x="${tx}" y="1" width="104" height="23" rx="6" fill="#e0f4ec"/><text x="${tx+52}" y="17" font-size="11.5" font-weight="600" text-anchor="middle" fill="#006956">직전 종가 ${short(stock.start_date)}</text>
  <circle cx="${sx}" cy="${y(series[start][1])}" r="4.2" fill="white" stroke="#007962" stroke-width="2.4"/>`;
 }
 svg+=`<circle cx="${right}" cy="${y(series.at(-1)[1])}" r="5.3" fill="#008767" stroke="white" stroke-width="2"/>
 <g id="marker" visibility="hidden"><path d="M0 ${y0}V${bottom}" stroke="#486379" stroke-dasharray="2 2"/><circle r="4.2" fill="#172a39" stroke="white" stroke-width="1.5"/></g></svg><div class="tip" id="tip" hidden></div>`;
 el.innerHTML=svg;
 let cursor=series.length-1;
 function show(i){
  cursor=Math.min(Math.max(0,i),series.length-1);
  const mark=$('marker'),tip=$('tip'),row=series[cursor];
  mark.setAttribute('transform','translate('+x(cursor)+' 0)');mark.lastChild.setAttribute('cy',y(row[1]));
  mark.setAttribute('visibility','visible');
  tip.hidden=false;tip.textContent=dot(row[0])+' · $'+money(row[1]);
  tip.style.left=Math.max(0,Math.min(W-tip.offsetWidth,x(cursor)-tip.offsetWidth/2))+'px';
  tip.style.top=Math.max(0,y(row[1])-53)+'px';
 }
 el.onpointermove=e=>show(Math.round((e.clientX-el.getBoundingClientRect().left-left)*(series.length-1)/(right-left)));
 el.onpointerleave=el.onblur=()=>{$('marker').setAttribute('visibility','hidden');$('tip').hidden=true};
 el.onkeydown=e=>{if(e.key==='ArrowLeft'||e.key==='ArrowRight'){e.preventDefault();show(cursor+(e.key==='ArrowLeft'?-1:1))}};
}
let watcher;
const isComplete=s=>s.status==='complete' && Number.isFinite(s.pct_change);
const periods=[[11,'2주'],[22,'1개월'],[65,'3개월']];
function movementText(stock,days){
 if(!isComplete(stock))return '';
 const diff=Math.abs(stock.end_price-stock.start_price);
 const dir=stock.pct_change>0?'상승':stock.pct_change<0?'하락':'보합';
 const brief=stock.pct_change===0?'이전과 같은 가격으로 마감했어요.':`주당 ${money(diff)}달러(${money(Math.abs(stock.pct_change))}%) ${dir}했어요.`;
 return `${stock.ticker} 가격은 기준 기사 발표 후 ${days}거래일 동안 ${brief}`;
}
function benchmark(stock){
 const value=window.etfInsights.compareSpy(data.prices,stock);
 return value?spyComparison(value.spyPct,value.excessPp):'';
}
function spyComparison(spyPct,excessPp){
 return `<div class="benchmark"><span>같은 기간 SPY <b>${pct(spyPct)}</b></span>
  <span>SPY 대비 <b class="${tone(excessPp)}">${pct(excessPp)}p</b></span></div>`;
}
function pastBenchmark(ticker,row){
 if(ticker==='SPY')return '';
 if(!Number.isFinite(row.spy_pct)||!Number.isFinite(row.excess_pp))
  return '<p class="mini">같은 기간의 SPY 가격 자료가 부족해요.</p>';
 return spyComparison(row.spy_pct,row.excess_pp);
}
function historyStats(stock,days){
 const stats=stock.historical_stats||window.historyStats.summarize(stock.historical_evidence||[]);
 if(!stats.n)return '';
 const directions=[['up','상승'],['flat','보합'],['down','하락']];
 const counts=directions.map(([key,label])=>`<span>${label} <b>${stats[key]}개</b> <small>(${Number(stats[key+'_pct'].toFixed(1))}%)</small></span>`);
 const bar=stats.small_sample?'':`<div class="directionBar" aria-hidden="true">${directions.map(([key])=>
  `<span class="${key}" style="width:${Number(stats[key+'_pct'])}%"></span>`).join('')}</div>`;
 const metrics=[['평균',stats.mean_pct],['중앙값',stats.median_pct],['최저',stats.min_pct],['최고',stats.max_pct]];
 const spy=stock.ticker==='SPY'?'':`<div class="spyAverage"><dt>SPY 대비 평균 <small>${stats.spy_n}개 구간</small></dt>
  <dd class="${tone(stats.mean_excess_pp)}">${stats.spy_n?pct(stats.mean_excess_pp)+'p':'자료 부족'}</dd></div>`;
 return `<section class="card historyStats">
  <div class="statsTitle"><h3>과거 유사 사례 통계</h3><span class="historyCount">유효 구간 ${stats.n}개</span>
   <span class="mini">기사 후 ${days}거래일 수익률 · 중복 기간 제외</span></div>
  <div class="statsBody"><div class="directions">${bar}<div class="directionCounts">${counts.join(' ')}</div></div>
   <dl class="returns">${metrics.map(([label,v])=>`<div><dt>${label}</dt><dd class="${tone(v)}">${pct(v)}</dd></div>`).join('')}${spy}</dl>
  </div>
  ${stats.small_sample?'<p class="sampleNote smallSample"><b>표본 부족</b> 구간이 10개 미만이라 한두 사례만으로도 평균과 비율이 크게 달라질 수 있어요.</p>':''}
  ${stats.concentrated?`<p class="sampleNote concentrated"><b>시기 편중</b> ${stats.n}개 중 ${stats.peak_n}개가 ${esc(stats.peak_month.slice(0,4))}년 ${Number(stats.peak_month.slice(5))}월에 시작해 당시 시장 상황의 영향을 크게 받을 수 있어요.</p>`:''}
  <p class="mini sampleLimit">기사의 관련 표현으로 고른 최대 30개 구간이에요. 종목만 검색하면 여러 주제가 섞일 수 있어요. 과거 상승 비율로 향후 상승 확률을 예측할 수 없어요.</p>
 </section>`;
}
function historyList(stock){
 const rows=stock.historical_evidence||[];
 const toggle=rows.length>3?`<button id="historyToggle" aria-expanded="false" aria-controls="historyList">전체 ${rows.length}개 보기</button>`:
  `<span class="tiny">${rows.length}개 구간</span>`;
 return `<div class="compare"><h3>${ico('clock')}과거 유사 사례${toggle}</h3>
  <div id="historyList">${rows.length?rows.map((v,i)=>{
   const end=v.start_date.slice(0,4)===v.end_date.slice(0,4)?short(v.end_date):dot(v.end_date);
   return `<button class="historyrow" data-comparison="${i}"><span>${dot(v.start_date)} – ${end}</span><b class="${tone(v.pct_change)}">${pct(v.pct_change)}</b>${ico('chevron')}</button>`;
  }).join(''):`<p class="mini">${emptyHistory(stock.event_class)}</p>`}</div></div>`;
}
function matchLabel(ticker,hit){
 if(!hit || !ticker)return '';
 if(window.directTickers(hit.title||'').includes(ticker))return '제목에 코드 언급';
 if(window.directTickers(hit.text||hit.summary||'').includes(ticker))return '발췌문에 코드 언급';
 return '관련 키워드';
}
function rateLabel(event){
 if(!event)return '';
 const {bank,action,kind}=event;
 const institution={fed:'미 연준',bok:'한국은행',ecb:'유럽중앙은행',boj:'일본은행',other:'기타·복수 기관',unknown:'중앙은행 미확인'}[bank];
 const move={cut:'인하',hike:'인상',hold:'동결'}[action];
 const stage={expected:'기대',decision:'결정',emergency:'긴급 결정',reversal:'기대 후퇴',unclear:'맥락 불분명'}[kind];
 if(!institution||!move||!stage)return '';
 const label=kind==='emergency'?`긴급 금리 ${move} 결정`:`금리 ${move} ${stage}`;
 return esc(`${institution} · ${label}`);
}
function rateContext(event){
 const label=rateLabel(event);
 return label?`<div class="rateClass"><small>기사 분류</small> <strong>${label}</strong></div>`:'';
}
function emptyHistory(event){
 if(!event)return '가격 비교가 가능한 과거 사례가 없어요.';
 if(event.kind==='unclear')return '제목과 발췌문만으로는 금리 관련 맥락이 불분명해 과거 사례 비교를 생략했어요.';
 if(event.bank==='other')return '여러 기관이 언급됐거나 개별 분류를 지원하지 않는 기관이라 과거 비교를 생략했어요.';
 if(event.bank==='unknown')return '중앙은행이 확인되지 않은 기사 중 같은 유형으로 가격을 비교할 수 있는 과거 사례가 없어요.';
 return '같은 중앙은행의 같은 유형 기사 중 가격을 비교할 수 있는 과거 사례가 없어요.';
}
function rationale(stock){
 const ev=stock.event_sources[0], ticker=stock.ticker;
 const headline=window.articleTickers(ev.title||'').includes(ticker);
 const hit=(current.result.relatedPool||current.result.hits).find(h=>sameSource(h,ev));
 const keywords=window.matchedTopics(current.params.question,hit?.text||ev.summary||ev.title||'');
 const tier=window.relevanceTier(ticker,ev.title||'',hit?.text||ev.summary||ev.title||'');
 const explanation=[
  '제목에서 종목 코드를 확인해 우선했어요.',
  '발췌문에 나온 종목 정보나 제목의 주요 지수·업종·자산 표현을 근거로 골랐어요.',
  '기사의 주제나 시장 동향이 이 종목과 관련돼 있어요.',
  '직접적인 근거가 적어 발췌문이나 종목 언급을 참고했어요. 기사의 중심 주제가 다를 수 있어요.',
  '관련성이 낮을 수 있어요. 다른 시장이나 상품에 관한 기사인지 원문을 확인해 주세요.'
 ][tier];
 const rule=stock.manual?'목록에서 직접 고른 기사예요.':
  current.params.lookbackDays?explanation+' 상위 12건에서 종목과 질문에 맞는 정도가 같으면 최신 기사를 골라요.':
  '관련도 상위 12건 중 종목과 연결되는 표현이 제목에 있는 최신 기사를 우선해요. 제목에 없으면 발췌문까지 찾아요.';
 const evidence=matchLabel(ticker,hit||ev)==='관련 키워드'?
  `${headline?'제목':'발췌문'}의 주제와 연결했어요. 이 기사에 ${esc(ticker)} 코드는 확인되지 않아요.`:
  `기사에서 ${esc(ticker)} 코드를 확인했어요.`;
 const showEvidence=stock.manual||!current.params.lookbackDays||tier!==0;
 const context=stock.event_class?' 금리 유형은 제목과 발췌문에서 추정했어요. 향후 금리나 수익률을 예측하지 않아요.':'';
 return `${rule}${showEvidence?' '+evidence:''}${keywords.length?' 일치한 검색어는 '+esc(keywords.join(', '))+' 등이에요.':''} 발표 시각은 뉴욕 기준 ${esc(ny(stock.event_at))}이에요.${context}`;
}
function sameSource(hit,event){
 return !!event && (hit.url ? hit.url===event.url :
    hit.title===event.title && Date.parse(hit.date)===Date.parse(event.date));
}
function drawStock(){
 if(watcher)watcher.disconnect();
 const {result,params}=current, stock=result.stocks[selection], tabs=$('tickers');
 tabs.innerHTML=result.stocks.length>1?result.stocks.map((s,i)=>`<button data-stock="${i}" aria-pressed="${i===selection}" class="${i===selection?'selected':''}">${esc(s.ticker)} ${isComplete(s)?pct(s.pct_change):'자료 부족'}</button>`).join(''):'';
 tabs.querySelectorAll('button').forEach(b=>b.onclick=()=>{selection=Number(b.dataset.stock);drawStock();sourceList(expandedSources)});
 if(!stock){
  $('insight').hidden=true;
  if(result.reason==='no_recent_match'){
   const today=/오늘|금일/.test(params.question);
   $('result').innerHTML=`<div class="card empty"><h3>${periodText(params)} 범위에서 일치하는 기사를 찾지 못했어요</h3><p>${dot(params.newsDate)} 기준으로 ‘${esc(params.question)}’에 맞는 뉴스가 없어요. ${today?'다른 날짜를 포함하려면 검색어에서 오늘 또는 금일을 빼 주세요.':'기준일을 유지한 채 검색 기간을 넓힐 수 있어요.'}</p>${today?'':`<button id="widen" class="nav outline">전체 기간에서 다시 찾기</button>`}</div>`;
   if($('widen'))$('widen').onclick=()=>{controls({...params,lookbackDays:0});$('search').requestSubmit()};
   return;
  }
  const missing=result.reason==='no_topic_match';
  const heading=missing?'질문에 맞는 근거가 부족해요':result.hits.length?'연결되는 ETF가 없어요':'조건에 맞는 기사가 없어요';
  const hint=missing?`수록된 기사 제목과 발췌문에서 ‘${esc(params.question)}’에 맞는 내용을 찾지 못해 가격 변동률을 계산하지 않았어요. 기간이나 주제를 바꿔 보세요.`:'키워드를 짧게 줄이거나, QQQ처럼 종목 코드를 넣어 보세요. ‘오늘’을 빼면 선택한 기준일까지의 모든 기사를 검색해요.';
  $('result').innerHTML=`<div class="card empty"><h3>${heading}</h3><p>${hint}</p><button id="pick" class="nav outline">분석 가능한 종목 보기</button></div>`;
  $('pick').onclick=()=>$('coverage').click();return;
 }
 const ok=isComplete(stock), days=params.horizon, event=stock.event_sources[0];
 $('insight').textContent=movementText(stock,days);
 $('insight').hidden=!ok;
 const hist=stock.historical_evidence || [];
 const company=data.profiles[stock.ticker]||stock.ticker;
 const caption=ok?`${days}거래일 변동률`:'';
 const ranges=periods.map(([n,label])=>`<button data-span="${n}" class="${n===span?'selected':''}" aria-pressed="${n===span}">${label}</button>`).join('');
 const title=`<div class="row stock"><div class="stockmark">${esc(stock.ticker[0])}</div>
 <div class="stockinfo"><h3>${esc(stock.ticker)}</h3><span class="company" title="${esc(company)}">${esc(company)}</span></div></div>`;
 const observed=data.prices[stock.ticker].filter(p=>p[0]<=params.priceDate);
 const last=observed.at(-1), hasChart=ok || observed.length>1;
 const value=ok?`<strong class="${tone(stock.pct_change)}">${pct(stock.pct_change)}</strong><span>${caption}</span>`:
  last?`<strong>$${money(last[1])}</strong><span>${dot(last[0])} 수정 종가</span>`:'';
 const chart=`<div class="movement">${value}${hasChart?`<div class="ranges" role="group" aria-label="차트 표시 범위">${ranges}</div>`:''}</div>`+
  (hasChart?`<div class="plot" id="plot" tabindex="0" role="img" aria-label="${esc(stock.ticker)} 수정 종가 추이. 좌우 방향키로 종가 확인"></div>`:'');
 const graph=chart+(ok?`<div class="prices"><div><span>기사 직전 종가<time>${dot(stock.start_date)}</time></span><b>$${money(stock.start_price)}</b></div>${ico('arrow')}
 <div><span>${days}거래일 후 종가<time>${dot(stock.end_date)}</time></span><b>$${money(stock.end_price)}</b></div></div>${benchmark(stock)}`:
 `<div class="pending"><div><b>${days}거래일 변동률 관측 대기</b><p>${stock.status==='awaiting_observations'?'기사 발표 후 종가가 '+(stock.available_post_event_closes||0)+'개 확인됐어요. '+days+'개가 모이면 비교할 수 있어요.':'기사 직전 종가를 확인할 수 없어요.'}</p></div><button class="nav outline" id="earlier">기준일 변경</button></div>`);
 $('result').innerHTML=`<section class="card chart">${title}${graph}</section>
 <aside class="card details"><h3>${ico('news')}기준 기사<span class="tiny">${ny(stock.event_at).slice(11)} · 뉴욕</span></h3>
 <div class="evidence">${matchLabel(stock.ticker,(result.relatedPool||result.hits).find(h=>sameSource(h,event))||event)} · ${periodText(params)}</div>
 ${rateContext(stock.event_class)}${article(event)}
 <div class="why"><details><summary>${stock.manual?'직접 선택한 기사':'이 기사를 선택한 이유'}</summary><p>${rationale(stock)}</p></details>
 ${stock.manual?'<button class="pickArticle" id="restoreArticle">자동 선택으로</button>':''}</div>
 ${historyList(stock)}</aside>${historyStats(stock,days)}`;
 const toggle=$('historyToggle');
 if(toggle)toggle.onclick=()=>{
  const expanded=$('historyList').classList.toggle('expanded');
  $('historyList').scrollTop=0;
  toggle.setAttribute('aria-expanded',String(expanded));
  toggle.textContent=expanded?'최근 3개만 보기':`전체 ${hist.length}개 보기`;
 };
 if($('restoreArticle'))$('restoreArticle').onclick=()=>changeEvent(null);
 if(hasChart){
  plotGraph();
  watcher=new ResizeObserver(plotGraph);watcher.observe($('plot'));
  document.querySelectorAll('[data-span]').forEach(b=>b.onclick=()=>{
   span=Number(b.dataset.span);
   document.querySelectorAll('[data-span]').forEach(v=>{const on=+v.dataset.span===span;v.classList.toggle('selected',on);v.setAttribute('aria-pressed',String(on))});plotGraph()
  });
 }
 if(!ok)$('earlier').onclick=()=>{$('cutoff').focus();$('cutoff').showPicker?.()};
 document.querySelectorAll('[data-comparison]').forEach(b=>b.onclick=()=>{
  const row=hist[Number(b.dataset.comparison)];
  modal(stock.ticker+' 과거 유사 사례',`<p>${dot(row.start_date)} – ${dot(row.end_date)} · ${days}거래일 <b class="${tone(row.pct_change)}">${pct(row.pct_change)}</b></p>${pastBenchmark(stock.ticker,row)}${rateContext(row.event_class)}${row.sources.map(article).join('')}`)
 });
}
function changeEvent(hit){
 if($('output').getAttribute('aria-busy')==='true')return;
 const {result,params,automatic}=current;
 let next=automatic[selection];
 if(hit){
  const stock=window.repriceArticle(data,searchParams(params),hit,next.ticker);
  if(!stock){showMessage('선택한 종목과 이 기사를 연결할 수 없어요.',true);return}
  next={...stock,manual:true};
 }
 result.stocks[selection]=next;
 showMessage('');
 drawStock();
 sourceList(expandedSources);
 $('result').scrollIntoView({block:'start'});
}
function displayHits(){
 return useSpread?current.spread:current.result.hits;
}
function sourceList(expand=false){
 expandedSources=expand;
 const root=$('sources'),r=current.result,hits=displayHits();
 root.hidden=!r.hits.length;
 const stock=r.stocks[selection], events=window.etfInsights.groupStories(hits);
 const groups=grouped?events:hits.map(hit=>[hit]);
 function item(h){
  const i=hits.indexOf(h);
  const active=sameSource(h,stock?.event_sources[0]);
  const canPick=stock && (h.tickers||window.articleTickers(h.title+'\n'+h.text)).includes(stock.ticker);
  const choice=active?'<span class="currentArticle">기준 기사</span>':canPick?
   `<button class="pickArticle" data-hit="${i}" aria-label="${esc(h.title)} 기준으로 선택">기준으로 선택</button>`:'';
  return `<div class="source"><span class="index">${String(i+1).padStart(2,'0')}</span>
   <div class="sourceName">${titleLink(h)}<span class="mini">${dot(ny(h.date))} · ${esc(domain(h.url))}${canPick?' · '+matchLabel(stock.ticker,h):''}</span></div>${choice}</div>`;
 }
 function story(group){
  if(group.length===1)return item(group[0]);
  const active=group.find(h=>sameSource(h,stock?.event_sources[0]));
  const main=active||group[0];
  return item(main)+`<details class="related"><summary>같은 이슈의 다른 보도 ${group.length-1}건</summary>${group.filter(h=>h!==main).map(item).join('')}</details>`;
 }
 const toggle=events.length<r.hits.length?`<button class="nav" id="groupToggle" aria-pressed="${grouped}">${grouped?'묶음 풀기':'이슈별 묶기'}</button>`:'';
 const changed=current.spread!==r.hits;
 const order=changed?`<button class="nav" id="spreadToggle" title="목록만 바뀌고 기준 기사와 차트는 유지돼요">${useSpread?'관련도순 보기':'날짜 분산 보기'}</button>`:'';
 const dayCount=new Set(hits.map(h=>nyDay(h.date))).size;
 root.innerHTML=`<div class="row"><h3>${ico('file')}관련 기사 <span>${hits.length}</span></h3>${order}${toggle}<span class="mini">검색 후보 ${r.count}건 · ${dayCount}일치 · ${changed&&useSpread?'날짜 분산':'관련도순'}</span></div>`+
 groups.slice(0,expand?undefined:4).map(story).join('')+
 (groups.length>4?`<button class="more" id="more">${expand?'접기':'더 보기 · '+(groups.length-4)+(groups.length===r.hits.length?'건':'개 이슈')} ${ico('down')}</button>`:'');
 root.querySelectorAll('[data-hit]').forEach(button=>button.onclick=()=>changeEvent(hits[Number(button.dataset.hit)]));
 if($('spreadToggle'))$('spreadToggle').onclick=()=>{useSpread=!useSpread;sourceList(expand)};
 if($('groupToggle'))$('groupToggle').onclick=()=>{grouped=!grouped;sourceList(expand)};
 if($('more'))$('more').onclick=()=>sourceList(!expand);
}
function present(view){
 current={...view,automatic:view.automatic||view.result.stocks,
  result:{...view.result,stocks:[...view.result.stocks]}};
 current.spread=window.etfInsights.spreadDates({...current.result,stocks:current.automatic});
 span=22;selection=0;controls(view.params);
 $('badge').textContent=view.example?'저장 예시 · BGE-M3':(view.result.mode==='bge'?'BGE-M3 정밀 분석':view.result.mode==='graph'?'Python · LangGraph':'빠른 분석 · BM25');
 $('download').hidden=!view.result.hits.length;
 drawStock();sourceList();
}
function reset(){
 preferred.lookbackDays=7;preferred.horizon=3;
 showMessage('');
 const params={question:'QQQ',horizon:3,newsDate:lastNews,priceDate:lastObservation,mode:'fast',lookbackDays:7};
 present({params,result:window.searchArchive(data,params)});
}
$('home').onclick=reset;

function exportReport(){
 const {params:p,result:r}=current;
 const query=window.parseIntent(p.question).query;
 const hits=displayHits();
 const boxes=r.stocks.map(s=>{
  const rows=s.historical_evidence.map(h=>`<li>${dot(h.start_date)} ~ ${dot(h.end_date)} <b>${pct(h.pct_change)}</b>${pastBenchmark(s.ticker,h)}${rateContext(h.event_class)}${h.sources.map(titleLink).join(' / ')}</li>`);
  return `<article><h2>${esc(s.ticker)} · ${esc(data.profiles[s.ticker])}</h2>
  ${isComplete(s)?`<h3 class="${tone(s.pct_change)}">${p.horizon}거래일 ${pct(s.pct_change)}</h3><p>${dot(s.start_date)} $${money(s.start_price)} → ${dot(s.end_date)} $${money(s.end_price)}</p>`:'<p>관측 가능한 종가가 부족합니다.</p>'}
  ${benchmark(s)}
  <h4>기준 기사</h4>${rateContext(s.event_class)}${s.event_sources.map(article).join('')}<p>${rationale(s)}</p><p>${esc(movementText(s,p.horizon))}</p>
  ${historyStats(s,p.horizon)}
  <h4>과거 유사 사례 · ${rows.length}개 구간</h4>${rows.length?'<ol>'+rows.join('')+'</ol>':emptyHistory(s.event_class)}</article>`;
 }).join('');
 const doc=`<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>ETF Lens · ${esc(p.question)}</title>
 <style>body{font:16px/1.7 system-ui,"Malgun Gothic",sans-serif;color:#142438;max-width:830px;margin:40px auto;padding:0 22px;word-break:keep-all;overflow-wrap:anywhere}
 h1,h2{line-height:1.35;letter-spacing:-.03em}a,header{color:#007562}a svg{width:14px;vertical-align:middle}article{border-block-start:1px solid #d4dde0;margin:24px 0}h3{font-size:25px;margin-bottom:0}.down{color:#2468cb}.up{color:#c33d49}.mini,small{font-size:13px;color:#526174}li{padding:5px 0}h4{margin-bottom:5px}.bodytext{font-size:14px;margin-top:7px}li,.article{break-inside:avoid}.benchmark,.returns,.directionCounts,.statsTitle{display:flex;flex-wrap:wrap;align-items:baseline;gap:8px 22px}
 .historyStats{border-block:1px solid #d4dde0;padding:17px 0;break-inside:avoid}.statsTitle h3{font-size:18px;margin:0}.historyCount{color:#007562;font-weight:bold}.directionCounts{margin-top:10px}.returns dd{margin:0;font-weight:bold}.returns dt,li .benchmark{font-size:14px}.sampleNote{font-size:14px;color:#86450f;margin:6px 0}.sampleLimit{margin-bottom:0}</style></head>
 <body><header><b>ETF Lens</b> · ${synthetic?'합성 데이터 데모 · 架空のニュースと価格 · ':''}${esc($('badge').textContent)}</header><h1>${esc(p.question)}</h1><p>뉴스 기준일 ${dot(p.newsDate)} · ${periodText(p)} · 가격 관측 마감일 ${dot(p.priceDate)} · ${p.horizon}거래일</p>
 ${query===p.question?'':'<p>적용한 검색어 · '+esc(query)+'</p>'}
 ${boxes||'<p>연결되는 ETF가 없습니다.</p>'}
 <h2>검색 기사 ${hits.length}건 · ${hits===r.hits?'관련도순':'날짜 분산'}</h2><ol>${hits.map(h=>`<li>${titleLink(h)} <small>${dot(ny(h.date))}</small></li>`).join('')}</ol>
 <p><small>과거 구간은 기준 기사보다 30일 이상 앞선 기사 중 수익률 계산 기간이 겹치지 않는 구간을 골랐습니다. SPY 대비 평균은 같은 두 날짜의 SPY 자료가 있는 구간에서 수익률 차이를 평균한 값입니다. 구간이 10개 미만이면 표본 부족을, 5개 이상이면서 절반 이상이 같은 달에 시작하면 시기 편중을 표시합니다.</small></p>
 <p><small>미국 뉴욕 정규장 16시를 기준으로 수정 종가를 비교했습니다. 시간과 날짜는 뉴욕 기준입니다. 조기 폐장과 누락 거래일은 보정하지 않습니다. 기사와 가격 변동의 인과관계는 검증하지 않았습니다.</small></p></body></html>`;
 const url=URL.createObjectURL(new Blob([doc],{type:'text/html;charset=utf-8'}));
 const a=document.createElement('a');a.href=url;
 a.download='ETF-Lens_'+(r.stocks[0]?.ticker||'news')+'_'+p.newsDate+'_'+p.horizon+'d.html';
 document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),30000);
}
$('download').onclick=()=>{
 modal('보고서 저장',`<p>${esc(current.params.question)}</p>
 <button class="wide" id="savePage">${ico('download')} 전체 종목 보고서 저장 (.html)</button>
 <button class="wide" id="printPage">${ico('chart')} 화면의 차트 인쇄 또는 PDF 저장</button>
 <p class="mini">HTML 보고서에는 이번 분석 결과와 기사 링크만 들어가요. PDF는 인쇄 화면에서 ‘PDF로 저장’을 선택하세요.</p>`);
 $('savePage').onclick=()=>{exportReport();closeModal()};
 $('printPage').onclick=()=>{closeModal();sourceList(true);document.querySelectorAll('.related').forEach(el=>el.open=true);window.print()};
};
reset();
})();
