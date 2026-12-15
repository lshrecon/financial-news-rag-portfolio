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
const options=[['QQQ 전후 · 5거래일','최근 한 달 QQQ 뉴스 전후 5거래일 수익률은?'],['QQQ · SPY 비교','최근 한 달 QQQ와 SPY를 비교해 줘'],['ARKK · 초과수익률','최근 한 달 ARKK 뉴스 전후 3거래일 초과수익률은?'],['GLD · 같은 유형','최근 7일 GLD 뉴스 이후 3거래일 초과수익률 분포'],['XLF · 과거 분포','최근 한 달 XLF 뉴스 이후 10거래일 초과수익률 분포'],['금리 인하 · QQQ','금리 인하 나스닥 QQQ ETF'],['국제 유가 · XLE','원유 국제 유가 XLE'],['금값 · GLD','금값 상승 GLD'],['반도체 · XLK','반도체 기술주 XLK']];
let selection=0, horizon=3, span=0, compareSpyView=false, priceDate=lastDay, mode='fast', task=0, lookbackDays=7;
const periodText=p=>/오늘|금일/.test(p.question)?'오늘 · 한국 시간':p.lookbackDays?'최근 '+p.lookbackDays+'일':'전체 기간';
let current = { example:true };
let recent=[], expandedSources=false, grouped=true, useSpread=true;
// A newly fetched article may not have any subsequent closes yet.
const lastObservation=lastDay>lastNews?lastDay:lastNews;
const {sameSource,mention}=window.etfEvidence;
const sourceOf=h=>window.etfEvidence.sourceInfo(data,h);
function titleLink(h){
 const {href}=sourceOf(h), title=esc(h.title||'제목 미확인');
 return href? `<a class="link" rel="noopener noreferrer" target="_blank" href="${esc(href)}">${title}${ico('external')}</a>`:`<span class="title">${title}</span>`;
}
function sourceLabel(h){
 if(synthetic)return '합성 데이터';
 const {host,kind,secondary,savedPortal,href}=sourceOf(h);
 const label={original:'원문',portal:'네이버 링크만 있음',saved:'저장 링크만 있음',missing:'주소 없음'}[kind];
 const other=secondary?` · <a class="alternate" rel="noopener noreferrer" target="_blank" href="${esc(secondary)}">${savedPortal?'네이버 기사':'저장 링크'}</a>`:'';
 return label+(host?' '+esc(host):'')+(href.startsWith('http:')?' (HTTP)':'')+other;
}
function article(h) {
 const text=(h.summary||h.text||'').trim();
 const desc=text.startsWith(h.title)?text.slice(h.title.length).trim():text;
 const proof=h.event_evidence?`<div class="eventProof">요약문 근거 · ${esc(h.event_evidence)}</div>`:'';
 return `<div class="article">${titleLink(h)}<div class="mini">${dot(ny(h.date))} · ${sourceLabel(h)}</div>${proof}${desc?'<div class="bodytext">'+esc(desc)+'</div>':''}</div>`;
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
   if(!tally[t]||!window.codeMentioned(t,title+'\n'+desc))continue;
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
 <p class="mini">UltraPro QQQ 등 다른 상품 이름에만 나오는 QQQ는 제외했어요. 검색 결과에는 코드 언급 없이 지수·업종·자산으로 연결한 기사도 포함돼요.</p>`);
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
 <p>‘최근 한 달 QQQ 뉴스 전후 5거래일 수익률은?’처럼 물어보세요. ‘최근 일주일’은 7일, ‘최근 한 달’은 30일로 계산해요. 검색창 아래에서 적용될 검색어와 기간을 확인하세요. 질문을 쓴 뒤 버튼으로 기간을 바꾸면 직접 고른 값이 우선해요.</p>
 <h3>2. 기준일과 거래일 수를 정하세요</h3><p>뉴스 기준일은 뉴욕 시간으로 해당 날짜까지 기사를 검색한다는 뜻이에요. ‘오늘’은 기준일 마감 시각에 해당하는 한국 날짜를 가리켜요. 분석 설정에서 가격 관측 마감일도 조절할 수 있어요.</p>
 <h3>3. 최근 기사와 과거 사례를 구분하세요</h3><p>기준일을 포함해 최근 7일, 30일 또는 전체 기간을 선택해요. 최근 검색에서는 종목을 자세히 다루거나 기초자산과 밀접한 기사를 우선해요. 매수 순위 등에 코드만 등장하면 순위가 낮아질 수 있어요. 과거 사례는 뉴스 범위 밖의 자료도 찾아요.</p>
 <p>기사 시각까지 확인된 마지막 수정 종가를 기준으로 앞뒤를 같은 거래일 수로 비교해요. 장중 기사라면 발표 후 수익률에 그날 발표 전 움직임도 포함돼요. 뉴욕 16시 마감을 가정하며 조기 폐장은 반영하지 않아요. 다른 ETF에만 있는 거래일이 중간에 빠지면 해당 구간의 수익률은 표시하지 않아요.</p>
 <p>‘SPY 대비’는 종목 수익률에서 같은 기간 SPY 수익률을 뺀 초과수익률이에요. 예를 들어 종목이 1% 내리고 SPY가 3% 내리면 차이는 +2%p예요. SPY를 미국 주식시장의 비교 기준으로 사용해요. 금이나 원유처럼 자산이 다르면 해석에 주의하세요.</p>
 <p>‘SPY 비교’를 누르면 전후 각 구간의 누적 수익률을 같은 눈금에서 비교할 수 있어요. 한 구간의 SPY 종가가 하나라도 없으면 그 구간의 차이는 표시하지 않아요. SPY 자체를 검색하면 자기 비교를 생략해요.</p>
 <p>관련 기사가 한 날짜에 몰리면 상위 3건과 기준 기사를 유지하고 나머지는 뉴욕 기준 하루 2건까지 우선 보여줘요. 다른 날짜의 후보가 부족하면 같은 날 기사로 채워요. 관련도순으로 바꿔도 기준 기사와 계산값은 유지돼요.</p>
 <h3>4. 기준 기사를 직접 바꿔 보세요</h3><p>관련 기사에서 ‘기준으로 선택’을 누르면 그 기사 시점으로 차트와 과거 사례를 다시 계산해요. ‘자동 선택으로’로 되돌릴 수 있어요. 같은 날짜에 지수와 주요 수치가 일치하는 일부 보도는 묶어서 표시해요.</p>
 <p>‘분석 근거’에서 원문 주소와 종목 코드 언급 여부, 수록된 수정 종가로 변동률을 다시 계산한 결과를 확인할 수 있어요. 원문이 있으면 제목을 눌러 열고, 별도로 저장된 네이버 기사도 비교할 수 있어요. 발행일과 핵심 수치 등이 겹치는 보도가 있으면 펼쳐서 각 출처를 확인하세요.</p>
 <p>‘최근 한 달 QQQ와 SPY를 비교해 줘’처럼 코드를 함께 쓰면 선택한 기준 기사의 날짜로 두 종목을 비교해요. 종목 탭은 기사 발행일을 표시해요. 탭을 바꾸면 기준 기사와 비교 기간이 함께 바뀔 수 있어요. 한 종목만 검색했을 때는 ‘+ 종목 비교’로 다른 ETF 가격을 추가하세요.</p>
 <h3>5. 과거 비교 기준을 확인하세요</h3><p>기준 기사보다 30일 이상 앞선 기사를 관련도순으로 살펴봐요. 기준 기사가 나올 때까지 가격 관측이 끝난 구간 중 수익률 계산 기간이 겹치지 않는 구간을 최대 30개 골라요. 한 구간의 마지막 종가가 다음 구간의 시작 종가가 될 수 있어요.</p>
 <p>선택한 구간을 최신순으로 정렬해요. 날짜를 누르면 해당 기간의 수익률과 근거 기사를 볼 수 있어요. 같은 구간의 보도가 여러 건이어도 통계에서는 한 번만 세요.</p>
 <p>‘GLD · 같은 유형’에서는 기준 기사가 금값 상승을 다루면 금값이 오른 과거 기사를 찾아요. 제목에서 사건 유형을 찾지 못하면 같은 기사의 요약 첫 문장을 확인해요. 같은 자산의 등락이 명확할 때만 보완하고 근거 문구를 표시해요.</p>
 <p>유형을 정하기 어려우면 ‘종목 참고’로 표시해요. 종목과 검색어가 맞아도 서로 다른 사건이 섞일 수 있어요. 같은 유형으로 분류된 기사도 가격이 움직인 이유는 다를 수 있어요.</p>
 <p>금리 기사에서는 인하·인상·동결을 구분하고, 시장의 기대와 기대 후퇴, 실제 결정, 긴급 결정을 나눠요. 같은 중앙은행 분류와 같은 유형의 사례끼리만 비교해요. 중앙은행을 확인하지 못한 기사는 미확인 기사끼리만 비교해요. 제목과 발췌문을 바탕으로 추정하므로 원문을 확인해 주세요.</p>
 <h3>6. 통계를 읽는 방법</h3><p>상승·보합·하락은 해당 ETF의 수익률로 구분해요. SPY보다 수익률이 높았던 비율은 같은 기간의 두 종목 수정 종가를 모두 확인한 구간으로 계산해요. ETF 가격이 하락해도 SPY보다 덜 내렸다면 ‘SPY보다 높음’에 포함돼요.</p>
 <p>‘XLF · 과거 분포’ 예시를 열어 보세요. 각 막대는 한 구간의 ETF 수익률에서 SPY 수익률을 뺀 값이에요. 막대를 누르거나 좌우 방향키로 이동하고 ‘기사 보기’를 누르면 날짜와 근거 기사를 볼 수 있어요.</p>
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
  line.textContent='검색어  '+intent.query+'  ·  뉴스 '+periodText(values)+'  ·  기사 전후 각 '+horizon+'거래일'+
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
 document.querySelectorAll('[data-record]').forEach(b=>b.onclick=()=>{
  const index=Number(b.dataset.record);
  closeModal();present(recent[index]);recent[index]=current;showMessage('');
 });
};

const periods=[[0,'전후'],[11,'2주'],[22,'1개월'],[65,'3개월']];
const signLabel=v=>v>0?'상승':v<0?'하락':'보합';
const flowReason={awaiting_observations:'관측 대기',insufficient_history:'이전 종가 부족',missing:'거래일 누락',invalid:'가격 자료 오류'};
const hasSpy=flow=>[flow.benchmark.pre,flow.benchmark.post].some(s=>s.status==='complete');
const pp=value=>value!==0 && Math.abs(value)<0.005?(value>0?'+':'−')+Math.abs(value).toPrecision(2)+'%p':pct(value)+'p';
function spySide(ref){
 if(ref.status==='self'||ref.status==='unavailable')return '';
 if(ref.status!=='complete')return `<div class="spyRows spyMissing">${ref.status==='missing'?'SPY 종가 누락':'SPY 종가 중복 또는 오류'}</div>`;
 return `<div class="spyRows">
  <div><span>SPY 수익률</span><b>${pct(ref.pct_change)}</b></div>
  <div><span>SPY 대비</span><b class="spyGap ${tone(ref.excess_pp)}">${pp(ref.excess_pp)}</b></div></div>`;
}
function spySummary(flow){
 if(!hasSpy(flow))return '';
 const key=flow.benchmark.post.status==='complete'?'post':'pre';
 const {pct_change:spy,excess_pp:gap}=flow.benchmark[key], value=flow[key].pct_change;
 const ticker=esc(flow.ticker), period=(key==='post'?'발표 후':'발표 전')+' '+flow.horizon_sessions+'거래일';
 const amount=Math.abs(gap)<.005?'0.01%p 미만':money(Math.abs(gap))+'%p';
 let message;
 if(gap===0)message=`${ticker}와 SPY의 수익률이 같았어요.`;
 else if(Math.abs(gap)<.005)message=`${ticker}와 SPY의 수익률 차이는 0.01%p 미만이에요.`;
 else if(value<0 && spy<0)message=`${ticker}의 하락 폭이 SPY보다 ${amount} ${gap>0?'작았어요':'컸어요'}.`;
 else if(value>0 && spy>0)message=`${ticker}의 상승 폭이 SPY보다 ${amount} ${gap>0?'컸어요':'작았어요'}.`;
 else message=`${ticker} 수익률이 SPY보다 ${amount} ${gap>0?'높았어요':'낮았어요'}.`;
 return `<div class="spySummary"><b>${period}</b> ${message}</div>`;
}
function spyLegend(flow){
 return `<div class="spyLegend"><span>${esc(flow.ticker)}</span><span>SPY</span></div>`;
}
const spyHint='각 구간의 첫 종가를 기준으로 누적 수익률을 계산해요.';
function spyReport(flow){
 return hasSpy(flow)?`<div class="spyPrint"><div class="flowTools"><b>구간별 누적 수익률</b>${spyLegend(flow)}</div>
  ${window.etfBenchmarkPlot.report(flow)}<p class="spyHint">${spyHint}</p></div>`:'';
}
function flowHeader(flow){
 if(!flow.baseline_date){
  const reason=flow.status==='no_prior_close'?'기사 시각까지 확인된 종가가 없어요.':
   flow.status==='missing'?'기준일의 종가가 빠져 있어요.':'기준 기사와 가격 기록이 일치하지 않아요.';
  return `<div class="flowEmpty"><b>전후 비교 보류</b><p>${reason}</p></div>`;
 }
 const n=flow.horizon_sessions;
 function side(key,label,count){
  const s=flow[key], done=s.status==='complete';
  return `<div class="flowSide ${key}"><div class="flowLabel">${label} ${n}거래일</div>
    ${done?`<strong class="${tone(s.pct_change)}">${pct(s.pct_change)}</strong>
    <div class="flowDates">${dot(s.start_date)} – <span class="${s.start_date.slice(0,4)===s.end_date.slice(0,4)?'sameYear':''}">${s.end_date.slice(0,4)}.</span>${short(s.end_date)}</div>
    <div class="flowPrices">$${money(s.start_price)} → $${money(s.end_price)}</div>${spySide(flow.benchmark[key])}`:
    `<b class="flowWait">${flowReason[s.status]}</b><div class="flowDates">확인한 구간 ${count}/${n}거래일</div>`}</div>`;
 }
 const direction=flow.direction ? `<b class="flowDirection">${signLabel(flow.pre.pct_change)} → ${signLabel(flow.post.pct_change)}</b>` : '';
 return `<div class="flowTitle"><b>기사 전후 수익률</b>${direction}</div>
  <div class="flowPair">${side('pre','발표 전',flow.available_pre_sessions)}${side('post','발표 후',flow.available_post_closes)}</div>${spySummary(flow)}`;
}
function flowDetails(flow,report=false){
 if(!flow.baseline_date)return '';
 const stamp=ny(flow.event_at), day=stamp.slice(0,10), time=stamp.slice(11);
 const intraday=time>='09:30' && time<'16:00' && Object.values(data.prices).some(rows=>rows.some(row=>row[0]===day));
 const timing=intraday?'장중에 나온 기사여서 발표 후 수익률에는 당일 발표 전 움직임도 포함돼요.':
  '발표 후 수익률은 기사 시각까지 확인된 마지막 종가에서 출발해요.';
 const showSpy=hasSpy(flow), ticker=esc(flow.ticker);
 const rows=flow.points.map(({offset,date,price})=>{
   const {pre,post}=flow.benchmark;
   const spy=offset===0?pre.prices.at(-1)??post.prices[0]:
     offset<0?pre.prices[flow.horizon_sessions+offset]:post.prices[offset];
   return `<tr${offset===0?' class="flowBase"':''}>
    <th scope="row">${offset===0?'직전 종가':Math.abs(offset)+'거래일 '+(offset<0?'전':'후')}</th>
    <td>${dot(date)}</td><td>$${money(price)}</td>${showSpy?`<td>${spy==null?'—':'$'+money(spy)}</td>`:''}</tr>`;
 }).join('');
 const formula=showSpy?`<p>SPY 대비는 ${ticker} 수익률에서 같은 기간의 SPY 수익률을 뺀 값이에요. 차이는 반올림 전에 계산해요.</p>`:'';
 return `<div class="flowNote"><b>기사 발표 ${dot(stamp)} ${time} · 뉴욕${intraday?' 장중':''}</b>
  <p>${timing} 뉴욕 16시 마감을 가정해요.</p>${formula}</div>
  <details class="flowDaily"${report?' open':''}><summary>일별 수정 종가 ${flow.points.length}개</summary>
  <table aria-label="${ticker} 기사 직전 종가 기준 거래일별 가격"><thead><tr><th>시점</th><th>거래일</th><th>${ticker}</th>${showSpy?'<th>SPY</th>':''}</tr></thead><tbody>${rows}</tbody></table>
  ${showSpy && (!flow.benchmark.pre.prices.length||!flow.benchmark.post.prices.length)?'<p class="spyHint">SPY 종가는 비교가 끝난 구간에만 표시해요.</p>':''}</details>`;
}
function movementText(flow){
 if(!flow.direction)return '';
 const days=flow.horizon_sessions;
 const change=s=>s.pct_change===0?'보합':money(Math.abs(s.pct_change))+'% '+signLabel(s.pct_change);
 return `${flow.ticker}의 기사 직전 종가 기준으로 앞선 ${days}거래일은 ${change(flow.pre)}, 뒤이은 ${days}거래일은 ${change(flow.post)}으로 마감했어요.`;
}
let watcher;
const isComplete=s=>s.status==='complete' && Number.isFinite(s.pct_change);


function spyComparison(spyPct,excessPp){
 return `<div class="benchmark"><span>발표 후 같은 기간 SPY <b>${pct(spyPct)}</b></span>
  <span>SPY 대비 <b class="${tone(excessPp)}">${pp(excessPp)}</b></span></div>`;
}
function pastBenchmark(ticker,row){
 if(ticker==='SPY')return '';
 if(!window.historyStats.validPair(row))
  return '<p class="mini">같은 기간의 SPY 가격 자료가 부족해요.</p>';
 return spyComparison(row.spy_pct,row.excess_pp);
}
const excessHistory=window.createExcessHistory({esc,dot,pct,pp});
function historyHeading(stock){
 if(stock.event_class)return '과거 금리 사례';
 return stock.history_event?'같은 유형의 과거 사례':'종목 참고 자료';
}
function historyScope(stock){
 if(stock.event_class)return '';
 const label=stock.history_event?.label;
 const excerpt=stock.history_event?.basis==='excerpt';
 return label?`<div class="historyScope"><span>${excerpt?'기준 기사 · 요약문':'제목 기준'}</span><b>${esc(label)}</b>${excerpt?'<span class="leadProof">'+esc(stock.history_event.evidence)+'</span>':''}</div>`:
   '<div class="historyScope broad">제목과 요약문에서 유형을 구분하기 어려워요. 종목과 검색어로 찾은 서로 다른 사건이 섞일 수 있어요.</div>';
}
function historyStats(stock,days,report=false){
 const stats=stock.historical_stats||window.historyStats.summarize(stock.historical_evidence||[]);
 if(!stats.n)return '';
 const directions=[['up','상승'],['flat','보합'],['down','하락']];
 const counts=directions.map(([key,label])=>`<span>${label} <b>${stats[key]}개</b> <small>(${Number(stats[key+'_pct'].toFixed(1))}%)</small></span>`);
 const bar=stats.small_sample?'':`<div class="directionBar" aria-hidden="true">${directions.map(([key])=>
  `<span class="${key}" style="width:${Number(stats[key+'_pct'])}%"></span>`).join('')}</div>`;
 const metrics=[['평균',stats.mean_pct],['중앙값',stats.median_pct],['최저',stats.min_pct],['최고',stats.max_pct]];

 return `<section class="card historyStats">
  <div class="statsTitle"><h3>${esc(stock.ticker)} · ${stock.history_event || stock.event_class?'과거 사례 통계':'종목 참고 통계'}</h3><span class="historyCount">유효 구간 ${stats.n}개</span>
   <span class="mini">기사 후 ${days}거래일 수익률 · 중복 기간 제외</span></div>
  ${historyScope(stock)}
  <div class="statsBody"><div class="directions">${bar}<div class="directionCounts">${counts.join(' ')}</div></div>
   <dl class="returns">${metrics.map(([label,v])=>`<div><dt>${label}</dt><dd class="${tone(v)}">${pct(v)}</dd></div>`).join('')}</dl>
  </div>
  ${stats.small_sample?'<p class="sampleNote smallSample"><b>표본 부족</b> 구간이 10개 미만이라 한두 사례만으로도 평균과 비율이 크게 달라질 수 있어요.</p>':''}
  ${stats.concentrated?`<p class="sampleNote concentrated"><b>시기 편중</b> ${stats.n}개 중 ${stats.peak_n}개가 ${esc(stats.peak_month.slice(0,4))}년 ${Number(stats.peak_month.slice(5))}월에 시작해 당시 시장 상황의 영향을 크게 받을 수 있어요.</p>`:''}
  ${excessHistory.panel(stock,days,report)}
  <p class="mini sampleLimit">${stock.history_event?'같은 유형이라도 원인과 시장 상황은 다를 수 있어요. ':''}과거 비율은 앞으로 오르거나 SPY를 웃돌 확률을 뜻하지 않아요.</p>
 </section>`;
}
function historyList(stock){
 const rows=stock.historical_evidence||[];
 const toggle=rows.length>3?`<button id="historyToggle" aria-expanded="false" aria-controls="historyList">전체 ${rows.length}개 보기</button>`:
  `<span class="tiny">${rows.length}개 구간</span>`;
 return `<div class="compare"><h3>${ico('clock')}${historyHeading(stock)}${toggle}</h3>
  ${historyScope(stock)}
  <div id="historyList">${rows.length?rows.map((v,i)=>{
   const end=v.start_date.slice(0,4)===v.end_date.slice(0,4)?short(v.end_date):dot(v.end_date);
   return `<button class="historyrow" data-comparison="${i}"><span>${dot(v.start_date)} – ${end}</span><b class="${tone(v.pct_change)}">${pct(v.pct_change)}</b>${ico('chevron')}</button>`;
  }).join(''):`<p class="mini">${emptyHistory(stock)}</p>`}</div></div>`;
}
const mentionLabels={title:'제목에 코드 언급',excerpt:'발췌문에 코드 언급',indirect:'관련 키워드',other_product:'다른 상품명에만 코드 등장'};
function matchLabel(ticker,hit){
 return hit&&ticker?mentionLabels[mention(ticker,hit)]:'';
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
function emptyHistory(stock){
 const event=stock.event_class;
 if(stock.history_event)return '같은 유형의 기사 중 가격을 비교할 수 있는 구간이 없어요. 다른 유형은 포함하지 않았어요.';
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
  const code=mention(ticker,hit||ev);
  const evidence=code==='other_product'?'QQQ는 다른 상품명에만 등장해요. 이 기사가 다루는 상품을 확인해 주세요.':
   code==='indirect'?`${headline?'제목':'발췌문'}의 주제와 연결했어요. 수록된 부분에서 ${esc(ticker)} 코드는 확인되지 않아요.`:
   `기사에서 ${esc(ticker)} 코드를 확인했어요.`;
 const showEvidence=stock.manual||!current.params.lookbackDays||tier!==0;
 const context=stock.event_class?' 금리 유형은 제목과 발췌문에서 추정했어요. 향후 금리나 수익률을 예측하지 않아요.':'';
 return `${rule}${showEvidence?' '+evidence:''}${keywords.length?' 일치한 검색어는 '+esc(keywords.join(', '))+' 등이에요.':''} 발표 시각은 뉴욕 기준 ${esc(ny(stock.event_at))}이에요.${context}`;
}
function evidencePanel(stock,params,result){
 const {source,code,weak,topics,prices,history,reports}=window.etfEvidence.review(data,params,result,stock);
 const topicText=topics.length?'질문과 일치한 주제 · '+topics.join(', '):'';
 const linkDetail=weak?'관련성이 낮을 수 있어요. 기사에서 상품을 확인하세요.':
  code==='indirect'?'종목 코드가 확인되지 않아요.':topicText?'':'제목과 발췌문 기준';
 const item=(title,value,detail,warn=false)=>`<div><dt>${esc(title)}</dt><dd${warn?' class="caution"':''}>${esc(value)}</dd><dd class="mini">${esc(detail)}</dd></div>`;
 const origin=synthetic?'합성 데이터':{original:'원문 주소 수록',portal:'네이버 링크만 수록',saved:'저장 링크만 수록',missing:'기사 주소 없음'}[source.kind];
 const price={
  verified:['변동률 일치',`기사 직전과 ${params.horizon}거래일 후 수정 종가로 재계산`],
  awaiting_observations:['종가 관측 중',`기사 이후 ${prices.available}개 관측 · 총 ${params.horizon}개 필요`],
  no_prior_close:['기준 종가 없음','기사 직전 종가가 없어 비교할 수 없어요.'],
  mismatch:['계산 결과 확인 필요','기사 시각 또는 가격 구간이 수록 자료와 맞지 않아요.']
 }[prices.status];
 const notes=[];
 if(stock.history_event)notes.push(esc(stock.history_event.label));
 else if(!stock.event_class)notes.push('종목 참고 · 여러 사건이 섞일 수 있음');
 if(!history.n)notes.push('비교할 구간 없음');
 if(history.small_sample)notes.push('표본 10개 미만');
 if(history.concentrated)notes.push(`시기 편중 · ${history.peak_month}에 ${history.peak_n}개 시작`);
 const extra=reports.others.length?`<details class="related matchingReports"><summary>같은 수치를 다룬 다른 기사 ${reports.others.length}건</summary>
  <p class="mini">기준 기사 포함 원문 도메인 ${reports.domains}개 · 보도 간 독립성은 확인하지 않았어요.</p>
  <ul>${reports.others.map(h=>`<li>${titleLink(h)} <span class="mini">${sourceLabel(h)}</span></li>`).join('')}</ul></details>`:'';
 return `<section class="card evidenceReview"><h3>분석 근거</h3><dl>
  ${item('기준 기사',origin,source.host?source.host+(source.href.startsWith('http:')?' · HTTP':''):(synthetic?'가상 기사에는 원문 링크가 없어요.':'등록된 주소가 없어요.'),!synthetic&&!source.original)}
  ${item(stock.ticker+' 연결 근거',mentionLabels[code],[topicText,linkDetail].filter(Boolean).join(' '),weak)}
  ${item('가격 검산',...price,prices.status!=='verified')}
  ${item('과거 표본',history.n+'개 구간',notes.join(' · ')||'수익률 계산 기간 중복 제외',!history.n || history.small_sample || history.concentrated || (!stock.history_event && !stock.event_class))}
 </dl>${extra}<p class="mini">${stock.event_sources.length>1?'같은 시각에 선택된 기사 중 첫 기사를 기준으로 표시해요. ':''}저장된 자료로 점검했어요. 링크 접속 여부, 기사 내용의 진위, 가격 변동과의 인과관계는 확인하지 않았어요.</p></section>`;
}
// Only the selected article supplies dates. Additional funds use cached closes only.
function editPeers(){
 if($('output').getAttribute('aria-busy')==='true')return;
 const {params,result,extra}=current;
 const base=window.etfAligned.members(params,result);
 const choices=funds.filter(t=>!base.includes(t)).sort();
 modal('같은 기간에 비교할 ETF',`<p>기본 종목 <b>${esc(base.join(', '))}</b>에 비교할 종목을 더할 수 있어요. 기준 기사는 유지하고 같은 거래일의 가격만 비교해요.</p>
 <form id="peerForm"><div class="peerOptions">${choices.map(t=>`<label title="${esc(data.profiles[t])}"><input type="checkbox" name="peer" value="${esc(t)}" ${extra.includes(t)?'checked':''}>${esc(t)}</label>`).join('')}</div>
 <div class="actions"><button type="button" id="clearPeers" class="nav">추가 선택 해제</button><button type="submit" class="primary">적용</button></div></form>`);
 const form=$('peerForm');
 $('clearPeers').onclick=()=>form.querySelectorAll('input').forEach(el=>el.checked=false);
 form.onsubmit=e=>{
  e.preventDefault();
  current.extra=new FormData(form).getAll('peer');
  closeModal();
  drawStock();
  $('editPeers')?.focus({preventScroll:true});
  $('result').scrollIntoView({block:'start'});
 };
}
function peerButton(comparing){
 if(window.etfAligned.members(current.params,current.result).length>=funds.length)return '';
 return `<button class="pickArticle" id="editPeers" aria-haspopup="dialog">${comparing?'비교 종목 편집':'+ 종목 비교'}</button>`;
}
function alignedPanel(c,stock,report=false){
 if(!c)return '';
 const {anchor,horizon_sessions:days,rows,status}=c;
 const name=esc(anchor), ready=status==='complete';
 const period=ready?`${dot(c.start_date)} – ${dot(c.end_date)} · ${days}거래일`:`${days}거래일 · 비교 보류`;
 const header=`<div class="alignedHeading"><h3>같은 기간 ETF 비교</h3><span class="anchorLabel">${name} 기사 기준</span>${report?'':peerButton(true)}</div>
  <div class="alignedDates">${period}<span>기사 발행 ${esc(ny(c.event_at))} · 뉴욕</span></div>`;
 if(!ready){
  const peers=window.etfAligned.members(current.params,current.result,current.extra).filter(t=>t!==anchor);
  const reason={
   awaiting_observations:`기사 이후 종가가 ${stock.available_post_event_closes||0}개 모였어요. ${days}개가 필요해요.`,
   no_prior_close:'기사 직전 종가가 없어요.',
   mismatch:'기사 시각이나 가격 구간이 수록 자료와 맞지 않아 비교를 중단했어요.'
  }[status];
  const alt=report?-1:current.result.stocks.findIndex(s=>s!==stock && isComplete(s));
  const change=alt<0?'':`<button class="pickArticle" data-anchor="${alt}">${esc(current.result.stocks[alt].ticker)} 기사로 비교</button>`;
  return `<section class="card aligned" data-status="${status}">${header}
   <p class="alignedNote">비교 대상 · ${esc(peers.join(', '))}</p>
   <div class="waitForPrices"><span>${esc(reason)} ${report?'':alt<0?'더 이른 기사를 선택해 보세요.':'다른 기사를 선택하면 기준일도 바뀌어요.'}</span>${change}</div></section>`;
 }
 const largest=Math.max(...rows.map(row=>Math.abs(row.pct_change||0)))||1;
 const reason={missing:'시작일 또는 종료일 종가 없음',misaligned:'중간 거래일 불일치',invalid:'종가 중복 또는 오류'};
 const body=rows.map(row=>{
  const base=row.ticker===anchor;
  const label=`<th scope="row" title="${esc(data.profiles[row.ticker]||row.ticker)}">${esc(row.ticker)}</th>`;
  if(row.status!=='complete')return `<tr>${label}<td colspan="4" class="priceIssue">${reason[row.status]}</td></tr>`;
  const change=row.pct_change, gap=row.difference_pp;
  const bar=`<span class="returnTrack"><span class="${tone(change)}" style="width:${Math.abs(change)/largest*50}%"></span></span>`;
  return `<tr class="${base?'baseRow':''}">${label}
   <td class="pairPrices">$${money(row.start_price)} <span>→</span> $${money(row.end_price)}</td>
   <td aria-hidden="true" class="barCell">${bar}</td><td class="returnValue ${tone(change)}">${pct(change)}</td>
   <td class="gapValue ${tone(gap)}">${base?'기준':pct(gap)+'p'}</td></tr>`;
 }).join('');
 return `<section class="card aligned" data-status="complete">${header}
  <table aria-label="${name} 기사 기준 ${days}거래일 수익률"><thead><tr><th scope="col">종목</th>
   <th scope="col" class="pairPrices">수정 종가 · 시작 → 종료</th><th class="barCell" aria-hidden="true">0%</th>
   <th scope="col">수익률</th><th scope="col">${name} 대비</th></tr></thead><tbody>${body}</tbody></table>
  <p class="alignedNote">각 종목 수익률에서 ${name} 수익률을 뺀 뒤 소수 둘째 자리까지 반올림했어요. ${name!=='SPY' && rows.some(r=>r.ticker==='SPY')?'전후 차트의 SPY 대비 값은 두 종목을 빼는 순서가 반대예요.':'다른 종목은 같은 기간의 가격만 비교해요.'}</p></section>`;
}

function drawStock(){
 if(watcher)watcher.disconnect();
 const {result,params}=current, stock=result.stocks[selection], tabs=$('tickers');
 tabs.innerHTML=result.stocks.length>1?'<span class="tabHint">기준 기사</span>'+result.stocks.map((s,i)=>
  `<button data-stock="${i}" aria-pressed="${i===selection}" class="${i===selection?'selected':''}">${esc(s.ticker)} <span>${dot(ny(s.event_at))}${isComplete(s)?'':' · 관측 대기'}</span></button>`).join(''):'';
 function selectStock(i){
  selection=i;current.activeStock=i;
  drawStock();sourceList(expandedSources);
  const tab=tabs.querySelector('[aria-pressed="true"]');
  tab?.focus({preventScroll:true});
  tab?.scrollIntoView({block:'nearest',inline:'nearest'});
 }
 tabs.querySelectorAll('button').forEach(b=>b.onclick=()=>selectStock(Number(b.dataset.stock)));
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
 const flow=window.etfEventFlow.analyze(data,params,stock);
 const ok=flow.post.status==='complete', days=params.horizon, event=stock.event_sources[0];
 const comparison=window.etfAligned.compare(data,params,result,stock,current.extra);
 $('insight').textContent=movementText(flow);
 $('insight').hidden=!flow.direction;
 const hist=stock.historical_evidence || [];
 const company=data.profiles[stock.ticker]||stock.ticker;
 const ranges=periods.map(([n,label])=>`<button data-span="${n}" class="${n===span?'selected':''}" aria-pressed="${n===span}">${label}</button>`).join('');
 const title=`<div class="row stock"><div class="stockmark">${esc(stock.ticker[0])}</div>
 <div class="stockinfo"><h3>${esc(stock.ticker)}</h3><span class="company" title="${esc(company)}">${esc(company)}</span></div>${comparison?'':peerButton(false)}</div>`;
 const hasChart=flow.points.length>0;
 const history=(data.prices[stock.ticker]||[]).filter(([date,price])=>date<=flow.points.at(-1)?.date && Number.isFinite(price) && price>0);
 const canCompare=hasSpy(flow);
 const modes=canCompare?`<div class="plotModes" role="group" aria-label="차트 종류">
   <button data-view="price">종가 · USD</button><button data-view="spy">SPY 비교</button></div>`:'<span>수정 종가 · USD</span>';
 const chart=hasChart?`<div class="flowTools">${modes}<div class="ranges" role="group" aria-label="차트 표시 범위">${ranges}</div>
   ${canCompare?spyLegend(flow):''}</div>
   <div class="plot" id="plot" tabindex="0" role="img"></div>
   <p class="spyHint" id="spyHint" hidden>${spyHint}</p>`:'';
 const graph=flowHeader(flow)+chart+flowDetails(flow)+(ok?'':
  `<div class="pending"><span class="mini">${flow.post.status==='awaiting_observations'?'이전 기사로 바꾸면 더 긴 구간을 확인할 수 있어요.':'다른 기준일을 선택해 보세요.'}</span><button class="nav outline" id="earlier">기준일 변경</button></div>`);
 $('result').innerHTML=`${alignedPanel(comparison,stock)}<section class="card chart">${title}${graph}</section>
 <aside class="card details"><h3>${ico('news')}기준 기사<span class="tiny">${ny(stock.event_at).slice(11)} · 뉴욕</span></h3>
 <div class="evidence">${matchLabel(stock.ticker,(result.relatedPool||result.hits).find(h=>sameSource(h,event))||event)} · ${periodText(params)}</div>
 ${rateContext(stock.event_class)}${article(event)}
 <div class="why"><details><summary>${stock.manual?'직접 선택한 기사':'이 기사를 선택한 이유'}</summary><p>${rationale(stock)}</p></details>
 ${stock.manual?'<button class="pickArticle" id="restoreArticle">자동 선택으로</button>':''}</div>
 ${historyList(stock)}</aside>${evidencePanel(stock,params,result)}${historyStats(stock,days)}`;
 if($('editPeers'))$('editPeers').onclick=editPeers;
 const alternate=$('result').querySelector('[data-anchor]');
 if(alternate)alternate.onclick=()=>selectStock(Number(alternate.dataset.anchor));
 const toggle=$('historyToggle');
 if(toggle)toggle.onclick=()=>{
  const expanded=$('historyList').classList.toggle('expanded');
  $('historyList').scrollTop=0;
  toggle.setAttribute('aria-expanded',String(expanded));
  toggle.textContent=expanded?'최근 3개만 보기':`전체 ${hist.length}개 보기`;
 };
 if($('restoreArticle'))$('restoreArticle').onclick=()=>changeEvent(null);
 if(hasChart){
   const el=$('plot');
   const controls=$('result').querySelectorAll('[data-view]');
   const render=()=>{
    if(canCompare && compareSpyView)window.etfBenchmarkPlot.draw(el,flow);
    else window.etfFlowPlot.draw(el,flow,history,span);
   };
   const modeChanged=()=>{
    const relative=canCompare && compareSpyView;
    controls.forEach(b=>b.setAttribute('aria-pressed',String((b.dataset.view==='spy')===relative)));
    $('result').querySelector('.ranges').hidden=relative;
    if(canCompare)$('result').querySelector('.spyLegend').hidden=!relative;
    $('spyHint').hidden=!relative;
    const desc=relative?'SPY와 구간별 누적 수익률 비교':'수정 종가 추이';
    el.setAttribute('aria-label',`${stock.ticker} 기사 직전 종가 ${dot(flow.baseline_date)} 기준 ${desc}. 좌우 방향키로 날짜별 값 확인`);
    render();
   };
   controls.forEach(b=>b.onclick=()=>{compareSpyView=b.dataset.view==='spy';modeChanged()});
   modeChanged();
   watcher=new ResizeObserver(render);watcher.observe(el);
  document.querySelectorAll('[data-span]').forEach(b=>b.onclick=()=>{
   span=Number(b.dataset.span);
   document.querySelectorAll('[data-span]').forEach(v=>{const on=+v.dataset.span===span;v.classList.toggle('selected',on);v.setAttribute('aria-pressed',String(on))});render()
  });
 }
 if(!ok)$('earlier').onclick=()=>{$('cutoff').focus();$('cutoff').showPicker?.()};
 function openComparison(index){
  const row=hist[index];
  modal(stock.ticker+' '+historyHeading(stock),`${historyScope(stock)}<p>${dot(row.start_date)} – ${dot(row.end_date)} · ${days}거래일 <b class="${tone(row.pct_change)}">${pct(row.pct_change)}</b></p>${pastBenchmark(stock.ticker,row)}${rateContext(row.event_class)}${row.sources.map(article).join('')}`);
 }
 document.querySelectorAll('[data-comparison]').forEach(b=>b.onclick=()=>openComparison(Number(b.dataset.comparison)));
 excessHistory.bind($('result'),stock,openComparison);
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
   <div class="sourceName">${titleLink(h)}<span class="mini">${dot(ny(h.date))} · ${sourceLabel(h)}${canPick?' · '+matchLabel(stock.ticker,h):''}</span></div>${choice}</div>`;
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
 current={...view,extra:view.extra||[],automatic:view.automatic||view.result.stocks,
  result:{...view.result,stocks:[...view.result.stocks]}};
 current.spread=window.etfInsights.spreadDates({...current.result,stocks:current.automatic});
 span=0;
 compareSpyView=/초과\s*수익률|(?:^|[^a-z0-9])spy\s*대비/i.test(view.params.question.normalize('NFKC'));
 selection=view.activeStock??window.etfAligned.initialIndex(view.params,view.result);controls(view.params);
 $('badge').textContent=view.example?'저장 예시 · BGE-M3':(view.result.mode==='bge'?'BGE-M3 정밀 분석':view.result.mode==='graph'?'Python · LangGraph':'빠른 분석 · BM25');
 $('download').hidden=!view.result.hits.length;
 drawStock();sourceList();
 if(/수익률\s*분포/.test(view.params.question))($('result').querySelector('.historyStats') || $('historyList')?.parentElement)?.scrollIntoView({block:'start'});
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
 const ordered=[...r.stocks];
 if(selection>0)ordered.unshift(...ordered.splice(selection,1));
 const boxes=ordered.map(s=>{
  const comparison=window.etfAligned.compare(data,p,r,s,current.extra);
  const flow=window.etfEventFlow.analyze(data,p,s);
  const rows=s.historical_evidence.map((h,i)=>`<li id="case-${esc(s.ticker)}-${i}">${dot(h.start_date)} ~ ${dot(h.end_date)} <b>${pct(h.pct_change)}</b>${pastBenchmark(s.ticker,h)}${rateContext(h.event_class)}${h.sources.map(a=>titleLink(a)+' <small>'+sourceLabel(a)+'</small>'+(a.event_evidence?'<div class="eventProof">요약문 근거 · '+esc(a.event_evidence)+'</div>':'')).join(' / ')}</li>`);
  return `<article><h2>${esc(s.ticker)} · ${esc(data.profiles[s.ticker])}</h2>
  ${flowHeader(flow)}${flow.points.length?'<div class="flowPrint">'+window.etfFlowPlot.report(flow)+'</div>':''}${spyReport(flow)}${flowDetails(flow,true)}
  ${alignedPanel(comparison,s,true)}
  <h4>기준 기사</h4>${rateContext(s.event_class)}${s.event_sources.map(article).join('')}<p>${rationale(s)}</p><p>${esc(movementText(flow))}</p>
  ${evidencePanel(s,p,r)}
  ${historyStats(s,p.horizon,true)}
  <h4>${historyHeading(s)} · ${rows.length}개 구간</h4>${rows.length?'<ol>'+rows.join('')+'</ol>':historyScope(s)+emptyHistory(s)}</article>`;
 }).join('');
 const doc=`<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>ETF Lens · ${esc(p.question)}</title>
 <style>body{font:16px/1.7 system-ui,"Malgun Gothic",sans-serif;color:#142438;max-width:830px;margin:40px auto;padding:0 22px;word-break:keep-all;overflow-wrap:anywhere}
 h1,h2{line-height:1.35;letter-spacing:-.03em}a,header{color:#007562}a svg{width:14px;vertical-align:middle}article{border-block-start:1px solid #d4dde0;margin:24px 0}h3{font-size:25px;margin-bottom:0}.down{color:#2468cb}.up{color:#c33d49}.mini,small{font-size:13px;color:#526174}li{padding:5px 0}h4{margin-bottom:5px}.bodytext{font-size:14px;margin-top:7px}li,.article{break-inside:avoid}.benchmark,.returns,.directionCounts,.statsTitle{display:flex;flex-wrap:wrap;align-items:baseline;gap:8px 22px}
 ${$('alignedStyle').textContent}
  ${$('flowStyle').textContent}
  ${$("excessStyle").textContent}
 .evidenceReview{border-top:1px solid #d4dde0;break-inside:avoid}.evidenceReview h3{font-size:18px}.evidenceReview dl{display:grid;grid-template-columns:repeat(auto-fit,minmax(160px,1fr));gap:14px}.evidenceReview dt{font-size:13px;color:#526174}.evidenceReview dd{margin:0}.evidenceReview dd:not(.mini){font-weight:bold}.caution{color:#86450f}
 .historyStats{border-block:1px solid #d4dde0;padding:17px 0;break-inside:avoid}.statsTitle h3{font-size:18px;margin:0}.historyCount{color:#007562;font-weight:bold}.directionCounts{margin-top:10px}.returns dd{margin:0;font-weight:bold}.returns dt,li .benchmark{font-size:14px}.sampleNote{font-size:14px;color:#86450f;margin:6px 0}.sampleLimit{margin-bottom:0}</style></head>
 <body><header><b>ETF Lens</b> · ${synthetic?'합성 데이터 데모 · 架空のニュースと価格 · ':''}${esc($('badge').textContent)}</header><h1>${esc(p.question)}</h1><p>뉴스 기준일 ${dot(p.newsDate)} · ${periodText(p)} · 가격 관측 마감일 ${dot(p.priceDate)} · 기사 전후 각 ${p.horizon}거래일</p>
  ${query===p.question?'':'<p>적용한 검색어 · '+esc(query)+'</p>'}
  ${boxes||'<p>연결되는 ETF가 없습니다.</p>'}
 <h2>검색 기사 ${hits.length}건 · ${hits===r.hits?'관련도순':'날짜 분산'}</h2><ol>${hits.map(h=>`<li>${titleLink(h)} <small>${dot(ny(h.date))} · ${sourceLabel(h)}</small></li>`).join('')}</ol>
 <p><small>과거 구간은 기준 기사보다 30일 이상 앞선 기사 중 수익률 계산 기간이 겹치지 않는 구간을 골랐습니다. SPY 대비 초과수익률은 ETF 수익률에서 같은 기간의 SPY 수익률을 뺀 값입니다. 분포에는 모든 거래일의 수정 종가를 두 종목 모두 확인한 구간만 사용합니다. 구간이 10개 미만이면 표본 부족을, 5개 이상이면서 절반 이상이 같은 달에 시작하면 시기 편중을 표시합니다.</small></p>
 <p><small>미국 뉴욕 정규장 16시를 기준으로 수정 종가를 비교했습니다. 시간과 날짜는 뉴욕 기준입니다. 조기 폐장과 누락 거래일은 보정하지 않습니다. 기사와 가격 변동의 인과관계는 검증하지 않았습니다.</small></p></body></html>`;
 const url=URL.createObjectURL(new Blob([doc],{type:'text/html;charset=utf-8'}));
 const a=document.createElement('a');a.href=url;
 a.download='ETF-Lens_'+(ordered[0]?.ticker||'news')+'_'+p.newsDate+'_'+p.horizon+'d.html';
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
