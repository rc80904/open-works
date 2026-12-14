import {$,$$,api,state,active,esc,icon,btn,link,badge,field,check,input,area,select,collectionOpts,tagOpts,heading,panel,section,empty,progress,formatDate,terms,pct,route,queryString,mount,bind,each,guard,dialog,close,confirm,toast,formData,refreshMeta,speak,renderSenses,delay,onCleanup,wordButton,labels} from './ui.js';

const kinds=[['word','单词'],['phrase','短语'],['compound','复合词'],['proper','专有名词']];
const sorts=[['alpha','字母顺序'],['added','添加时间'],['studied','学习时间'],['frequency','词频'],['level','熟练程度'],['difficulty','记忆难度'],['due','下次复习'],['lapses','遗忘次数'],['ielts','雅思相关性']];
const rootTypes=[['root','词根'],['prefix','前缀'],['suffix','后缀'],['historical','历史词源']];
const rootConfidence={verified:'已查证',manual:'人工',inferred:'推断'};
const labelsOpt=Object.entries(labels);
export const reload=()=>window.dispatchEvent(new Event('lexora-reload'));
const statusOpt=[['','所有状态'],...labelsOpt];
const icons=[['book','词汇'],['folder','文件夹'],['star','重点'],['target','目标'],['roots','词根']];

