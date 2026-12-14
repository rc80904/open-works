import csv
import io
import json
import re
import unicodedata
import zipfile
from pathlib import Path

import pymupdf
from fastapi import HTTPException
from openpyxl import load_workbook

from .db import dumps, stamp
from .study import refresh_unstarted
from . import lexicon

MAX_ROWS = 60000
MAX_FILE = 32*1024*1024
TERM = re.compile(r"[A-Za-z]+(?:['-][A-Za-z]+)*(?: [A-Za-z]+(?:['-][A-Za-z]+)*){0,4}")
STATE_ALIASES = {
    "new":"new","unseen":"new","未学习":"new","known":"good","认识":"good","good":"good","true":"good",
    "unknown":"again","不认识":"again","again":"again","false":"again","hard":"hard","模糊认识":"hard",
    "easy":"easy","mastered":"easy","完全掌握":"easy",
}
ALIASES = {
    "term": ("word","term","vocabulary","lemma","normalized","单词","词汇","英文"),
    "zh": ("zh","translation","meaning","meaning_zh","chinese","中文","中文释义","释义"),
    "en": ("en","definition","definition_en","英文释义"),
    "pos": ("pos","part_of_speech","词性"),
    "ipa": ("ipa","phonetic","音标"), "ipa_uk": ("ipa_uk","英式音标"), "ipa_us": ("ipa_us","美式音标"),
    "example": ("example","sentence","samplesentence","例句"), "example_zh": ("example_zh","例句翻译"),
    "status": ("status","state","known","学习状态"),"source": ("source","来源"),
    "original": ("original","original_form","原始词形"),"note": ("note","笔记"),
    "kind": ("kind","词汇类型"),"tags": ("tags","标签"),
}


def norm_term(value):
    raw = unicodedata.normalize("NFKC",str(value or "")).translate(str.maketrans({"’":"'", "‘":"'", "‐":"-", "‑":"-"}))
    raw = " ".join(raw.strip(" \t\n\r.,;:!?()[]{}\"“”'").split())
    if len(raw)>90 or not TERM.fullmatch(raw):
        return None
    return raw.casefold(), raw


def text_value(value, limit=12000):
    return str(value).strip()[:limit] if isinstance(value,(str,int,float,bool)) else ""


def normalize_row(item, name, mapping, initial):
    if isinstance(item,str):
        item = {"word":item}
    elif isinstance(item,list):
        item = {str(i+1): value for i,value in enumerate(item)}
    if not isinstance(item,dict):
        return None
    lower = {str(k).strip().casefold():v for k,v in item.items()}
    def read(key):
        explicit = mapping.get(key)
        if explicit:
            return lower.get(str(explicit).strip().casefold())
        return next((lower[a] for a in ALIASES[key] if a in lower), None)
    term = norm_term(read("term"))
    if not term:
        return None
    normalized, display = term
    zh, en, pos = (text_value(read(k)) for k in ("zh","en","pos"))
    if zh and not re.search(r"[\u3400-\u9fff]", zh) and not en:
        en, zh = zh, ""
    fields = dict(item.get("fields",{})) if isinstance(item.get("fields"),dict) else {}
    allowed = ("ipa","ipa_uk","ipa_us","audio_uk","audio_us","etymology","morphology","synonyms","antonyms","related","prefix","suffix","etymology_source","etymology_license","audio_uk_source","audio_us_source","audio_uk_license","audio_us_license")
    fields = {k:text_value(fields[k]) for k in allowed if fields.get(k)} | {
        k:fields[k] for k in ("definitions","examples") if isinstance(fields.get(k),list) and
        all(isinstance(x,dict) for x in fields[k]) and len(fields[k])<=100
    }
    if zh or en or pos:
        fields.setdefault("definitions", [{"zh":zh,"en":en,"pos":pos,"source":"导入"}])
    if read("example"):
        fields.setdefault("examples",[{"en":text_value(read("example")),"zh":text_value(read("example_zh")),"source":"导入"}])
    for key in ("ipa","ipa_uk","ipa_us"):
        if read(key):
            fields.setdefault(key,text_value(read(key)))
    status = STATE_ALIASES.get(text_value(read("status")).casefold(), initial)
    kind = text_value(read("kind"))
    if kind not in ("word","phrase","compound","proper"):
        kind = "phrase" if " " in display else "compound" if "-" in display else "word"
    tags = read("tags")
    originals = item.get("forms", [])
    extra_sources = item.get("sources", [])
    return {"norm":normalized,"word":display,"original":text_value(read("original"),120) or display,
        "fields":fields,"source":text_value(read("source"),300) or name,"status":status,"kind":kind,
        "note":text_value(read("note")),"tags":tags if isinstance(tags,list) else re.split(r"[,，;；]", text_value(tags)),
        "forms":originals if isinstance(originals,list) else [],
        "sources":extra_sources if isinstance(extra_sources,list) else []}


