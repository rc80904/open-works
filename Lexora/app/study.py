import json
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException
from fsrs import Card, Rating, Scheduler

from .db import day, dumps, get_settings, stamp, utcnow

RATINGS = ["new", "again", "hard", "good", "easy"]
ENGINE = "py-fsrs/6.3.4 (FSRS-6)"
SORTS = {
    "alpha":"w.norm", "frequency":"w.frequency IS NULL,w.frequency DESC,w.norm",
    "ielts":"w.ielts DESC,w.frequency IS NULL,w.frequency DESC,w.norm",
    "roots":"(SELECT MIN(r.name) FROM word_roots wr JOIN roots r ON r.id=wr.root WHERE wr.word=w.id) IS NULL, (SELECT MIN(r.name) FROM word_roots wr JOIN roots r ON r.id=wr.root WHERE wr.word=w.id),w.norm",
    "random":"random()"
}


def ensure_day(db, settings, extra=0, collection=None, tag=None, root=None):
    today = day(settings)
    current = db.execute("SELECT config FROM daily WHERE day=?", (today,)).fetchone()
    if current and not extra:
        return today
    config = {"strategy": settings["strategy"], "collection": settings["collection"], "tag": settings["tag"], "quota": settings["quota"]}
    if not current:
        db.execute("INSERT INTO daily VALUES(?,?)", (today, dumps(config)))
        if extra:
            ensure_day_items(db, today, config, settings["quota"], None, None, None)
    ensure_day_items(db, today, config, extra or settings["quota"], collection, tag, root)
    return today


def ensure_day_items(db, today, config, limit, collection, tag, root):
    conditions = ["l.first_review IS NULL", "l.paused=0", "NOT EXISTS(SELECT 1 FROM task_items t WHERE t.word=w.id AND t.day=?)"]
    args = [today]
    collection = config["collection"] if collection is None else collection
    tag = config["tag"] if tag is None else tag
    if collection:
        conditions.append("EXISTS(SELECT 1 FROM memberships m WHERE m.word=w.id AND m.collection=?)")
        args.append(collection)
    if tag:
        conditions.append("EXISTS(SELECT 1 FROM tags t WHERE t.word=w.id AND t.tag=?)")
        args.append(tag)
    if root:
        conditions.append("EXISTS(SELECT 1 FROM word_roots wr WHERE wr.word=w.id AND wr.root=?)")
        args.append(root)
    if not collection and not tag and not root:
        order = "CASE WHEN w.id=(SELECT word FROM daily_focus WHERE id=1) THEN 0 ELSE 1 END,"+SORTS[config["strategy"]]
    else:
        order = SORTS[config["strategy"]]
    sql = f"SELECT w.id FROM words w JOIN learning l ON l.word=w.id WHERE {' AND '.join(conditions)} ORDER BY {order} LIMIT ?"
    seq = db.execute("SELECT COALESCE(MAX(seq),0) FROM task_items WHERE day=?", (today,)).fetchone()[0]
    db.executemany("INSERT INTO task_items(day,word,seq) VALUES(?,?,?)",
                   [(today, row[0], seq+i) for i,row in enumerate(db.execute(sql, (*args,limit)),1)])


def refresh_unstarted(db):
    settings = get_settings(db)
    today = day(settings)
    if not db.execute("SELECT 1 FROM daily WHERE day=?", (today,)).fetchone():
        return
    config = json.loads(db.execute("SELECT config FROM daily WHERE day=?", (today,)).fetchone()[0])
    total = db.execute("SELECT COUNT(*) FROM task_items WHERE day=?", (today,)).fetchone()[0]
    if total < config["quota"]:
        ensure_day_items(db, today, config, config["quota"]-total, None, None, None)


def due_count(db):
    return db.execute("SELECT COUNT(*) FROM learning WHERE paused=0 AND due<=?", (stamp(),)).fetchone()[0]


