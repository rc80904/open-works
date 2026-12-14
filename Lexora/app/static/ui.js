export const $=(s,root=document)=>root.querySelector(s);
export const $$=(s,root=document)=>[...root.querySelectorAll(s)];
export const esc=(value='')=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export const uid=()=>{
 if(typeof crypto.randomUUID==='function')return crypto.randomUUID();
 const bytes=crypto.getRandomValues(new Uint8Array(16));
 bytes[6]=(bytes[6]&15)|64;bytes[8]=(bytes[8]&63)|128;
 const hex=Array.from(bytes,n=>n.toString(16).padStart(2,'0')).join('');
 return [hex.slice(0,8),hex.slice(8,12),hex.slice(12,16),hex.slice(16,20),hex.slice(20)].join('-');
};
export const labels={new:'未学习',again:'不认识',hard:'模糊认识',good:'认识',easy:'完全掌握'};
export const colors={new:'var(--line)',again:'var(--danger)',hard:'var(--warn)',good:'var(--accent)',easy:'var(--success)'};
const paths={
 home:'M3 10l9-7 9 7v10H3z M9 20v-7h6v7',sun:'M12 7a5 5 0 1 0 0 10 5 5 0 0 0 0-10 M12 2v2m0 16v2M2 12h2m16 0h2M5 5l1.4 1.4m11.2 11.2L19 19m0-14-1.4 1.4M6.4 17.6 5 19',
 clock:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M12 7v5l3 2',book:'M3 5h5a4 4 0 0 1 4 4v12a4 4 0 0 0-4-4H3zm18 0h-5a4 4 0 0 0-4 4v12a4 4 0 0 1 4-4h5z',
 roots:'M12 3v7m0 0H5v4m7-4h7v4m-7-4v7 M3 14h4v4H3zm7 3h4v4h-4zm7-3h4v4h-4z',
 graph:'M6 6l12 3M6 6l5 13m7-10-7 10 M4 4h4v4H4zm12 3h4v4h-4zm-7 10h4v4H9z',
 folder:'M3 6h7l2 3h9v11H3z',target:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0 M17 12a5 5 0 1 1-10 0 5 5 0 0 1 10 0 M12 12h.01',
 chart:'M4 3v17h17 M8 16v-4m4 4V7m4 9v-6m4 6V5',
 swap:'M3 8h17m-4-4 4 4-4 4m5 4H4m4-4-4 4 4 4',
 settings:'M10 3h4l.8 2.7 2 .9 2.5-1.3 2 3.4-2 1.9v2.8l2 1.9-2 3.4-2.5-1.3-2 .9-.8 2.7h-4l-.8-2.7-2-.9-2.5 1.3-2-3.4 2-1.9v-2.8l-2-1.9 2-3.4 2.5 1.3 2-.9z M15 12a3 3 0 1 1-6 0 3 3 0 0 1 6 0',
 search:'M16 10a6 6 0 1 1-12 0 6 6 0 0 1 12 0m-1 5 5 5',
 bell:'M5 17h14l-2-3V9a5 5 0 0 0-10 0v5zm5 3h4',
 menu:'M4 5h16v14H4z M9 5v14',plus:'M12 5v14M5 12h14',
 check:'m5 12 4 4 10-10',sound:'M4 9h4l5-4v14l-5-4H4z M16 9c2 1 2 5 0 6m3-9c4 4 4 8 0 12',
 bolt:'m13 2-8 12h6l-1 8 9-13h-6z',close:'m6 6 12 12M18 6 6 18',
 upload:'M5 15v5h14v-5m-7 1V4m-4 4 4-4 4 4',chevron:'m9 5 7 7-7 7',
 star:'m12 3 2.8 5.8 6.4.9-4.6 4.5 1.1 6.3-5.7-3-5.7 3 1.1-6.3-4.6-4.5 6.4-.9z',
 keyboard:'M3 6h18v12H3z M6 10h.1m4 0h.1m4 0h.1m4 0h.1M7 14h10',
 pencil:'M4 20l4-1 12-12-3-3L5 16zm11-14 3 3',
 refresh:'M20 10a8 8 0 1 0-2 7m2-12v5h-5',
 list:'M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01',
 calendar:'M4 6h16v14H4zm0 4h16M8 4v4m8-4v4'
};
export const icon=name=>'<svg aria-hidden="true" class="icon" viewBox="0 0 24 24"><path d="'+(paths[name]||paths.book)+'"/></svg>';
export const state={settings:null,meta:null,page:'home',version:0,cleanups:[],keys:null};
export const btn=(label,attrs='',glyph='')=>'<button '+attrs+'>'+ (glyph?icon(glyph):'')+esc(label)+'</button>';
export const link=(label,url,cls='button',glyph='')=>'<a class="'+cls+'" href="'+esc(url)+'">'+(glyph?icon(glyph):'')+esc(label)+'</a>';
export const badge=(key,paused)=>'<span class="status '+esc(key)+'">'+esc(paused?'已暂停':labels[key]||labels.new)+'</span>';
export const field=(label,content)=>'<label class="field"><span>'+esc(label)+'</span>'+content+'</label>';
export const check=(name,label,on=false)=>'<label class="check"><input name="'+esc(name)+'" type="checkbox" '+(on?'checked':'')+'>'+esc(label)+'</label>';
export const input=(name,value='',type='text',attrs='')=>'<input name="'+esc(name)+'" type="'+type+'" value="'+esc(value)+'" '+attrs+'>';
export const area=(name,value='',attrs='')=>'<textarea name="'+esc(name)+'" '+attrs+'>'+esc(value)+'</textarea>';
export const select=(name,values,value='',attrs='')=>'<select name="'+esc(name)+'" '+attrs+'>'+values.map(([k,v])=>'<option value="'+esc(k)+'" '+(String(k)===String(value)?'selected':'')+'>'+esc(v)+'</option>').join('')+'</select>';
export const collectionOpts=(label='全部词库')=>[[0,label],...(state.meta?.collections||[]).map(c=>[c.id,c.name])];
export const tagOpts=()=>[['','全部标签'],...(state.meta?.tags||[]).map(t=>[t.tag,t.tag])];
export const heading=(title,summary='',right='')=>'<div class="heading"><div><h1>'+esc(title)+'</h1>'+(summary?'<p>'+esc(summary)+'</p>':'')+'</div>'+right+'</div>';
export const panel=(content,cls='')=>'<section class="panel pad '+cls+'">'+content+'</section>';
export const section=(title,right='')=>'<div class="section-heading"><h2>'+esc(title)+'</h2>'+right+'</div>';
export const empty=(glyph,title,desc='',actions='')=>'<div class="empty">'+icon(glyph)+'<h2>'+esc(title)+'</h2>'+(desc?'<p>'+esc(desc)+'</p>':'')+(actions?'<div class="actions">'+actions+'</div>':'')+'</div>';
export const progress=(n,max,label='进度')=>'<progress aria-label="'+esc(label)+'" value="'+n+'" max="'+Math.max(1,max)+'"></progress>';
export const formatDate=(x,full=false)=>x?new Intl.DateTimeFormat('zh-CN',full?{dateStyle:'medium',timeStyle:'short'}:{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit'}).format(new Date(x)):'—';
export const dateISO=(date)=>date.getFullYear()+'-'+String(date.getMonth()+1).padStart(2,'0')+'-'+String(date.getDate()).padStart(2,'0');
export const dateOffset=(s,n)=>{const d=new Date(s+'T12:00:00');d.setDate(d.getDate()+n);return dateISO(d);};
export const terms=w=>(w?.fields?.definitions||[]).find(x=>x.zh)?.zh||(w?.fields?.definitions||[]).find(x=>x.en)?.en||'';
export const pct=x=>x==null?'—':Math.round(x*100)+'%';
export const duration=x=>x<60?x+' 秒':x<3600?Math.round(x/60)+' 分钟':(x/3600).toFixed(1)+' 小时';
export const route=(page,query={})=>'#'+page+(Object.keys(query).length?'?'+new URLSearchParams(query):'');
export const queryString=(data)=>new URLSearchParams(Object.entries(data).filter(([,v])=>v!==''&&v!=null)).toString();
export const delay=(callback,ms=170)=>{let timer;return (...args)=>{clearTimeout(timer);timer=setTimeout(()=>callback(...args),ms);};};
export const mount=(content)=>{$('#main').innerHTML=content;};
export const onCleanup=(fn)=>state.cleanups.push(fn);
export const active=(version)=>state.version===version;

export async function api(path,data,method=data==null?'GET':'POST'){
 const options={method};
 if(data instanceof FormData) options.body=data;
 else if(data!=null){options.headers={'Content-Type':'application/json'};options.body=JSON.stringify(data);}
 const response=await fetch('/api'+path,options);
 const result=await response.json();
 if(!response.ok) throw Error(typeof result.detail==='string'?result.detail:'输入有误，请检查字段后重试。');
 return result;
}
export async function refreshMeta(){state.meta=await api('/metadata');return state.meta;}
export function toast(message,error=false){
 const node=document.createElement('div');
 node.className='toast'+(error?' error':'');
 node.textContent=message;const stack=$('#toasts');while(stack.childElementCount>=2)stack.firstElementChild.remove();stack.append(node);
 setTimeout(()=>node.remove(),4800);
}
export function guard(fn){return async event=>{try{await fn(event);}catch(error){toast(error.message,true);}};}
export function bind(selector,event,fn,root=document){$(selector,root)?.addEventListener(event,guard(fn));}
export function each(selector,event,fn,root=document){for(const el of $$(selector,root)) el.addEventListener(event,guard(e=>fn(e,el)));}
export function formData(form){
 const result=Object.fromEntries(new FormData(form));
 for(const element of $$('input[type=checkbox][name]',form)) result[element.name]=element.checked;
 return result;
}
export function dialog(title,content){
 const modal=$('#modal');
 $('#modal-body').innerHTML='<div class="dialog-header"><h2 id="modal-title">'+esc(title)+'</h2>'+btn('', 'class="icon-button" data-close aria-label="关闭"','close')+'</div>'+content;
 bind('[data-close]','click',()=>modal.close(),modal);
 if(!modal.open)modal.showModal();
 return modal;
}
export const close=()=>$('#modal').close();
export function confirm(title,message,required=''){
 return new Promise(resolve=>{
  const modal=dialog(title,'<form id="confirm-form" class="stack"><p>'+esc(message)+'</p>'+(required?field('请输入 '+required,input('check','','text','required autocomplete="off"')):'')+'<div class="actions">'+btn('确认','class="primary" type="submit"')+btn('取消','type="button" id="confirm-cancel"')+'</div></form>');
  let done=false;
  modal.addEventListener('close',()=>{if(!done)resolve(false);},{once:true});
  bind('#confirm-cancel','click',close);
  bind('#confirm-form','submit',e=>{e.preventDefault();if(required&&new FormData(e.currentTarget).get('check')!==required){toast('确认文字不匹配',true);return;}done=true;close();resolve(true);});
 });
}
export function setTheme(settings){
 const {theme,accent}=settings;
 document.documentElement.dataset.theme=theme;
 document.documentElement.style.setProperty('--accent',accent);
 const rgb=accent.match(/[a-f0-9]{2}/gi)?.map(n=>parseInt(n,16)/255)||[0,0,0];
 const l=rgb.map(n=>n<=.04045?n/12.92:((n+.055)/1.055)**2.4).reduce((sum,n,i)=>sum+n*[.2126,.7152,.0722][i],0);
 document.documentElement.style.setProperty('--on-accent',l>.18?'#111827':'#fff');
 localStorage.setItem('lexora.appearance',JSON.stringify({theme,accent}));
}
let playing;
export function speak(word,accent='uk',speed=1,allowNetwork=true){
 const lang=accent==='us'?'en-US':'en-GB';
 const native=()=>{
  playing=new Audio('/api/pronounce?'+queryString({term:word.display||word.word,accent,speed}));
  playing.play().catch(error=>{if(error.name!=='AbortError')toast('所选地区的本地语音不可用。可在 Windows 的语音设置中安装英语语音。',true);});
 };
 const say=()=>{
  if(!('speechSynthesis' in window)){native();return;}
  const synth=window.speechSynthesis;
  const voice=synth.getVoices().find(v=>v.lang.toLowerCase()===lang.toLowerCase()&&v.localService);
  if(!voice){native();return;}
  const msg=new SpeechSynthesisUtterance(word.display||word.word);msg.lang=voice.lang;msg.voice=voice;msg.rate=speed;
  msg.onerror=e=>{if(!['interrupted','canceled'].includes(e.error))native();};
  synth.cancel();synth.speak(msg);
 };
 if(playing){playing.pause();playing=null;}
 const url=word.fields?.['audio_'+accent];
 if(allowNetwork&&typeof url==='string'&&/^https:\/\//i.test(url)){
  playing=new Audio(url);playing.playbackRate=speed;playing.play().catch(say);
 }else say();
}
export function renderSenses(fields,limit=6){
 const defs=(fields?.definitions||[]).slice(0,limit);
 return defs.length?'<ul class="senses">'+defs.map(d=>'<li class="sense">'+(d.pos?'<span class="status">'+esc(d.pos)+'</span> ':'')+esc(d.zh||d.en)+(d.zh&&d.en?'<div class="muted small">'+esc(d.en)+'</div>':'')+(d.source?'<div class="muted small">'+esc(d.source)+'</div>':'')+'</li>').join('')+'</ul>':'<p class="muted">这条词汇还没有释义。</p>';
}
export function wordButton(w){return '<button class="word-link" data-word="'+w.id+'" type="button">'+esc(w.display||w.word)+'</button>';}

