import json
import sqlite3
import re
from fastapi import APIRouter,Body,HTTPException,Request
from pydantic import BaseModel,Field
from . import imports,study,lexicon
from .db import connect,dumps,get_settings,stamp

router=APIRouter()
LABELS={"new":"未学习","again":"不认识","hard":"模糊认识","good":"认识","easy":"完全掌握"}
SORT={"alpha":"w.norm","added":"w.added DESC,w.id DESC","studied":"l.last_review DESC,w.norm",
    "frequency":"w.frequency DESC,w.norm","level":"CASE l.state WHEN 'easy' THEN 4 WHEN 'good' THEN 3 WHEN 'hard' THEN 2 WHEN 'again' THEN 1 ELSE 0 END DESC,w.norm",
    "difficulty":"CAST(json_extract(l.card,'$.difficulty') AS REAL) DESC,w.norm","due":"l.due IS NULL,l.due,w.norm",
    "lapses":"l.lapses DESC,w.norm","ielts":"w.ielts DESC,w.norm"}
BASE=" FROM words w JOIN learning l ON l.word=w.id"
COLS="w.*,l.state,l.paused,l.due,l.last_review,l.first_review,l.reviews,l.lapses,l.revision AS learn_rev"
WORD_FIELDS={"ipa","ipa_uk","ipa_us","audio_uk","audio_us","definitions","examples","prefix","suffix","morphology","etymology","synonyms","antonyms","related"}


def clean_word(row):
    result=dict(row)
    result["fields"]=json.loads(result.get("fields","{}"))
    result["label"]=LABELS[result.get("state","new")]
    return result


def scoped(q="",letter="",state="",collection=0,tag="",root=0,favorite=False,paused=None,kind="",source=""):
    clauses=[]
    values=[]
    def add(sql,*vals):
        clauses.append(sql)
        values.extend(vals)
    if q.strip():
        raw=q.strip()[:120]
        clean=raw.lower().replace("\\","\\\\").replace("%","\\%").replace("_","\\_")
        add("(w.norm LIKE ? ESCAPE '\\' OR instr(w.fields,?)>0 OR EXISTS(SELECT 1 FROM forms f WHERE f.word=w.id AND f.base=?))","%"+clean+"%",raw,raw.lower())
    if len(letter)==1 and letter.isascii() and letter.isalpha():
        add("w.norm>=? AND w.norm<?",letter.lower(),chr(ord(letter.lower())+1))
    if state in LABELS: add("l.state=?",state)
    if collection: add("EXISTS(SELECT 1 FROM memberships m WHERE m.collection=? AND m.word=w.id)",collection)
    if tag: add("EXISTS(SELECT 1 FROM tags t WHERE t.tag=? AND t.word=w.id)",tag[:80])
    if root==-1: add("NOT EXISTS(SELECT 1 FROM word_roots wr WHERE wr.word=w.id)")
    elif root: add("EXISTS(SELECT 1 FROM word_roots wr WHERE wr.root=? AND wr.word=w.id)",root)
    if favorite: add("w.favorite=1")
    if paused is not None: add("l.paused=?",int(paused))
    if kind: add("w.kind=?",kind)
    if source: add("EXISTS(SELECT 1 FROM sources s WHERE s.name=? AND s.word=w.id)",source[:300])
    return (" WHERE "+" AND ".join(clauses) if clauses else ""),values


@router.get("/words")
def list_words(q:str="",letter:str="",state:str="",collection:int=0,tag:str="",root:int=0,
               favorite:bool=False,paused:bool|None=None,kind:str="",source:str="",sort:str="alpha",offset:int=0,limit:int=100):
    where,vals=scoped(q,letter,state,collection,tag,root,favorite,paused,kind,source)
    with connect() as db:
        count=db.execute("SELECT COUNT(*)"+BASE+where,vals).fetchone()[0]
        rows=db.execute("SELECT "+COLS+BASE+where+" ORDER BY "+SORT.get(sort,SORT["alpha"])+" LIMIT ? OFFSET ?",(*vals,max(1,min(limit,200)),max(offset,0)))
        return {"total":count,"words":[clean_word(r) for r in rows]}


