import re
import sqlite3
from contextlib import closing
from datetime import date
from uuid import uuid4
from threading import RLock
from fastapi import HTTPException
from .db import DB, DATA, VERSION, connect, get_settings, audit, WRITE_GATE

DIR = DATA / "backups"
PATTERN = re.compile(r"(?:auto|manual|before-restore)-[0-9-]+(?:-[a-f0-9]+)?\.sqlite3")
LOCK = RLock()


def backup(kind):
    with LOCK:
        DIR.mkdir(parents=True,exist_ok=True)
        prefix=date.today().isoformat()
        name=f"{kind}-{prefix}.sqlite3" if kind=="auto" else f"{kind}-{prefix}-{uuid4().hex[:12]}.sqlite3"
        target=DIR/name
        if target.exists():
            return name
        temp=target.with_suffix(".tmp")
        try:
            with closing(sqlite3.connect(DB)) as src, closing(sqlite3.connect(temp)) as dst:
                src.backup(dst)
            temp.replace(target)
            with connect(True) as db:
                audit(db,"backup",name)
                limit=get_settings(db)["backup_days"]
            if kind=="auto":
                for expired in sorted(DIR.glob("auto-*.sqlite3"),reverse=True)[limit:]:
                    if PATTERN.fullmatch(expired.name):
                        expired.unlink(missing_ok=True)
            return name
        finally:
            temp.unlink(missing_ok=True)


def path_for(name):
    path=DIR/name
    if not PATTERN.fullmatch(name) or not path.is_file():
        raise HTTPException(404,"备份不存在")
    return path


def restore(path):
    with LOCK, WRITE_GATE:
        try:
            with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as src, closing(sqlite3.connect(DB)) as dst:
                src.execute("PRAGMA trusted_schema=OFF")
                sql="SELECT type,name,tbl_name,sql FROM sqlite_master WHERE name NOT LIKE 'sqlite_%' ORDER BY type,name"
                if (src.execute("PRAGMA user_version").fetchone()[0]!=VERSION or
                        src.execute("PRAGMA quick_check").fetchall()!=[("ok",)] or
                        src.execute("PRAGMA foreign_key_check").fetchone() or src.execute(sql).fetchall()!=dst.execute(sql).fetchall()):
                    raise ValueError()
        except (sqlite3.Error,ValueError):
            raise HTTPException(422,"数据库损坏或与当前 Lexora 版本不兼容")
        protection=backup("before-restore")
        with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True)) as src, closing(sqlite3.connect(DB,timeout=15)) as dst:
            src.backup(dst)
        with connect(True) as db:
            audit(db,"restore",protection)
        return protection