def json_rows(raw):
    value = json.loads(raw)
    if isinstance(value,list):
        return value, "JSON 数组"
    if not isinstance(value,dict):
        raise ValueError("JSON 顶层应为词汇数组或对象")
    if value.get("schema")=="lexora" and value.get("schema_version")!=1:
        raise ValueError("此 Lexora 交换协议版本尚不支持")
    if any(isinstance(value.get(k),dict) for k in ("known","unknown","proper")):
        return [
            (meta if isinstance(meta,dict) else {}) | {"word":key,"status":bucket if bucket!="proper" else "new"}
            | ({"kind":"proper"} if bucket=="proper" else {})
            for bucket in ("known","unknown","proper")
            for key,meta in (value.get(bucket) or {}).items()
        ], "阅读站备份结构"
    content = value.get("words", value.get("vocabulary", value.get("items", value)))
    if isinstance(content,list):
        return content, "结构化 JSON"
    if isinstance(content,dict):
        status = value.get("type","")
        return [
            (meta if isinstance(meta,dict) else {"meaning":meta}) | {"word":key}
            | ({"status":status} if status in ("known","unknown") else {})
            for key,meta in content.items()
        ], "词汇键值对象"
    raise ValueError("找不到词汇数据")


def table_rows(rows, mapping):
    if not rows:
        return [], []
    first = [text_value(x) for x in rows[0]]
    headers = {alias for values in ALIASES.values() for alias in values}
    use_header = any(x.casefold() in headers for x in first) or any(
        str(x).casefold() in {y.casefold() for y in first} for x in mapping.values() if x
    )
    names = first if use_header else [str(i+1) for i in range(len(first))]
    mapped = [dict(zip(names, r)) for r in rows[int(use_header):]]
    return mapped, names


def read_text(raw):
    for encoding in (("utf-16",) if raw.startswith((b"\xff\xfe",b"\xfe\xff")) else ("utf-8-sig","gb18030")):
        try:
            return raw.decode(encoding)
        except UnicodeError:
            pass
    raise ValueError("文件编码无法识别，请另存为 UTF-8")


def text_rows(text, mapping, separator):
    if separator:
        return table_rows(list(csv.reader(io.StringIO(text),delimiter=separator)), mapping)
    output = []
    for line in text.splitlines():
        line = re.sub(r"^\s*(?:[•●]|\d+[.、)])\s*", "",line).strip()
        if not line:
            continue
        cols = re.split(r"\t+| {2,}|\s+[-–—:=]\s+|\s*[:：]\s*",line,maxsplit=1)
        if len(cols)==1:
            cols = re.split(r"(?<=[A-Za-z])\s+(?=[\u3400-\u9fff])",line,maxsplit=1)
        if len(cols)==2:
            output.append({"word":cols[0],"meaning":cols[1]})
        elif re.fullmatch(r"[A-Za-z][A-Za-z'-]*",line):
            output.append({"word":line})
        else:
            output.append({"raw":line})
    if output and output[0].get("word","").casefold() in ALIASES["term"] and output[0].get("meaning","").casefold() in ALIASES["zh"]+ALIASES["en"]:
        output.pop(0)
    return output, ["word","meaning"]