export async function browse(params,version){
 const filter=Object.fromEntries(params);
 const current=state.meta?.collections.find(x=>x.id===Number(filter.collection));
 let roots=[];
 if(filter.root&&filter.root!=='-1')roots=(await api('/roots')).roots;
 if(!active(version))return;
 const root=roots.find(x=>x.id===Number(filter.root));
 const head=heading(root?root.name:current?current.name:'全部词汇',
  filter.root==='-1'?'待分类词汇':root?[root.zh,root.en,root.origin].filter(Boolean).join(' · '):current?'查看或学习这个词库内的词汇。':'按字母浏览，或组合筛选词汇。',link('添加词汇','#import?tab=manual','button','plus'));
 mount(head+'<form id="word-filters" class="toolbar">'+input('q',filter.q,'search','placeholder="搜索单词、释义" aria-label="搜索词汇"')+
  select('collection',collectionOpts(),filter.collection||0,'aria-label="词库"')+select('state',statusOpt,filter.state,'aria-label="学习状态"')+
  select('sort',sorts,filter.sort||'alpha','aria-label="排序"')+select('tag',tagOpts(),filter.tag,'aria-label="标签"')+
  select('kind',[['','所有词类'],...kinds],filter.kind,'aria-label="词汇类型"')+
  select('source',[['','全部来源'],...(state.meta?.sources||[]).map(s=>[s.name,s.name])],filter.source,'aria-label="来源"')+
  check('favorite','仅收藏',filter.favorite==='true')+select('paused',[['','所有调度'],['true','已暂停'],['false','未暂停']],filter.paused,'aria-label="调度状态"')+'</form>'+
  '<div class="alphabet" aria-label="字母导航">'+['',...'ABCDEFGHIJKLMNOPQRSTUVWXYZ'].map(l=>btn(l||'全部','data-letter="'+l+'" class="'+((filter.letter||'')===l?'selected':'')+'"')).join('')+'</div>'+
  '<div class="toolbar"><strong id="word-total">加载中</strong><span class="spacer"></span>'+
  ((current||root)?link('词卡学习',route('training',{mode:'cards',collection:current?.id||0,root:root?.id||0}),'button','book'):'')+
  btn('批量操作','id="batch-words" disabled')+'</div><div id="word-results" class="panel"></div>');
 let picked=new Set(),cache=new Map(),pending=new Map(),listVersion=0,scroll=null,inner=null,total=0;
 const allowed=['q','collection','state','sort','tag','kind','source','favorite','paused'];
 const filters=$('#word-filters');
 const selectedButton=$('#batch-words');
 const updatePicked=()=>{selectedButton.disabled=!picked.size;selectedButton.textContent=picked.size?'批量操作 · '+picked.size:'批量操作';};
 function parameters(){
  const values=formData(filters);
  for(const key of allowed)filter[key]=values[key]||'';
  return queryString(filter);
 }
 async function batchPage(index,gen){
  if(cache.has(index))return cache.get(index);
  if(pending.has(index))return pending.get(index);
  const result=api('/words?'+parameters()+'&offset='+index*100+'&limit=100');
  pending.set(index,result);
  try{const payload=await result;if(listVersion===gen&&active(version))cache.set(index,payload);return payload;}
  finally{if(listVersion===gen)pending.delete(index);}
 }
 async function virtual(){
  if(!scroll?.isConnected)return;
  const gen=listVersion;
  const viewTop=scroll.scrollTop,start=Math.max(0,Math.floor(viewTop/54)-4),end=Math.min(total,Math.ceil((viewTop+scroll.clientHeight)/54)+5);
  if(end<=start)return;
  await Promise.all(Array.from({length:Math.floor((end-1)/100)-Math.floor(start/100)+1},(_,i)=>batchPage(Math.floor(start/100)+i,gen)));
  if(gen!==listVersion||!scroll?.isConnected)return;
  if(Math.abs(scroll.scrollTop-viewTop)>54){requestAnimationFrame(guard(virtual));return;}
  inner.innerHTML=Array.from({length:end-start},(_,i)=>{
   const index=i+start,w=cache.get(Math.floor(index/100))?.words[index%100];
   if(!w)return '';
   return '<div class="v-row" role="row" style="top:'+(index*54)+'px"><span role="cell"><input type="checkbox" data-select="'+w.id+'" aria-label="选择 '+esc(w.display)+'" '+(picked.has(w.id)?'checked':'')+'></span>'+
    '<span role="cell">'+wordButton(w)+'</span><span role="cell" title="'+esc(terms(w))+'">'+esc(terms(w)||'—')+'</span>'+
    '<span role="cell">'+badge(w.state,w.paused)+'</span><span role="cell" class="muted small">'+esc(formatDate(w.due))+'</span></div>';
  }).join('');
 }
 async function load(){
  const gen=++listVersion;
  cache=new Map();pending=new Map();picked.clear();updatePicked();
  const qs=parameters();
  history.replaceState(null,'', '#words'+(qs?'?'+qs:''));
  const data=await batchPage(0,gen);
  if(gen!==listVersion||!active(version))return;
  total=data.total;
  $('#word-total').textContent=total.toLocaleString('zh-CN')+' 词';
  $('#word-results').innerHTML=total?'<div class="scroll-table"><div class="v-outer" role="table" aria-label="词汇列表" aria-rowcount="'+(total+1)+'">'+
   '<div class="v-head" role="row"><span role="columnheader"><input id="select-visible" type="checkbox" aria-label="选择当前可见的词"></span><span role="columnheader">单词</span><span role="columnheader">释义</span><span role="columnheader">状态</span><span role="columnheader">下次复习</span></div>'+
   '<div class="v-scroll" tabindex="0" aria-label="滚动词汇列表"><div class="v-inner" style="height:'+total*54+'px"></div></div></div></div>':
   empty('book','没有符合条件的词汇','调整筛选条件，或先导入词汇。',link('前往导入','#import'));
  scroll=$('.v-scroll');inner=$('.v-inner');
  if(scroll){
   let frame=0;
   scroll.addEventListener('scroll',()=>{cancelAnimationFrame(frame);frame=requestAnimationFrame(guard(virtual));},{passive:true});
   scroll.addEventListener('change',e=>{const id=Number(e.target.dataset.select);if(id){e.target.checked?picked.add(id):picked.delete(id);updatePicked();}});
   bind('#select-visible','change',e=>{for(const x of $$('[data-select]',scroll)){x.checked=e.currentTarget.checked;x.checked?picked.add(Number(x.dataset.select)):picked.delete(Number(x.dataset.select));}updatePicked();});
   await virtual();
  }
 }
 bind('#word-filters','submit',e=>{e.preventDefault();return load();});
 bind('[name=q]','input',delay(guard(load)));
 each('#word-filters select,#word-filters input[type=checkbox]','change',load);
 each('[data-letter]','click',async(_,el)=>{
  filter.letter=el.dataset.letter;$$('[data-letter]').forEach(x=>x.classList.toggle('selected',x===el));await load();
 });
 bind('#batch-words','click',()=>batchDialog([...picked],Number(filter.collection)||0,load));
 await load();
}
export function batchDialog(ids,source,after=reload){
 dialog('批量操作 · '+ids.length+' 词','<form id="batch-form" class="stack">'+field('操作',select('action',[
  ['favorite','添加收藏'],['unfavorite','取消收藏'],['pause','暂停复习'],['resume','恢复复习'],['add','加入词库'],['remove','移出词库'],
  ['move','移动词库'],['label','批量熟悉度标记'],['tag','添加标签'],['untag','移除标签']
 ]))+'<div id="batch-options"></div>'+btn('应用','type="submit" class="primary"')+'</form>');
 const options=()=>{
  const action=$('#batch-form [name=action]').value;
  $('#batch-options').innerHTML=['add','remove','move'].includes(action)?field('目标词库',select('collection',collectionOpts('选择词库'),action==='remove'?source:0)):
   action==='label'?field('熟悉度',select('value',labelsOpt))+'<p class="muted small">只修改显示的熟悉度标记，FSRS 调度与历史从正式评价读取。</p>':
   ['tag','untag'].includes(action)?field('标签',input('value','','text','required maxlength="80"')):'';
 };
 options();bind('#batch-form [name=action]','change',options);
 bind('#batch-form','submit',async e=>{
  e.preventDefault();const form=formData(e.currentTarget);
  const r=await api('/words/batch',{ids,action:form.action,collection:Number(form.collection)||0,source_collection:source,value:form.value||''});
  close();toast('已处理 '+r.count+' 词');await refreshMeta();await after();
 });
}