@router.get("/words/{word}")
def details(word:int):
    with connect() as db:
        row=db.execute("SELECT "+COLS+",l.card,l.version"+BASE+" WHERE w.id=?",(word,)).fetchone()
        if not row:
            raise HTTPException(404,"词汇不存在")
        item=clean_word(row)
        item["memory"]=study.memory(item,get_settings(db))
        queries={
            "sources":"SELECT name,original,meta FROM sources WHERE word=?",
            "forms":"SELECT form,base,provenance FROM forms WHERE word=?",
            "roots":"SELECT r.*,wr.detail,wr.relation,wr.source AS evidence FROM roots r JOIN word_roots wr ON r.id=wr.root WHERE wr.word=?",
            "collections":"SELECT c.* FROM collections c JOIN memberships m ON m.collection=c.id WHERE m.word=?",
            "history":"SELECT id,at,day,rating,mode,first,scheduled FROM reviews WHERE word=? AND undone=0 ORDER BY id DESC LIMIT 500"
        }
        item.update({k:[dict(x) for x in db.execute(sql,(word,))] for k,sql in queries.items()})
        item["related_entries"]=[]
        for a,b,url in lexicon.DERIVATIONS:
            if row["norm"] in (a,b):
                related=db.execute("SELECT id,display FROM words WHERE norm=?",(b if row["norm"]==a else a,)).fetchone()
                if related:
                    item["related_entries"].append(dict(related)|{"relation":"派生词关联","source":url})
        item["tags"]=[r[0] for r in db.execute("SELECT tag FROM tags WHERE word=?",(word,))]
        return item


def checked_fields(fields):
    if not isinstance(fields,dict):
        raise HTTPException(422,"词典字段格式无效")
    out={}
    for key,value in fields.items():
        if key not in WORD_FIELDS:
            continue
        if key in ("definitions","examples"):
            if not isinstance(value,list) or len(value)>100 or not all(isinstance(v,dict) for v in value):
                raise HTTPException(422,"每组释义或例句最多 100 条")
            keys=("pos","zh","en","source","license") if key=="definitions" else ("zh","en","source","license")
            out[key]=[{k:imports.text_value(v.get(k),6000) for k in keys if v.get(k)} for v in value]
        else:
            out[key]=imports.text_value(value)
    return out


@router.patch("/words/{word}")
def edit_word(word:int,item:dict=Body()):
    with connect(True) as db:
        row=db.execute("SELECT * FROM words WHERE id=?",(word,)).fetchone()
        if not row:
            raise HTTPException(404,"词汇不存在")
        if "revision" in item and item["revision"]!=row["revision"]:
            raise HTTPException(409,"词汇已更新，请重新打开后编辑")
        old_fields=json.loads(row["fields"])
        fields=checked_fields(item["fields"]) if "fields" in item else old_fields
        if fields.get("etymology")==old_fields.get("etymology"):
            fields.update({k:old_fields[k] for k in ("etymology_source","etymology_license") if k in old_fields})
        for accent in ("uk","us"):
            key="audio_"+accent
            if fields.get(key)==old_fields.get(key):
                fields.update({k:old_fields[k] for k in (key+"_source",key+"_license") if k in old_fields})
        display=imports.norm_term(item.get("display",row["display"]))
        kind=item.get("kind",row["kind"])
        if not display or display[0]!=row["norm"] or kind not in ("word","phrase","compound","proper"):
            raise HTTPException(422,"显示词形须与当前词条的规范化拼写一致")
        frequency=item.get("frequency",row["frequency"])
        if frequency is not None and (not isinstance(frequency,int) or not 0<=frequency<=1000000):
            raise HTTPException(422,"词频排序分须介于 0 和 1,000,000")
        db.execute("UPDATE words SET display=?,kind=?,fields=?,note=?,favorite=?,frequency=?,ielts=?,revision=revision+1 WHERE id=?",
             (display[1],kind,dumps(fields),imports.text_value(item.get("note",row["note"])),
              int(bool(item.get("favorite",row["favorite"]))),frequency,int(bool(item.get("ielts",row["ielts"]))),word))
        if isinstance(item.get("tags"),list):
            db.execute("DELETE FROM tags WHERE word=?",(word,))
            db.executemany("INSERT OR IGNORE INTO tags VALUES(?,?)",[(word,imports.text_value(t,80)) for t in item["tags"][:100] if imports.text_value(t)])
        if isinstance(item.get("forms"),list):
            db.execute("DELETE FROM forms WHERE word=?",(word,))
            db.executemany("INSERT OR IGNORE INTO forms VALUES(?,?,?,?)",[
                (word,imports.text_value(f["form"],120),imports.text_value(f.get("base"),90),imports.text_value(f.get("provenance"),300) or "人工")
                for f in item["forms"][:100] if isinstance(f,dict) and imports.norm_term(f.get("form"))])
        if "paused" in item:
            db.execute("UPDATE learning SET paused=?,revision=revision+1 WHERE word=? AND paused<>?",(int(bool(item["paused"])),word,int(bool(item["paused"]))))
    return details(word)


