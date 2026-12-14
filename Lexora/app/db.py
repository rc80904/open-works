import json
import os
import sqlite3
from contextlib import contextmanager, nullcontext
from threading import RLock
from datetime import datetime, timedelta, timezone
from pathlib import Path

HOME = Path(__file__).resolve().parents[1]
DATA = Path(os.environ.get("LEXORA_DATA", HOME / "data")).resolve()
DB = DATA / "lexora.sqlite3"
VERSION = 2
WRITE_GATE = RLock()
DEFAULTS = {
    "quota": 50, "reset": "04:00", "retention": .9, "strategy": "alpha",
    "collection": "", "tag": "", "theme": "system", "accent": "#355fb4",
    "backup_days": 30, "remind": False, "remind_at": "19:30",
    "online": False, "ollama_url": "http://localhost:11434", "model": "",
    "ollama_timeout": 45, "ollama_parallel": 1, "temperature": .2,
    "keys": {"again":"Control,1","hard":"Shift,2","good":"Alt,3","easy":"4",
             "reveal":"Space","audio":"Enter","undo":"Ctrl+z","search":"Ctrl+k","close":"Escape"},
}
STATES = ("new", "again", "hard", "good", "easy")


def dumps(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def utcnow():
    return datetime.now(timezone.utc)


def stamp(value=None):
    return (value or utcnow()).astimezone(timezone.utc).isoformat()


def day(settings, now=None):
    hr, minute = map(int, settings["reset"].split(":"))
    wall = (now or utcnow()).astimezone().replace(tzinfo=None)
    return (wall - timedelta(hours=hr, minutes=minute)).date().isoformat()


@contextmanager
def connect(write=False):
    with WRITE_GATE if write else nullcontext():
        with _connection(write) as db:
            yield db


@contextmanager
def _connection(write):
    db = sqlite3.connect(DB, timeout=15)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA busy_timeout=15000")
        db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
        yield db
        db.commit()
    except BaseException:
        db.rollback()
        raise
    finally:
        db.close()


def get_settings(db):
    row = db.execute("SELECT value FROM settings WHERE id=1").fetchone()
    return DEFAULTS | (json.loads(row[0]) if row else {})


def initialize():
    DATA.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(DB)
    try:
        db.execute("PRAGMA journal_mode=WAL")
        version = db.execute("PRAGMA user_version").fetchone()[0]
        if version > VERSION:
            raise RuntimeError("数据库版本高于当前应用，请使用更新版本")
        for target in range(version+1,VERSION+1):
            script = "schema.sql" if target==1 else f"migration_{target}.sql"
            db.executescript("BEGIN IMMEDIATE;\n" + (HOME / "app" / script).read_text("utf-8") + f"\nPRAGMA user_version={target}; COMMIT;")
    finally:
        db.close()


def audit(db, kind, detail):
    db.execute("INSERT INTO audit(at,kind,detail) VALUES(?,?,?)", (stamp(), kind, detail))

