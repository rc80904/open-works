import json
from uuid import uuid4
from zipfile import BadZipFile
from typing import Literal

import pymupdf
from fastapi import APIRouter,Body,File,Form,HTTPException,UploadFile
from fastapi.responses import FileResponse,JSONResponse,Response
from subprocess import TimeoutExpired
from openpyxl.utils.exceptions import InvalidFileException
from pydantic import BaseModel,Field

from . import backups,imports,lexicon,study,voice
from .db import HOME,DATA,DEFAULTS,connect,day,dumps,get_settings,stamp
from .library import BASE,COLS,clean_word,scoped

router=APIRouter()


class ImportBody(BaseModel):
    rows:list=Field(max_length=imports.MAX_ROWS)
    collection:int=0
    token:str=Field(min_length=8,max_length=100)
    conflict:Literal["keep","initial"]="keep"


@router.post("/import/preview")
def preview(file:UploadFile=File(),mapping:str=Form("{}"),separator:str=Form(""),
            initial:str=Form("new"),ocr:bool=Form(False)):
    raw=file.file.read(imports.MAX_FILE+1)
    name=(file.filename or "").replace("\\","/").split("/")[-1][:250]
    try:
        parsed_mapping=json.loads(mapping)
        if not isinstance(parsed_mapping,dict): raise ValueError("字段映射须为对象")
        with connect() as db:
            tess=(get_settings(db).get("tessdata") or str(HOME/"resources/tessdata")) if ocr else False
        parsed=imports.parse_file(name,raw,parsed_mapping,separator,initial,tess or bool(ocr))
    except (ValueError,TypeError,AttributeError,KeyError,pymupdf.FileDataError,BadZipFile,InvalidFileException,RuntimeError,imports.csv.Error) as exc:
        raise HTTPException(422,"无法读取此文件。"+str(exc)[:300])
    lexicon.annotate(parsed["rows"])
    with connect() as db:
        return imports.compare(db,parsed)


@router.post("/import")
def import_words(body:ImportBody):
    with connect(True) as db:
        return imports.commit(db,body.rows,body.collection,body.token,body.conflict)


@router.get("/import/history")
def import_history():
    with connect() as db:
        return [dict(r)|{"summary":json.loads(r["summary"])} for r in db.execute(
            "SELECT id,at,summary,undone FROM imports ORDER BY id DESC LIMIT 30")]


@router.post("/import/{event}/undo")
def undo_import(event:int):
    with connect(True) as db:
        return imports.undo_import(db,event)


@router.get("/export")
def export(collection:int=0,state:Literal["all","known","unknown"]="all",format:Literal["lexora","reader"]="lexora"):
    where,vals=scoped(collection=collection)
    if state!="all":
        where+=(" AND " if where else " WHERE ")+("l.state IN ('good','easy')" if state=="known" else "l.state='again'")
    with connect() as db:
        rows=db.execute("SELECT "+COLS+BASE+where+" ORDER BY w.norm",vals).fetchall()
        entries=[]
        for row in rows:
            r=clean_word(row)
            word=r["id"]
            entries.append({"word":r["display"],"normalized":r["norm"],"status":r["state"],"kind":r["kind"],
                "fields":r["fields"],"note":r["note"],"tags":[t[0] for t in db.execute("SELECT tag FROM tags WHERE word=?",(word,))],
                "forms":[dict(f) for f in db.execute("SELECT form,base,provenance FROM forms WHERE word=?",(word,))],
                "sources":[dict(s) for s in db.execute("SELECT name,original,meta FROM sources WHERE word=?",(word,))]})
    if format=="reader":
        result={"version":2,"known":{},"unknown":{},"proper":{},"completedDocs":{}}
        for r in entries:
            bucket="proper" if r["kind"]=="proper" and state=="all" else {"good":"known","easy":"known","again":"unknown"}.get(r["status"])
            if bucket:
                result[bucket][r["normalized"]]={"source":next((s["name"] for s in r["sources"]),"Lexora"),
                    "sampleSentence":next((x.get("en","") for x in r["fields"].get("examples",[])),"")}
        if state!="all": result={"type":state,"words":result[state]}
    else:
        result={"schema":"lexora","schema_version":1,"exported_at":stamp(),"words":entries}
    return JSONResponse(result,headers={"Content-Disposition":f'attachment; filename="lexora-{format}-{state}.json"'})


@router.get("/study")
def get_study(mode:Literal["daily","due","cards"]="daily",collection:int=0,root:int=0):
    with connect(mode=="daily") as db:
        response=study.queue(db,mode,get_settings(db),collection,root)
        if response["word"]: response["word"]=clean_word(response["word"])
        if "words" in response: response["words"]=[clean_word(x) for x in response["words"]]
        return response


