import hashlib
import json
import os
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid
import webbrowser
from contextlib import contextmanager
from pathlib import Path
import msvcrt

ROOT=Path(__file__).resolve().parent
DATA=Path(os.environ.get("LEXORA_DATA",ROOT/"data")).resolve()
RUN=DATA/"run"
LOG=RUN/"lexora.log"
INFO=RUN/"instance.json"
STOP=RUN/"stop.request"


@contextmanager
def launcher_lock():
    RUN.mkdir(parents=True,exist_ok=True)
    with (RUN/"launcher.lock").open("a+b") as handle:
        if handle.tell()==0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        msvcrt.locking(handle.fileno(),msvcrt.LK_LOCK,1)
        try:
            yield
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)


def setup():
    requirements=ROOT/"requirements.lock"
    signature=hashlib.sha256(requirements.read_bytes()).hexdigest()
    marker=ROOT/".venv/lexora-dependencies"
    if marker.exists() and marker.read_text()==signature:
        return
    required={"fastapi","uvicorn","fsrs","openpyxl","pymupdf","httpx","python_multipart"}
    from importlib.util import find_spec
    from importlib.metadata import version,PackageNotFoundError
    installed=all(find_spec(name) is not None for name in required)
    for line in requirements.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        name,expected=line.split("==",1)
        try:
            installed=installed and version(name)==expected
        except PackageNotFoundError:
            installed=False
    if not installed:
        print("[Lexora] 首次安装或依赖版本已更新。正在通过网络安装锁定版本…",flush=True)
        subprocess.run([sys.executable,"-m","pip","install","--disable-pip-version-check","-r",str(requirements)],check=True)
    marker.write_text(signature)


def health(port):
    address=f"http://127.0.0.1:{port}/api/health"
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(address,timeout=.5) as response:
            return json.load(response)
    except (OSError,ValueError,urllib.error.URLError):
        return None


def instance():
    try:
        data=json.loads(INFO.read_text(encoding="utf-8"))
        result=health(int(data["port"]))
        if result and result.get("app")=="Lexora" and result.get("instance")==data["token"]:
            return data
    except (ValueError,OSError,KeyError):
        pass
    return None


def free_port():
    for port in range(19547,19568):
        try:
            with socket.socket() as sock:
                sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
                sock.bind(("127.0.0.1",port))
                return port
        except OSError:
            continue
    raise RuntimeError("本地端口 19547–19567 均被占用")


def start():
    with launcher_lock():
        data=instance()
        if not data:
            STOP.unlink(missing_ok=True)
            port=free_port()
            token=uuid.uuid4().hex
            data={"port":port,"token":token}
            env=os.environ|{"LEXORA_DATA":str(DATA),"LEXORA_INSTANCE":token,"PYTHONUTF8":"1"}
            with LOG.open("ab") as log:
                process=subprocess.Popen([sys.executable,str(ROOT/"launcher.py"),"serve",str(port),token],cwd=ROOT,env=env,
                    stdin=subprocess.DEVNULL,stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW|subprocess.CREATE_NEW_PROCESS_GROUP)
            INFO.write_text(json.dumps(data),encoding="utf-8")
            deadline=time.monotonic()+80
            while time.monotonic()<deadline:
                if process.poll() is not None:
                    break
                result=health(port)
                if result and result.get("instance")==token:
                    break
                time.sleep(.25)
            else:
                process.terminate()
            if not instance():
                if process.poll() is None:
                    process.terminate()
                INFO.unlink(missing_ok=True)
                raise RuntimeError("服务未通过健康检查")
    url=f"http://127.0.0.1:{data['port']}/"
    print(f"[Lexora] 已启动 {url}",flush=True)
    print(f"[Lexora] 数据目录 {DATA}",flush=True)
    if "--no-browser" not in sys.argv:
        webbrowser.open(url)


def stop():
    with launcher_lock():
        data=instance()
        if not data:
            print("[Lexora] 当前没有运行中的服务。")
            return
        STOP.write_text(data["token"],encoding="utf-8")
        for _ in range(100):
            if not instance():
                INFO.unlink(missing_ok=True)
                STOP.unlink(missing_ok=True)
                print("[Lexora] 服务已停止。")
                return
            time.sleep(.2)
        raise RuntimeError("服务正在关闭，请查看日志")


def serve(port,token):
    from threading import Thread
    import uvicorn
    server=uvicorn.Server(uvicorn.Config("app.main:app",host="127.0.0.1",port=port,access_log=False,timeout_graceful_shutdown=8))
    def watch():
        while not server.should_exit:
            try:
                if STOP.read_text(encoding="utf-8")==token:
                    from app import lexicon
                    with lexicon.CONTROL:
                        if lexicon.JOB["state"] in ("running","paused"):
                            lexicon.JOB["state"]="cancelling"
                            lexicon.CONTROL.notify_all()
                    server.should_exit=True
                    return
            except OSError:
                pass
            time.sleep(.25)
    Thread(target=watch,daemon=True).start()
    server.run()


if __name__=="__main__":
    try:
        command=sys.argv[1]
        if command=="serve":
            serve(int(sys.argv[2]),sys.argv[3])
        else:
            {"setup":setup,"start":start,"stop":stop}[command]()
    except (ValueError,OSError,RuntimeError,subprocess.CalledProcessError,KeyError) as error:
        print(f"[Lexora] {error}\n[Lexora] 日志 {LOG}",file=sys.stderr)
        sys.exit(1)

