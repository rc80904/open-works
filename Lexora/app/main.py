import asyncio
import json
import logging
import os
import re
import sqlite3
from contextlib import asynccontextmanager,suppress
from pathlib import Path
from fastapi import FastAPI,Request,HTTPException
from fastapi.responses import FileResponse,JSONResponse
from fastapi.staticfiles import StaticFiles
from . import backups,lexicon
from .db import DATA,initialize

STATIC=Path(__file__).parent/"static"


async def daily_backup():
    while True:
        try:
            await asyncio.to_thread(backups.backup,"auto")
        except (OSError,sqlite3.Error):
            logging.exception("Daily backup")
        await asyncio.sleep(900)


@asynccontextmanager
async def lifespan(_):
    initialize()
    lexicon.prepare_dictionary()
    task=asyncio.create_task(daily_backup())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


app=FastAPI(title="Lexora",docs_url=None,redoc_url=None,openapi_url=None,lifespan=lifespan)
app.mount("/assets",StaticFiles(directory=STATIC),name="assets")


@app.middleware("http")
async def local_access(request:Request, next_):
    host=request.headers.get("host","")
    if not re.fullmatch(r"(?:127\.0\.0\.1|localhost|\[::1\])(?::[0-9]{1,5})?",host):
        return JSONResponse({"detail":"只允许本机访问"},status_code=403)
    if request.method not in ("GET","HEAD","OPTIONS"):
        origin=request.headers.get("origin")
        if (origin and origin!=f"http://{host}") or request.headers.get("sec-fetch-site")=="cross-site":
            return JSONResponse({"detail":"跨站请求已拒绝"},status_code=403)
        if int(request.headers.get("content-length","0") or "0")>160*1024*1024:
            return JSONResponse({"detail":"请求体过大"},status_code=413)
    response=await next_(request)
    response.headers["X-Content-Type-Options"]="nosniff"
    response.headers["Referrer-Policy"]="no-referrer"
    response.headers["X-Frame-Options"]="DENY"
    response.headers["Content-Security-Policy"]="default-src 'self'; style-src 'self' 'unsafe-inline'; script-src 'self'; img-src 'self' data:; media-src 'self' https:; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'"
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"]="no-store"
    return response


@app.get("/")
def index():
    return FileResponse(STATIC/"index.html",headers={"Cache-Control":"no-cache"})


@app.get("/api/health")
def health():
    return {"app":"Lexora","version":"1.0.1","data":str(DATA),"instance":os.environ.get("LEXORA_INSTANCE","")}


from . import library, operations, reports
for module in (library,operations,reports):
    app.include_router(module.router,prefix="/api")