@router.delete("/words/{word}")
def delete_word(word:int,confirm:str=""):
    with connect(True) as db:
        row=db.execute("SELECT norm FROM words WHERE id=?",(word,)).fetchone()
        if not row: raise HTTPException(404,"词汇不存在")
        if confirm!=row[0]: raise HTTPException(422,"请输入规范化单词确认永久删除")
        db.execute("DELETE FROM words WHERE id=?",(word,))
    return {"ok":True}


class Batch(BaseModel):
    ids:list[int]=Field(min_length=1,max_length=3000)
    action:str
    collection:int=0
    source_collection:int=0
    value:str=""


@router.post("/words/batch")
def batch(body:Batch):
    a=body.action
    if a not in ("favorite","unfavorite","pause","resume","add","remove","move","label","tag","untag"):
        raise HTTPException(422,"批量操作无效")
    with connect(True) as db:
        if a in ("add","remove","move") and not db.execute("SELECT 1 FROM collections WHERE id=?",(body.collection,)).fetchone():
            raise HTTPException(404,"词库不存在")
        if a=="move" and (body.collection==body.source_collection or not body.source_collection):
            raise HTTPException(422,"请选择不同的源词库和目标词库")
        if (a=="label" and body.value not in LABELS) or (a in ("tag","untag") and not body.value.strip()):
            raise HTTPException(422,"请输入有效的学习标记或标签")
        total=0
        for word in set(body.ids):
            if not db.execute("SELECT 1 FROM words WHERE id=?",(word,)).fetchone(): continue
            if a in ("favorite","unfavorite"):
                db.execute("UPDATE words SET favorite=?,revision=revision+1 WHERE id=?",(int(a=="favorite"),word))
            if a in ("pause","resume"):
                db.execute("UPDATE learning SET paused=?,revision=revision+1 WHERE word=?",(int(a=="pause"),word))
            if a in ("add","move"):
                db.execute("INSERT OR IGNORE INTO memberships VALUES(?,?)",(body.collection,word))
            if a in ("remove","move"):
                db.execute("DELETE FROM memberships WHERE collection=? AND word=?",(body.source_collection if a=="move" else body.collection,word))
            if a=="label":
                db.execute("UPDATE learning SET state=?,revision=revision+1 WHERE word=?",(body.value,word))
            if a=="tag": db.execute("INSERT OR IGNORE INTO tags VALUES(?,?)",(word,body.value.strip()[:80]))
            if a=="untag": db.execute("DELETE FROM tags WHERE word=? AND tag=?",(word,body.value.strip()[:80]))
            if a in ("add","remove","move","tag","untag"): db.execute("UPDATE words SET revision=revision+1 WHERE id=?",(word,))
            total+=1
    return {"count":total}


@router.get("/metadata")
def metadata():
    with connect() as db:
        return {"collections":[dict(r) for r in db.execute("""SELECT c.*,COUNT(m.word) AS count,COALESCE(SUM(l.state='easy'),0) AS mastered
          FROM collections c LEFT JOIN memberships m ON c.id=m.collection LEFT JOIN learning l ON m.word=l.word GROUP BY c.id ORDER BY c.id DESC""")],
          "tags":[dict(r) for r in db.execute("SELECT tag,COUNT(*) AS count FROM tags GROUP BY tag ORDER BY tag")],
          "sources":[dict(r) for r in db.execute("SELECT name,COUNT(DISTINCT word) AS count FROM sources GROUP BY name ORDER BY name")]}


