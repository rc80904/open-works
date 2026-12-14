import {$,$$,api,state,icon,esc,btn,guard,bind,each,toast,dialog,close,active,refreshMeta,setTheme,delay,empty,link,mount,heading,queryString} from './ui.js';
import {home,statistics} from './dashboard.js';
import {browse,collections,roots,graph,showWord} from './library.js';
import {studyPage,trainingPage} from './learn.js';
import {importPage,settingsPage} from './manage.js';

const groups=[
 ['',[['home','首页概览','home']]],
 ['学习',[['daily','每日新词','sun'],['due','到期复习','clock'],['training','专项训练','target']]],
 ['词汇库',[['words','全部词汇','book'],['roots','词根词族','roots'],['graph','词根知识图谱','graph'],['collections','我的词库','folder']]],
 ['管理',[['stats','学习统计','chart'],['import','导入与导出','swap'],['settings','系统设置','settings']]],
];
const titles=Object.fromEntries(groups.flatMap(([,items])=>items.map(([k,t])=>[k,t])));
const pages={home,daily:studyPage,due:studyPage,training:trainingPage,words:browse,roots,graph,collections,stats:statistics,import:importPage,settings:settingsPage};
$('#collapse').innerHTML=icon('menu');$('#search-icon').innerHTML=icon('search');$('#notifications').innerHTML=icon('bell');
$('#shell').classList.toggle('collapsed',localStorage.getItem('lexora.sidebar')==='folded');
bind('#collapse','click',()=>{
 const folded=$('#shell').classList.toggle('collapsed');
 $('#collapse').setAttribute('aria-expanded',String(!folded));
 localStorage.setItem('lexora.sidebar',folded?'folded':'open');
});
function syncNav(key){
 $('#nav').innerHTML=groups.map(([group,items])=>(group?'<div class="nav-group">'+group+'</div>':'')+items.map(([id,title,glyph])=>
 '<a class="nav-item" href="#'+id+'" aria-label="'+title+'" title="'+title+'" '+(key===id?'aria-current="page"':'')+'>'+icon(glyph)+'<span>'+title+'</span></a>').join('')).join('');
 $('#crumb').textContent=titles[key];document.title=titles[key]+' · Lexora';
}
async function page(){
 const [name,q='']=(location.hash.slice(1)||'home').split('?');
 const key=pages[name]?name:'home';
 const version=++state.version;
 for(const f of state.cleanups.splice(0)) f();
 state.page=key;state.keys=null;
 if($('#modal').open)close();
 window.scrollTo(0,0);
 if(!state.settings){
  try{state.settings=await api('/settings');setTheme(state.settings);await refreshMeta();}
  catch(error){mount(heading('无法连接 Lexora')+empty('refresh',error.message,'请确认 Start.bat 已启动服务器。',btn('重试','id="retry-page"')));bind('#retry-page','click',page);return;}
 }
 if(!active(version))return;
 syncNav(key);
 mount(heading(titles[key])+'<div class="loading" aria-label="加载中"><i></i><i></i><i></i></div>');
 try{await pages[key](new URLSearchParams(q),version,key);}
 catch(error){if(active(version)){mount(heading(titles[key])+empty('refresh','页面暂时无法加载',error.message,btn('重试','id="retry-page"')));bind('#retry-page','click',page);}}
}
window.addEventListener('hashchange',page);
window.addEventListener('lexora-reload',page);
document.body.addEventListener('click',guard(async e=>{
 const target=e.target.closest('[data-word]');
 if(target)await showWord(Number(target.dataset.word));
 const date=e.target.closest('[data-date]');
 if(date)await showDate(date.dataset.date);
}));
async function showDate(date){
 const data=await api('/day?date_='+encodeURIComponent(date));
 dialog(date+' 学习详情',data.reviews.length||data.training.length?'<div class="stack">'+[
  ...data.reviews.map(r=>[r,'记忆评价 · '+['','不认识','模糊认识','认识','完全掌握'][r.rating]]),
  ...data.training.map(r=>[r,(r.mode==='spelling'?'拼写':'听音')+' · '+(r.correct?'正确':'错误')])
 ].map(([r,label])=>'<div class="list-line">'+btn(r.display,'data-word="'+r.id+'"')+'<span class="muted">'+esc(label)+'</span></div>').join('')+'</div>':empty('calendar','当天没有学习记录'));
}
function openSearch(){
 const modal=dialog('搜索词汇','<input id="command-search" type="search" autocomplete="off" placeholder="输入单词或中文释义" aria-label="搜索词汇" autofocus><div id="command-results" class="section-gap"><p class="muted">输入内容开始搜索。</p></div>');
 const input=$('#command-search');
 let request=0;
 const lookup=delay(guard(async()=>{
  const term=input.value.trim(),seq=++request;
  const target=$('#command-results');if(!target)return;
  if(!term){target.textContent='输入内容开始搜索。';return;}
  const result=await api('/words?'+queryString({q:term,limit:12}));
  if(seq!==request||!target.isConnected||input.value.trim()!==term)return;
  target.innerHTML=result.words.length?result.words.map(w=>'<div class="list-line">'+btn(w.display,'data-word="'+w.id+'"')+'<span class="muted truncated">'+esc((w.fields.definitions||[]).find(d=>d.zh)?.zh||'')+'</span></div>').join('')+
    '<div class="section-gap">'+link('在全部词汇中查看','#words?q='+encodeURIComponent(term))+'</div>':empty('search','没有找到词汇');
 }));
 input.addEventListener('input',lookup);input.focus();
 modal.addEventListener('close',()=>$('#search-open').focus(),{once:true});
}
bind('#search-open','click',openSearch);
bind('#notifications','click',async()=>{
 const s=await api('/stats');
 dialog('通知','<div class="stack">'+[
  [s.due?'有 '+s.due+' 个词到期':'当前没有到期词汇','#due','查看到期复习'],
  [s.task.total>s.task.done?'今日还有 '+(s.task.total-s.task.done)+' 个新词待学':'今日没有待学的新词','#daily','查看每日新词'],
 ].map(([t,url,label])=>'<div class="list-line"><span class="spacer">'+esc(t)+'</span>'+link(label,url)+'</div>').join('')+
 '<p class="muted small">系统提醒可在设置中开启。浏览器桌面通知需要授权并保持 Lexora 页面打开。</p></div>');
 each('#modal a','click',close);
});
const MODS=new Set(['Control','Shift','Alt','Meta']);
let modifier=null;
const typed=e=>Boolean(e.target.closest?.('input,textarea,select,[contenteditable=true]'));
function chord(e){
 const key=e.code==='Space'?'Space':e.key.length===1?e.key.toLowerCase():e.key;
 if(MODS.has(e.key)) return e.key;
 return (e.ctrlKey?'Ctrl+':'')+(e.altKey?'Alt+':'')+(e.shiftKey?'Shift+':'')+(e.metaKey?'Meta+':'')+key;
}
function match(binding,key){return (binding||'').split(',').some(v=>v.trim().toLowerCase()===key.toLowerCase());}
function action(e,key){
 const config=state.settings?.keys||{};
 if(match(config.search||'Ctrl+k',key)){e.preventDefault();openSearch();return;}
 if(match(config.close||'Escape',key)&&$('#modal').open){e.preventDefault();close();return;}
 if(typed(e)||$('#modal').open)return;
 for(const [name,method] of Object.entries(state.keys||{})){
  if(match(config[name],key)){e.preventDefault();guard(method)(e);return;}
 }
}
document.addEventListener('keydown',e=>{
 if(e.repeat)return;
 if(MODS.has(e.key)){
  if(modifier){modifier=null;return;}
  if(!typed(e)&&!$('#modal').open&&[e.ctrlKey,e.altKey,e.shiftKey,e.metaKey].filter(Boolean).length===1)modifier=e.key;
  return;
 }
 modifier=null;
 if(e.target.closest?.('button,a')&&(e.key==='Enter'||e.key===' ')&&!state.keys)return;
 action(e,chord(e));
},true);
document.addEventListener('keyup',e=>{if(MODS.has(e.key)&&modifier===e.key){modifier=null;action(e,e.key);}},true);
window.addEventListener('blur',()=>modifier=null);
window.addEventListener('hashchange',()=>modifier=null);
document.addEventListener('visibilitychange',()=>modifier=null);
let checking=false;
async function checkReminder(){
 const settings=state.settings;
 if(checking||!settings?.remind||!('Notification' in window)||Notification.permission!=='granted')return;
 const d=new Date(),time=d.toTimeString().slice(0,5);
 if(time<settings.remind_at)return;
 checking=true;
 try{
  const s=await api('/stats');
  if(!navigator.locks)return;
  await navigator.locks.request('lexora-reminder',async()=>{
   if(localStorage.getItem('lexora.notified')===s.today||(!s.due&&s.task.done===s.task.total))return;
   const n=new Notification('Lexora 学习提醒',{body:'到期 '+s.due+' 词 · 今日新词剩余 '+Math.max(0,s.task.total-s.task.done)+' 词',tag:'lexora-'+s.today});
   n.onclick=()=>{window.focus();location.hash=s.due?'due':'daily';n.close();};
   localStorage.setItem('lexora.notified',s.today);
  });
 }catch(error){console.debug('Reminder unavailable',error);}
 finally{checking=false;}
}
setInterval(checkReminder,60000);
await page();
checkReminder();

