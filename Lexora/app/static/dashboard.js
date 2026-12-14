import {$,api,active,esc,btn,link,icon,mount,heading,panel,section,empty,progress,colors,labels,bind,dateOffset,duration,pct,wordButton,queryString,select} from './ui.js';

const dateTitle=s=>new Intl.DateTimeFormat('zh-CN',{month:'long',day:'numeric',weekday:'long'}).format(new Date(s+'T12:00:00'));
const ind=(name,n,note,glyph)=>'<div class="panel metric"><span>'+icon(glyph)+esc(name)+'</span><b>'+esc(n)+'</b>'+(note?'<small>'+esc(note)+'</small>':'')+'</div>';
function dist(s){
 const values=Object.entries(s.distribution);
 return '<div class="segment" aria-label="各学习状态的词汇比例">'+values.map(([k,v])=>'<i style="background:'+colors[k]+';width:'+(s.total?v/s.total*100:0)+'%"></i>').join('')+'</div>'+
  '<div class="legend">'+values.map(([k,v])=>'<span><i class="swatch" style="background:'+colors[k]+'"></i>'+labels[k]+' '+v+'</span>').join('')+'</div>';
}
function forecast(s,days){
 const dates=Array.from({length:days},(_,i)=>dateOffset(s.today,i+1));
 const max=Math.max(1,...dates.map(d=>s.forecast[d]||0));
 return '<div class="forecast" aria-label="已安排的未来复习量">'+dates.map((d,i)=>{
  const n=s.forecast[d]||0;
  return '<div title="'+d+' · '+n+' 词"><i class="'+(n?'':'zero')+'" style="height:'+Math.max(2,Math.round(n/max*70))+'px"></i><span>'+(days===7||i%5===0?d.slice(5).replace('-','/'):'·')+'</span></div>';
 }).join('')+'</div><p class="muted small section-gap">未来 '+days+' 天已有 '+dates.reduce((n,d)=>n+(s.forecast[d]||0),0)+' 项复习安排。</p>';
}
function heat(s,days){
 const first=dateOffset(s.today,1-days);
 const weekday=(new Date(first+'T12:00:00').getDay()+6)%7;
 const cells=Array.from({length:days},(_,i)=>{
  const day=dateOffset(first,i),n=s.activities[day]||0,level=n>=30?4:n>=15?3:n>=5?2:n?1:0;
  return '<button data-date="'+day+'" data-level="'+level+'" title="'+day+' · '+n+' 项" aria-label="'+day+' '+n+' 项学习活动"></button>';
 });
 return '<div class="heat-scroll"><div class="heat">'+('<span></span>'.repeat(weekday))+cells.join('')+'</div></div><div class="heat-labels"><span>'+first+'</span><span class="spacer"></span><span>少</span><span>▨</span><span>多</span><span>'+s.today+'</span></div>';
}
function forecastPanel(s){
 return panel(section('未来复习量',select('forecast',[[7,'未来 7 天'],[30,'未来 30 天']],7))+'<div id="forecast-body">'+forecast(s,7)+'</div>');
}
function heatPanel(s,days=91){
 return panel(section('学习活动',select('heat',[[28,'最近 4 周'],[91,'最近 13 周'],[365,'最近一年']],days))+'<div id="heat-body">'+heat(s,days)+'</div>');
}
function charts(s){
 bind('[name=forecast]','change',e=>$('#forecast-body').innerHTML=forecast(s,Number(e.currentTarget.value)));
 bind('[name=heat]','change',e=>$('#heat-body').innerHTML=heat(s,Number(e.currentTarget.value)));
}
export async function home(_,version){
 const s=await api('/stats');
 if(!active(version))return;
 const ready=s.total>0,open=s.task.total-s.task.done;
 const action=ready?link(open?'继续学习':'查看每日新词','#daily','button primary','sun'):link('导入词汇','#import','button primary','upload');
 const hero='<section class="panel hero"><div class="hero-copy"><span class="hero-tag">'+icon('sun')+' 今日学习</span><h2>'+(ready?(open?'继续今天的新词任务':'查看今天的学习安排'):'建立你的第一份词库')+'</h2><p>'+
  (ready?(open?'还有 '+open+' 个新词。到期复习独立安排。':'今天的新词任务暂无待学词汇。'):'导入已有词表，或从 PDF 阅读站导入标记过的生词。')+
  '</p><div class="actions">'+action+(ready?link('开始复习','#due','button','clock'):link('手动添加','#import?tab=manual','button','plus'))+'</div></div>'+
  '<div class="hero-progress"><strong>今日新词进度</strong><b>'+s.task.done+' <span class="muted small">/ '+s.task.total+' 词</span></b>'+progress(s.task.done,s.task.total,'今日新词进度')+
  '<span class="muted small">今日 '+duration(s.duration)+' · 连续 '+s.streak+' 天 · '+s.wrong+' 个错词</span></div></section>';
 const metrics='<div class="metrics">'+ind('全部词汇',s.total,'个人全局词库','book')+ind('完全掌握',s.distribution.easy,'占词库 '+pct(s.total?s.distribution.easy/s.total:null),'check')+
  ind('今日新词',open,'剩余待学','sun')+ind('到期复习',s.due,'含逾期词汇','clock')+'</div>';
 const recent=s.recent.length?s.recent.map(c=>'<div class="list-line">'+icon('folder')+link(c.name,'#words?collection='+c.id,'link')+'<span class="spacer"></span><span class="muted small">'+c.count+' 词</span></div>').join(''):
  '<p class="muted">导入时可指定词库，或在「我的词库」中创建。</p>';
 mount(heading('学习概览','', '<span class="today-date">'+icon('calendar')+' '+esc(dateTitle(s.today))+'</span>')+
  '<div class="stack">'+hero+metrics+'<div class="grid home-secondary">'+forecastPanel(s)+panel(section('词汇掌握程度')+dist(s))+'</div>'+
  '<div class="grid home-secondary">'+heatPanel(s)+panel(section('最近词库',link('查看全部','#collections','link'))+recent)+'</div></div>');
 charts(s);
}
const ranges=[['today','今日'],['7','最近 7 天'],['30','最近 30 天'],['90','最近 90 天'],['year','本年度'],['all','全部时间'],['custom','自定义']];
export async function statistics(params,version){
 const range=params.get('range')||'30',[base,families,metadata]=await Promise.all([api('/stats'),api('/roots'),api('/metadata')]);
 if(!active(version))return;
 const end=params.get('end')||base.today;
 const start=range==='all'?'':range==='today'?base.today:range==='year'?base.today.slice(0,4)+'-01-01':range==='custom'?params.get('start')||base.today:dateOffset(base.today,1-Number(range));
 const s=start?await api('/stats?'+queryString({start,end})):base;
 if(!active(version))return;
 const sum=key=>s.days.reduce((n,d)=>n+d[key],0),reviews=sum('reviews');
 const filter='<div class="toolbar">'+select('range',ranges,range,'aria-label="统计周期"')+(range==='custom'?'<input type="date" id="date-start" value="'+esc(start)+'" aria-label="开始日期"><input type="date" id="date-end" value="'+esc(end)+'" aria-label="结束日期">'+btn('应用','id="dates"'):'')+'</div>';
 const scores=['spelling','listening'].map((k,i)=>{
  const r=s.training.find(t=>t.mode===k);
  return '<div class="list-line"><span class="spacer">'+(i?'听音辨词':'拼写测试')+'</span><strong>'+pct(r?r.correct/r.total:null)+'</strong><span class="muted small">'+(r?r.correct+' / '+r.total:'无记录')+'</span></div>';
 }).join('');
 const tough=s.tough.length?s.tough.map(w=>'<div class="list-line">'+wordButton(w)+'<span class="spacer"></span><span class="muted">'+w.lapses+' 次遗忘</span></div>').join(''):'<p class="muted">暂无进入长期复习后被评为“不认识”的词。</p>';
 const scopes=(items,key)=>items.length?items.map(item=>'<div class="list-line">'+link(item.name,'#words?'+key+'='+item.id,'link')+'<span class="spacer"></span><span class="muted small">'+item.mastered+' / '+item.count+' 词</span><strong>'+pct(item.count?item.mastered/item.count:null)+'</strong></div>').join(''):'<p class="muted">暂无进度记录。</p>';
 const rows=s.days.slice().reverse().map(r=>'<tr><td><button class="quiet" data-date="'+r.day+'">'+r.day+'</button></td><td>'+r.fresh+'</td><td>'+r.reviews+'</td><td>'+duration(r.duration)+'</td></tr>').join('');
 mount(heading('学习统计','复习成功率按再次评价为认识或完全掌握的比例计算。')+filter+
  '<div class="stack"><div class="metrics">'+ind('首次学习',sum('fresh'),'不同词汇','sun')+ind('复习',reviews,'正式评价次数','clock')+
  ind('实际复习成功率',pct(reviews?sum('success')/reviews:null),'所选时间范围','check')+ind('FSRS 估计回忆概率',pct(s.recall),'当前 '+s.recall_count+' 张未暂停卡片','chart')+'</div>'+
  '<div class="grid two">'+heatPanel(s,365)+forecastPanel(s)+'</div><div class="grid two">'+panel(section('专项训练正确率')+scores)+
  panel(section('词汇掌握程度')+dist(s)+'<p class="muted small section-gap">当前全局掌握率 '+pct(s.total?s.distribution.easy/s.total:null)+' · 遗忘 '+s.lapses+' 次 · 连续 '+s.streak+' 天</p>')+'</div>'+
  '<div class="grid two">'+panel(section('词库掌握率')+scopes(metadata.collections,'collection'))+panel(section('词族掌握率')+scopes(families.roots.filter(r=>r.count).slice(0,12),'root'))+'</div>'+
  '<div class="grid two">'+panel(section('顽固词汇')+tough)+panel(section('每日记录','<span class="muted small">累计 '+duration(sum('duration'))+'</span>')+
  (rows?'<div class="scroll-table"><table><thead><tr><th>日期</th><th>新词</th><th>复习</th><th>学习时长</th></tr></thead><tbody>'+rows+'</tbody></table></div>':'<p class="muted">此周期没有学习记录。</p>'))+'</div></div>');
 bind('[name=range]','change',e=>location.hash='stats?range='+e.currentTarget.value);
 bind('#dates','click',()=>location.hash='stats?'+queryString({range:'custom',start:$('#date-start').value,end:$('#date-end').value}));
 charts(s);
}

