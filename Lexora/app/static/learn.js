import {$,$$,api,active,state,esc,btn,link,icon,badge,field,input,select,collectionOpts,tagOpts,heading,panel,section,empty,progress,formatDate,terms,route,queryString,mount,bind,each,guard,onCleanup,dialog,close,toast,formData,speak,renderSenses,uid,labels} from './ui.js';
import {listTraining} from './list-training.js';

const ratings=['again','hard','good','easy'];
const fallbackKeys=['1','2','3','4'];
const rateButton=(level,i,disabled)=>'<button data-grade="'+(i+1)+'" class="'+(i===2?'primary':'')+'" '+(disabled?'disabled':'')+'>'+
 esc(labels[level])+' <kbd>'+esc((state.settings.keys[level]||fallbackKeys[i]).split(',').map(key=>key==='Control'?'Ctrl':key).join(' / '))+'</kbd></button>';
function clock(){
 let total=0,mark=performance.now(),engaged=document.hasFocus()&&!document.hidden;
 const tick=()=>{
  if(engaged)total+=Math.min(30000,Math.max(0,performance.now()-mark));
  mark=performance.now();engaged=document.hasFocus()&&!document.hidden;
 };
 for(const e of ['visibilitychange','focus','blur'])window.addEventListener(e,tick,true);
 const ping=e=>{if(e.isTrusted)tick();};
 for(const e of ['keydown','pointerdown'])window.addEventListener(e,ping,true);
 onCleanup(()=>{
  for(const e of ['visibilitychange','focus','blur'])window.removeEventListener(e,tick,true);
  for(const e of ['keydown','pointerdown'])window.removeEventListener(e,ping,true);
 });
 return {reset(){mark=performance.now();total=0;},value(){tick();return Math.round(total/1000);}};
}
const modes=[
 ['cards','单词卡片','看词、回想并给出正式熟悉度评价。','book'],
 ['list','批量列表标记','在列表中连续标记，也可以批量管理词汇。','list'],
 ['spelling','拼写测试','根据释义、例句或语音输入词汇。','keyboard'],
 ['listening','听音辨词','播放发音后拼写，或选择匹配的释义。','sound'],
];
function settingsExtra(){
 dialog('追加今日新词','<form id="extra-review" class="stack">'+field('追加数量',input('number',20,'number','min="1" max="1000" required'))+
  field('词库范围',select('collection',collectionOpts('按默认学习范围')))+field('标签范围',select('tag',tagOpts()))+
  btn('追加任务','class="primary" type="submit"')+'</form>');
}
function cardContent(w,revealed){
 const f=w.fields;
 if(!revealed)return '<p class="muted">先试着回想这个单词的意思，再显示答案。</p>';
 return renderSenses(f,8)+(f.examples?.length?'<div><h3>例句</h3><p>'+esc(f.examples[0].en)+'</p><p class="muted">'+esc(f.examples[0].zh)+'</p></div>':'')+
  (f.morphology||f.related?'<p class="muted small">'+esc([f.morphology,f.related].filter(Boolean).join(' · '))+'</p>':'');
}
export async function studyPage(params,version,mode){
 let queue,w,revealed=false,busy=false,finished=0,pin=null,blankTimer;
 const undoHistory=[];
 const scope={
  collection:Number(params.get('collection'))||0,root:Number(params.get('root'))||0,
 };
 const offsetKey='lexora.cards.'+scope.collection+'.'+scope.root;
 const time=clock();
 let offset=mode==='cards'?Math.max(0,Number(localStorage.getItem(offsetKey))||0):0;
 onCleanup(()=>clearTimeout(blankTimer));
 async function load(){
  if(mode==='cards'){
   const data=await api('/words?'+queryString({...scope,paused:false,offset,limit:1}));
   queue={word:data.words[0],total:data.total,done:offset};
  }else{
   queue=await api('/study?'+queryString({mode,...scope}));
  }
  if(!active(version))return;
  w=queue.word;
  revealed=mode==='daily'&&w&&!w.retry;
  pin=null;time.reset();render();
 }
 async function grade(rating){
  if(!w||!revealed||busy)return;
  busy=true;
  const item=w;pin ||= uid();
  try{
   const result=await api('/study/grade',{word:item.id,rating,mode,token:pin,revision:item.learn_rev,duration:time.value(),task_day:item.task_day||null});
   if(!result.undone)undoHistory.push({id:result.id,offset});
   finished++;
   if(mode==='cards'){offset++;localStorage.setItem(offsetKey,String(offset));}
   await load();
  }catch(error){
   if(error.message.includes('已变化')||error.message.includes('尚未到期'))await load();
   throw error;
  }finally{busy=false;}
 }
 async function undo(){
  if(!undoHistory.length||busy)return;
  busy=true;
  try{
   const event=undoHistory.at(-1);
   await api('/study/undo/'+event.id,{});
   undoHistory.pop();finished=Math.max(0,finished-1);
   if(mode==='cards'){offset=event.offset;localStorage.setItem(offsetKey,String(offset));}
   await load();toast('已撤销上次评价');
  }finally{busy=false;}
 }
 function toggle(){
  if(!w)return;
  revealed=!revealed;
  $('#card-answer').innerHTML=cardContent(w,revealed);
  $('#reveal-answer').textContent=revealed?'隐藏释义':'显示释义';
  for(const button of $$('[data-grade]'))button.disabled=!revealed;
 }
 function render(){
  const title=mode==='daily'?'每日新词':mode==='due'?'到期复习':'单词卡片';
  const subtitle=mode==='daily'?'今日新词进度会自动保存。错词达到再次学习时间后会进入本轮回顾。':
   mode==='due'?'先主动回想，再打开释义并给出评价。':'按当前词库或词族顺序浏览并评价。';
  const extra=mode==='daily'?btn('追加新词','id="extra"','plus'):mode==='cards'?btn('从头学习','id="cards-restart"','refresh'):'';
  const top='<div class="study-top"><div class="toolbar"><strong>'+
   (mode==='due'?'待复习 '+queue.total+' 词 · 本轮完成 '+finished:'已完成 '+Math.min(queue.done||0,queue.total)+' / '+queue.total)+
   '</strong><span class="spacer"></span>'+btn('撤销','id="undo-study" '+(undoHistory.length?'':'disabled'))+'</div>'+
   progress(mode==='due'?finished:queue.done||0,mode==='due'?queue.total+finished:queue.total,'学习进度')+'</div>';
  let content;
  if(!w){
   const text=mode==='daily'&&queue.wrong?'错词将在 '+formatDate(queue.next)+' 后出现。可先完成其它任务。':
    mode==='due'?'到期词汇会按各自的记忆计划出现在这里。':'导入词汇或追加任务后即可继续。';
   content=panel(empty(mode==='due'?'clock':'book',mode==='daily'&&queue.wrong?'等待错词回顾':mode==='due'?'当前没有到期词汇':'这一轮词汇已完成',text,
     link('导入词汇','#import')+(mode!=='due'?link('到期复习','#due'):link('每日新词','#daily'))),'study-card');
   if(mode==='daily'&&queue.wrong&&queue.next){
    clearTimeout(blankTimer);
    blankTimer=setTimeout(guard(load),Math.min(60000,Math.max(2000,new Date(queue.next).getTime()-Date.now()+100)));
   }
  }else{
   const f=w.fields,ipa=f.ipa_uk||f.ipa||f.ipa_us;
   content='<section class="panel study-card"><div class="toolbar">'+(w.retry?'<span class="status again">错词回顾</span>':badge(w.state))+
    '<span class="spacer"></span>'+btn('英音','id="study-audio"','sound')+btn('美音','id="study-us"','sound')+
    btn('词汇详情','data-word="'+w.id+'"')+'</div><h2 class="headword" lang="en">'+esc(w.display)+'</h2>'+
    (ipa?'<p class="muted mono">/'+esc(ipa)+'/</p>':'')+
    '<div id="card-answer" aria-live="polite">'+cardContent(w,revealed)+'</div>'+
    '<div class="actions">'+btn(revealed?'隐藏释义':'显示释义','id="reveal-answer"')+'<kbd>Space</kbd></div></section>'+
    '<div class="learn-ratings">'+ratings.map((key,i)=>rateButton(key,i,!revealed)).join('')+'</div>';
  }
  mount(heading(title,subtitle,extra)+top+content);
  const audio=accent=>{if(w)speak(w,accent,1,state.settings.online);};
  state.keys={again:()=>grade(1),hard:()=>grade(2),good:()=>grade(3),easy:()=>grade(4),reveal:toggle,audio:()=>audio('uk'),undo};
  bind('#undo-study','click',undo);
  bind('#reveal-answer','click',toggle);
  bind('#study-audio','click',()=>audio('uk'));bind('#study-us','click',()=>audio('us'));
  each('[data-grade]','click',(_,el)=>grade(Number(el.dataset.grade)));
  bind('#cards-restart','click',async()=>{offset=0;localStorage.removeItem(offsetKey);await load();});
  bind('#extra','click',()=>{
   settingsExtra();
   bind('#extra-review','submit',async e=>{
    e.preventDefault();const f=formData(e.currentTarget);
    await api('/study/extra?'+queryString({number:f.number,collection:f.collection,tag:f.tag}),{});
    close();await load();toast('已追加可用的新词');
   });
  });
 }
 await load();
}