@router.post("/sources/rename")
def rename_source(body:dict=Body()):
    old=imports.text_value(body.get("old"),300)
    new=imports.text_value(body.get("name"),300)
    if not old or not new or old==new: raise HTTPException(422,"请提供不同的原名和新名称")
    with connect(True) as db:
        db.execute("UPDATE words SET revision=revision+1 WHERE id IN (SELECT word FROM sources WHERE name=?)",(old,))
        db.execute("INSERT OR IGNORE INTO sources SELECT word,?,original,meta FROM sources WHERE name=?",(new,old))
        db.execute("DELETE FROM sources WHERE name=?",(old,))
    return {"ok":True}


class Collection(BaseModel):
    name:str=Field(min_length=1,max_length=120)
    color:str=Field(default="#355fb4",pattern=r"^#[a-fA-F0-9]{6}$")
    icon:str=Field(default="book",max_length=20)


@router.post("/collections")
@router.put("/collections/{collection}")
def save_collection(body:Collection,collection:int=0):
    try:
        with connect(True) as db:
            if not body.name.strip(): raise HTTPException(422,"词库名称不能为空")
            vals=(body.name.strip(),body.color,body.icon)
            if collection:
                cur=db.execute("UPDATE collections SET name=?,color=?,icon=? WHERE id=?",(*vals,collection))
                if not cur.rowcount: raise HTTPException(404,"词库不存在")
                return {"id":collection}
            return {"id":db.execute("INSERT INTO collections(name,color,icon,added) VALUES(?,?,?,?)",(*vals,stamp())).lastrowid}
    except sqlite3.IntegrityError:
        raise HTTPException(409,"词库名称已存在")


@router.delete("/collections/{collection}")
def remove_collection(collection:int,into:int=0):
    if collection==into: raise HTTPException(422,"请指定另一个词库")
    with connect(True) as db:
        if into and not db.execute("SELECT 1 FROM collections WHERE id=?",(into,)).fetchone(): raise HTTPException(404,"目标词库不存在")
        db.execute("UPDATE words SET revision=revision+1 WHERE id IN (SELECT word FROM memberships WHERE collection=?)",(collection,))
        if into: db.execute("INSERT OR IGNORE INTO memberships SELECT ?,word FROM memberships WHERE collection=?",(into,collection))
        db.execute("DELETE FROM collections WHERE id=?",(collection,))
    return {"ok":True}


@router.get("/roots")
def roots(q:str=""):
    like="%"+q[:100]+"%"
    with connect() as db:
        rows=db.execute("""SELECT r.*,COUNT(wr.word) AS count,COALESCE(SUM(l.state='easy'),0) AS mastered
            FROM roots r LEFT JOIN word_roots wr ON r.id=wr.root LEFT JOIN learning l ON l.word=wr.word
            WHERE r.name LIKE ? OR r.variants LIKE ? OR r.zh LIKE ? GROUP BY r.id ORDER BY r.name LIMIT 500""",(like,like,like))
        return {"roots":[dict(r) for r in rows],"unassigned":db.execute(
            "SELECT COUNT(*) FROM words w WHERE NOT EXISTS(SELECT 1 FROM word_roots wr WHERE wr.word=w.id)").fetchone()[0]}


@router.post("/roots")
@router.put("/roots/{root}")
def save_root(body:dict=Body(),root:int=0):
    keys=("name","zh","en","variants","origin","source","confidence","kind")
    vals=[imports.text_value(body.get(k),300) for k in keys]
    vals[6]=vals[6] if vals[6] in ("manual","inferred") else "manual"
    vals[7]=vals[7] if vals[7] in ("root","prefix","suffix","historical") else "root"
    if not vals[0]: raise HTTPException(422,"请输入词根或词缀")
    try:
        with connect(True) as db:
            if root:
                result=db.execute("UPDATE roots SET name=?,zh=?,en=?,variants=?,origin=?,source=?,confidence=?,kind=? WHERE id=?",(*vals,root))
                if not result.rowcount: raise HTTPException(404,"找不到词根")
                return {"id":root}
            return {"id":db.execute("INSERT INTO roots(name,zh,en,variants,origin,source,confidence,kind) VALUES(?,?,?,?,?,?,?,?)",vals).lastrowid}
    except sqlite3.IntegrityError:
        raise HTTPException(409,"该名称已存在")


