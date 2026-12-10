'use strict';
const categories = ['Site sections','Design improvements','Follow the Money','Bot strategies','Backtests','Paper trading','Small-cap alerts','Crypto news','XRP research'];
const statuses = ['Planned','In progress','Tested','Confirmed','Archived'];
const evidence = ['Experimental','Confirmed','Speculative'];
const confidence = ['Unrated','Low','Medium','High'];
const phases = ['Forward paper test','Historical backtest'];
const views = ['Overview', ...categories, 'Planned queue','Compare results','Changelog'];
const site = 'https://butlerwake-alt.github.io/sift/';
const key = 'sift-website-research-desk-v1';
const seed = [
  [0,'SIFT website','In progress','Track the public stock and crypto research site and its section inventory.'],
  [1,'Compact Paper Bots list','Planned','Show strategy names and dated forward returns in a compact list. Open each row for the description, backtest, and forward history.'],
  [1,'YouTube Shorts landing experience','Planned','Put the latest verified results, dates, and sources first for visitors arriving on a phone.'],
  [2,'Follow the Money activity review','Planned','Track reported buys and sells with original disclosures. Record disclosure lag and document how any estimated return was calculated.'],
  [3,'EMA 13/80 crypto trend','In progress','Track the simulated strategy and explain why it was selected.'],
  [3,'30-day breakout','In progress','Track breakout entries and simulated performance.'],
  [3,'Halving ±500 days','In progress','Track the rules and simulated results for the halving window.'],
  [3,'9 EMA + VWAP','In progress','Track execution assumptions and simulated results.'],
  [4,'Historical strategy validation','Planned','Log the test window, benchmark, fees, drawdown, and out-of-sample results for each backtest.'],
  [5,'Nasdaq top-5 momentum','In progress','Track paper results against QQQ. Add each verified observation with its date.'],
  [5,'S&P 500 dip-buy','In progress','Track paper results against SPY. Add each verified observation with its date.'],
  [6,'Small-cap AI & robotics watch','Planned','Record dated catalysts with original filings or releases and evidence quality.'],
  [7,'Crypto news brief','Planned','Track sourced developments across major crypto assets and emerging projects.'],
  [8,'XRP large-wallet activity','Planned','Track observable transfers and distinguish them from hypotheses about accumulation.']
].map(([category,title,status,summary],i)=>({id:'sift-'+i,title,category:categories[category],status,summary,date:'',evidence:'Experimental',confidence:'Unrated',sources:i===0?site:'',risks:'',results:'',visitor:false,history:[]}));
const $ = id => document.getElementById(id);
const esc = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const options = (list,value) => list.map(x=>'<option'+(x===value?' selected':'')+'>'+esc(x)+'</option>').join('');
const badge = value => '<span class="badge '+value.toLowerCase().replaceAll(' ','-')+'">'+esc(value)+'</span>';
const validUrl = value => /^https?:\/\/[^\s]+$/i.test(value) && URL.canParse(value);
const percent = value => value==null?'—':(value>0?'+':'')+Number(value).toFixed(2)+'%';
const fmt = date => date?new Date(date).toLocaleDateString('en-US',{timeZone:'UTC',month:'short',day:'numeric',year:'numeric'}):'Date pending';
const day = value => typeof value==='string' && /^\d{4}-\d{2}-\d{2}$/.test(value) && Number.isFinite(Date.parse(value)) && new Date(value).toISOString().slice(0,10)===value;
const today = () => new Date().toLocaleDateString('en-CA',{timeZone:'America/New_York'});
const format = d => new Date(d).toLocaleString();
function valid(data){
 const strings=['title','summary','sources','risks','results'];
 return data?.version===1 && Array.isArray(data.items) && Array.isArray(data.log) &&
 new Set(data.items.map(x=>x?.id)).size===data.items.length &&
 data.items.every(x=>x && typeof x.id==='string' && strings.every(k=>typeof x[k]==='string') && x.title.trim() &&
 categories.includes(x.category) && statuses.includes(x.status) && evidence.includes(x.evidence) &&
 confidence.includes(x.confidence) && (x.date==='' || day(x.date)) && typeof x.visitor==='boolean' &&
 Array.isArray(x.history) && x.history.every(s=>s && day(s.date) && phases.includes(s.phase) &&
 Number.isFinite(s.returnPct) && (s.benchmark===null || Number.isFinite(s.benchmark)) &&
 Number.isFinite(s.drawdown) && s.drawdown>=0 && s.drawdown<=100)) &&
 data.log.every(x=>x && typeof x.message==='string' && typeof x.time==='string' && Number.isFinite(Date.parse(x.time)));
}
let data = {version:1,items:seed,log:[]};
try { const stored = JSON.parse(localStorage.getItem(key)); if(valid(stored)) data=stored; } catch { $('storage-note').textContent='Browser storage could not be read.'; }
const sectionLinks = [
 ['Paper Bots','bots.html','Compact forward-return results and individual strategy factsheets.'],
 ['Research and backtests','research.html','Historical tests, assumptions, and research notes.'],
 ['Paper results','scoreboard.html','Forward paper results and benchmarks.'],
 ['Follow the Money','follow_money.html','Reported market activity and related paper strategies.'],
 ['Small-cap alerts','small-cap-alerts.html','Dated small-cap catalysts and their sources.'],
 ['XRP news and alerts','news.html','XRP news, tracked events, and on-chain research.'],
 ['SIFT updates','updates.html','Changes and updates to the live website.']
];
const published = sectionLinks.map(([title,url,summary],i)=>({
 id:'public-section-'+i,title,summary,category:'Site sections',status:'Confirmed',evidence:'Confirmed',
 date:'',confidence:'Unrated',sources:site+url,results:'',risks:'',history:[]
}));
const board = window.NEW_EXPERIMENTS;
function buildForwardHistory(strategy){
 const marks = strategy.equity_curve || [];
 const base = Number(strategy.equity)/(1+Number(strategy.return));
 const benchmarkMarks = new Map((strategy.forward_benchmark_curve || []).map(mark=>[mark.date,mark.equity]));
 const benchmarkBase = Number(strategy.benchmark_equity)/(1+Number(strategy.benchmark_return));
 let peak=base, maxDrawdown=0;
 const history = [];
 if(Number.isFinite(base)&&base>0){
  for(const mark of [...marks].sort((a,b)=>a.date.localeCompare(b.date))){
   if(!day(mark.date)||!Number.isFinite(mark.equity)||mark.equity<0)continue;
   peak=Math.max(peak,mark.equity);
   maxDrawdown=Math.max(maxDrawdown,100*(1-mark.equity/peak));
   const benchmarkEquity=benchmarkMarks.get(mark.date);
   history.push({date:mark.date,phase:phases[0],returnPct:100*(mark.equity/base-1),
    benchmark:benchmarkBase>0&&Number.isFinite(benchmarkEquity)?100*(benchmarkEquity/benchmarkBase-1):null,drawdown:maxDrawdown});
  }
 }
 if(day(strategy.as_of)&&Number.isFinite(strategy.return)&&Number.isFinite(strategy.max_drawdown)){
  const latest={date:strategy.as_of,phase:phases[0],returnPct:100*strategy.return,
   benchmark:Number.isFinite(strategy.benchmark_return)?100*strategy.benchmark_return:null,drawdown:100*Math.abs(strategy.max_drawdown)};
  return [...history.filter(mark=>mark.date<latest.date),latest];
 }
 return history;
}
const liveStrategies = (board?.strategies || []).map(strategy=>{
 const historical=strategy.backtest;
 const results=[strategy.status,historical?.start&&historical?.end?'Historical test: '+historical.start+' to '+historical.end:'',
  Number.isFinite(historical?.cagr)?'Historical CAGR: '+percent(100*historical.cagr):'',
  Number.isFinite(historical?.max_drawdown)?'Historical max drawdown: '+percent(100*Math.abs(historical.max_drawdown)):'',
  strategy.benchmark_key?'Forward benchmark: '+strategy.benchmark_key.replace(/^benchmark_/,'').toUpperCase():''].filter(Boolean).join('\n');
 return {id:'public-bot-'+strategy.id, title:strategy.display_name||strategy.name,
  category:categories[3],status:'In progress',evidence:'Experimental',confidence:'Unrated',
  date:day(strategy.as_of)?strategy.as_of:'',summary:strategy.why||'',risks:strategy.why_fail||'',results,
  sources:[site+'bots.html?id='+encodeURIComponent(strategy.id),strategy.source].filter(Boolean).join('\n'),
  history:buildForwardHistory(strategy)};
});
let view='Overview', visitor=true;
const publicViews = ['Overview','Site sections','Bot strategies','Compare results'];
function save(next){
 try {localStorage.setItem(key,JSON.stringify(next));data=next;return true;}
 catch {alert('Could not save to browser storage. Free some space or enable site storage and try again.');return false;}
}
function change(item,message){
 const found=data.items.some(x=>x.id===item.id);
 const items=found?data.items.map(x=>x.id===item.id?item:x):[item,...data.items];
 return save({...data,items,log:[{time:new Date().toISOString(),message},...data.log]});
}
function setView(next){
 view=next;$('search').value='';$('status-filter').value='All statuses';render();
}
$('mobile-nav').innerHTML=options(views,view);
$('status-filter').innerHTML=options(['All statuses',...statuses],'All statuses');
$('mobile-nav').onchange=e=>setView(e.target.value);
$('search').oninput=$('status-filter').onchange=()=>render();
$('visitor').onclick=()=>{visitor=!visitor;setView('Overview');};
$('add').onclick=()=>edit();
$('close').onclick=()=>$('dialog').close();
const eligible=x=>x.visitor && x.status==='Confirmed' && x.evidence==='Confirmed' && day(x.date) && x.sources.split(/\s+/).some(validUrl);
function newest(item,phase){return item.history.filter(s=>s.phase===phase).sort((a,b)=>b.date.localeCompare(a.date))[0];}
function resultCell(s){return s?'<span class="numbers '+(s.returnPct<0?'loss':'')+'">'+percent(s.returnPct)+'</span> <small>'+fmt(s.date)+'</small>':'<small>Awaiting forward data</small>';}
function render(){
 const visibleViews=visitor?publicViews:views;
 $('mobile-nav').innerHTML=options(visibleViews,view);
 $('nav').replaceChildren(...visibleViews.map(v=>{
  const button=document.createElement('button');button.textContent=v;button.setAttribute('aria-current',String(v===view));button.onclick=()=>setView(v);return button;
 }));
 $('visitor').textContent=visitor?'Manage workspace':'Visitor view';
 $('add').hidden=$('metrics').hidden=$('export').hidden=$('import').parentElement.hidden=$('storage-note').hidden=visitor;
 $('path-label').textContent=visitor?'SIFT PAPER RESEARCH':'SIFT WORKSPACE';
 $('heading').textContent=visitor?(view==='Overview'?'SIFT research':view):view==='Overview'?'Research desk':view;
 $('subtitle').textContent=visitor?'Explore forward paper results and the original strategy factsheets.':view==='Compare results'?'Review dated paper and backtest observations by strategy.':'Track SIFT research, paper results, and site improvements.';
 $('list-title').textContent=visitor?(view==='Overview'?'Latest paper results and site sections':view):view==='Overview'?'Research & improvements':view;
 $('metrics').innerHTML=[
  ['Tracked items',data.items.filter(x=>x.status!=='Archived').length],
  ['Planned',data.items.filter(x=>x.status==='Planned').length],
  ['In progress',data.items.filter(x=>x.status==='In progress').length],
  ['Drawdown limit','10%']
 ].map(([label,n])=>'<div class="metric"><strong>'+n+'</strong>'+label+'</div>').join('');
 $('filters').hidden=view==='Changelog';$('status-filter').hidden=visitor;
 const query=$('search').value.trim().toLowerCase(),status=$('status-filter').value;
 const items=(visitor?[...liveStrategies,...published,...data.items.filter(eligible)]:data.items).filter(x=>{
  if(view==='Planned queue' && !['Planned','In progress'].includes(x.status))return false;
  if(categories.includes(view) && x.category!==view)return false;
  if(status!=='All statuses' && x.status!==status)return false;
  return [x.title,x.summary,x.category].some(v=>v.toLowerCase().includes(query));
 });
 if(visitor)items.sort((a,b)=>b.date.localeCompare(a.date));
 if(view==='Changelog'){
  $('content').innerHTML=data.log.map(x=>'<div class="log"><strong>'+esc(x.message)+'</strong><p>'+esc(format(x.time))+'</p></div>').join('')||'<p class="empty">New items, edits, and result entries will appear here.</p>';return;
 }
 if(view==='Compare results'){
  const rows=items.flatMap(x=>x.history.map(s=>({...s,title:x.title}))).sort((a,b)=>b.date.localeCompare(a.date));
  $('content').innerHTML=historyTable(rows,true);return;
 }
 $('content').innerHTML=items.map((x,i)=>{
  const paper=['Bot strategies','Paper trading'].includes(x.category);
  const latest=newest(x,phases[0]);
  return '<button class="row" data-row="'+i+'"><span class="name">'+esc(x.title)+'<small>'+esc(x.category)+(paper?' · Forward paper test':' · '+fmt(x.date))+'</small></span><span class="status-cell">'+badge(visitor?x.evidence:x.status)+'</span><span>'+(paper?resultCell(latest)+(latest?.drawdown>=10?'<span class="badge breach">Pause</span>':''):'<small>'+esc(x.evidence)+'</small>')+'</span></button>';
 }).join('')||'<p class="empty">'+('No items match this view.')+'</p>';
 $('content').querySelectorAll('[data-row]').forEach(b=>b.onclick=()=>show(items[Number(b.dataset.row)]));
}
function historyTable(rows,includeTitle=false){
 if(!rows.length)return '<p class="empty">No dated results recorded yet.</p>';
 return '<div class="scroll"><table><thead><tr>'+(includeTitle?'<th>Item</th>':'')+'<th>Date</th><th>Test</th><th>Return</th><th>Benchmark</th><th>Max drawdown</th></tr></thead><tbody>'+
 rows.map(s=>'<tr>'+(includeTitle?'<td>'+esc(s.title)+'</td>':'')+'<td>'+fmt(s.date)+'</td><td>'+esc(s.phase)+'</td><td>'+percent(s.returnPct)+'</td><td>'+percent(s.benchmark)+'</td><td class="'+(s.drawdown>=10?'breach':'')+'">'+Number(s.drawdown).toFixed(2)+'%'+(s.drawdown>=10?' · Pause':'')+'</td></tr>').join('')+'</tbody></table></div>';
}
function openDialog(title,html){
 $('dialog-title').textContent=title;$('detail').innerHTML=html;
 if(!$('dialog').open)$('dialog').showModal();
 $('dialog').scrollTop=0;
}
function block(title,body){return '<section class="detail-block"><h3>'+title+'</h3><p>'+esc(body||'Pending')+'</p></section>';}
function show(item){
 const links=item.sources.split(/\s+/).filter(validUrl).map(link=>'<a target="_blank" rel="noopener noreferrer" href="'+esc(link)+'">'+esc(link)+'</a>').join('<br>');
 const metrics=['Bot strategies','Backtests','Paper trading'].includes(item.category)||item.history.length;
 const paused=phases.some(p=>newest(item,p)?.drawdown>=10);
 openDialog(item.title,'<div class="meta">'+badge(item.status)+badge(item.evidence)+badge(item.confidence+' confidence')+'</div><p>'+esc(item.category)+' · '+fmt(item.date)+'</p>'+
 block('Summary / why we picked this',item.summary)+block('Results',item.results)+block('Risks',item.risks)+
 '<section class="detail-block"><h3>Sources</h3>'+(links||'<p>Sources pending</p>')+'</section>'+
 (metrics?'<section class="detail-block"><h3>Performance history</h3>'+(paused?'<p class="loss">Drawdown limit reached. Pause the affected paper test and review.</p>':'')+historyTable([...item.history].sort((a,b)=>b.date.localeCompare(a.date)))+'</section>':'')+
 (visitor?'':'<div class="actions"><button id="edit-item">Edit item</button>'+(metrics?'<button class="secondary" id="record">Log result</button>':'')+
 '<label class="field">Workflow status<select id="move">'+options(statuses,item.status)+'</select></label></div>'));
 if(visitor)return;
 $('edit-item').onclick=()=>edit(item);
 if(metrics)$('record').onclick=()=>record(item);
 $('move').onchange=e=>{
  const next={...item,status:e.target.value};
  if(change(next,item.title+' moved from '+item.status+' to '+next.status)){render();show(next);}else e.target.value=item.status;
 };
}
const field=(label,html,wide=false)=>'<label class="field'+(wide?' wide':'')+'">'+label+html+'</label>';
const input=(name,value='',attrs='')=>'<input name="'+name+'" value="'+esc(value)+'" '+attrs+'>';
const select=(name,values,value)=>'<select name="'+name+'">'+options(values,value)+'</select>';
const area=(name,value)=>'<textarea name="'+name+'">'+esc(value)+'</textarea>';
function edit(item){
 const old=item||{title:'',category:categories.includes(view)?view:view==='Planned queue'?categories[1]:categories[0],status:'Planned',evidence:'Experimental',confidence:'Unrated',date:today(),sources:'',summary:'',results:'',risks:'',visitor:false};
 openDialog(item?'Edit item':'New item','<form id="editor"><div class="grid">'+
 field('Title',input('title',old.title,'required maxlength="150"'),true)+field('Section',select('category',categories,old.category))+
 field('Date',input('date',old.date,'type="date"'))+field('Workflow status',select('status',statuses,old.status))+
 field('Evidence',select('evidence',evidence,old.evidence))+field('Confidence',select('confidence',confidence,old.confidence))+
 field('Summary / why we picked this',area('summary',old.summary),true)+field('Results',area('results',old.results),true)+
 field('Risks',area('risks',old.risks),true)+field('Source URLs (one per line)',area('sources',old.sources),true)+
 '<label class="wide"><input name="visitor" type="checkbox" '+(old.visitor?'checked':'')+'> Show in this browser’s visitor view once confirmed and sourced</label>'+
 '</div><div class="actions"><button>Save item</button><button type="button" class="secondary" id="cancel">Cancel</button></div></form>');
 $('cancel').onclick=()=>item?show(item):$('dialog').close();
 $('editor').onsubmit=e=>{
  e.preventDefault();
  const fields=Object.fromEntries(new FormData(e.target));
  const next={...fields,title:fields.title.trim(),visitor:fields.visitor==='on',id:item?.id||crypto.randomUUID(),history:item?.history||[]};
  if(!next.title){alert('Enter a title.');return;}
  if(next.sources.trim()&&!next.sources.trim().split(/\s+/).every(validUrl)){alert('Enter valid HTTP or HTTPS source URLs.');return;}
  const action=!item?'Added':item.status===next.status?'Updated':'Updated status from '+item.status+' to '+next.status+' for';
  if(change(next,action+' '+next.title)){render();show(next);}
 };
}
function record(item){
 openDialog('Log result','<form id="result"><div class="grid">'+field('Observation date',input('date',today(),'type="date" required'))+
 field('Test type',select('phase',phases,item.category==='Backtests'?phases[1]:phases[0]))+
 field('Strategy return (%)',input('returnPct','','type="number" step="any" required'))+
 field('Benchmark return (%)',input('benchmark','','type="number" step="any"'))+
 field('Maximum drawdown (%)',input('drawdown','','type="number" step="any" min="0" max="100" required'))+
 '</div><p>A drawdown of 10% or higher flags the test for pause.</p><div class="actions"><button>Save result</button><button class="secondary" type="button" id="cancel">Cancel</button></div></form>');
 $('cancel').onclick=()=>show(item);
 $('result').onsubmit=e=>{
  e.preventDefault();
  const f=Object.fromEntries(new FormData(e.target));
  const sample={date:f.date,phase:f.phase,returnPct:Number(f.returnPct),benchmark:f.benchmark===''?null:Number(f.benchmark),drawdown:Number(f.drawdown)};
  const duplicate=item.history.some(s=>s.date===sample.date&&s.phase===sample.phase);
  if(duplicate&&!confirm('Replace the result for this date and test type?'))return;
  const history=item.history.filter(s=>s.date!==sample.date||s.phase!==sample.phase);
  const next={...item,history:[...history,sample]};
  const message=(duplicate?'Revised ':'Logged ')+f.phase.toLowerCase()+' for '+item.title+' ('+fmt(sample.date)+')'+(sample.drawdown>=10?' · drawdown limit reached':'');
  if(change(next,message)){render();show(next);}
 };
}
$('export').onclick=()=>{
 const url=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));
 const a=document.createElement('a');a.href=url;a.download='sift-research-backup.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
};
$('import').onchange=async e=>{
 const file=e.target.files[0];e.target.value='';
 if(!file)return;
 try{
  const incoming=JSON.parse(await file.text());
  if(!valid(incoming))throw Error('Invalid backup');
  if(!confirm('Replace this browser’s SIFT workspace with the backup?'))return;
  if(save(incoming)){render();$('notice').textContent='Backup restored.';}
 }catch{$('notice').textContent='This file is not a valid SIFT backup.';}
};
render();
if ('serviceWorker' in navigator) {
  navigator.serviceWorker.register('../sw.js').catch(function () {});
}