function definitionsEditor(key,fields){
 const list=fields[key]||[];
 const label=key==='definitions'?'释义':'例句';
 const make=(r={})=>'<div class="sense edit-sense"><div class="columns">'+(key==='definitions'?field('词性',input('pos',r.pos)):'')+
  field('中文',area('zh',r.zh,'rows="2"'))+field('英文',area('en',r.en,'rows="2"'))+field('来源',input('source',r.source||'人工'))+
  '</div><input name="license" type="hidden" value="'+esc(r.license)+'">'+btn('移除此条','type="button" class="quiet danger" data-remove-sense')+'</div>';
 return {html:'<fieldset data-list="'+key+'"><legend>'+label+'</legend><div class="sense-items">'+list.map(make).join('')+'</div>'+btn('添加'+label,'type="button" data-add-sense="'+key+'"','plus')+'</fieldset>',make};
}
function editWord(w){
 const defs=definitionsEditor('definitions',w.fields),examples=definitionsEditor('examples',w.fields);
 const map={ipa:'通用 IPA',ipa_uk:'英式 IPA',ipa_us:'美式 IPA',audio_uk:'英式音频 URL',audio_us:'美式音频 URL',
  prefix:'前缀',suffix:'后缀',morphology:'构词分析',etymology:'词源信息',synonyms:'同义词',antonyms:'反义词',related:'相关词汇'};
 const forms=w.forms.map(f=>[f.form,f.base,f.provenance].join('\t')).join('\n');
 dialog('编辑 '+w.display,'<form class="stack" id="word-edit"><div class="columns">'+field('显示词形',input('display',w.display,'text','required'))+
  field('词汇类型',select('kind',kinds,w.kind))+field('标签（以逗号分隔）',input('tags',w.tags.join(', ')))+
  field('词频排序分',input('frequency',w.frequency??'','number','min="0" max="1000000"'))+'</div>'+
  '<div class="actions">'+check('favorite','收藏',w.favorite)+check('paused','暂停复习',w.paused)+check('ielts','雅思相关标签（来源或人工估计）',w.ielts)+'</div>'+
  defs.html+examples.html+'<div class="columns">'+Object.entries(map).map(([k,v])=>field(v,input(k,w.fields[k]||''))).join('')+'</div>'+
  field('词形、关联原形和来源（每行一组，以 Tab 分隔）',area('forms',forms,'rows="3"'))+
  field('个人笔记',area('note',w.note,'rows="4"'))+'<div class="actions">'+btn('保存词汇','type="submit" class="primary"')+btn('返回','type="button" id="word-edit-back"')+'</div></form>');
 each('[data-add-sense]','click',(_,el)=>{
  const key=el.dataset.addSense;$('[data-list="'+key+'"] .sense-items').insertAdjacentHTML('beforeend',(key==='definitions'?defs:examples).make());
 });
 bind('#word-edit','click',e=>{const remove=e.target.closest('[data-remove-sense]');if(remove)remove.closest('.edit-sense').remove();});
 bind('#word-edit-back','click',()=>showWord(w.id));
 bind('#word-edit','submit',async e=>{
  e.preventDefault();const form=e.currentTarget,values=formData(form),fields={};
  for(const k of Object.keys(map))fields[k]=values[k]||'';
  for(const k of ['definitions','examples']){
   fields[k]=$$('[data-list="'+k+'"] .edit-sense',form).map(row=>Object.fromEntries($$('[name]',row).map(i=>[i.name,i.value])));
  }
  const forms=values.forms.split('\n').filter(x=>x.trim()).map(line=>{const [form,base='',provenance='人工']=line.split('\t');return {form,base,provenance};});
  await api('/words/'+w.id,{display:values.display,kind:values.kind,tags:values.tags.split(/[,，]/),frequency:values.frequency===''?null:Number(values.frequency),
   favorite:values.favorite,paused:values.paused,ielts:values.ielts,note:values.note,fields,forms,revision:w.revision},'PATCH');
  await refreshMeta();toast('已保存词汇');await showWord(w.id);
 });
}


