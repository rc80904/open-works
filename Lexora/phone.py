"""Launch an authenticated Wi-Fi gateway without restarting the main server."""
import ipaddress
import json
import os
import secrets
import socket
import subprocess
import sys
import time
import urllib.request
from contextlib import closing

import launcher

PORT=19570
INFO=launcher.RUN/"phone.json"
LOG=launcher.RUN/"phone.log"
STOP=launcher.RUN/"phone.stop"
RFCS=[ipaddress.ip_network(n) for n in ("10.0.0.0/8","172.16.0.0/12","192.168.0.0/16")]
NETWORK_SCRIPT=r"""
$physical = @(Get-NetAdapter -Physical | Where-Object Status -eq 'Up')
$result = foreach ($adapter in $physical) {
    $c = Get-NetIPConfiguration -InterfaceIndex $adapter.ifIndex -ErrorAction SilentlyContinue
    if ($c.IPv4DefaultGateway) {
        foreach($ip in $c.IPv4Address) {
            if($ip.AddressState -eq 'Preferred') {
                [pscustomobject]@{address=$ip.IPAddress;prefix=$ip.PrefixLength;alias=$adapter.Name;wifi=($adapter.NdisPhysicalMedium -match '802.11|Wireless')}
            }
        }
    }
}
[Console]::OutputEncoding=[Text.UTF8Encoding]::new($false)
ConvertTo-Json -InputObject @($result | Sort-Object wifi -Descending) -Compress
"""


def network():
    raw=subprocess.check_output(["powershell.exe","-NoProfile","-NonInteractive","-Command",NETWORK_SCRIPT],
                                creationflags=subprocess.CREATE_NO_WINDOW,timeout=15)
    for item in json.loads(raw.decode("utf-8-sig")) or []:
        ip=ipaddress.IPv4Address(item["address"])
        if any(ip in block for block in RFCS):
            subnet=ipaddress.ip_interface(f"{ip}/{item['prefix']}").network
            if any(subnet.subnet_of(block) for block in RFCS):
                return str(ip),str(subnet),item["alias"]
    raise RuntimeError("未找到带网关的 Wi-Fi 或有线局域网地址")


def read_info():
    try:
        return json.loads(INFO.read_text(encoding="utf-8"))
    except (OSError,ValueError):
        return None


def ready(info):
    if not info:
        return False
    try:
        address=f"http://{info['address']}:{info['port']}/_phone/probe"
        request=urllib.request.Request(address,headers={"X-Lexora-Probe":info["id"]})
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request,timeout=.7) as response:
            return response.status==204
    except (OSError,KeyError):
        return False


def stop():
    info=read_info()
    if not info:
        return
    STOP.write_text(info["id"],encoding="utf-8")
    for _ in range(30):
        if not ready(info):
            return
        time.sleep(.2)
    raise RuntimeError("iPhone 入口仍在关闭中，请查看 phone.log")


def start():
    with launcher.launcher_lock():
        backend=launcher.instance()
        if not backend:
            raise RuntimeError("请先双击 Start.bat 启动 Lexora，再启动 iPhone 入口")
        address,network_cidr,alias=network()
        old=read_info()
        if ready(old) and old["address"]==address and old["backend"]==backend["port"]:
            show(old)
            return
        if ready(old):
            stop()
        info={"id":secrets.token_hex(20),"address":address,"network":network_cidr,"alias":alias,
              "port":PORT,"code":secrets.token_hex(5),"backend":backend["port"]}
        STOP.unlink(missing_ok=True)
        env=os.environ|{
            "LEXORA_PHONE_ADDRESS":address,"LEXORA_PHONE_NETWORK":network_cidr,"LEXORA_PHONE_PORT":str(PORT),
            "LEXORA_PHONE_CODE":info["code"],"LEXORA_PHONE_KEY":secrets.token_hex(32),"LEXORA_BACKEND_PORT":str(backend["port"]),
            "LEXORA_PHONE_ID":info["id"],
        }
        with LOG.open("ab") as log:
            process=subprocess.Popen([sys.executable,__file__,"serve",info["id"]],cwd=launcher.ROOT,env=env,
                stdin=subprocess.DEVNULL,stdout=log,stderr=log,creationflags=subprocess.CREATE_NO_WINDOW)
        INFO.write_text(json.dumps(info,ensure_ascii=False),encoding="utf-8")
        for _ in range(48):
            if process.poll() is not None:
                break
            if ready(info):
                show(info)
                return
            time.sleep(.25)
        if process.poll() is None:
            process.terminate()
        INFO.unlink(missing_ok=True)
        raise RuntimeError("iPhone 入口未能启动。请检查端口占用及 phone.log")


def show(info):
    print("在 iPhone 的 Safari 中打开：")
    print(f"  http://{info['address']}:{info['port']}/")
    if "--hide-code" not in sys.argv:
        print(f"  配对码：{info['code']}")
    print("如手机打不开，请双击 Allow-iPhone.bat 并在 Windows 提示中确认。")
    print("可关此窗口。要关闭 iPhone 入口请双击 Stop-iPhone.bat。")


def serve(identity):
    import uvicorn
    from threading import Thread
    address=os.environ["LEXORA_PHONE_ADDRESS"]
    port=int(os.environ["LEXORA_PHONE_PORT"])
    server=uvicorn.Server(uvicorn.Config("phone_gateway:app",host=address,port=port,access_log=False,proxy_headers=False))
    sock=socket.socket(socket.AF_INET,socket.SOCK_STREAM)
    sock.setsockopt(socket.SOL_SOCKET,socket.SO_EXCLUSIVEADDRUSE,1)
    sock.bind((address,port))
    def watch():
        while not server.should_exit:
            try:
                requested=STOP.read_text(encoding="utf-8")==identity
            except OSError:
                requested=False
            if requested or not launcher.health(int(os.environ["LEXORA_BACKEND_PORT"])):
                server.should_exit=True
                return
            time.sleep(2)
    with closing(sock):
        Thread(target=watch,daemon=True).start()
        server.run(sockets=[sock])


if __name__=="__main__":
    try:
        mode=sys.argv[1]
        if mode=="serve":
            serve(sys.argv[2])
        elif mode=="stop":
            with launcher.launcher_lock():
                stop()
            print("iPhone 入口已关闭。")
        elif mode=="start":
            start()
    except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as error:
        print(error,file=sys.stderr)
        print(f"日志：{LOG}",file=sys.stderr)
        sys.exit(1)

