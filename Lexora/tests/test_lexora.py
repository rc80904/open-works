import io
import json
import os
from datetime import datetime, timedelta, timezone
from uuid import uuid4

import pymupdf
import pytest
from fastapi.testclient import TestClient
from fsrs import Card, Rating, Scheduler
from openpyxl import Workbook

from app import backups,db,operations,study
from app.main import app

HOST="http://127.0.0.1:19599"


@pytest.fixture
def client(tmp_path,monkeypatch):
    monkeypatch.setattr(db,"DB",tmp_path/"lexora.sqlite3")
    monkeypatch.setattr(db,"DATA",tmp_path)
    monkeypatch.setattr(operations,"DATA",tmp_path)
    monkeypatch.setattr(backups,"DB",db.DB)
    monkeypatch.setattr(backups,"DIR",tmp_path/"backups")
    with TestClient(app,base_url=HOST) as service:
        yield service


def req(c,method,path,**kwargs):
    response=c.request(method,"/api"+path,**kwargs)
    assert response.status_code==200,response.text
    return response.json()


def preview(c,name,raw,**data):
    return req(c,"POST","/import/preview",files={"file":(name,raw)},data=data)


def load(c,words,collection=0,token=None):
    return req(c,"POST","/import",json={"rows":[{"word":w} if isinstance(w,str) else w for w in words],
        "collection":collection,"token":token or uuid4().hex})


def grade(c,w,rating,mode="daily",token=None):
    return req(c,"POST","/study/grade",json={"word":w["id"],"rating":rating,"mode":mode,
        "revision":w["learn_rev"],"duration":5,"task_day":w.get("task_day"),"token":token or uuid4().hex})


def test_file_formats_and_unreliable_lines(client):
    text=preview(client,"clipboard.txt","hand\t手\nmake a noise in the morning, and then go home.\n".encode())
    assert [r["norm"] for r in text["rows"]]==["hand"] and text["invalid_count"]==1
    csv=preview(client,"custom.csv","LEX;ZH;P\npredict;预测;verb\n".encode(),separator=";",
                mapping=json.dumps({"term":"LEX","zh":"ZH","pos":"P"}))
    assert csv["rows"][0]["fields"]["definitions"][0]["zh"]=="预测"
    wb=Workbook()
    wb.active.append(["word","definition"])
    wb.active.append(["verdict","a decision"])
    b=io.BytesIO()
    wb.save(b)
    assert preview(client,"terms.xlsx",b.getvalue())["rows"][0]["norm"]=="verdict"
    assert len(preview(client,"terms.json",b'["predict", "addict"]')["rows"])==2
    doc=pymupdf.open()
    p=doc.new_page()
    p.insert_text((80,100),"predict : to state what is likely to happen")
    p.insert_text((80,125),"The history of this research has many chapters and an unexpected conclusion.")
    pdf=preview(client,"terms.pdf",doc.tobytes())
    assert [r["norm"] for r in pdf["rows"]]==["predict"] and pdf["invalid_count"]==1
    pix=pymupdf.Pixmap(pymupdf.csRGB,pymupdf.IRect(0,0,20,20),False)
    pix.clear_with(230)
    scan=pymupdf.open()
    scan.new_page().insert_image(pymupdf.Rect(0,0,20,20),pixmap=pix)
    res=preview(client,"scan.pdf",scan.tobytes())
    assert not res["rows"] and "扫描页" in res["notices"][0]
    for name in ("bad.xlsx","bad.json","bad.pdf","bad.exe"):
        response=client.post("/api/import/preview",files={"file":(name,b"this is broken")})
        assert response.status_code==422


def test_reader_exchange_preserves_learning(client):
    a=req(client,"POST","/collections",json={"name":"阅读生词"})["id"]
    b=req(client,"POST","/collections",json={"name":"雅思"})["id"]
    initial=preview(client,"reader.json",json.dumps({"version":2,"unknown":{"predict":{"source":"Passage 1","sampleSentence":"We predict rainfall."}},"known":{"verdict":{}}}).encode())
    assert initial["adapter"]=="阅读站备份结构"
    load(client,initial["rows"],a)
    word=req(client,"GET","/words?q=predict")["words"][0]
    history=grade(client,word,4,"cards")
    detail=req(client,"GET",f"/words/{word['id']}")
    req(client,"PATCH",f"/words/{word['id']}",json={"note":"我的笔记","revision":detail["revision"]})
    duplicate=load(client,[{"word":"PREDICT","status":"again","source":"Workbook","fields":{"definitions":[{"zh":"覆盖测试"}]}}],b)
    assert duplicate["new"]==0 and duplicate["conflicts"]==1
    now=req(client,"GET",f"/words/{word['id']}")
    assert now["state"]=="easy" and now["due"]==detail["due"] and now["note"]=="我的笔记"
    assert len(now["collections"])==2 and now["history"][0]["id"]==history["id"]
    assert any(x["name"]=="Passage 1" for x in now["sources"])
    assert {r["normalized"] for r in req(client,"GET","/export?state=known")["words"]}=={"predict","verdict"}
    reader=req(client,"GET","/export?format=reader")
    assert "predict" in reader["known"]
    parsed=preview(client,"lexora.json",json.dumps(req(client,"GET","/export"),ensure_ascii=False).encode())
    assert all(r["existing"] for r in parsed["rows"])