@router.post("/study/extra")
def extra(number:int=20,collection:int=0,root:int=0,tag:str|None=None):
    with connect(True) as db:
        today=study.ensure_day(db,get_settings(db),min(1000,max(1,number)),collection or None,tag,root or None)
    return {"day":today}


class Grade(BaseModel):
    word:int
    rating:int=Field(ge=1,le=4)
    mode:Literal["daily","due","cards","list"]
    token:str=Field(min_length=8,max_length=100)
    revision:int
    duration:int=0
    task_day:str|None=None


@router.post("/study/grade")
def grade(body:Grade):
    with connect(True) as db:
        return study.grade(db,body.word,body.rating,body.mode,body.token,body.revision,body.duration,body.task_day)


@router.post("/study/undo/{event}")
def undo_grade(event:int):
    with connect(True) as db:
        return study.undo(db,event)


class Training(BaseModel):
    word:int
    mode:Literal["spelling","listening"]
    session:str=Field(max_length=100)
    answer:str=Field(max_length=12000)
    token:str=Field(min_length=8,max_length=100)
    duration:int=0
    choice:bool=False


def clue(fields):
    return next((r.get("zh") or r.get("en") for r in fields.get("definitions",[]) if r.get("zh") or r.get("en")),"")


@router.get("/training")
def training_words(collection:int=0,retry:bool=False,mode:Literal["spelling","listening"]="spelling"):
    where,vals=scoped(collection=collection)
    where+=(" AND " if where else " WHERE ")+"l.paused=0"
    if retry:
        where+=" AND EXISTS(SELECT 1 FROM training t WHERE t.word=w.id AND t.mode=? AND t.correct=0 AND t.id=(SELECT MAX(t2.id) FROM training t2 WHERE t2.word=w.id AND t2.mode=t.mode))"
        vals.append(mode)
    with connect() as db:
        words=[clean_word(x) for x in db.execute("SELECT "+COLS+BASE+where+" ORDER BY random() LIMIT 30",vals)]
        options=db.execute("SELECT fields FROM words WHERE json_array_length(fields,'$.definitions')>0 ORDER BY random() LIMIT 150")
        choices=list(dict.fromkeys(v for row in options if (v:=clue(json.loads(row[0])))))[:60]
    return {"session":uuid4().hex,"words":words,"choices":choices}


@router.post("/training")
def train(body:Training):
    with connect(True) as db:
        row=db.execute("SELECT norm,display,fields FROM words WHERE id=?",(body.word,)).fetchone()
        if not row: raise HTTPException(404,"词汇不存在")
        correct_answer=clue(json.loads(row["fields"])) if body.choice else row["display"]
        response=body.answer.strip().casefold()
        correct=bool(response and response==correct_answer.casefold())
        old=db.execute("SELECT correct FROM training WHERE token=?",(body.token,)).fetchone()
        if old: return {"correct":bool(old[0]),"answer":correct_answer}
        db.execute("INSERT INTO training(token,word,mode,session,correct,answer,day,at,duration) VALUES(?,?,?,?,?,?,?,?,?)",
            (body.token,body.word,body.mode,body.session,int(correct),body.answer,day(get_settings(db)),stamp(),min(90,max(0,body.duration))))
    return {"correct":correct,"answer":correct_answer}


@router.get("/pronounce")
def pronounce(term:str,accent:Literal["uk","us"]="uk",speed:float=1):
    word=imports.norm_term(term)
    if not word or not .6<=speed<=1.4:
        raise HTTPException(422,"无法播放这个词形或语速")
    try:
        audio=voice.pronounce(word[1],"en-GB" if accent=="uk" else "en-US",round((speed-1)*9))
    except (ValueError,OSError,TimeoutExpired) as exc:
        raise HTTPException(503,"Windows 本地英语语音不可用") from exc
    return Response(audio,media_type="audio/wav")


@router.get("/settings")
def settings():
    with connect() as db: return get_settings(db)


@router.put("/settings")
def save_settings(body:dict=Body()):
    import re
    with connect(True) as db:
        current=get_settings(db)
        value=current|{k:v for k,v in body.items() if k in DEFAULTS or k=="tessdata"}
        try:
            for key,lo,hi in (("quota",1,1000),("backup_days",1,365),("ollama_timeout",5,600),("ollama_parallel",1,4)):
                value[key]=int(value[key])
                if not lo<=value[key]<=hi: raise ValueError()
            for key,lo,hi in (("retention",.7,.99),("temperature",0,2)):
                value[key]=float(value[key])
                if not lo<=value[key]<=hi: raise ValueError()
            for key in ("reset","remind_at"):
                if not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]",value[key]): raise ValueError()
            if value["strategy"] not in study.SORTS or value["theme"] not in ("light","dark","system"): raise ValueError()
            if not re.fullmatch(r"#[0-9a-fA-F]{6}",value["accent"]): raise ValueError()
            value["ollama_url"]=lexicon.ollama_address(value["ollama_url"])
            for key in ("tag","model","tessdata"): value[key]=imports.text_value(value.get(key),300)
            if value["collection"]: value["collection"]=str(int(value["collection"]))
            for key in ("online","remind"):
                if not isinstance(value[key],bool): raise ValueError()
            value["keys"]={k:imports.text_value(value["keys"].get(k,v),100) for k,v in DEFAULTS["keys"].items()}
        except (ValueError,TypeError,AttributeError):
            raise HTTPException(422,"设置超出允许范围，请检查时间、保持率、并发和本机服务地址")
        db.execute("INSERT OR REPLACE INTO settings VALUES(1,?)",(dumps(value),))
        if any(current[k]!=value[k] for k in ("quota","strategy","collection","tag")):
            today=day(value)
            if not db.execute("SELECT 1 FROM task_items WHERE day=? AND phase<>'pending'",(today,)).fetchone():
                db.execute("DELETE FROM daily WHERE day=?",(today,))
    return value