def queue(db, mode, settings, collection=None, root=None):
    today = ensure_day(db, settings) if mode == "daily" else day(settings)
    now = stamp()
    params = []
    scope = ""
    if collection:
        scope += " AND EXISTS(SELECT 1 FROM memberships m WHERE m.word=w.id AND m.collection=?)"
        params.append(collection)
    if root:
        scope += " AND EXISTS(SELECT 1 FROM word_roots wr WHERE wr.word=w.id AND wr.root=?)"
        params.append(root)
    base = " FROM words w JOIN learning l ON l.word=w.id"
    cols = "w.*,l.state,l.paused,l.due,l.card,l.first_review,l.last_review,l.revision AS learn_rev"
    if mode == "daily":
        task = db.execute("SELECT COUNT(*),COALESCE(SUM(phase<>'pending'),0) FROM task_items WHERE day=?", (today,)).fetchone()
        item = db.execute(f"""SELECT {cols}, t.day AS task_day, 0 AS retry {base}
            JOIN task_items t ON t.word=w.id WHERE t.day=? AND t.phase='pending' AND l.first_review IS NULL AND l.paused=0
            {scope} ORDER BY t.seq LIMIT 1""", (today,*params)).fetchone()
        if item and not collection and not root:
            db.execute("INSERT OR REPLACE INTO daily_focus VALUES(1,?)",(item["id"],))
        wrong = db.execute(f"""SELECT COUNT(*),MIN(l.due) {base} JOIN task_items t ON t.word=w.id
            WHERE t.phase='wrong' AND t.day<=? AND l.paused=0 {scope}""", (today,*params)).fetchone()
        if not item:
            item = db.execute(f"""SELECT {cols}, t.day AS task_day, 1 AS retry {base}
                JOIN task_items t ON t.word=w.id WHERE t.phase='wrong' AND t.day<=? AND l.due<=? AND l.paused=0
                {scope} ORDER BY t.day,t.seq LIMIT 1""", (today,now,*params)).fetchone()
        return {"word":dict(item) if item else None, "total":task[0], "done":task[1], "wrong":wrong[0], "next":wrong[1], "day":today}
    where = "l.paused=0 AND l.due<=?" if mode=="due" else "l.paused=0"
    values = [now] if mode=="due" else []
    total = db.execute(f"SELECT COUNT(*) {base} WHERE {where}{scope}", (*values,*params)).fetchone()[0]
    order = "l.due,w.norm" if mode=="due" else "w.norm"
    rows = db.execute(f"SELECT {cols} {base} WHERE {where}{scope} ORDER BY {order} LIMIT ?", (*values,*params,1 if mode=="due" else 100)).fetchall()
    return {"word":dict(rows[0]) if rows else None, "words":[dict(r) for r in rows], "total":total, "day":today}