def test_rs_task_undo_and_stale_tab(client):
    load(client,["addict","predict","study"])
    queued=req(client,"GET","/study")["word"]
    token=uuid4().hex
    event=grade(client,queued,1,token=token)
    duplicate=grade(client,queued,1,token=token)
    assert event["id"]==duplicate["id"]
    stale=client.post("/api/study/grade",json={"word":queued["id"],"rating":2,"mode":"cards","revision":queued["learn_rev"],"token":uuid4().hex})
    assert stale.status_code==409
    assert req(client,"GET","/study")["wrong"]==1
    req(client,"POST",f"/study/undo/{event['id']}",json={})
    st=req(client,"GET","/stats")
    assert st["task"]["done"]==0 and st["distribution"]["new"]==3
    first=req(client,"GET","/study")["word"]
    assert first["id"]==queued["id"] and first["learn_rev"]>queued["learn_rev"]
    for i in (1,2,3,4):
        clock=datetime(2026,12,11,12,i,tzinfo=timezone.utc)
        with db.connect(True) as con:
            w=con.execute("SELECT word,revision,card FROM learning WHERE word=?",(first["id"],)).fetchone()
            if w["card"] is not None:
                clock=datetime.fromisoformat(con.execute("SELECT due FROM learning WHERE word=?",(first["id"],)).fetchone()[0])+timedelta(minutes=5)
            expected,_=Scheduler(enable_fuzzing=False).review_card(Card.from_json(w["card"]) if w["card"] else Card(card_id=w["word"],due=clock),Rating(i),clock)
            result=study.grade(con,w["word"],i,"cards",uuid4().hex,w["revision"],5,now=clock)
            assert result["due"]==db.stamp(expected.due)


def fake_word(i):
    result=""
    for _ in range(5):
        result=chr(97+i%26)+result
        i//=26
    return "test"+result


def test_day_boundary_no_quota_rollover_and_overdue(client,monkeypatch):
    load(client,[fake_word(n) for n in range(96)])
    localtz=datetime.now().astimezone().tzinfo
    before=datetime(2026,12,11,3,59,tzinfo=localtz)
    after=before+timedelta(minutes=1)
    assert db.day(db.DEFAULTS,before)=="2026-12-10"
    assert db.day(db.DEFAULTS,after)=="2026-12-11"
    assert db.day(db.DEFAULTS|{"reset":"03:00"},before)=="2026-12-11"
    monkeypatch.setattr(study,"day",lambda settings,now=None:db.day(settings,now or before))
    first=req(client,"GET","/study")
    assert first["total"]==50
    assert req(client,"GET","/study")["word"]["id"]==first["word"]["id"]
    with db.connect(True) as con:
        w=first["word"]
        study.grade(con,w["id"],1,"daily",uuid4().hex,w["learn_rev"],12,w["task_day"],before)
    assert req(client,"GET","/study?mode=due")["total"]>=1
    monkeypatch.setattr(study,"day",lambda settings,now=None:db.day(settings,now or after))
    second=req(client,"GET","/study")
    assert second["total"]==50 and second["done"]==0 and second["word"]["id"]!=first["word"]["id"]
    assert second["wrong"]==1


def test_sources_roots_forms_and_transaction_undo(client):
    result=load(client,["running","studies","run","study","interested","interesting","addict","addiction","predict","verdict"])
    lookup={r["norm"]:r["id"] for r in req(client,"GET","/words")["words"]}
    assert len(lookup)==10
    assert any(f["base"]=="run" for f in req(client,"GET",f"/words/{lookup['running']}")["forms"])
    assert any(f["base"]=="study" for f in req(client,"GET",f"/words/{lookup['studies']}")["forms"])
    roots=req(client,"GET","/roots")
    dictroot=next(r for r in roots["roots"] if r["name"]=="dict")
    assert dictroot["count"]==4 and dictroot["confidence"]=="verified"
    graph=req(client,"GET",f"/graph?root={dictroot['id']}")
    assert any(n["label"]=="predict" for n in graph["nodes"])
    req(client,"POST",f"/import/{result['id']}/undo",json={})
    assert req(client,"GET","/words")["total"]==0