@router.get("/ollama")
def ollama():
    with connect() as db: values=get_settings(db)
    return lexicon.ollama_models(values)


@router.get("/dictionary")
def dictionary():
    with lexicon.CONTROL: return dict(lexicon.JOB)|{"local":lexicon.DICT.exists()}


class DictJob(BaseModel):
    mode:Literal["local","online","ai"]="local"
    words:list[int]=Field(default_factory=list,max_length=imports.MAX_ROWS)


@router.post("/dictionary/start")
def dict_start(body:DictJob):
    with lexicon.CONTROL:
        if lexicon.JOB["state"] in ("running","paused","cancelling"): raise HTTPException(409,"已有补全任务运行")
        with connect() as db:
            options=get_settings(db)
            ids=body.words or [r[0] for r in db.execute("SELECT id FROM words WHERE COALESCE(json_array_length(fields,'$.definitions'),0)=0")]
        if body.mode=="online" and not options["online"]: raise HTTPException(422,"请在设置中启用在线词典")
        if body.mode=="ai" and not options["model"]: raise HTTPException(422,"请先在设置中选择 Ollama 模型")
        lexicon.FAILED.clear()
        lexicon.JOB.update(state="running",done=0,total=len(ids),errors=0,misses=0,messages=[],mode=body.mode)
        lexicon.POOL.submit(lexicon.run_job,ids,body.mode,options)
        return dict(lexicon.JOB)


@router.post("/dictionary/{action}")
def dict_control(action:Literal["pause","resume","cancel","retry"]):
    if action=="retry":
        with lexicon.CONTROL:
            failed=list(lexicon.FAILED)
            mode=lexicon.JOB.get("mode","local")
        if not failed: raise HTTPException(422,"没有失败项可重试")
        return dict_start(DictJob(mode=mode,words=failed))
    with lexicon.CONTROL:
        state=lexicon.JOB["state"]
        if action=="pause" and state=="running": lexicon.JOB["state"]="paused"
        if action=="resume" and state=="paused": lexicon.JOB["state"]="running"
        if action=="cancel" and state in ("running","paused"): lexicon.JOB["state"]="cancelling"
        lexicon.CONTROL.notify_all()
        return dict(lexicon.JOB)


@router.get("/backups")
def list_backups():
    with connect() as db:
        events=[dict(r) for r in db.execute("SELECT at,kind,detail FROM audit ORDER BY id DESC LIMIT 30")]
    files=[{"name":x.name,"size":x.stat().st_size} for x in sorted(backups.DIR.glob("*.sqlite3"),reverse=True) if backups.PATTERN.fullmatch(x.name)]
    return {"files":files,"events":events}


@router.post("/backups")
def create_backup():
    return {"name":backups.backup("manual")}


@router.get("/backups/{name}")
def download_backup(name:str):
    path=backups.path_for(name)
    return FileResponse(path,media_type="application/octet-stream",filename=path.name)


@router.post("/backups/{name}/restore")
def restore_backup(name:str,confirm:str=Form()):
    if confirm!="恢复": raise HTTPException(422,"请确认恢复")
    ensure_restore_idle()
    return {"protection":backups.restore(backups.path_for(name))}


@router.post("/backups/restore-upload")
def restore_upload(file:UploadFile=File(),confirm:str=Form()):
    if confirm!="恢复": raise HTTPException(422,"请确认恢复")
    ensure_restore_idle()
    path=DATA/("restore-"+uuid4().hex+".sqlite3")
    try:
        raw=file.file.read(150*1024*1024+1)
        if len(raw)>150*1024*1024: raise HTTPException(413,"备份超过 150 MiB")
        path.write_bytes(raw)
        return {"protection":backups.restore(path)}
    finally:
        path.unlink(missing_ok=True)


def ensure_restore_idle():
    if lexicon.JOB["state"] in ("running","paused","cancelling"):
        raise HTTPException(409,"请完成或取消词典补全后恢复")