export async function showWord(id){
 const w=await api('/words/'+id),f=w.fields;
 const sourceLink=(url)=>/^https:\/\//i.test(url||'')?'<a class="link" target="_blank" rel="noreferrer" href="'+esc(url)+'">查看来源</a>':'';
 const data=[
  ['构词分析',f.morphology],['前缀',f.prefix],['后缀',f.suffix],['词源',f.etymology],['同义词',f.synonyms],['反义词',f.antonyms],
  ['相关词汇',f.related],['个人笔记',w.note],['词库',w.collections.map(c=>c.name).join('、')],['自定义标签',w.tags.join('、')],
  ['词频排序分',w.frequency],['雅思相关性',w.ielts?'相关（ECDICT 标签或人工估计）':'未分类']
 ];
 const audio=btn('英音','data-audio="uk"','sound')+btn('美音','data-audio="us"','sound');
 const rootRows=w.roots.map(r=>'<div class="list-line"><div class="spacer"><strong>'+esc(r.name)+'</strong> <span class="status">'+esc(r.relation)+'</span>'+
  '<p class="muted small">'+esc(r.detail)+' '+sourceLink(r.evidence)+'</p></div>'+btn('解除关联','data-unlink="'+r.id+'" class="quiet"')+'</div>').join('');
 const hist=w.history.map(r=>'<tr><td>'+esc(formatDate(r.at,true))+'</td><td>'+labels[['new','again','hard','good','easy'][r.rating]]+'</td><td>'+
  (r.scheduled<1?Math.round(r.scheduled*1440)+' 分钟':r.scheduled.toFixed(1)+' 天')+'</td></tr>').join('');
 dialog(w.display,'<div class="stack"><div class="actions">'+badge(w.state,w.paused)+audio+btn('编辑','id="edit-word"','pencil')+
  btn(w.favorite?'取消收藏':'收藏','id="star-word"','star')+btn(w.paused?'恢复复习':'暂停复习','id="pause-word"')+'</div>'+
  (f.audio_uk_source||f.audio_us_source?'<div class="small muted">'+['uk','us'].filter(a=>f['audio_'+a+'_source']).map(a=>(a==='uk'?'英音':'美音')+' '+sourceLink(f['audio_'+a+'_source'])+' '+esc(f['audio_'+a+'_license'])).join('　')+'</div>':'')+
  '<div class="muted mono">'+[f.ipa&&'/'+f.ipa+'/',f.ipa_uk&&'英 /'+f.ipa_uk+'/',f.ipa_us&&'美 /'+f.ipa_us+'/'].filter(Boolean).map(esc).join('　')+'</div>'+
  '<div>'+section('释义')+renderSenses(f,100)+'</div>'+
  (w.related_entries?.length?'<div>'+section('词汇关联')+w.related_entries.map(r=>'<div class="list-line">'+wordButton(r)+'<span class="muted small">'+esc(r.relation)+'</span>'+sourceLink(r.source)+'</div>').join('')+'</div>':'')+
  (f.examples?.length?'<div>'+section('例句')+f.examples.map(x=>'<div class="sense">'+esc(x.en)+'<p class="muted">'+esc(x.zh)+'</p><small class="muted">'+esc(x.source)+'</small></div>').join('')+'</div>':'')+
  '<div>'+section('词根关系',btn('关联词根','id="link-root"','plus'))+(rootRows||'<p class="muted">暂未归入词族。</p>')+'</div>'+
  '<div>'+section('词形与来源')+w.forms.map(f=>'<p class="small">'+esc(f.form)+(f.base?' → '+esc(f.base):'')+' · '+esc(f.provenance)+'</p>').join('')+
  w.sources.map(s=>'<p class="muted small">'+esc(s.name)+' · '+esc(s.original)+'</p>').join('')+'</div>'+
  '<dl class="detail-data columns">'+data.filter(([,v])=>v!==''&&v!=null).map(([k,v])=>'<div><dt>'+esc(k)+'</dt><dd>'+esc(v)+(k==='词源'&&f.etymology_source?' <small>'+esc(f.etymology_license)+' · '+sourceLink(f.etymology_source)+'</small>':'')+'</dd></div>').join('')+'</dl>'+
  '<div>'+section('记忆与复习历史')+'<p class="muted small">下次复习 '+esc(formatDate(w.due,true))+' · 正式评价 '+w.reviews+' 次 · 遗忘 '+w.lapses+' 次</p>'+
   (w.memory?'<p class="muted small">估计回忆概率 '+pct(w.memory.recall)+' · '+esc(w.memory.state)+' · 难度 '+w.memory.difficulty?.toFixed(2)+' · 稳定性 '+w.memory.stability?.toFixed(2)+' 天</p><p class="muted small">'+esc(w.version)+'</p>':'')+
   (hist?'<div class="scroll-table"><table><thead><tr><th>日期</th><th>评价</th><th>间隔</th></tr></thead><tbody>'+hist+'</tbody></table></div>'+
    '<div class="actions section-gap">'+btn('撤销最近一次正式评价','id="undo-word-review"')+'</div>':'')+'</div>'+
   '<div class="actions">'+btn('加入词库 / 批量标记','id="single-batch"')+btn('本地词典补全','id="lookup-local"')+
   btn('在线词典补全','id="lookup-online"')+btn('Ollama 补全','id="lookup-ai"')+btn('永久删除','class="danger quiet" id="delete-word"')+'</div></div>');
 each('[data-audio]','click',(_,el)=>speak(w,el.dataset.audio,1,state.settings.online));
 bind('#edit-word','click',()=>editWord(w));
 bind('#undo-word-review','click',async()=>{await api('/study/undo/'+w.history[0].id,{});toast('已撤销最近一次正式评价');await showWord(w.id);});
 bind('#star-word','click',async()=>{await api('/words/'+w.id,{favorite:!w.favorite},'PATCH');await showWord(w.id);});
 bind('#pause-word','click',async()=>{await api('/words/'+w.id,{paused:!w.paused},'PATCH');await showWord(w.id);});
 bind('#single-batch','click',()=>batchDialog([w.id],0,()=>showWord(w.id)));
 for(const mode of ['local','online','ai'])bind('#lookup-'+mode,'click',async()=>{
  await api('/dictionary/start',{mode,words:[w.id]});toast('已开始补全。可在系统设置查看进度。');
 });
 each('[data-unlink]','click',async(_,el)=>{await api('/words/'+w.id+'/roots/'+el.dataset.unlink,null,'DELETE');await showWord(w.id);});
 bind('#link-root','click',async()=>{
  const {roots}=await api('/roots');
  if(!roots.length){dialog('关联词根',empty('roots','还没有词根','请先创建词根。',link('创建词根','#roots?new=1')));return;}
  dialog('关联词根','<form id="attach-root" class="stack">'+field('词根',select('root',roots.map(r=>[r.id,r.name])))+
   field('关系',select('relation',['构词关系','共同词源','派生关系','词形关联','其他'].map(x=>[x,x])))+
   field('说明',area('detail','','rows="3"'))+field('来源',input('source'))+btn('保存关系','type="submit" class="primary"')+'</form>');
  bind('#attach-root','submit',async e=>{e.preventDefault();const {root,...values}=formData(e.currentTarget);await api('/words/'+w.id+'/roots/'+root,values,'PUT');await showWord(w.id);});
 });
 bind('#delete-word','click',async()=>{
  if(!await confirm('永久删除词汇','词条及其正式评价和训练记录会一并删除。',w.norm))return;
  await api('/words/'+w.id+'?confirm='+encodeURIComponent(w.norm),null,'DELETE');toast('已删除词汇');await refreshMeta();reload();
 });
}

