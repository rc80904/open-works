import {$,$$,api,active,state,esc,icon,btn,link,field,input,area,select,check,collectionOpts,tagOpts,heading,panel,section,empty,progress,formatDate,queryString,mount,bind,each,guard,dialog,close,confirm,toast,formData,refreshMeta,uid,setTheme,onCleanup,labels,terms} from './ui.js';
import {collectionDialog,reload} from './library.js';

const tabs=(items,current,prefix)=>'<div class="tabs toolbar">'+items.map(([id,title])=>link(title,prefix+id,'button tab '+(current===id?'selected':''))).join('')+'</div>';
const loadStates=[['new','未学习'],['good','认识'],['again','不认识'],['hard','模糊认识'],['easy','完全掌握']];
const mappingLabels={term:'单词',zh:'中文释义',en:'英文释义',pos:'词性',ipa:'音标',ipa_uk:'英式音标',ipa_us:'美式音标',example:'例句',example_zh:'例句中文',source:'来源',original:'原始词形',status:'学习状态',kind:'词汇类型',tags:'标签',note:'笔记'};

export async function importPage(params,version){
 const tab=params.get('tab')||'files';
 const meta=await refreshMeta();
 if(!active(version))return;
 const header=heading('导入与导出','将文件或阅读站生词加入你的全局词库。')+
  tabs([['files','导入文件'],['paste','粘贴文本'],['manual','手动添加'],['export','导出'],['history','导入历史']],tab,'#import?tab=');
 if(tab==='export'){
  mount(header+panel(section('导出词汇')+'<form class="stack" id="export-form">'+
   '<div class="columns">'+field('文件格式',select('format',[['lexora','Lexora 交换 JSON v1'],['reader','阅读站 JSON']]))+
   field('词库范围',select('collection',collectionOpts()))+field('学习状态',select('state',[['all','全部词汇'],['known','认识与完全掌握'],['unknown','不认识']]))+'</div>'+
   '<p class="muted small">这里导出词汇、释义和熟悉度标记。完整 FSRS 历史可在系统设置中导出数据库备份。</p>'+
   '<div class="actions">'+btn('下载 JSON','type="submit" class="primary"')+link('交换格式示例','/assets/lexora-example.json','button')+'</div></form>'));
  bind('#export-form','submit',e=>{e.preventDefault();location.href='/api/export?'+queryString(formData(e.currentTarget));});return;
 }
 if(tab==='history'){
  const rows=await api('/import/history');if(!active(version))return;
  mount(header+panel(section('最近导入')+(rows.length?rows.map(r=>'<div class="list-line"><span class="spacer">'+esc(formatDate(r.at,true))+
   ' · 新增 '+r.summary.new+' · 已有 '+r.summary.existing+' · 冲突 '+r.summary.conflicts+'</span>'+
   (r.undone?'<span class="status">已撤销</span>':btn('撤销该批','data-undo-import="'+r.id+'"'))+'</div>').join(''):'<p class="muted">还没有导入记录。</p>')));
  each('[data-undo-import]','click',async(_,button)=>{
   if(!await confirm('撤销导入','确认撤销这一批导入？如果涉及的词汇之后有变动，系统会保护相关数据。'))return;
   await api('/import/'+button.dataset.undoImport+'/undo',{});toast('该批导入已撤销');reload();
  });return;
 }
 const target=field('目标词库',select('collection',collectionOpts('只加入全局词库'),0));
 const beginning=field('无状态词汇的初始标记',select('initial',loadStates,'new'));
 const inputs=tab==='manual'?
  '<div class="columns">'+field('单词或短语',input('manual-term','','text','required placeholder="predict"'))+
   field('词性',input('manual-pos','','text','placeholder="v."'))+field('中文释义',input('manual-zh'))+field('英文释义',input('manual-en'))+
   field('音标',input('manual-ipa'))+field('例句',input('manual-example'))+
   field('词汇类型',select('manual-kind',[['','识别单词或短语'],['word','普通单词'],['phrase','短语'],['compound','复合词'],['proper','专有名词']]))+
   field('来源',input('manual-source','手动录入'))+'</div>':
  tab==='paste'?field('词汇文本',area('paste','','rows="6" placeholder="predict\t预测\ntransport\t运输" required')):
   '<div class="drop" id="drop">'+icon('upload')+'<strong>将词表文件拖到这里</strong><small class="muted">PDF、JSON、TXT、CSV、XLSX · 每个文件最多 32 MiB</small>'+
    '<input type="file" id="import-files" name="files" multiple accept=".pdf,.json,.txt,.csv,.xlsx" aria-label="选择词表文件"></div><p id="file-names" class="muted small"></p>';
 mount(header+'<div class="stack">'+panel('<form id="import-form" class="stack">'+inputs+
  '<div class="columns"><div><div id="import-target">'+target+'</div>'+btn('新建词库','id="import-create-collection" type="button" class="quiet"','plus')+'</div>'+beginning+
  (tab==='manual'?'':field('分隔规则',select('separator',[['','自动识别'],['\t','Tab'],[',','逗号'],[';','分号'],['|','竖线']]))+ 
   (tab==='files'?check('ocr','扫描 PDF 使用本地 OCR'):''))+'</div>'+
  '<details '+(Object.keys(Object.fromEntries(params)).length>9?'open':'')+'><summary>高级字段映射</summary><p class="muted small">填写源文件列名、JSON 字段名或从 1 开始的无表头列号。</p>'+
  '<div class="columns section-gap">'+Object.entries(mappingLabels).map(([key,title])=>field(title,input('map-'+key))).join('')+'</div></details>'+
  '<div class="actions">'+btn(tab==='manual'?'添加词汇':'生成导入预览','class="primary" id="preview-start" type="submit"')+
   (tab==='manual'?'':btn('直接入库','id="import-auto" type="button"'))+'</div><div id="preview-progress" aria-live="polite"></div></form>')+
  '<div id="import-results" aria-live="polite"></div></div>');
 let files=[],raw=[],rows=[],invalid=[],notices=[],total=0,invalidCount=0,page=0,previewToken='',working=false;
 const form=$('#import-form');
 bind('#import-create-collection','click',()=>collectionDialog(null,id=>{$('#import-target').innerHTML=field('目标词库',select('collection',collectionOpts('只加入全局词库'),id));}));
 function fileSet(list){
  files=[...list];if($('#file-names'))$('#file-names').textContent=files.map(f=>f.name).join('、');
 }
 bind('#import-files','change',e=>fileSet(e.currentTarget.files));
 for(const event of ['dragenter','dragover','dragleave','drop'])bind('#drop',event,e=>{
  e.preventDefault();$('#drop').classList.toggle('drag',event==='dragover'||event==='dragenter');if(event==='drop')fileSet(e.dataTransfer.files);
 });
 const report=(stage,n,max)=>{$('#preview-progress').innerHTML='<p>'+esc(stage)+'</p>'+progress(n,max,'导入进度');};
 function render(accepted){
  if(!active(version))return;
  const target=$('#import-results');
  if(accepted){
   target.innerHTML=panel(section('导入报告')+
    '<div class="actions"><span>新增 '+accepted.new+' 词</span><span>已有 '+accepted.existing+' 词</span><span>状态冲突 '+accepted.conflicts+' 项</span><span>跳过 '+(accepted.skipped+invalidCount)+' 项</span></div>'+
    '<div class="actions section-gap">'+link('查看词汇','#words','button primary')+link('查看记录 / 撤销','#import?tab=history')+'</div>'+
    notices.map(x=>'<p class="muted small">'+esc(x)+'</p>').join(''));return;
  }
  const first=page*35,last=Math.min(rows.length,first+35);
  const existing=rows.filter(r=>r.existing||r.duplicate).length;
  const missing=rows.filter(r=>!r.fields.definitions?.length).length;
  const conflict=rows.filter(r=>r.conflict).length;
  const selectedTarget=state.meta.collections.find(c=>String(c.id)===form.elements.collection.value)?.name||'全局词库';
  const cases=rows.slice(first,last).map((r,i)=>{
   const idx=first+i,zh=r.fields.definitions?.find(d=>d.zh)?.zh||'';
   return '<tr><td><input type="checkbox" data-accept="'+idx+'" aria-label="导入 '+esc(r.word)+'" '+(r.checked?'checked':'')+'></td>'+
   '<td>'+input('term-'+idx,r.word,'text','aria-label="单词 '+(idx+1)+'" data-term="'+idx+'"')+'</td>'+
   '<td>'+input('zh-'+idx,zh,'text','aria-label="中文释义 '+(idx+1)+'" data-zh="'+idx+'"')+'</td>'+
   '<td>'+esc(r.source)+'</td><td>'+(r.conflict?'状态冲突':r.existing||r.duplicate?'重复':r.spelling_check?'词典未收录，核对拼写':'可导入')+'</td></tr>';
  }).join('');
  target.innerHTML=panel(section('导入预览')+'<p class="muted">原始 '+total+' · 有效 '+rows.length+' · 新增 '+(rows.length-existing)+' · 重复 '+existing+
   ' · 已掌握 '+new Set(rows.filter(r=>r.mastered).map(r=>r.norm)).size+' · 待补释义 '+missing+' · 无法识别 '+invalidCount+' · 状态冲突 '+conflict+'</p>'+
   '<p class="muted small">目标词库：'+esc(selectedTarget)+'。尚未提供释义的词会尝试本地词典。</p>'+
   notices.map(x=>'<p class="notice section-gap">'+esc(x)+'</p>').join('')+
   (cases?'<div class="toolbar section-gap">'+btn('全选','id="accept-all"')+btn('全部取消','id="accept-none"')+
   btn('取消疑似拼写问题','id="accept-spelling"')+'<span class="spacer"></span>'+btn('上一页','id="import-prev" '+(page?'':'disabled'))+
   '<span>'+String(first+1)+'–'+last+' / '+rows.length+'</span>'+btn('下一页','id="import-next" '+(last<rows.length?'':'disabled'))+'</div>'+
   '<div class="scroll-table"><table><thead><tr><th>入库</th><th>单词</th><th>中文释义</th><th>来源</th><th>检查结果</th></tr></thead><tbody>'+cases+'</tbody></table></div>':'')+
   (invalid.length?'<details class="section-gap"><summary>查看无法识别的内容（最多显示前 100 条）</summary><ul>'+invalid.slice(0,100).map(r=>'<li>'+esc(r.file)+' · '+r.line+' · '+esc(r.text)+'</li>').join('')+'</ul></details>':'')+
   (rows.length?'<div class="toolbar section-gap">'+select('conflict',[['keep','保留既有标记'],['initial','仅无正式历史时采用导入标记']],'keep','aria-label="状态冲突处理方式"')+
   btn('确认入库 · '+rows.filter(r=>r.checked).length+' 词','id="import-confirm" class="primary"')+'</div>':''));
  const update=()=>{const button=$('#import-confirm');if(button)button.textContent='确认入库 · '+rows.filter(r=>r.checked).length+' 词';};
  each('[data-accept]','change',(_,el)=>{rows[Number(el.dataset.accept)].checked=el.checked;update();});
  each('[data-term]','input',(_,el)=>{rows[Number(el.dataset.term)].word=el.value;});
  each('[data-zh]','input',(_,el)=>{
   const r=rows[Number(el.dataset.zh)],defs=r.fields.definitions||=[];
   const existing=defs.find(d=>d.zh);
   if(existing)existing.zh=el.value;else if(el.value)defs.unshift({zh:el.value,source:'导入预览手工编辑'});
  });
  bind('#accept-all','click',()=>{for(const r of rows)r.checked=true;render();});
  bind('#accept-none','click',()=>{for(const r of rows)r.checked=false;render();});
  bind('#accept-spelling','click',()=>{for(const r of rows)if(r.spelling_check)r.checked=false;render();});
  bind('#import-prev','click',()=>{page--;render();});bind('#import-next','click',()=>{page++;render();});
  bind('#import-confirm','click',()=>commit(false));
 }
 async function commit(automatic){
  if(working)return;
  const selected=rows.filter(r=>r.checked&&(!automatic||!r.spelling_check||r.existing||r.kind!=='word'||r.fields.definitions?.length));
  if(!selected.length)throw Error('没有可安全入库的词汇，请检查预览。');
  if(selected.length>60000)throw Error('每批最多导入 60,000 行，请分批处理。');
  if(automatic&&selected.length!==rows.length){invalidCount+=rows.length-selected.length;notices.push('词典未收录且未提供释义的词留待人工确认。');}
  working=true;
  try{
   report('正在事务写入词库…',0,1);
   const body={rows:selected,collection:Number(form.elements.collection.value),token:previewToken,conflict:$('[name=conflict]')?.value||'keep'};
   const result=await api('/import',body);
   await refreshMeta();
   if(!active(version))return;
   report('导入完成',1,1);render(result);toast('导入完成 · 新增 '+result.new+' 词');
  }finally{working=false;}
 }
 async function preview(automatic=false){
  if(working)return;working=true;
  const values=formData(form);
  try{
   raw=[];rows=[];invalid=[];notices=[];total=0;invalidCount=0;page=0;previewToken=uid();
   if(tab==='paste')files=[new File([values.paste||''],'剪贴板.txt',{type:'text/plain'})];
   if(tab==='manual'){
    const row={word:values['manual-term'],zh:values['manual-zh'],en:values['manual-en'],pos:values['manual-pos'],
      ipa:values['manual-ipa'],example:values['manual-example'],source:values['manual-source'],kind:values['manual-kind'],status:values.initial};
    files=[new File([JSON.stringify([row])],'手动添加.json',{type:'application/json'})];
   }
   if(!files.length)throw Error('请先选择要导入的文件。');
   const mapping=Object.fromEntries(Object.keys(mappingLabels).filter(k=>values['map-'+k]).map(k=>[k,values['map-'+k]]));
   const known=new Set();
   for(let i=0;i<files.length;i++){
    report('解析 '+files[i].name+' · '+(i+1)+' / '+files.length,i,files.length);
    const fd=new FormData();fd.append('file',files[i]);fd.append('mapping',JSON.stringify(mapping));fd.append('separator',values.separator||'');
    fd.append('initial',values.initial);fd.append('ocr',String(Boolean(values.ocr)));
    let data;
    try{data=await api('/import/preview',fd);}
    catch(error){invalidCount++;notices.push(files[i].name+'：'+error.message);continue;}
    if(!active(version))return;
    raw.push(data);total+=data.total;invalidCount+=data.invalid_count;
    invalid.push(...data.invalid.map(r=>({...r,file:files[i].name})));
    notices.push(...data.notices);
    if(data.adapter)notices.push(files[i].name+' · '+data.adapter);
    for(const r of data.rows){rows.push({...r,duplicate:r.duplicate||known.has(r.norm),checked:true});known.add(r.norm);}
   }
   report('解析完成 · '+rows.length+' 条有效数据',files.length,files.length);
   render();
   if((automatic||tab==='manual')&&rows.length){working=false;await commit(automatic);}
  }finally{working=false;}
 }
 bind('#import-form','submit',async e=>{e.preventDefault();await preview(false);});
 bind('#import-auto','click',()=>{if(form.reportValidity())return preview(true);});
 bind('[name=collection]','change',()=>{if(rows.length&&$('#import-confirm'))render();});
}

