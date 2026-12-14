from datetime import date,datetime,timedelta
from fastapi import APIRouter,HTTPException
from . import study
from .db import connect,day,get_settings,stamp,utcnow
from .library import LABELS

router=APIRouter()


@router.get("/stats")
def stats(start:str="",end:str=""):
    with connect(True) as db:
        settings=get_settings(db)
        today=study.ensure_day(db,settings)
        try:
            if start: date.fromisoformat(start)
            if end: date.fromisoformat(end)
            if start and end and start>end: raise ValueError()
        except ValueError:
            raise HTTPException(422,"日期范围无效")
    with connect() as db:
        datespan=(start or "0000",end or "9999")
        dist={k:0 for k in LABELS}
        dist.update({r[0]:r[1] for r in db.execute("SELECT state,COUNT(*) FROM learning GROUP BY state")})
        task=db.execute("SELECT COUNT(*),COALESCE(SUM(phase<>'pending'),0) FROM task_items WHERE day=?",(today,)).fetchone()
        learning_days=[dict(r) for r in db.execute("""SELECT day,SUM(first) AS fresh,SUM(1-first) AS reviews,
            SUM(duration) AS duration,SUM(CASE WHEN first=0 AND rating>=3 THEN 1 ELSE 0 END) AS success
            FROM reviews WHERE undone=0 AND day BETWEEN ? AND ? GROUP BY day ORDER BY day""",datespan)]
        training=[dict(r) for r in db.execute("SELECT mode,COUNT(*) AS total,SUM(correct) AS correct FROM training WHERE day BETWEEN ? AND ? GROUP BY mode",datespan)]
        durations={r[0]:r[1] for r in db.execute("SELECT day,SUM(duration) FROM training WHERE day BETWEEN ? AND ? GROUP BY day",datespan)}
        for r in learning_days: r["duration"]+=durations.pop(r["day"],0)
        learning_days.extend({"day":d,"fresh":0,"reviews":0,"duration":s,"success":0} for d,s in durations.items())
        learning_days.sort(key=lambda r:r["day"])
        activities={r[0]:r[1] for r in db.execute("""SELECT day,COUNT(*) FROM
            (SELECT day FROM reviews WHERE undone=0 UNION ALL SELECT day FROM training) GROUP BY day""")}
        cursor=date.fromisoformat(today)
        if today not in activities: cursor-=timedelta(days=1)
        streak=0
        while cursor.isoformat() in activities:
            streak+=1
            cursor-=timedelta(days=1)
        forecast={}
        now=utcnow()
        for r in db.execute("SELECT due FROM learning WHERE paused=0 AND due>? AND due<=?",(stamp(now),stamp(now+timedelta(days=31)))):
            d=day(settings,datetime.fromisoformat(r[0]))
            forecast[d]=forecast.get(d,0)+1
        duration=db.execute("""SELECT COALESCE(SUM(duration),0) FROM (SELECT duration FROM reviews WHERE day=? AND undone=0
          UNION ALL SELECT duration FROM training WHERE day=?)""",(today,today)).fetchone()[0]
        tough=[dict(r) for r in db.execute("""SELECT w.id,w.display,l.state,l.lapses,l.reviews,l.due FROM words w
          JOIN learning l ON l.word=w.id WHERE l.lapses>0 ORDER BY l.lapses DESC,l.reviews DESC LIMIT 10""")]
        recent=[dict(r) for r in db.execute("""SELECT c.*,COUNT(m.word) AS count FROM collections c
          LEFT JOIN memberships m ON c.id=m.collection GROUP BY c.id ORDER BY c.id DESC LIMIT 5""")]
        cards=db.execute("SELECT card FROM learning WHERE card IS NOT NULL AND paused=0").fetchall()
        scheduler=study.Scheduler(desired_retention=settings["retention"])
        recall=sum(scheduler.get_card_retrievability(study.Card.from_json(r[0]),now) for r in cards)/len(cards) if cards else None
        return {"today":today,"distribution":dist,"total":sum(dist.values()),"task":{"total":task[0],"done":task[1]},
            "due":study.due_count(db),"wrong":db.execute("SELECT COUNT(*) FROM task_items t JOIN learning l ON l.word=t.word WHERE t.phase='wrong' AND l.paused=0").fetchone()[0],
            "streak":streak,"duration":duration,"forecast":forecast,"activities":activities,"days":learning_days,
            "training":training,"lapses":db.execute("SELECT COALESCE(SUM(lapses),0) FROM learning").fetchone()[0],"tough":tough,
            "recent":recent,"recall":recall,"recall_count":len(cards)}


@router.get("/day")
def day_detail(date_:str):
    with connect() as db:
        events=[dict(r) for r in db.execute("""SELECT w.display,w.id,r.rating,r.at,r.mode FROM reviews r
            JOIN words w ON w.id=r.word WHERE r.day=? AND r.undone=0 ORDER BY r.id DESC LIMIT 300""",(date_,))]
        attempts=[dict(r) for r in db.execute("""SELECT w.display,w.id,t.correct,t.at,t.mode FROM training t
            JOIN words w ON w.id=t.word WHERE t.day=? ORDER BY t.id DESC LIMIT 300""",(date_,))]
    return {"reviews":events,"training":attempts}