export function collectionDialog(entry,after=reload){
 dialog(entry?'编辑词库':'创建词库','<form id="collection-form" class="stack">'+field('词库名称',input('name',entry?.name,'text','required maxlength="120" autofocus'))+
  '<div class="columns">'+field('颜色',input('color',entry?.color||'#355fb4','color'))+field('图标',select('icon',icons,entry?.icon||'book'))+'</div>'+
  btn('保存词库','type="submit" class="primary"')+'</form>');
 bind('#collection-form','submit',async e=>{
  e.preventDefault();const value=await api('/collections'+(entry?'/'+entry.id:''),formData(e.currentTarget),entry?'PUT':'POST');
  await refreshMeta();close();toast('词库已保存');await after(value.id);
 });
}
export async function collections(_,version){
 const meta=await refreshMeta();
 if(!active(version))return;
 const items=meta.collections.map(c=>panel('<div class="section-heading"><h2>'+icon(c.icon)+' '+esc(c.name)+'</h2><i class="swatch" style="background:'+esc(c.color)+'"></i></div>'+
  '<p class="muted small">'+c.count+' 词 · 完全掌握 '+pct(c.count?c.mastered/c.count:null)+'</p><div class="section-gap">'+progress(c.mastered,c.count,'词库掌握进度')+'</div>'+
  '<div class="actions section-gap">'+link('查看词汇','#words?collection='+c.id,'button primary')+link('学习','#training?mode=cards&collection='+c.id)+
  btn('编辑','data-edit-collection="'+c.id+'"')+btn('管理','data-manage-collection="'+c.id+'"')+'</div>')).join('');
 const sources=meta.sources.map((s,i)=>'<div class="list-line">'+icon('book')+'<span class="spacer">'+esc(s.name)+'</span><span class="muted">'+s.count+' 词</span>'+
  link('查看','#words?source='+encodeURIComponent(s.name))+btn('改名','data-source-edit="'+i+'"')+'</div>').join('');
 mount(heading('我的词库','同一个词可以加入多个词库，学习记录全局共享。',btn('新建词库','id="new-collection" class="primary"','plus'))+
  '<div class="stack">'+(items?'<div class="pickgrid">'+items+'</div>':panel(empty('folder','还没有词库','创建词库后即可按词库导入或学习。')))+
  panel(section('来源文件')+(sources||'<p class="muted">还没有导入来源。</p>'))+'</div>');
 bind('#new-collection','click',()=>collectionDialog());
 each('[data-edit-collection]','click',(_,el)=>collectionDialog(meta.collections.find(c=>c.id===Number(el.dataset.editCollection))));
 each('[data-manage-collection]','click',(_,el)=>{
  const c=meta.collections.find(c=>c.id===Number(el.dataset.manageCollection));
  dialog('管理 '+c.name,'<div class="stack">'+field('合并目标',select('into',[[0,'选择另一个词库'],...meta.collections.filter(r=>r.id!==c.id).map(x=>[x.id,x.name])]))+
   '<div class="actions">'+btn('合并词库','id="merge-collection"')+btn('移除这个词库','id="delete-collection" class="danger"')+'</div>'+
   '<p class="muted small">移除词库只会移除分类。合并会把成员加入目标词库。</p></div>');
  bind('#merge-collection','click',async()=>{
   const into=Number($('[name=into]').value);
   if(!into)throw Error('请选择合并目标');
   await api('/collections/'+c.id+'?into='+into,null,'DELETE');close();toast('已合并词库');reload();
  });
  bind('#delete-collection','click',async()=>{
   if(!await confirm('移除词库','确认移除「'+c.name+'」及其分类关系？'))return;
   await api('/collections/'+c.id,null,'DELETE');toast('已移除词库');reload();
  });
 });
 each('[data-source-edit]','click',(_,el)=>{
  const s=meta.sources[Number(el.dataset.sourceEdit)];
  dialog('修改来源名称','<form id="source-form" class="stack">'+field('名称',input('name',s.name,'text','required'))+btn('保存','class="primary" type="submit"')+'</form>');
  bind('#source-form','submit',async e=>{e.preventDefault();await api('/sources/rename',{old:s.name,name:new FormData(e.currentTarget).get('name')});close();toast('已更新来源');reload();});
 });
}