const shuffled=a=>[...a].map(v=>[Math.random(),v]).sort((a,b)=>a[0]-b[0]).map(([,v])=>v);
function errChars(answer,correct){
 const a=[...answer],b=[...correct],dp=Array.from({length:a.length+1},()=>new Uint16Array(b.length+1));
 for(let i=a.length;i>=0;i--)for(let j=b.length;j>=0;j--){
  if(i===a.length)dp[i][j]=b.length-j;
  else if(j===b.length)dp[i][j]=a.length-i;
  else dp[i][j]=a[i].toLowerCase()===b[j].toLowerCase()?dp[i+1][j+1]:1+Math.min(dp[i+1][j],dp[i][j+1],dp[i+1][j+1]);
 }
 let out='',i=0,j=0;
 while(i<a.length||j<b.length){
  const match=a[i]?.toLowerCase()===b[j]?.toLowerCase();
  if(i<a.length&&j<b.length&&(match||dp[i][j]===1+dp[i+1][j+1])){out+='<span class="'+(match?'correct-char':'wrong-char')+'">'+esc(a[i++])+'</span>';j++;}
  else if(i<a.length&&(j>=b.length||dp[i][j]===1+dp[i+1][j]))out+='<span class="wrong-char">'+esc(a[i++])+'</span>';
  else{out+='<span class="wrong-char" title="漏写 '+esc(b[j++])+'">_</span>';}
 }
 return out;
}
async function testTraining(params,version,mode){
 const storageKey='lexora.practice.'+mode+'.'+(params.get('collection')||'0');
 const time=clock();
 let data,index=0,result=null,right=0,busy=false,inputMode=mode==='spelling'?'meaning':'audio',accent='uk',speed=1;
 try {
  const saved=JSON.parse(sessionStorage.getItem(storageKey)||'null');
  if(saved&&!params.has('retry'))({data,index,right,inputMode,accent,speed,result}=saved);
 } catch {data=null;}
 const stash=()=>sessionStorage.setItem(storageKey,JSON.stringify({data,index,right,inputMode,accent,speed,result}));
 async function start(retry){
  data=await api('/training?'+queryString({collection:params.get('collection')||0,retry,mode}));index=0;right=0;result=null;stash();render();time.reset();
 }
 function render(){
  if(!active(version))return;
  const title=mode==='spelling'?'拼写测试':'听音辨词',w=data.words[index],clue=terms(w),choicesAvailable=clue&&data.choices.some(x=>x!==clue);
  if(!w){
   mount(heading(title,'专项训练成绩独立统计。',link('返回专项训练','#training'))+
    panel(empty('target',data.words.length?'本轮结束 · '+right+' / '+data.words.length+' 正确':'没有符合条件的词汇',
     '可开始新一轮，或重新练习你最近答错的词。',btn('开始新一轮','id="test-start" class="primary"')+btn('错词重练','id="test-retry"'))));
   bind('#test-start','click',()=>start(false));bind('#test-retry','click',()=>start(true));return;
  }
  let audio=inputMode==='audio'||mode==='listening';
  const ex=w.fields.examples?.find(e=>e.en?.toLowerCase().includes(w.display.toLowerCase()));
  const cue=mode==='spelling'&&inputMode==='example'&&ex?ex.en.replace(new RegExp(w.display.replace(/[.*+?^$(){}|[\]\\]/g,'\\$&'),'ig'),'____'):clue;
  if(!cue&&mode==='spelling')audio=true;
  const choice=inputMode==='choice'&&choicesAvailable;
  const attempts=choice?shuffled([clue,...shuffled(data.choices.filter(x=>x!==clue)).slice(0,3)]):[];
  const choose=choice?'<div class="pickgrid">'+attempts.map(a=>btn(a,'type="button" class="choice-panel" data-choice="'+esc(a)+'"')).join('')+'</div>':
   '<form id="train-answer" class="actions">'+input('answer','','text','required maxlength="120" autocomplete="off" spellcheck="false" placeholder="输入英文单词" aria-label="拼写答案"')+btn('检查','class="primary" type="submit"')+'</form>';
  const controls=select('hint',mode==='spelling'?[['meaning','释义提示'],['example','例句填空'],['audio','发音提示']]:
   [['audio','听音拼写'],['choice','释义选择']],inputMode,'aria-label="训练提示"');
  mount(heading(title,'专项训练结果不会改动 FSRS 调度。',link('返回专项训练','#training'))+
   '<div class="study-top"><div class="toolbar"><strong>'+(index+1)+' / '+data.words.length+'</strong><span class="spacer"></span>'+controls+
    select('accent',[['uk','英音'],['us','美音']],accent,'aria-label="发音地区"')+select('speed',[[.7,'0.7×'],[.85,'0.85×'],[1,'1×'],[1.2,'1.2×']],speed,'aria-label="播放速度"')+'</div>'+
    progress(index,data.words.length)+'</div><section class="panel study-card">'+
    (audio?'<div class="actions">'+btn('播放发音','id="test-speak"','sound')+'</div>':'<h2>'+esc(cue)+'</h2>')+
    (result?'<div class="notice '+(result.correct?'':'error')+'"><strong>'+(result.correct?'正确':'正确答案 · '+esc(result.answer))+'</strong>'+
      (!result.correct&&!result.choice?'<p class="mono">'+errChars(result.given,result.answer)+'</p>':'')+'</div>'+
      '<div class="actions">'+btn('下一题','class="primary" id="test-next"')+'</div>':choose)+'</section>');
  const play=()=>speak(w,accent,speed,state.settings.online);
  bind('#test-speak','click',play);state.keys={audio:play};
  bind('[name=hint]','change',e=>{inputMode=e.currentTarget.value;stash();render();});
  bind('[name=accent]','change',e=>{accent=e.currentTarget.value;stash();});
  bind('[name=speed]','change',e=>{speed=Number(e.currentTarget.value);stash();});
  async function answer(given,isChoice){
   if(busy)return;busy=true;
   try{
    result=await api('/training',{word:w.id,mode,session:data.session,answer:given,token:uid(),duration:time.value(),choice:isChoice});
    if(result.correct)right++;
    result.given=given;result.choice=isChoice;stash();render();$('#test-next')?.focus();
   }finally{busy=false;}
  }
  bind('#train-answer','submit',e=>{e.preventDefault();return answer(new FormData(e.currentTarget).get('answer'),false);});
  each('[data-choice]','click',(_,el)=>answer(el.dataset.choice,true));
  bind('#test-next','click',()=>{index++;result=null;time.reset();stash();render();});
 }
 if(data)render();else await start(params.get('retry')==='true');
}
export async function trainingPage(params,version){
 const mode=params.get('mode');
 if(mode==='cards')return studyPage(params,version,'cards');
 if(mode==='list')return listTraining(params,version,clock);
 if(mode==='spelling'||mode==='listening')return testTraining(params,version,mode);
 mount(heading('专项训练','选择练习方式和词库。')+'<div class="toolbar">'+select('training-collection',collectionOpts(),0,'aria-label="训练词库"')+
  '</div><div class="pickgrid">'+modes.map(([id,title,description,glyph])=>'<button class="panel choice-panel" data-mode="'+id+'">'+icon(glyph)+'<strong>'+title+'</strong><p>'+description+'</p></button>').join('')+'</div>');
 each('[data-mode]','click',(_,el)=>location.hash=route('training',{mode:el.dataset.mode,collection:$('[name=training-collection]').value}).slice(1));
}