def pdf_rows(raw, mapping, separator, ocr=False):
    pages, tables, columns = [], [], []
    scanned = []
    with pymupdf.open(stream=raw,filetype="pdf") as doc:
        if doc.needs_pass or len(doc)>500:
            raise ValueError("PDF 已加密或超过 500 页")
        for page in doc:
            txt = page.get_text(sort=True)
            if len(txt.strip())<4 and page.get_image_info():
                if ocr:
                    if not isinstance(ocr,str) or not (Path(ocr)/"eng.traineddata").is_file():
                        raise ValueError("OCR 需要有效的 Tesseract tessdata 目录，内含 eng.traineddata")
                    txt = page.get_text(textpage=page.get_textpage_ocr(language="eng",dpi=200,full=True,tessdata=ocr),sort=True)
                else:
                    scanned.append(page.number+1)
            if not separator and txt.strip() and len(page.get_drawings())>=4:
                found=[]
                covered=[]
                for table in page.find_tables().tables:
                    cells=table.extract()
                    if not cells or len(cells[0])<2:
                        continue
                    part, labels=table_rows(cells,mapping)
                    if len(labels)>1 and labels[0]=="1":
                        part=[{"word":r.get("1"),"meaning":r.get("2")} for r in part]
                    recognized=sum(bool(normalize_row(row,"",mapping,"new")) for row in part)
                    if recognized and recognized>=len(part)*.65:
                        found.extend(part)
                        covered.append(pymupdf.Rect(table.bbox))
                        columns=list(dict.fromkeys(columns+labels))
                if found:
                    tables.extend(found)
                    txt="\n".join(b[4] for b in page.get_text("blocks",sort=True) if not any(area.intersects(pymupdf.Rect(b[:4])) for area in covered))
            pages.append(txt)
    rows, text_columns = text_rows("\n".join(pages),mapping,separator)
    columns=list(dict.fromkeys(columns+text_columns))
    good = sum(1 for row in rows if row.get("word"))
    notices = []
    if scanned:
        notices.append(f"第 {', '.join(map(str,scanned[:20]))} 页疑似扫描页，未提取。可勾选本地 OCR 后重新导入。")
    if not separator and rows and good/len(rows)<.45:
        rows = [row if row.get("meaning") else {"raw":row.get("raw",row.get("word"))} for row in rows]
        notices.append("检测到正文或混排 PDF，只保留明显的词汇释义行。可调整分隔符或提取词汇列后重试。")
    return tables+rows, columns, notices


def parse_file(name, raw, mapping=None, separator="", initial="new", ocr=False):
    mapping = mapping or {}
    if initial not in STATE_ALIASES.values():
        raise ValueError("初始状态不受支持")
    if separator not in ("", "\t",",",";","|"):
        raise ValueError("不支持该分隔符")
    if len(raw)>MAX_FILE:
        raise ValueError("单文件不能超过 32 MiB")
    ext = Path(name).suffix.lower()
    notices, columns, adapter = [], [], ""
    if ext==".json":
        rows, adapter = json_rows(read_text(raw))
        columns = list(dict.fromkeys(k for r in rows[:60] if isinstance(r,dict) for k in r))
    elif ext==".pdf":
        rows, columns, notices = pdf_rows(raw,mapping,separator,ocr)
    elif ext==".xlsx":
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            if sum(f.file_size for f in archive.infolist()) > 96*1024*1024:
                raise ValueError("Excel 展开体积超过 96 MiB")
        wb = load_workbook(io.BytesIO(raw),read_only=True,data_only=True)
        try:
            rows = []
            for sheet in wb:
                if sheet.max_column and sheet.max_column>250:
                    raise ValueError("Excel 每张表最多 250 列")
                part, current = table_rows(list(sheet.iter_rows(max_row=min(sheet.max_row or MAX_ROWS+1,MAX_ROWS+2),max_col=sheet.max_column or 50,values_only=True)),mapping)
                rows.extend({**r,"source":r.get("source") or f"{name} / {sheet.title}"} for r in part if any(v is not None for v in r.values()))
                columns = list(dict.fromkeys(columns+current))
                if len(rows)>MAX_ROWS:
                    raise ValueError(f"单批最多 {MAX_ROWS} 行")
        finally:
            wb.close()
    elif ext in (".csv",".txt"):
        txt = read_text(raw)
        if ext==".csv" and not separator:
            try:
                separator = csv.Sniffer().sniff(txt[:10000], delimiters=",;\t|").delimiter
            except csv.Error:
                separator = ","
        if separator:
            rows, columns = table_rows(list(csv.reader(io.StringIO(txt),delimiter=separator)),mapping)
            if not mapping.get("term") and columns and columns[0]=="1":
                mapping = {"term":"1","zh":"2"} | mapping
        else:
            rows, columns = text_rows(txt,mapping,separator)
    else:
        raise ValueError("支持 PDF、JSON、TXT、CSV、XLSX")
    if len(rows)>MAX_ROWS:
        raise ValueError(f"单批最多 {MAX_ROWS} 行")
    output, invalid = [], []
    for i,row in enumerate(rows):
        entry = normalize_row(row,name,mapping,initial)
        if entry:
            output.append(entry)
        else:
            invalid.append({"line":i+1,"text":(row.get("raw",dumps(row)) if isinstance(row,dict) else str(row))[:300]})
    return {"rows":output,"invalid":invalid[:1000],"invalid_count":len(invalid),"total":len(rows),
            "columns":columns,"notices":notices,"adapter":adapter}