function rootDialog(root){
 dialog(root?'修正词根或词缀':'新建词根或词缀','<form id="root-form" class="stack"><div class="columns">'+field('名称',input('name',root?.name,'text','required'))+
  field('类型',select('kind',rootTypes,root?.kind||'root'))+field('中文释义',input('zh',root?.zh))+field('英文释义',input('en',root?.en))+
  field('异形',input('variants',root?.variants))+field('历史词源',input('origin',root?.origin))+field('来源',input('source',root?.source))+
  field('可信度',select('confidence',[['manual','人工'],['inferred','推断']],root?.confidence==='inferred'?'inferred':'manual'))+'</div>'+
  btn('保存','class="primary" type="submit"')+'</form>');
 bind('#root-form','submit',async e=>{e.preventDefault();await api('/roots'+(root?'/'+root.id:''),formData(e.currentTarget),root?'PUT':'POST');close();toast('已保存词根');reload();});
}
export async function roots(params,version){
 const data=await api('/roots?'+queryString({q:params.get('q')||''}));
 if(!active(version))return;
 const rows=data.roots.map(r=>'<tr><td><strong>'+esc(r.name)+'</strong><div class="muted small">'+esc(r.variants)+'</div></td><td>'+esc([r.zh,r.en].filter(Boolean).join(' · '))+
  '<div class="muted small">'+esc(r.origin)+'</div></td><td><span class="status">'+esc(rootConfidence[r.confidence])+'</span></td><td>'+r.count+
  ' 词 · '+pct(r.count?r.mastered/r.count:null)+'</td><td><div class="actions">'+link('查看词族','#words?root='+r.id)+
  link('学习','#training?mode=cards&root='+r.id)+link('图谱','#graph?root='+r.id)+btn('修正','data-edit-root="'+r.id+'"')+'</div></td></tr>').join('');
 mount(heading('词根词族','按词根、词缀和历史词源组织词汇。',btn('新建词根','id="new-root" class="primary"','plus'))+
  '<form class="toolbar" id="root-search">'+input('q',params.get('q'),'search','placeholder="搜索词根、异形或中文释义" aria-label="搜索词根"')+
   btn('搜索','type="submit"')+link('待分类 · '+data.unassigned,'#words?root=-1')+'</form><div class="panel scroll-table">'+
   (rows?'<table><thead><tr><th>词根 / 异形</th><th>释义 / 词源</th><th>可信度</th><th>掌握进度</th><th>操作</th></tr></thead><tbody>'+rows+'</tbody></table>':
    empty('roots','还没有符合条件的词族','词典已有词源依据的词会归类，其余词可在详情里关联。'))+'</div>');
 bind('#new-root','click',()=>rootDialog());
 each('[data-edit-root]','click',(_,el)=>rootDialog(data.roots.find(r=>r.id===Number(el.dataset.editRoot))));
 bind('#root-search','submit',e=>{e.preventDefault();location.hash='roots?'+queryString(formData(e.currentTarget));});
 if(params.get('new'))rootDialog();
}

