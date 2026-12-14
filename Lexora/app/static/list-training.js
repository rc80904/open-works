import {$,$$,api,active,state,esc,btn,link,badge,heading,panel,empty,terms,queryString,mount,bind,guard,toast,speak,uid,labels,onCleanup} from './ui.js';
import {batchDialog} from './library.js';

const ROW=54,CHUNK=100;
const levels=['again','hard','good','easy'];

export async function listTraining(params,version,makeClock){
 const scope={collection:Number(params.get('collection'))||0,root:Number(params.get('root'))||0,paused:false};
 const revealed=new Set(),selected=new Set(),history=[];
 const time=makeClock();
 const pages=new Map(),requests=new Map();
 let total=0,index=0,busy=false,frame=0,scroll,inner,renderEpoch=0;
 async function page(start){
  const chunk=Math.floor(start/CHUNK);
  if(pages.has(chunk))return pages.get(chunk);
  if(requests.has(chunk))return requests.get(chunk);
  const task=api('/words?'+queryString({...scope,offset:chunk*CHUNK,limit:CHUNK})).then(result=>{
   pages.set(chunk,result);
   while(pages.size>14)pages.delete(pages.keys().next().value);
   return result;
  }).finally(()=>requests.delete(chunk));
  requests.set(chunk,task);
  return task;
 }
 async function wordAt(position){return (await page(position)).words[position%CHUNK];}
 function updateButtons(){
  const batch=$('#train-batch'),undo=$('#list-undo');
  batch.disabled=!selected.size;batch.textContent='多选操作 · '+selected.size;
  undo.disabled=!history.length;
 }
 function markFocus(){
  for(const row of $$('[data-row]',inner))row.classList.toggle('active',Number(row.dataset.row)===index);
 }
 async function draw(focus=false){
  if(!scroll?.isConnected)return;
  const gen=++renderEpoch;
  const pos=scroll.scrollTop;
  const start=Math.max(0,Math.floor(pos/ROW)-4),end=Math.min(total,Math.ceil((pos+scroll.clientHeight)/ROW)+5);
  const chunks=new Map();
  for(let chunk=Math.floor(start/CHUNK);chunk<=Math.floor((end-1)/CHUNK);chunk++) {
   chunks.set(chunk,await page(chunk*CHUNK));
  }
  if(gen!==renderEpoch||!active(version))return;
  const currentFocus=document.activeElement?.dataset.row;
  inner.innerHTML=Array.from({length:end-start},(_,i)=>{
   const n=start+i,w=chunks.get(Math.floor(n/CHUNK))?.words[n%CHUNK];
   if(!w)return '';
   return '<div class="v-row list-row '+(n===index?'active':'')+'" role="row" aria-rowindex="'+(n+2)+'" tabindex="0" data-row="'+n+'" style="top:'+(n*ROW)+'px">'+
    '<span role="cell"><input type="checkbox" data-pick="'+w.id+'" aria-label="选择 '+esc(w.display)+'" '+(selected.has(w.id)?'checked':'')+'></span>'+
    '<span role="cell"><button class="word-link" data-word="'+w.id+'">'+esc(w.display)+'</button></span><span role="cell">'+
    '<button data-show="'+n+'" title="'+esc(revealed.has(w.id)?terms(w):'显示释义')+'">'+esc(revealed.has(w.id)?terms(w)||'缺少释义':'显示释义')+
    '</button></span><span role="cell">'+badge(w.state)+'</span></div>';
  }).join('');
  if(focus||currentFocus!=null)$('[data-row="'+index+'"]',inner)?.focus({preventScroll:true});
 }
 async function setIndex(next,redraw=true){
  index=Math.max(0,Math.min(next,total-1));
  if(index*ROW<scroll.scrollTop)scroll.scrollTop=index*ROW;
  if((index+1)*ROW>scroll.scrollTop+scroll.clientHeight)scroll.scrollTop=(index+1)*ROW-scroll.clientHeight;
  if(redraw)await draw(true);
 }
 async function judge(rating){
  if(busy||!total)return;
  busy=true;
  try{
   const w=await wordAt(index);
   if(!w)return;
   const r=await api('/study/grade',{word:w.id,rating,mode:'list',token:uid(),revision:w.learn_rev,duration:time.value()});
   history.push({event:r.id,index});
   pages.delete(Math.floor(index/CHUNK));
   await setIndex(index+1);time.reset();updateButtons();
  }finally{busy=false;}
 }
 async function undo(){
  if(busy||!history.length)return;
  busy=true;
  try{
   const prev=history.at(-1);
   await api('/study/undo/'+prev.event,{});history.pop();
   pages.delete(Math.floor(prev.index/CHUNK));
   await setIndex(prev.index);updateButtons();toast('已撤销上次评价');
  }finally{busy=false;}
 }
 async function toggle(i){
  if(!total)return;
  index=i;const w=await wordAt(i);if(!w)return;
  revealed.has(w.id)?revealed.delete(w.id):revealed.add(w.id);await draw(true);
 }
 total=(await page(0)).total;
 if(!active(version))return;
 const ratingBtns=levels.map((key,i)=>'<button data-grade="'+(i+1)+'" class="'+(i===2?'primary':'')+'">'+labels[key]+' <kbd>'+esc(state.settings.keys[key])+'</kbd></button>').join('');
 mount(heading('批量列表标记','选中一行后可按评价键。正式评价之后自动移到下一行。',link('返回专项训练','#training'))+
  '<div class="toolbar"><strong>'+total.toLocaleString('zh-CN')+' 词</strong><span class="spacer"></span>'+btn('多选操作 · 0','id="train-batch" disabled')+
  btn('撤销','id="list-undo" disabled')+'</div>'+
  (total?'<div class="panel scroll-table"><div class="v-outer" role="table" aria-label="批量评价列表" aria-rowcount="'+(total+1)+'">'+
   '<div class="v-head list-row" role="row"><span role="columnheader">选取</span><span role="columnheader">单词</span><span role="columnheader">释义</span><span role="columnheader">熟悉度</span></div>'+
   '<div class="v-scroll" tabindex="0" aria-label="滚动批量评价列表"><div class="v-inner" style="height:'+total*ROW+'px"></div></div></div></div>'+
   '<div class="learn-ratings">'+ratingBtns+'</div>':panel(empty('list','没有可用词汇'))));
 if(!total)return;
 scroll=$('.v-scroll');inner=$('.v-inner');
 onCleanup(()=>cancelAnimationFrame(frame));
 scroll.addEventListener('scroll',()=>{
  cancelAnimationFrame(frame);
  frame=requestAnimationFrame(guard(async()=>{if(!busy)await draw();}));
 },{passive:true});
 inner.addEventListener('focusin',e=>{
  const row=e.target.closest('[data-row]');
  if(row){index=Number(row.dataset.row);markFocus();}
 });
 inner.addEventListener('click',guard(async e=>{
  const row=e.target.closest('[data-row]');if(!row)return;
  index=Number(row.dataset.row);
  const action=e.target.closest('[data-show]');
  if(action)await toggle(index);
  else if(!e.target.closest('button,input'))row.focus();
 }));
 inner.addEventListener('change',e=>{
  const id=Number(e.target.dataset.pick);if(!id)return;
  e.target.checked?selected.add(id):selected.delete(id);updateButtons();
 });
 scroll.addEventListener('keydown',guard(async e=>{
  if(!['ArrowDown','ArrowUp'].includes(e.key)||e.target.matches('input'))return;
  e.preventDefault();await setIndex(index+(e.key==='ArrowDown'?1:-1));
 }));
 state.keys={again:()=>judge(1),hard:()=>judge(2),good:()=>judge(3),easy:()=>judge(4),reveal:()=>toggle(index),
  audio:async()=>{const w=await wordAt(index);if(w)speak(w,'uk',1,state.settings.online);},undo};
 for(const b of $$('[data-grade]'))b.addEventListener('click',guard(()=>judge(Number(b.dataset.grade))));
 bind('#list-undo','click',undo);
 bind('#train-batch','click',()=>batchDialog([...selected],scope.collection,async()=>{
  selected.clear();pages.clear();await draw(true);updateButtons();
 }));
 await draw();
}