const settingsTabs=[['study','学习与复习'],['look','外观与快捷键'],['dictionary','词典与 Ollama'],['backup','备份与恢复'],['reminders','通知提醒']];
const strategies=[['alpha','字母顺序'],['roots','词根分组'],['random','随机顺序'],['frequency','词频优先'],['ielts','雅思相关性优先']];
const keyLabels={again:'不认识',hard:'模糊认识',good:'认识',easy:'完全掌握',reveal:'显示或隐藏释义',audio:'播放发音',undo:'撤销上次评价',search:'全局搜索',close:'关闭浮层'};
const saveButton=btn('保存设置','type="submit" class="primary"');
const jobNames={idle:'尚无任务',running:'进行中',paused:'已暂停',cancelling:'正在停止',cancelled:'已取消',finished:'已完成'};

export async function settingsPage(params,version){
 const tab=params.get('tab')||'study';
 const config=await api('/settings');
 if(!active(version))return;
 state.settings=config;
 const head=heading('系统设置','管理学习计划、词典和本地数据。')+tabs(settingsTabs,tab,'#settings?tab=');
 let content='';
 if(tab==='study'){
  content=panel(section('每日学习计划')+'<form id="settings-form" class="stack"><div class="columns">'+
   field('每日新词数量',input('quota',config.quota,'number','min="1" max="1000" required'))+
   field('学习日刷新时间（本地时区）',input('reset',config.reset,'time','required'))+
   field('新词顺序',select('strategy',strategies,config.strategy))+
   field('默认词库',select('collection',collectionOpts(),config.collection||0))+
   field('默认标签',select('tag',tagOpts(),config.tag))+
   field('目标记忆保持率（70–99%）',input('retention',Math.round(config.retention*100),'number','min="70" max="99" required'))+
   '</div><p class="muted small">当天已经开始的任务保留原批次。词频按 ECDICT 收录的语料排名换算。雅思优先使用 ECDICT 的 IELTS 标签及人工标记。</p>'+
   '<div class="actions">'+saveButton+'</div></form>');
 }else if(tab==='look'){
  content=panel(section('外观')+'<form id="settings-form" class="stack"><div class="columns">'+
   field('主题',select('theme',[['system','跟随系统'],['light','浅色'],['dark','深色']],config.theme))+
   field('主题色',input('accent',config.accent,'color'))+'</div><div>'+section('快捷键')+
   '<p class="muted small">一项可填多个键，以逗号分隔。组合键示例 Ctrl+k。单独 Ctrl 写作 Control。输入文字时不触发学习评价。</p>'+
   '<div class="columns section-gap">'+Object.entries(keyLabels).map(([name,label])=>field(label,input('key-'+name,config.keys[name]))).join('')+'</div></div>'+
   '<div class="actions">'+saveButton+'</div></form>');
 }else if(tab==='dictionary'){
  content='<div class="stack">'+panel(section('词典与本地模型')+'<form id="settings-form" class="stack">'+check('online','启用在线词典及在线发音',config.online)+
   '<div class="columns">'+field('Ollama 服务地址',input('ollama_url',config.ollama_url,'url','required'))+
   field('Ollama 模型',input('model',config.model,'text','list="models"')+'<datalist id="models"></datalist>')+
   field('生成超时（秒）',input('ollama_timeout',config.ollama_timeout,'number','min="5" max="600" required'))+
   field('生成并发数',input('ollama_parallel',config.ollama_parallel,'number','min="1" max="4" required'))+
   field('生成温度',input('temperature',config.temperature,'number','min="0" max="2" step="0.1" required'))+
   field('扫描 PDF OCR 的 tessdata 文件夹',input('tessdata',config.tessdata||'','text','placeholder="例如 C:\\Program Files\\Tesseract-OCR\\tessdata"'))+'</div>'+
   '<p class="muted small">开启网络词典后，主动查询时只发送单词。Ollama 只接受本机 HTTP 地址。OCR 默认使用内置 Tesseract 英语数据，也可指定另一个 tessdata 文件夹。</p>'+
   '<div class="actions">'+saveButton+btn('检测已保存的 Ollama 地址','id="probe-ollama" type="button"')+
   '<span class="muted" id="ollama-state"></span></div></form>')+
   panel(section('批量词典补全')+'<div class="toolbar">'+select('dict-mode',[['local','本地词典'],['online','本地与在线词典'],['ai','本地词典与 Ollama']],'local','aria-label="选择补全方式"')+
   btn('补全缺少释义的词','id="dict-run" class="primary"')+btn('暂停','id="dict-pause" disabled')+btn('继续','id="dict-resume" disabled')+
   btn('停止','id="dict-cancel" disabled')+btn('重试失败项','id="dict-retry" disabled')+'</div><div id="dict-state" aria-live="polite"></div>')+'</div>';
 }else if(tab==='backup'){
  const [data,health]=await Promise.all([api('/backups'),api('/health')]);if(!active(version))return;
  const entries=data.files.map((file,i)=>'<div class="list-line"><div class="spacer"><strong>'+esc(file.name)+'</strong><p class="muted small">'+
   (file.size/1024).toFixed(1)+' KiB</p></div>'+link('下载','/api/backups/'+encodeURIComponent(file.name))+
   btn('恢复','data-restore="'+i+'"')+'</div>').join('');
  content='<div class="stack">'+panel(section('数据库安全备份')+'<p class="muted">数据目录 '+esc(health.data)+'</p>'+
   '<form id="settings-form" class="stack section-gap">'+field('每日自动备份保留上限',input('backup_days',config.backup_days,'number','min="1" max="365" required'))+
   '<div class="actions">'+saveButton+btn('立即备份','id="manual-backup" type="button"')+btn('上传备份并恢复','id="upload-backup" type="button"')+'</div></form>'+
   '<p class="muted small section-gap">服务运行时按本地日期检查自动备份，启动时会检查当天。恢复前会验证文件并备份当前数据库。</p>')+
   panel(section('备份文件')+(entries||'<p class="muted">尚无备份。</p>'))+
   panel(section('操作记录')+(data.events.length?data.events.map(e=>'<div class="list-line"><span>'+esc(formatDate(e.at,true))+'</span><span class="status">'+
    (e.kind==='restore'?'恢复':'创建备份')+'</span><span class="muted small">'+esc(e.detail)+'</span></div>').join(''):'<p class="muted">暂无操作。</p>'))+'</div>';
  async function restoreExisting(i){
   const file=data.files[i];
   if(!await confirm('恢复备份','确认从 '+file.name+' 恢复？当前数据会先备份。','恢复'))return;
   const fd=new FormData();fd.append('confirm','恢复');
   const result=await api('/backups/'+encodeURIComponent(file.name)+'/restore',fd);
   await refreshMeta();toast('恢复完成。恢复前备份 '+result.protection);reload();
  }
  requestAnimationFrame(()=>{
   each('[data-restore]','click',(_,button)=>restoreExisting(Number(button.dataset.restore)));
   bind('#manual-backup','click',async()=>{const value=await api('/backups',{});toast('已创建 '+value.name);reload();});
   bind('#upload-backup','click',()=>{
    dialog('上传 SQLite 备份','<form id="backup-upload-form" class="stack">'+field('选择备份文件','<input type="file" name="file" accept=".sqlite3,.db" required>')+
     field('请输入 恢复',input('confirm','','text','required'))+btn('校验并恢复','type="submit" class="primary"')+'</form>');
    bind('#backup-upload-form','submit',async e=>{
     e.preventDefault();const result=await api('/backups/restore-upload',new FormData(e.currentTarget));
     close();await refreshMeta();toast('恢复完成。恢复前备份 '+result.protection);reload();
    });
   });
  });
 }else{
  content=panel(section('每日提醒')+'<form id="settings-form" class="stack">'+check('remind','启用每日学习提醒',config.remind)+
   field('提醒时间（本地时区）',input('remind_at',config.remind_at,'time','required'))+
   '<p class="muted">Lexora 服务和浏览器页面打开时才能发送桌面通知。每天在设定时间之后，有未完成任务时最多提醒一次。</p>'+
   '<div class="actions">'+saveButton+btn('授权桌面通知','id="notify-permission" type="button"')+'<span id="notify-state" class="muted"></span></div></form>');
 }
 mount(head+content);
 bind('#settings-form','submit',async e=>{
  e.preventDefault();const form=formData(e.currentTarget);
  if(tab==='study'){form.retention=Number(form.retention)/100;form.collection=Number(form.collection)?String(form.collection):'';}
  if(tab==='look'){form.keys=Object.fromEntries(Object.keys(keyLabels).map(k=>[k,form['key-'+k]]));}
  state.settings=await api('/settings',form,'PUT');setTheme(state.settings);toast('设置已保存');
 });
 if(tab==='look'){
  const preview=()=>{if(active(version))setTheme({theme:$('[name=theme]').value,accent:$('[name=accent]').value});};
  bind('[name=theme]','change',preview);bind('[name=accent]','input',preview);onCleanup(()=>setTheme(state.settings));
 }
 if(tab==='dictionary'){
  bind('#probe-ollama','click',async()=>{
   const r=await api('/ollama');const target=$('#ollama-state');if(!target)return;
   target.textContent=r.online?(r.models.length?'已连接 · '+r.models.length+' 个模型':'已连接 · 尚无已安装模型'):'未检测到服务';
   $('#models').innerHTML=r.models.map(m=>'<option value="'+esc(m)+'"></option>').join('');
  });
  async function readJob(){
   const job=await api('/dictionary');if(!active(version))return;
   $('#dict-state').innerHTML='<p class="muted small">'+(job.local?'ECDICT 已就绪':'本地词典索引缺失')+' · '+esc(jobNames[job.state])+
    ' · '+job.done+' / '+job.total+' · 未收录 '+job.misses+' · 失败 '+job.errors+'</p>'+progress(job.done,job.total,'词典补全进度')+
    (job.messages?.length?'<p class="muted small">'+esc(job.messages.join('；'))+'</p>':'');
   $('#dict-run').disabled=['running','paused','cancelling'].includes(job.state);
   $('#dict-pause').disabled=job.state!=='running';$('#dict-resume').disabled=job.state!=='paused';
   $('#dict-cancel').disabled=!['running','paused'].includes(job.state);$('#dict-retry').disabled=!job.errors||$('#dict-run').disabled;
  }
  bind('#dict-run','click',async()=>{await api('/dictionary/start',{mode:$('[name=dict-mode]').value});await readJob();});
  for(const action of ['pause','resume','cancel','retry'])bind('#dict-'+action,'click',async()=>{await api('/dictionary/'+action,{});await readJob();});
  await readJob();
  const timer=setInterval(()=>readJob().catch(()=>{}),1800);if(active(version))onCleanup(()=>clearInterval(timer));else clearInterval(timer);
 }
 if(tab==='reminders'){
  const update=()=>{const target=$('#notify-state');if(target)target.textContent=!('Notification' in window)?'浏览器不支持桌面通知':({granted:'已授权',denied:'权限被拒绝，可在浏览器站点设置修改',default:'尚未授权'}[Notification.permission]);};
  update();
  bind('#notify-permission','click',async()=>{if('Notification' in window)await Notification.requestPermission();update();});
 }
}

