"""Authenticated, opt-in Wi-Fi entry point for the local Lexora service."""
import hashlib
import hmac
import ipaddress
import os
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from urllib.parse import parse_qs

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse, Response, StreamingResponse

ADDRESS=os.environ["LEXORA_PHONE_ADDRESS"]
NETWORK=ipaddress.ip_network(os.environ["LEXORA_PHONE_NETWORK"])
PORT=int(os.environ["LEXORA_PHONE_PORT"])
TARGET="http://127.0.0.1:"+os.environ["LEXORA_BACKEND_PORT"]
SECRET=os.environ["LEXORA_PHONE_CODE"]
AUTH=hmac.new(os.environ["LEXORA_PHONE_KEY"].encode(),b"Lexora WiFi",hashlib.sha256).hexdigest()
AUTH_COOKIE="lexora_phone"
ALLOWED=f"{ADDRESS}:{PORT}"
ATTEMPTS=defaultdict(deque)
LIMIT=160*1024*1024
HOP={"connection","keep-alive","proxy-authenticate","proxy-authorization","te","trailer","transfer-encoding","upgrade"}


@asynccontextmanager
async def lifespan(app):
    async with httpx.AsyncClient(base_url=TARGET,timeout=90,trust_env=False) as client:
        app.state.client=client
        yield

app=FastAPI(lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)


def login_page(message="",status=200):
    return HTMLResponse("""<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light dark">
<title>Lexora · 配对</title><style>
body{font:16px/1.5 system-ui,sans-serif;max-width:27rem;margin:14vh auto;padding:1rem}
input,button{box-sizing:border-box;width:100%;font:inherit;margin:8px 0;padding:12px;border-radius:8px}
button{background:#355fb4;color:white;border:0} h1{font-size:1.75rem} label{display:block}
</style></head><body><h1>配对 Lexora</h1><p>输入电脑上「Lexora iPhone」窗口显示的配对码。</p>
<form method="post" action="/_phone/connect"><label>配对码<input name="code" autocapitalize="none"
autocorrect="off" spellcheck="false" autocomplete="off" required maxlength="24"></label>
<button>连接</button></form><p aria-live="polite">"""+message+"</p></body></html>",status_code=status,
        headers={"Cache-Control":"no-store","Content-Security-Policy":"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'"})


@app.middleware("http")
async def verify(request:Request,next_):
    peer=request.client.host if request.client else ""
    try:
        local=ipaddress.ip_address(peer) in NETWORK
    except ValueError:
        local=False
    if not local or request.headers.get("host")!=ALLOWED:
        return PlainTextResponse("此地址仅供当前 Wi-Fi 子网使用。",status_code=403)
    if request.url.path=="/_phone/probe":
        probe=request.headers.get("x-lexora-probe","")
        return Response(status_code=204 if hmac.compare_digest(probe,os.environ["LEXORA_PHONE_ID"]) else 404)
    if request.method not in ("GET","HEAD"):
        origin=request.headers.get("origin")
        if origin!=f"http://{ALLOWED}":
            return PlainTextResponse("此请求须从 Lexora 页面发出。",status_code=403)
    if request.url.path=="/_phone/connect":
        return await next_(request)
    if not hmac.compare_digest(request.cookies.get(AUTH_COOKIE,"").encode(),AUTH.encode()):
        if request.url.path.startswith("/api/"):
            return PlainTextResponse("请在 Lexora 页面输入配对码。",status_code=401,headers={"Cache-Control":"no-store"})
        return login_page()
    return await next_(request)


@app.post("/_phone/connect")
async def connect(request:Request):
    now=time.monotonic()
    attempts=ATTEMPTS[request.client.host]
    while attempts and now-attempts[0]>60:
        attempts.popleft()
    if len(attempts)>=8:
        return login_page("尝试次数过多，请等一分钟。",429)
    if not 0<int(request.headers.get("content-length","0") or 0)<=300:
        return login_page("配对码格式无效。",400)
    attempts.append(now)
    try:
        code=parse_qs((await request.body()).decode()).get("code",[""])[0].strip().lower()
    except UnicodeError:
        code=""
    if not hmac.compare_digest(code.encode(),SECRET.encode()):
        return login_page("配对码错误，请核对电脑上的窗口。",401)
    attempts.clear()
    response=RedirectResponse("/",303,headers={"Cache-Control":"no-store"})
    response.set_cookie(AUTH_COOKIE,AUTH,httponly=True,samesite="strict",max_age=12*3600)
    return response


@app.api_route("/{rest:path}",methods=["GET","HEAD","POST","PUT","PATCH","DELETE"])
async def proxy(request:Request,rest:str):
    # Rebuild the URL from a fixed loopback authority and an absolute path.
    raw=request.scope["raw_path"].decode("ascii")
    if raw.startswith("//") or "\\" in raw:
        return PlainTextResponse("路径无效",status_code=400)
    if request.url.path=="/api/health":
        return Response('{"app":"Lexora","connection":"Wi-Fi"}',media_type="application/json")
    size=int(request.headers.get("content-length","0") or 0)
    if size>LIMIT:
        return PlainTextResponse("请求体过大",status_code=413)
    outgoing=httpx.Headers({key:value for key,value in request.headers.items()
              if key not in HOP and key not in {"host","origin","referer","cookie","forwarded","accept-encoding"}
              and not key.startswith(("x-forwarded-","sec-fetch-"))})
    outgoing["accept-encoding"]="identity"
    url=TARGET+raw
    if request.scope["query_string"]:
        url+="?"+request.scope["query_string"].decode("ascii")
    async def content():
        length=0
        async for chunk in request.stream():
            length+=len(chunk)
            if length>LIMIT:
                raise ValueError("上传体积过大")
            if chunk:
                yield chunk
    client=request.app.state.client
    forwarded=client.build_request(request.method,url,headers=outgoing,
        content=content() if request.method not in ("GET","HEAD") else None)
    try:
        remote=await client.send(forwarded,stream=True)
    except (httpx.HTTPError,ValueError):
        return PlainTextResponse("电脑上的 Lexora 服务暂时无法连接。",status_code=502)
    headers={key:value for key,value in remote.headers.items() if key not in HOP}
    async def chunks():
        try:
            async for chunk in remote.aiter_raw():
                yield chunk
        finally:
            await remote.aclose()
    return StreamingResponse(chunks(),status_code=remote.status_code,headers=headers)

