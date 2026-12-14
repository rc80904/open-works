import React from "react";
import {readData, writeData} from "./storage";
import { useEffect, useRef, useState } from "react";
import { Activity, LayoutDashboard, ListChecks, Target, Plus, Headphones, BookOpen, PenLine, Mic, Download, Upload, Search, X, Pencil, Trash2, CalendarDays, Clock3, ChevronRight, Check, HardDrive, RefreshCw, SlidersHorizontal, NotebookPen, CircleHelp, LogIn } from "lucide-react";
import { skills, labels, types, methods, defaults, overall, estimateBand, hasCorrectCount, publishedBandMinimum, referenceBandRanges, validateEntry, validateSettings, type CountedSkill, type Entry, type Skill, type Settings } from "./model";
const icons = {listening:Headphones,reading:BookOpen,writing:PenLine,speaking:Mic};
const colors = {listening:"#5264e8",reading:"#20a58c",writing:"#df9e32",speaking:"#ad70d6"};
const today=()=>{const d=new Date();return [d.getFullYear(),String(d.getMonth()+1).padStart(2,"0"),String(d.getDate()).padStart(2,"0")].join("-");};
const blank=()=>({date:today(),type:types[0],source:"",duration:"",note:"",method:methods[0],scores:{listening:"",reading:"",writing:"",speaking:""},correct:{listening:"",reading:""}});
const fmt=(n:number|null|undefined)=>n==null?"—":n.toFixed(1);
const dateLabel=(d:string)=>d.replaceAll("-",".");
function download(data:string,name:string,type:string){const url=URL.createObjectURL(new Blob([data],{type}));const a=document.createElement("a");a.href=url;a.download=name;a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);}
export default function Scorebook(){
 const [page,setPage]=useState("overview");const [records,setRecords]=useState<Entry[]>([]);const [settings,setSettings]=useState<Settings>(defaults);const [draft,setDraft]=useState<Settings>(defaults);const [loading,setLoading]=useState(true);const [loadError,setLoadError]=useState("");const [busy,setBusy]=useState(false);const [toast,setToast]=useState("");
 const [modal,setModal]=useState(false);const [editing,setEditing]=useState<string|null>(null);const [form,setForm]=useState(blank);const [error,setError]=useState("");const [deleting,setDeleting]=useState<Entry|null>(null);const dialog=useRef<HTMLDialogElement>(null);const deleteDialog=useRef<HTMLDialogElement>(null);const importInput=useRef<HTMLInputElement>(null);
 const [search,setSearch]=useState("");const [filter,setFilter]=useState("all");const [kind,setKind]=useState("all");const [from,setFrom]=useState("");const [to,setTo]=useState("");const [range,setRange]=useState("all");const [chartType,setChartType]=useState("all");
 async function load(){setLoading(true);setLoadError("");try{const data=readData();setRecords(data.records);setSettings(data.settings);setDraft(data.settings);}catch(e){setLoadError(e instanceof Error?e.message:"加载失败，请重试。");}finally{setLoading(false);}}
 useEffect(()=>{void load();},[]);
 useEffect(()=>{if(toast){const t=setTimeout(()=>setToast(""),4000);return()=>clearTimeout(t);}},[toast]);
 useEffect(()=>{if(modal)dialog.current?.showModal();else dialog.current?.close();},[modal]);
 useEffect(()=>{if(deleting)deleteDialog.current?.showModal();else deleteDialog.current?.close();},[deleting]);
 const write=writeData;
 function openNew(skill?:Skill){setEditing(null);setForm(blank());setError("");setModal(true);if(skill)setTimeout(()=>{dialog.current?.querySelector<HTMLElement>(`[aria-label="${labels[skill]}${hasCorrectCount(skill) ? "答对题数" : "分数"}"]`)?.focus();},50);}
 function updateCorrect(skill: CountedSkill, value: string) {
  setForm(current => {
   const previous = current.correct[skill];
   const previousBand = previous === "" ? null : estimateBand(skill, Number(previous));
   const nextBand = value === "" ? null : estimateBand(skill, Number(value));
   const score = nextBand?.toString() ??
    (previousBand?.toString() === current.scores[skill] ? "" : current.scores[skill]);
   return {
    ...current,
    correct: {...current.correct, [skill]:value},
    scores: {...current.scores, [skill]:score},
   };
  });
 }
 function edit(r:Entry){setEditing(r.id);setForm({date:r.date,type:r.type,source:r.source,duration:r.duration?.toString()||"",note:r.note,method:r.method,scores:Object.fromEntries(skills.map(k=>[k,r.scores[k]?.toString()??""])) as any,correct:{listening:r.correct.listening?.toString()??"",reading:r.correct.reading?.toString()??""}});setError("");setModal(true);}
 async function save(e:React.FormEvent){e.preventDefault();setError("");setBusy(true);try{const record=validateEntry({...form,duration:form.duration===""?null:Number(form.duration),scores:Object.fromEntries(skills.map(k=>[k,form.scores[k]===""?null:Number(form.scores[k])])),correct:Object.fromEntries(["listening","reading"].map(k=>[k,form.correct[k as "listening"|"reading"]===""?null:Number(form.correct[k as "listening"|"reading"])]))});await write(editing?"PUT":"POST",{record,id:editing});setModal(false);setToast(editing?"成绩已更新":"新的进步，已记录");await load();}catch(e){setError(e instanceof Error?e.message:"保存失败。");}finally{setBusy(false);}}
 async function remove(){if(!deleting)return;setBusy(true);try{await write("DELETE",{id:deleting.id});setDeleting(null);setToast("记录已删除");await load();}catch(e){setToast(e instanceof Error?e.message:"删除失败。");}finally{setBusy(false);}}
 async function saveSettings(e:React.FormEvent){e.preventDefault();setBusy(true);try{await write("POST",{action:"settings",settings:validateSettings(draft)});setSettings(draft);setToast("备考目标已保存");}catch(e){setToast(e instanceof Error?e.message:"保存失败。");}finally{setBusy(false);}}
 async function importFile(file:File){setBusy(true);try{if(file.size>2000000)throw new Error("备份文件不能超过 2 MB。");const data=JSON.parse(await file.text());if(data.format!=="ielts-scorebook-v1")throw new Error("请选择本网站导出的 JSON 备份。");await write("POST",{action:"import",records:data.records,settings:data.settings});await load();setToast("备份已导入，相同 ID 的记录会自动跳过");}catch(e){setToast(e instanceof Error?e.message:"导入失败。");}finally{setBusy(false);if(importInput.current)importInput.current.value="";}}
 function exportJSON(){download(JSON.stringify({format:"ielts-scorebook-v1",exportedAt:new Date().toISOString(),records,settings},null,2),`雅思成绩备份-${today()}.json`,"application/json");setToast("备份已导出");}
 function exportCSV(){const rows=[["日期","类型","来源","听力","阅读","写作","口语","四科参考总分","听力答对题数","阅读答对题数","用时（分钟）","评分方式","备注"],...records.map(r=>[r.date,r.type,r.source,...skills.map(k=>r.scores[k]??""),overall(r)??"",r.correct.listening??"",r.correct.reading??"",r.duration??"",r.method,r.note])];const cell=(x:unknown)=>'"'+String(x).replace(/^\s*[=+@-]/,"'$&").replaceAll('"','""')+'"';download("\ufeff"+rows.map(row=>row.map(cell).join(",")).join("\r\n"),`雅思成绩-${today()}.csv`,"text/csv;charset=utf-8");}
 const latest=(k:Skill)=>records.find(r=>r.scores[k]!==null);
 const totalTime=records.reduce((s,r)=>s+(r.duration||0),0);const complete=records.filter(r=>overall(r)!==null);const filtered=records.filter(r=>(filter==="all"||r.scores[filter as Skill]!==null)&&(kind==="all"||r.type===kind)&&(!from||r.date>=from)&&(!to||r.date<=to)&&(!search||`${r.source} ${r.note} ${r.type}`.toLowerCase().includes(search.toLowerCase())));
 const days=settings.examDate?Math.ceil((Date.parse(settings.examDate+"T00:00:00")-Date.parse(today()+"T00:00:00"))/86400000):null;
 const ready=!loading&&!loadError;
 const cutoff=new Date();cutoff.setDate(cutoff.getDate()-Number(range));const chartRecords=[...records].reverse().filter(r=>(range==="all"||r.date>=cutoff.toISOString().slice(0,10))&&(chartType==="all"||r.type===chartType));
 const nav=(id:string,label:string,Icon:typeof Target)=><button className={`nav-item ${page===id?"active":""}`} onClick={()=>setPage(id)}><Icon size={20}/><span>{label}</span>{id==="records"&&<small>{records.length}</small>}</button>;
 const recordTable=(rows:Entry[],compact=false)=><div className="table-scroll"><table><thead><tr><th>日期 / 练习</th><th>听力</th><th>阅读</th><th>写作</th><th>口语</th><th>参考总分</th><th>用时</th><th><span className="sr-only">操作</span></th></tr></thead><tbody>{rows.map(r=><tr key={r.id}><td><div className="row-title">{r.source||r.type}</div><div className="row-meta">{dateLabel(r.date)} <span>·</span> {r.type} <span>·</span> {r.method}</div>{!compact&&r.note&&<div className="row-note">{r.note}</div>}</td>{skills.map(k=><td key={k}><span className={`score-pill ${r.scores[k]===null?"muted":k}`}>{fmt(r.scores[k])}</span>{!compact&&(k==="listening"||k==="reading")&&r.correct[k]!==null&&<small className="correct-count">{r.correct[k]}/40</small>}</td>)}<td><strong>{fmt(overall(r))}</strong></td><td className="time-cell">{r.duration?`${r.duration} min`:"—"}</td><td><div className="row-actions"><button className="icon-button" onClick={()=>edit(r)} aria-label={`编辑 ${r.source||r.date}`}><Pencil size={16}/></button><button className="icon-button danger" onClick={()=>setDeleting(r)} aria-label={`删除 ${r.source||r.date}`}><Trash2 size={16}/></button></div></td></tr>)}</tbody></table></div>;
 return <div className="app-shell">
 <aside className="sidebar"><a className="brand" href="/" aria-label="雅思手账首页"><span className="brand-icon"><Activity size={25}/></span><div>雅思手账<small>IELTS SCOREBOOK</small></div></a><div className="workspace-label">我的学习空间</div><nav>{nav("overview","成绩概览",LayoutDashboard)}{nav("records","全部记录",ListChecks)}{nav("settings","目标与备份",Target)}</nav><div className="sidebar-bottom"><div className="small-note"><NotebookPen size={21}/><p>把努力记下来，<br/>让进步看得见。</p></div><div className="profile"><span className="avatar">R</span><div>Reat<small>我的雅思备考之旅</small></div><span className="profile-dot"/></div></div></aside>
 <div className="main-shell"><header className="topbar"><div className="breadcrumb">我的学习空间 <ChevronRight size={15}/><strong>{page==="overview"?"成绩概览":page==="records"?"全部记录":"目标与备份"}</strong></div><div className="topbar-right"><span className="cloud-state"><HardDrive size={16}/>{loading?"正在读取":loadError?"读取失败":"已存本机"}</span><button className="icon-button" title="重新读取" aria-label="重新读取" onClick={()=>void load()} disabled={loading||busy}><RefreshCw size={17} className={loading?"spin":""}/></button><span className="top-avatar">R</span></div></header>
 <main><div className="page-heading"><div><div className="eyebrow">YOUR PROGRESS, ONE PRACTICE AT A TIME</div><h1>{page==="overview"?"每一次练习，都算数。":page==="records"?"记录你的每一步。":"下一站，理想分数。"}</h1><p>{page==="overview"?"在这里记录听说读写，看见一点一滴的进步。":page==="records"?"回顾每次练习、模考和正式考试，找到自己的节奏。":"为备考定一个方向，也为努力留一份备份。"}</p></div><button className="button primary" onClick={()=>openNew()} disabled={!ready||busy}><Plus size={19}/>记录新成绩</button></div>
 {loadError&&<div className="connection-error" role="alert"><span>{loadError}</span>{<button className="button secondary" onClick={()=>void load()}>重试</button>}</div>}
 {loading&&<div className="loading-bar" role="status">正在读取本地成绩…</div>}
 {page==="overview"&&<><section className="journey-banner"><div><span className="banner-eyebrow"><span/> MY IELTS JOURNEY</span><h2>小小的积累，会成为大大的进步。</h2><p>不用每次都完美，坚持记录，就是向目标更近一步。</p><button onClick={()=>setPage("settings")} className="banner-link">调整我的目标 <SlidersHorizontal size={15}/></button></div><div className="target-display"><div className="target-ring"><span>目标分数</span><strong>{settings.target.toFixed(1)}</strong><small>ACADEMIC</small></div><div className="target-date"><CalendarDays size={15}/>{days===null?"考试日期待设置":days>0?`距离考试 ${days} 天`:days===0?"今天是考试日":`考试日期 ${dateLabel(settings.examDate)}`}</div></div><div className="banner-orbit orbit-one"/><div className="banner-orbit orbit-two"/></section>
 <section className="skill-grid" aria-label="四科最新成绩">{skills.map(k=>{const Icon=icons[k];const r=latest(k);const list=records.filter(r=>r.scores[k]!==null);const previous=list[1];const delta=r&&previous?r.scores[k]!-previous.scores[k]!:null;return <article className={`skill-card ${k}`} key={k}><div className="skill-heading"><span className="skill-icon"><Icon size={20}/></span><span>{labels[k]}<small>{k.toUpperCase()}</small></span><button className="icon-button" onClick={()=>openNew(k)} disabled={!ready||busy} aria-label={`登记${labels[k]}成绩`}><Plus size={17}/></button></div><div className="skill-number">{fmt(r?.scores[k])}<span>/ 9.0</span></div><div className="skill-caption">{r?<><span>最近一次 · {dateLabel(r.date).slice(5)}</span>{delta!==null&&<span className={`delta ${delta<0?"negative":""}`}>{delta>0?"+":""}{delta.toFixed(1)}</span>}</>:<span>等待你的第一笔记录</span>}</div><div className="progress-track"><div style={{width:`${(r?.scores[k]??0)/9*100}%`}}/><i style={{left:`${settings.target/9*100}%`}}/></div><div className="skill-foot"><span>{list.length} 次记录</span><span>目标 {settings.target.toFixed(1)}</span></div></article>;})}</section>
 <div className="analysis-grid"><section className="panel trend-panel"><div className="panel-heading"><div><h2>成绩趋势 <span className="subtle">SCORE TREND</span></h2><p>各科的练习轨迹，都在这里。</p></div><select aria-label="趋势时间范围" value={range} onChange={e=>setRange(e.target.value)}><option value="all">全部时间</option><option value="30">最近 30 天</option><option value="90">最近 90 天</option></select></div><div className="chart-toolbar"><div className="chart-legend">{skills.map(k=><span key={k}><i style={{background:colors[k]}}/>{labels[k]}</span>)}<span><i className="legend-dash"/>目标</span></div><select aria-label="趋势练习类型" value={chartType} onChange={e=>setChartType(e.target.value)}><option value="all">所有类型</option>{types.map(t=><option key={t}>{t}</option>)}</select></div><div className="chart-wrap"><svg viewBox="0 0 660 230" role="img" aria-label={chartRecords.length?"雅思四科成绩趋势图，具体成绩请查看下方记录":"暂无成绩数据"}>{[0,3,6,9].map(n=><g key={n}><line x1="35" x2="635" y1={195-n/9*160} y2={195-n/9*160} stroke="#e9edf4" strokeDasharray="4 5"/><text x="9" y={200-n/9*160} fill="#8490a4" fontSize="12">{n}</text></g>)}<line x1="35" x2="635" y1={195-settings.target/9*160} y2={195-settings.target/9*160} stroke="#bec5da" strokeDasharray="6 5"/>{skills.map(k=>{const points=chartRecords.map((r,i)=>({r,x:chartRecords.length===1?335:45+i/(chartRecords.length-1)*580,y:195-(r.scores[k]||0)/9*160})).filter(p=>p.r.scores[k]!==null);return <g key={k}><polyline points={points.map(p=>`${p.x},${p.y}`).join(" ")} fill="none" stroke={colors[k]} strokeWidth="2.5" strokeLinejoin="round"/>{points.map(p=><circle key={p.r.id} cx={p.x} cy={p.y} r="4" fill="white" stroke={colors[k]} strokeWidth="2"><title>{p.r.date} · {labels[k]} {fmt(p.r.scores[k])} · {p.r.source}</title></circle>)}</g>;})}{chartRecords.filter((_,i)=>i===0||i===chartRecords.length-1||i===Math.floor(chartRecords.length/2)).map(r=>{const i=chartRecords.indexOf(r);return <text key={r.id} x={chartRecords.length===1?335:45+i/(chartRecords.length-1)*580} y="224" textAnchor="middle" fill="#8490a4" fontSize="12">{r.date.slice(5).replace("-",".")}</text>;})}</svg>{!chartRecords.length&&<div className="chart-empty"><span className="empty-chart-icon"><Activity size={25}/></span><strong>{records.length?"这个范围内还没有记录":"你的进步曲线，即将从这里开始"}</strong><span>{records.length?"试试切换时间或练习类型":"登记第一份成绩，让每次努力都有迹可循"}</span></div>}</div></section>
 <section className="panel summary-panel"><div className="panel-heading"><h2>练习足迹</h2><span className="soft-icon"><ListChecks size={19}/></span></div><div className="summary-number">{records.length}<span>次练习与考试</span></div><div className="summary-item"><span><Clock3 size={17}/>已记录用时</span><strong>{totalTime>=60?`${(totalTime/60).toFixed(1)} 小时`:`${totalTime} 分钟`}</strong></div><div className="summary-item"><span><NotebookPen size={17}/>四科完整记录</span><strong>{complete.length} 次</strong></div><div className="summary-item"><span><Target size={17}/>最近参考总分</span><strong>{fmt(complete[0]?overall(complete[0]):null)}</strong></div><p className="hint"><CircleHelp size={15}/>参考总分只来自同一次四科完整记录，不拼合不同练习。</p></section></div>
 <section className="panel records-panel"><div className="panel-heading"><div><h2>最近记录 <span className="count">{records.length}</span></h2><p>每一次认真练习，都值得被记录。</p></div><button className="text-button" onClick={()=>setPage("records")}>查看全部 <ListChecks size={16}/></button></div>{records.length?recordTable(records.slice(0,5),true):<Empty onAdd={()=>openNew()} disabled={!ready||busy}/>}</section></>}
 {page==="records"&&<section className="panel records-panel"><div className="panel-heading"><div><h2>全部成绩 <span className="count">{records.length}</span></h2><p>单科成绩独立保留，四科完整记录显示参考总分。</p></div><button className="button secondary" onClick={exportCSV} disabled={!ready||!records.length}><Download size={16}/>导出 CSV</button></div><div className="filters"><label className="search-box"><Search size={18}/><input aria-label="搜索记录" placeholder="搜索题目来源、备注…" value={search} onChange={e=>setSearch(e.target.value)}/></label><select aria-label="按科目筛选" value={filter} onChange={e=>setFilter(e.target.value)}><option value="all">全部科目</option>{skills.map(k=><option key={k} value={k}>{labels[k]}</option>)}</select><select aria-label="按类型筛选" value={kind} onChange={e=>setKind(e.target.value)}><option value="all">全部类型</option>{types.map(t=><option key={t}>{t}</option>)}</select><label className="date-filter">从<input aria-label="开始日期" type="date" value={from} onChange={e=>setFrom(e.target.value)}/></label><label className="date-filter">至<input aria-label="结束日期" type="date" value={to} onChange={e=>setTo(e.target.value)}/></label>{(search||filter!=="all"||kind!=="all"||from||to)&&<button className="text-button" onClick={()=>{setSearch("");setFilter("all");setKind("all");setFrom("");setTo("");}}>清除筛选</button>}</div>{filtered.length?recordTable(filtered):records.length?<div className="empty-state"><Search size={28}/><h3>没有找到符合条件的记录</h3><p>调整筛选条件，再试一次。</p></div>:<Empty onAdd={()=>openNew()} disabled={!ready||busy}/>}<div className="table-footer">共 {filtered.length} 条记录</div></section>}
 {page==="settings"&&<div className="settings-grid"><section className="panel settings-panel"><div className="panel-heading"><div><h2>我的备考目标</h2><p>给下一次进步，一个明确的方向。</p></div><Target size={24}/></div><form onSubmit={saveSettings}><label className="field">目标分数<select value={draft.target} onChange={e=>setDraft({...draft,target:Number(e.target.value)})}>{Array.from({length:19},(_,i)=>i/2).map(n=><option key={n} value={n}>{n.toFixed(1)}</option>)}</select></label><label className="field">目标考试日期 <span className="optional">选填</span><input type="date" value={draft.examDate} onChange={e=>setDraft({...draft,examDate:e.target.value})}/></label><label className="field">每周可学习时间（小时）<span className="optional">选填</span><input type="number" min="0" max="168" step="0.5" placeholder="例如 20" value={draft.weeklyHours} onChange={e=>setDraft({...draft,weeklyHours:e.target.value})}/></label><p className="form-hint">目标分数会显示在各科进度条和趋势图中。考试日期尚未确定时，可以留空。</p><button type="submit" className="button primary" disabled={!ready||busy}><Check size={17}/>{busy?"正在保存…":"保存目标"}</button></form></section><div><section className="panel settings-panel"><div className="panel-heading"><div><h2>成绩备份</h2><p>你的努力，值得好好保存。</p></div><HardDrive size={24}/></div><div className="backup-item"><div><h3>导出完整备份</h3><p>包含全部成绩和目标，之后可重新导入。</p></div><button className="button secondary" onClick={exportJSON} disabled={!ready||busy}><Download size={16}/>导出 JSON</button></div><div className="backup-item"><div><h3>从备份恢复</h3><p>合并本网站的 JSON 备份；相同 ID 跳过，目标以备份为准。</p></div><button className="button secondary" onClick={()=>importInput.current?.click()} disabled={!ready||busy}><Upload size={16}/>导入备份</button><input ref={importInput} type="file" accept="application/json,.json" hidden onChange={e=>{const f=e.target.files?.[0];if(f)void importFile(f);}}/></div><div className="backup-item"><div><h3>导出表格</h3><p>下载 CSV，使用 Excel 查看或整理。</p></div><button className="button secondary" onClick={exportCSV} disabled={!ready||busy||!records.length}><Download size={16}/>导出 CSV</button></div></section><div className="privacy-note"><HardDrive size={19}/><p>成绩保存在当前浏览器。清理站点数据或换设备前，请先导出 JSON 备份。</p></div></div></div>}
 <footer className="page-footer"><span>IELTS SCOREBOOK</span><span>记录当下，靠近理想。</span></footer></main></div>
 <dialog ref={dialog} onCancel={e=>{if(busy)e.preventDefault();else setModal(false);}} className="entry-dialog" aria-labelledby="entry-title"><div className="dialog-heading"><div><span className="eyebrow">A LITTLE PROGRESS</span><h2 id="entry-title">{editing?"编辑成绩":"记录一份新成绩"}</h2><p>不用填满四科，只记录这次练过的内容。</p></div><button className="icon-button" aria-label="关闭" onClick={()=>setModal(false)} disabled={busy}><X size={21}/></button></div><form onSubmit={save}><div className="form-grid"><label className="field">练习日期<input type="date" required value={form.date} onChange={e=>setForm({...form,date:e.target.value})}/></label><label className="field">记录类型<select value={form.type} onChange={e=>setForm({...form,type:e.target.value})}>{types.map(t=><option key={t}>{t}</option>)}</select></label></div><label className="field">题目来源 / 名称 <span className="optional">选填</span><input placeholder="例如：剑桥雅思 19 · Test 1" maxLength={200} value={form.source} onChange={e=>setForm({...form,source:e.target.value})}/></label><div className="score-form-heading">
  <strong>这次的成绩</strong>
  <span id="estimate-note">听力和 A 类阅读可按答对题数换算参考分，分数也可手动调整。</span>
 </div>
 <div className="form-grid">
  {(["listening", "reading"] as const).map(skill => {
   const raw = form.correct[skill];
   const band = raw === "" ? null : estimateBand(skill, Number(raw));
   const entered = form.scores[skill];
   return (
    <div key={skill}>
     <label className="field">
      {labels[skill]}答对题数 <span className="optional">/ 40</span>
      <input
       aria-label={`${labels[skill]}答对题数`}
       aria-describedby="estimate-note"
       type="number" inputMode="numeric" min="0" max="40" step="1"
       placeholder="输入答对题数"
       value={raw}
       onChange={e => updateCorrect(skill, e.target.value)}
      />
     </label>
     <p className="score-reference" role="status">
      {band !== null && <>
       {band < publishedBandMinimum[skill] ? "练习估分" : "换算参考分"} {fmt(band)}
       {entered !== "" && Number(entered) !== band && <> · 登记分 {fmt(Number(entered))}</>}
      </>}
     </p>
    </div>
   );
  })}
 </div>
 <details className="conversion-details">
  <summary>查看分数换算表</summary>
  <table>
   <thead><tr><th scope="col">分数</th><th scope="col">听力答对题数</th><th scope="col">A 类阅读答对题数</th></tr></thead>
   <tbody>
    {referenceBandRanges.map(({band, listening, reading}) => (
     <tr key={band}>
      <th scope="row">{fmt(band)}</th>
      <td>{band >= publishedBandMinimum.listening ? listening : "—"}</td>
      <td>{reading}</td>
     </tr>
    ))}
   </tbody>
  </table>
  <p>表中为公开参考区间，各套试卷的分数门槛可能略有浮动。低于表中区间时，页面显示练习估分。</p>
  <p className="conversion-sources">
   <a href="https://ielts.idp.com/vietnam/about/news-and-articles/article-ielts-test-format-explained" target="_blank" rel="noopener noreferrer">IDP 听力</a>
   <a href="https://ielts.idp.com/oman/results/scores/reading" target="_blank" rel="noopener noreferrer">IDP A 类阅读</a>
   <a href="https://www.chinaielts.org/prepare/understand-ielts-score/bands" target="_blank" rel="noopener noreferrer">雅思官方计分说明</a>
  </p>
 </details>
 <div className="score-input-grid">
  {skills.map(skill => {
   const Icon = icons[skill];
   return (
    <label key={skill} className={`score-field ${skill}`}>
     <span><Icon size={17}/>{labels[skill]}</span>
     <select
      aria-label={`${labels[skill]}分数`}
      value={form.scores[skill]}
      onChange={e => {
       const value = e.target.value;
       setForm(current => ({
        ...current,
        scores: {...current.scores, [skill]:value},
        correct: hasCorrectCount(skill) && value === ""
         ? {...current.correct, [skill]:""}
         : current.correct,
       }));
      }}
     >
      <option value="">未登记</option>
      {Array.from({length:19}, (_, i) => i / 2).map(n => (
       <option key={n} value={n}>{n.toFixed(1)}</option>
      ))}
     </select>
    </label>
   );
  })}
 </div>
 <div className="form-grid"><label className="field">总用时（分钟）<span className="optional">选填</span><input type="number" min="1" max="1440" step="1" placeholder="例如 60" value={form.duration} onChange={e=>setForm({...form,duration:e.target.value})}/></label><label className="field">评分方式<select value={form.method} onChange={e=>setForm({...form,method:e.target.value})}>{methods.map(m=><option key={m}>{m}</option>)}</select></label></div><label className="field">复盘备注<span className="optional">选填</span><textarea rows={3} maxLength={3000} placeholder="哪里进步了？下次最想改进什么？" value={form.note} onChange={e=>setForm({...form,note:e.target.value})}/></label>{error&&<div className="form-error" role="alert">{error}</div>}<div className="dialog-footer"><span><HardDrive size={15}/>保存到我的本地记录</span><button type="button" className="button secondary" onClick={()=>setModal(false)} disabled={busy}>取消</button><button type="submit" className="button primary" disabled={busy}>{busy?"正在保存…":"保存成绩"}</button></div></form></dialog>
 <dialog ref={deleteDialog} className="delete-dialog" onCancel={e=>{if(busy)e.preventDefault();else setDeleting(null);}} aria-labelledby="delete-title"><span className="delete-icon"><Trash2 size={26}/></span><h2 id="delete-title">删除这条成绩？</h2><p>{deleting?.source||deleting?.type} · {deleting?.date}<br/>删除后无法直接恢复，可先导出备份。</p><div className="delete-buttons"><button className="button secondary" onClick={()=>setDeleting(null)} disabled={busy}>保留记录</button><button className="button destructive" onClick={()=>void remove()} disabled={busy}>{busy?"正在删除…":"确认删除"}</button></div></dialog>
 {toast&&<div className="toast" role="status"><Check size={18}/>{toast}<button className="icon-button" aria-label="关闭提示" onClick={()=>setToast("")}><X size={16}/></button></div>}
 </div>;
}
function Empty({onAdd,disabled}:{onAdd:()=>void;disabled:boolean}){return <div className="empty-state"><span className="empty-icon"><NotebookPen size={29}/></span><h3>从第一份成绩开始</h3><p>一场模考，或一次单科练习，都可以记在这里。</p><button className="button secondary" onClick={onAdd} disabled={disabled}><Plus size={17}/>登记第一份成绩</button></div>;}

