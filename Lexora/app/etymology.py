import json
import re
from html.parser import HTMLParser
from urllib.parse import quote

from .db import dumps

import httpx

LANGUAGES = {"ine-pro":"原始印欧语","la":"拉丁语","grc":"古希腊语","ang":"古英语","enm":"中古英语","gem-pro":"原始日耳曼语","fr":"法语","fro":"古法语"}
BASE = "https://en.wiktionary.org"
LICENSE = "CC BY-SA 4.0"


class EnglishEtymology(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.english = False
        self.collect = False
        self.paragraph = None
        self.paragraphs = []
        self.roots = set()

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        identifier = attrs.get("id","")
        if tag=="h2":
            self.english = identifier=="English"
            self.collect = False
        elif tag in ("h3","h4","h5"):
            self.collect = self.english and bool(re.fullmatch(r"Etymology(?:_\d+)?",identifier))
        elif self.collect and tag=="p":
            self.paragraph = []
        if self.collect and "data-mw" in attrs:
            self.add_roots(attrs["data-mw"])

    def add_roots(self, data):
        try:
            for item in json.loads(data).get("parts",[]):
                if not isinstance(item,dict):
                    continue
                t=item.get("template",{})
                if t.get("target",{}).get("wt","").strip()!="root":
                    continue
                params={k:str(v.get("wt","")).strip() for k,v in t.get("params",{}).items() if isinstance(v,dict)}
                if params.get("1")!="en" or params.get("2") not in LANGUAGES:
                    continue
                for k in ("3","4","5","6"):
                    target=params.get(k,"")
                    if target and len(target)<65 and re.fullmatch(r"\*?[\w\-·.’'ʷʰʲ]+",target):
                        self.roots.add((params["2"],target))
        except (ValueError,AttributeError):
            pass

    def handle_data(self,data):
        if self.paragraph is not None:
            self.paragraph.append(data)

    def handle_endtag(self,tag):
        if tag=="p" and self.paragraph is not None:
            text=" ".join("".join(self.paragraph).split())
            if text:
                self.paragraphs.append(text[:2000])
            self.paragraph=None


def fetch(term):
    with httpx.Client(timeout=7,headers={"User-Agent":"Lexora/1.0 (personal local vocabulary lookup)"}) as client:
        response=client.get(BASE+"/w/rest.php/v1/page/"+quote(term,safe="")+"/html")
    if response.status_code==404:
        return {}
    response.raise_for_status()
    parser=EnglishEtymology()
    parser.feed(response.text)
    paragraph="\n\n".join(parser.paragraphs[:4])
    source=BASE+"/wiki/"+quote(term,safe="")+"#English"
    if not paragraph and not parser.roots:
        return {}
    return {"text":paragraph,"source":source,"license":LICENSE,"roots":sorted(parser.roots)}


def store(db,word,entry):
    if entry.get("text"):
        row=db.execute("SELECT fields FROM words WHERE id=?",(word,)).fetchone()
        if not row:
            return
        fields=json.loads(row[0])
        if "etymology" not in fields:
            fields["etymology"]=entry["text"]
            fields["etymology_source"]=entry["source"]
            fields["etymology_license"]=entry["license"]
            db.execute("UPDATE words SET fields=?,revision=revision+1 WHERE id=?",(dumps(fields),word))
    for lang,root in entry["roots"]:
        origin=LANGUAGES[lang]
        root_name=root+" · "+origin
        db.execute("INSERT OR IGNORE INTO roots(name,zh,en,variants,origin,source,confidence,kind) VALUES(?,?,?,?,?,?,?,?)",
                   (root_name,"","",root,origin,"Wiktionary · "+entry["license"],"verified","historical"))
        db.execute("""INSERT OR IGNORE INTO word_roots(word,root,relation,detail,source)
                   SELECT ?,id,'共同词源',?,? FROM roots WHERE name=?""",
                   (word,"Wiktionary 英语词源节的显式词根标注 · "+entry["license"],entry["source"],root_name))