@router.put("/words/{word}/roots/{root}")
@router.delete("/words/{word}/roots/{root}")
def link_root(request:Request,word:int,root:int,body:dict=Body(default={})):
    with connect(True) as db:
        if not db.execute("SELECT 1 FROM words WHERE id=?",(word,)).fetchone() or not db.execute("SELECT 1 FROM roots WHERE id=?",(root,)).fetchone():
            raise HTTPException(404,"词汇或词根不存在")
        if request.method=="DELETE": db.execute("DELETE FROM word_roots WHERE word=? AND root=?",(word,root))
        else:
            db.execute("INSERT OR REPLACE INTO word_roots VALUES(?,?,?,?,?)",(word,root,imports.text_value(body.get("relation"),80) or "人工关系",
             imports.text_value(body.get("detail"),3000),imports.text_value(body.get("source"),300) or "人工"))
        db.execute("UPDATE words SET revision=revision+1 WHERE id=?",(word,))
    return {"ok":True}


@router.get("/graph")
def graph(root:int=0,q:str=""):
    with connect() as db:
        like="%"+q[:100]+"%"
        if root: roots=db.execute("SELECT * FROM roots WHERE id=?",(root,)).fetchall()
        elif q:
            roots=db.execute("""SELECT DISTINCT r.* FROM roots r LEFT JOIN word_roots wr ON wr.root=r.id LEFT JOIN words w ON w.id=wr.word
              WHERE r.name LIKE ? OR r.variants LIKE ? OR w.norm LIKE ? LIMIT 12""",(like,like,like)).fetchall()
        else: roots=db.execute("SELECT * FROM roots ORDER BY id LIMIT 6").fetchall()
        nodes,edges={},{}
        def add_word(w):
            key="w"+str(w["id"])
            nodes[key]=dict(w)|{"node":key,"type":"word","label":w["display"]}
            return key
        for r in roots:
            key="r"+str(r["id"])
            nodes[key]=dict(r)|{"node":key,"type":r["kind"],"label":r["name"]}
            if r["origin"]:
                origin="h"+str(r["id"])
                nodes[origin]={"node":origin,"type":"historical","label":r["origin"]}
                edges[(key,origin)]={"from":key,"to":origin,"label":"历史词源"}
            for w in db.execute("""SELECT w.id,w.norm,w.display,l.state,wr.relation FROM word_roots wr JOIN words w ON w.id=wr.word
                   JOIN learning l ON l.word=w.id WHERE wr.root=? ORDER BY w.norm LIMIT 24""",(r["id"],)):
                wid=add_word(w)
                edges[(key,wid)]={"from":key,"to":wid,"label":w["relation"]}
        if q:
            for w in db.execute("SELECT w.id,w.norm,w.display,l.state"+BASE+" WHERE w.norm LIKE ? ORDER BY w.norm LIMIT 18",(like,)):
                add_word(w)
        by_term={w["norm"]:w["node"] for w in nodes.values() if w["type"]=="word"}
        for term,wid in by_term.items():
            for f in db.execute("SELECT DISTINCT base FROM forms WHERE word=? AND base<>''",(nodes[wid]["id"],)):
                if f[0] in by_term and f[0]!=term:
                    target=by_term[f[0]]
                    edges[(wid,target)]={"from":wid,"to":target,"label":"词形关联"}
        for a,b,source in lexicon.DERIVATIONS:
            if a in by_term and b in by_term:
                source_node,target=by_term[a],by_term[b]
                edges[(source_node,target)]={"from":source_node,"to":target,"label":"派生关系","evidence":source}
    return {"nodes":list(nodes.values()),"edges":list(edges.values())}