def grade(db, word, rating, mode, token, revision, duration, task_day=None, now=None):
    existing = db.execute("SELECT id,word,rating,undone FROM reviews WHERE token=?", (token,)).fetchone()
    if existing:
        if existing["word"] != word or existing["rating"] != rating:
            raise HTTPException(409, "操作识别码已被使用")
        return {"id":existing["id"],"repeat":True,"undone":bool(existing["undone"])}
    current = db.execute("SELECT * FROM learning WHERE word=?", (word,)).fetchone()
    if not current:
        raise HTTPException(404, "词汇不存在")
    if revision != current["revision"] or current["paused"]:
        raise HTTPException(409, "词汇状态已变化，请刷新当前任务")
    now = (now or utcnow()).astimezone(timezone.utc)
    if mode == "due" and (not current["due"] or current["due"] > stamp(now)):
        raise HTTPException(409, "此词尚未到期")
    settings = get_settings(db)
    today = day(settings, now)
    scheduler = Scheduler(desired_retention=settings["retention"], enable_fuzzing=False)
    old_card = Card.from_json(current["card"]) if current["card"] else Card(card_id=word, due=now)
    result, _ = scheduler.review_card(old_card, Rating(rating), now)
    first = current["first_review"] is None
    tasks = db.execute("SELECT day,phase FROM task_items WHERE word=? AND (phase='pending' OR phase='wrong')", (word,)).fetchall()
    origin = None
    if mode == "daily":
        origin = next((r for r in tasks if r["day"]==task_day), None)
        if not origin or (origin["phase"]=="wrong" and current["due"] > stamp(now)):
            raise HTTPException(409, "这项新词任务已经变化")
    next_state = RATINGS[rating]
    after = dict(current) | {
        "state": next_state, "card": result.to_json(), "due": stamp(result.due),
        "last_review": stamp(now), "first_review": current["first_review"] or stamp(now),
        "reviews": current["reviews"]+1,
        "lapses": current["lapses"] + int(rating==1 and old_card.state.name=="Review"),
        "version": ENGINE + f"; retention={settings['retention']:.3f}",
        "revision": current["revision"]+1
    }
    update_learning(db,after)
    db.execute("DELETE FROM daily_focus WHERE word=?",(word,))
    db.execute("UPDATE task_items SET phase='done' WHERE word=? AND phase IN ('pending','wrong')", (word,))
    if origin and rating==1:
        db.execute("UPDATE task_items SET phase='wrong' WHERE word=? AND day=?", (word,origin["day"]))
    elif rating==1 and tasks and any(r["phase"]=="wrong" for r in tasks):
        db.executemany("UPDATE task_items SET phase='wrong' WHERE word=? AND day=?", [(word,r["day"]) for r in tasks if r["phase"]=="wrong"])
    scheduled = (result.due-now).total_seconds()/86400
    review = db.execute("""INSERT INTO reviews(token,word,at,day,rating,mode,first,duration,scheduled,before,after)
        VALUES(?,?,?,?,?,?,?,?,?,?,?)""", (token,word,stamp(now),today,rating,mode,int(first),min(90,max(0,duration)),scheduled,
                dumps({"learning":dict(current),"tasks":[dict(r) for r in tasks]}),dumps(after)))
    return {"id":review.lastrowid,"due":after["due"],"scheduled":scheduled}


def update_learning(db, state):
    fields = [k for k in state if k != "word"]
    db.execute("UPDATE learning SET "+",".join(f"{k}=?" for k in fields)+" WHERE word=?",
               [state[k] for k in fields]+[state["word"]])


def undo(db, event):
    row = db.execute("SELECT * FROM reviews WHERE id=? AND undone=0", (event,)).fetchone()
    if not row:
        raise HTTPException(404, "没有可撤销的评价")
    last = db.execute("SELECT id FROM reviews WHERE word=? AND undone=0 ORDER BY id DESC LIMIT 1", (row["word"],)).fetchone()
    current = dict(db.execute("SELECT * FROM learning WHERE word=?", (row["word"],)).fetchone())
    after = json.loads(row["after"])
    if last[0]!=event or any(current[k]!=after[k] for k in after if k!="revision"):
        raise HTTPException(409, "该词之后已有其它学习操作，不能覆盖")
    old = json.loads(row["before"])
    update_learning(db, old["learning"] | {"revision":current["revision"]+1})
    if row["mode"]=="daily" and old["learning"]["first_review"] is None:
        db.execute("INSERT OR REPLACE INTO daily_focus VALUES(1,?)",(row["word"],))
    db.executemany("UPDATE task_items SET phase=? WHERE word=? AND day=?",
                   [(r["phase"],row["word"],r["day"]) for r in old["tasks"]])
    db.execute("UPDATE reviews SET undone=1 WHERE id=?", (event,))
    return {"word":row["word"]}


def memory(row, settings):
    if not row.get("card"):
        return None
    card = Card.from_json(row["card"])
    scheduler = Scheduler(desired_retention=settings["retention"])
    return {"difficulty":card.difficulty,"stability":card.stability,
            "state":card.state.name,"recall":scheduler.get_card_retrievability(card,utcnow())}