def test_training_backup_restore_and_offline_dictionary(client,monkeypatch):
    load(client,["predict","run"])
    w=req(client,"GET","/words?q=predict")["words"][0]
    result=req(client,"POST","/training",json={"mode":"spelling","word":w["id"],"session":"test","answer":"PREDICT","token":uuid4().hex})
    assert result["correct"]
    assert not req(client,"GET",f"/words/{w['id']}")["history"]
    b=req(client,"POST","/backups",json={})
    downloaded=client.get("/api/backups/"+b["name"])
    assert downloaded.status_code==200 and downloaded.content.startswith(b"SQLite format 3")
    load(client,["transport"])
    req(client,"POST","/backups/"+b["name"]+"/restore",data={"confirm":"恢复"})
    assert req(client,"GET","/words")["total"]==2
    assert any(r["name"].startswith("before-restore") for r in req(client,"GET","/backups")["files"])
    assert client.post("/api/backups/restore-upload",data={"confirm":"恢复"},files={"file":("invalid.sqlite3",b"bad")}).status_code==422
    assert req(client,"GET","/study")["word"]
    assert req(client,"GET","/dictionary")["local"]
    assert client.post("/api/dictionary/start",json={"mode":"online","words":[w["id"]]}).status_code==422
    assert client.post("/api/import",json={},headers={"origin":"https://example.com"}).status_code==403
    assert client.get("/api/health",headers={"host":"example.com"}).status_code==403
    assert terms_present(req(client,"GET",f"/words/{w['id']}"))


def terms_present(w):
    return any(d.get("zh") for d in w["fields"]["definitions"])



def test_ruled_pdf_and_local_ocr(client):
    table=pymupdf.open()
    page=table.new_page()
    for x in (60,150,360):
        page.draw_line((x,60),(x,140))
    for y in (60,100,140):
        page.draw_line((60,y),(360,y))
    page.insert_text((69,87),"Word")
    page.insert_text((159,87),"Definition")
    page.insert_text((69,127),"predict")
    page.insert_text((159,127),"to say what will happen")
    result=preview(client,"table.pdf",table.tobytes())
    assert [(r["norm"],r["fields"]["definitions"][0]["en"]) for r in result["rows"]]==[("predict","to say what will happen")]
    text=pymupdf.open()
    source=text.new_page(width=450,height=160)
    source.insert_text((36,65),"predict : say what may happen",fontsize=18)
    source.insert_text((36,105),"portable : easy to carry",fontsize=18)
    pix=source.get_pixmap(dpi=200)
    scan=pymupdf.open()
    page=scan.new_page(width=450,height=160)
    page.insert_image(page.rect,pixmap=pix)
    result=preview(client,"ocr.pdf",scan.tobytes(),ocr="true")
    assert [r["norm"] for r in result["rows"]]==["predict","portable"]


def test_unfinished_focused_word_carries_into_next_day(client,monkeypatch):
    load(client,[fake_word(n) for n in range(95)])
    monkeypatch.setattr(study,"day",lambda *_:"2026-12-10")
    with db.connect(True) as c:
        settings=db.get_settings(c)|{"strategy":"random"}
        c.execute("INSERT OR REPLACE INTO settings VALUES(1,?)",(db.dumps(settings),))
    first=req(client,"GET","/study")
    assert first["total"]==50
    monkeypatch.setattr(study,"day",lambda *_:"2026-12-11")
    after=req(client,"GET","/study")
    assert after["total"]==50 and after["word"]["id"]==first["word"]["id"]



def test_provider_fills_blank_but_preserves_edited_text():
    from app.lexicon import merge_fields
    before={"ipa_us":"","audio_us":"","morphology":"人工构词笔记","definitions":[{"zh":"人工释义"}]}
    incoming={"ipa_us":"pɹɪˈdɪkt","audio_us":"https://example.com/predict-us.mp3","morphology":"自动构词笔记",
              "definitions":[{"en":"to say what may happen"},{"zh":"词典释义"}]}
    merged=merge_fields(before,incoming)
    assert merged["ipa_us"] and merged["audio_us"]
    assert merged["morphology"]==before["morphology"]
    assert merged["definitions"]==before["definitions"]+[{"en":"to say what may happen"}]