def compare(db, parsed):
    seen = set()
    ids = {r["norm"]:(r["id"],r["state"],bool(r["first_review"])) for r in db.execute(
        "SELECT w.norm,w.id,l.state,l.first_review FROM words w JOIN learning l ON l.word=w.id")}
    repeats = mastered = missing = conflicts = new = 0
    for row in parsed["rows"]:
        key = row["norm"]
        row["existing"] = key in ids
        row["duplicate"] = key in seen
        existing = ids.get(key)
        row["mastered"] = bool(existing and existing[1]=="easy")
        row["conflict"] = bool(existing and row["status"] not in ("new",existing[1]) and existing[1]!="new")
        repeats += int(row["existing"] or row["duplicate"])
        new += int(not row["existing"] and not row["duplicate"])
        mastered += int(existing is not None and existing[1]=="easy" and key not in seen)
        missing += int(not row["fields"].get("definitions"))
        conflicts += int(row["conflict"])
        seen.add(key)
    return parsed | {"duplicates":repeats,"new":new,"mastered":mastered,"missing":missing,"conflicts":conflicts}


def commit(db, rows, collection, token, conflict="keep"):
    already = db.execute("SELECT id,summary,undone FROM imports WHERE token=?", (token,)).fetchone()
    if already:
        return json.loads(already["summary"]) | {"id":already["id"],"undone":bool(already["undone"])}
    if collection and not db.execute("SELECT 1 FROM collections WHERE id=?", (collection,)).fetchone():
        raise HTTPException(404,"目标词库不存在")
    report = {"new":0,"existing":0,"skipped":0,"conflicts":0}
    snapshots = {}
    candidates = lexicon.lookup_many([term[0] for incoming in rows if isinstance(incoming,dict) and (term:=norm_term(incoming.get("word")))])
    for incoming in rows:
        if not isinstance(incoming,dict):
            report["skipped"]+=1
            continue
        term = norm_term(incoming.get("word"))
        if not term:
            report["skipped"]+=1
            continue
        key, display = term
        item = normalize_row(incoming | {"word":display}, text_value(incoming.get("source"),300) or "手动录入",{}, "new")
        before = db.execute("SELECT * FROM words WHERE norm=?", (key,)).fetchone()
        if before:
            word = before["id"]
            learning = db.execute("SELECT * FROM learning WHERE word=?", (word,)).fetchone()
            report["existing"]+=1
        else:
            word = db.execute("INSERT INTO words(norm,display,kind,note,added) VALUES(?,?,?,?,?)",
                              (key,display,item["kind"],item["note"],stamp())).lastrowid
            db.execute("INSERT INTO learning(word,state) VALUES(?,?)", (word,item["status"]))
            learning = None
            report["new"]+=1
        if word not in snapshots:
            snapshots[word] = {"old":dict(before) if before else None,"learn":dict(learning) if learning else None,
                "rev":None,"lrev":None,
                "sources": [dict(r) for r in db.execute("SELECT * FROM sources WHERE word=?",(word,))],
                "forms": [dict(r) for r in db.execute("SELECT * FROM forms WHERE word=?",(word,))],
                "tags": [r[0] for r in db.execute("SELECT tag FROM tags WHERE word=?",(word,))],
                "roots": [dict(r) for r in db.execute("SELECT * FROM word_roots WHERE word=?",(word,))],
                "membership": bool(collection and db.execute("SELECT 1 FROM memberships WHERE word=? AND collection=?",(word,collection)).fetchone())}
        previous = json.loads(before["fields"]) if before else {}
        merged = lexicon.merge_fields(previous,item["fields"])
        db.execute("UPDATE words SET fields=?,revision=revision+1 WHERE id=?", (dumps(merged),word))
        if learning and item["status"]!="new" and learning["state"]!=item["status"]:
            if learning["state"]!="new":
                report["conflicts"]+=1
            if not learning["first_review"] and (learning["state"]=="new" or conflict=="initial"):
                db.execute("UPDATE learning SET state=?,revision=revision+1 WHERE word=?", (item["status"],word))
        if collection:
            db.execute("INSERT OR IGNORE INTO memberships VALUES(?,?)", (collection,word))
        db.execute("INSERT OR IGNORE INTO sources(word,name,original) VALUES(?,?,?)", (word,item["source"],item["original"]))
        db.execute("INSERT OR IGNORE INTO forms VALUES(?,?,?,?)", (word,item["original"],"", "导入"))
        for form in item["forms"][:100]:
            if isinstance(form,dict) and norm_term(form.get("form")):
                db.execute("INSERT OR IGNORE INTO forms VALUES(?,?,?,?)",
                           (word,text_value(form["form"],120),text_value(form.get("base"),90),text_value(form.get("provenance"),300) or "导入"))
        for source in item["sources"][:100]:
            if isinstance(source,dict) and text_value(source.get("name")):
                db.execute("INSERT OR IGNORE INTO sources(word,name,original) VALUES(?,?,?)", (word,text_value(source["name"],300),text_value(source.get("original"),120) or item["original"]))
        db.executemany("INSERT OR IGNORE INTO tags VALUES(?,?)",
                       [(word,text_value(t,80)) for t in item["tags"][:100] if text_value(t)])
        if not before or not previous.get("definitions") or not previous.get("ipa"):
            lexicon.attach_lexicon(db,word,key,candidates.get(key,{}))
        snapshots[word]["rev"] = db.execute("SELECT revision FROM words WHERE id=?", (word,)).fetchone()[0]
        snapshots[word]["lrev"] = db.execute("SELECT revision FROM learning WHERE word=?", (word,)).fetchone()[0]
    record = db.execute("INSERT INTO imports(token,at,summary,before) VALUES(?,?,?,?)",
                        (token,stamp(),dumps(report),dumps({"collection":collection,"words":snapshots})))
    refresh_unstarted(db)
    return report | {"id":record.lastrowid}