let graphScript;
function loadGraph(){
 if(window.cytoscape)return Promise.resolve(window.cytoscape);
 if(!graphScript)graphScript=new Promise((resolve,reject)=>{
  const script=document.createElement('script');script.src='/assets/cytoscape.min.js';
  script.onload=()=>resolve(window.cytoscape);script.onerror=()=>{graphScript=null;reject(Error('无法加载本地图谱组件'));};document.head.append(script);
 });
 return graphScript;
}
export async function graph(params,version){
 const [create,data]=await Promise.all([loadGraph(),api('/graph?'+params.toString())]);
 if(!active(version))return;
 const root=Number(params.get('root'))||0;
 mount(heading('词根知识图谱','拖动节点或画布，滚轮缩放。点选词汇可查看详情。')+
  '<form class="toolbar" id="graph-search">'+input('q',params.get('q'),'search','placeholder="搜索词汇、词根或异形" aria-label="搜索图谱"')+
  btn('搜索节点','type="submit"')+link('显示概览','#graph')+select('layout',[['cose','关系布局'],['circle','环形布局'],['breadthfirst','层级布局']],'cose','aria-label="图谱布局"')+
  select('type',[['','所有节点'],...rootTypes,['word','单词']],'','aria-label="节点类型"')+btn('适应画布','id="graph-fit" type="button"')+'</form><div class="panel">'+
  (data.nodes.length?'<div class="graph" id="graph" tabindex="0" aria-label="交互式词根图谱"></div>':empty('graph','没有可显示的关系','导入词汇或为词条关联词根后再查看。',link('查看词根','#roots')))+
  '</div><div class="toolbar section-gap" id="graph-foot">'+(root?link('学习这个词族','#training?mode=cards&root='+root,'button primary'):'')+
  '<span class="muted small">显示 '+data.nodes.length+' 个节点。搜索可聚焦到其他词族。</span></div>');
 bind('#graph-search','submit',e=>{e.preventDefault();location.hash='graph?'+queryString({q:new FormData(e.currentTarget).get('q')});});
 if(!data.nodes.length)return;
 const css=getComputedStyle(document.documentElement);
 const color=key=>css.getPropertyValue(key).trim();
 const cy=create({
  container:$('#graph'),minZoom:.24,maxZoom:2.5,wheelSensitivity:.22,
  elements:[...data.nodes.map(n=>({data:{...n,id:n.node,record:n.id}})),
   ...data.edges.map((e,i)=>({data:{id:'edge'+i,source:e.from,target:e.to,label:e.label}}))],
  layout:{name:'cose',animate:false,padding:35},
  style:[
   {selector:'node',style:{'label':'data(label)','font-size':13,'text-valign':'bottom','text-margin-y':6,'color':color('--text'),'background-color':color('--accent'),'width':24,'height':24}},
   {selector:'node[type="root"],node[type="prefix"],node[type="suffix"]',style:{'shape':'round-rectangle','width':43,'height':29,'font-weight':700}},
   {selector:'node[type="historical"]',style:{'shape':'diamond','background-color':color('--soft')}},
   {selector:'node[state="new"]',style:{'background-color':color('--soft')}},
   {selector:'node[state="easy"]',style:{'background-color':color('--success')}},
   {selector:'node[state="again"]',style:{'background-color':color('--danger')}},
   {selector:'node[state="hard"]',style:{'background-color':color('--warn')}},
   {selector:'edge',style:{'curve-style':'bezier','width':1.1,'line-color':color('--soft'),'opacity':.45}},
   {selector:':selected',style:{'border-width':3,'border-color':color('--text'),'opacity':1}},
  ],
 });
 onCleanup(()=>cy.destroy());
 bind('[name=layout]','change',e=>cy.layout({name:e.currentTarget.value,animate:false,padding:34}).run());
 bind('[name=type]','change',e=>{
  const kind=e.currentTarget.value;cy.elements().show();
  if(kind)cy.nodes().filter(node=>node.data('type')!==kind).hide();
  cy.fit(cy.elements(':visible'),35);
 });
 bind('#graph-fit','click',()=>cy.fit(cy.elements(':visible'),35));
 cy.on('tap','node',event=>{
  const item=event.target.data();
  if(item.type==='word'){guard(()=>showWord(item.record))();return;}
  if(item.record){
   $('#graph-foot').innerHTML='<strong>'+esc(item.label)+'</strong>'+link(root?'收起词族':'展开词族',root?'#graph':'#graph?root='+item.record)+
    link('词族词汇','#words?root='+item.record)+link('学习词族','#training?mode=cards&root='+item.record,'button primary');
   cy.center(event.target);
  }
 });
 const q=params.get('q')?.toLowerCase();
 if(q){const n=cy.nodes().find(node=>node.data('label').toLowerCase()===q);if(n){n.select();cy.center(n);}}
}