def undo_import(db, id_):
    record = db.execute("SELECT before FROM imports WHERE id=? AND undone=0", (id_,)).fetchone()
    if not record:
        raise HTTPException(404,"找不到可撤销的导入")
    snapshot = json.loads(record[0])
    words = snapshot["words"]
    collection = snapshot["collection"]
    for w,s in words.items():
        rev = db.execute("SELECT w.revision,l.revision FROM words w JOIN learning l ON w.id=l.word WHERE w.id=?", (w,)).fetchone()
        if rev is None or tuple(rev)!=(s["rev"],s["lrev"]):
            raise HTTPException(409,"导入涉及的词汇已有后续操作，整批撤销会覆盖新数据")
    for w,s in words.items():
        if not s["old"]:
            db.execute("DELETE FROM words WHERE id=?", (w,))
            continue
        if collection and not s["membership"]:
            db.execute("DELETE FROM memberships WHERE word=? AND collection=?", (w,collection))
        for table, items, cols in (
            ("sources",s["sources"],("name","original","meta")),
            ("forms",s["forms"],("form","base","provenance")),
            ("tags",[{"tag":tag} for tag in s["tags"]],("tag",)),
            ("word_roots",s["roots"],("root","relation","detail","source"))
        ):
            db.execute(f"DELETE FROM {table} WHERE word=?", (w,))
            columns = ",".join(cols)
            placeholders = ",".join("?" for _ in range(len(cols)+1))
            db.executemany(f"INSERT INTO {table}(word,{columns}) VALUES({placeholders})", [(w,*(r[c] for c in cols)) for r in items])
        db.execute("UPDATE words SET fields=?,frequency=?,ielts=?,revision=revision+1 WHERE id=?", (s["old"]["fields"],s["old"]["frequency"],s["old"]["ielts"],w))
        db.execute("UPDATE learning SET state=?,revision=revision+1 WHERE word=?", (s["learn"]["state"],w))
    db.execute("UPDATE imports SET undone=1 WHERE id=?", (id_,))
    return {"restored":len(words)}

