"""STS2 卡图精选与合并工具本地 HTTP 服务。"""

from __future__ import annotations

import argparse
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import threading
from typing import Dict, Optional
from urllib.parse import parse_qs, urlparse
import webbrowser

import pck_utils
import scanner

BASE_DIR = Path(__file__).resolve().parent
WEB_DIR = BASE_DIR / "web"
EXPORTS_DIR = BASE_DIR / "exports"
OUTPUT_DIR = BASE_DIR / "output"

_STATE_LOCK = threading.Lock()
_CATALOG: Optional[dict] = None
_PCK_INDICES: Dict[str, dict] = {}


def _get_catalog(force_refresh: bool = False) -> dict:
    global _CATALOG
    with _STATE_LOCK:
        if _CATALOG is None or force_refresh:
            _CATALOG = scanner.scan_all()
            _PCK_INDICES.clear()
        return _CATALOG


def _get_pck_index(pck_path: str) -> dict:
    with _STATE_LOCK:
        if pck_path not in _PCK_INDICES:
            _PCK_INDICES[pck_path] = pck_utils.read_pck_index(pck_path)
        return _PCK_INDICES[pck_path]


def _load_saved_selection_map() -> Dict[str, str]:
    latest = EXPORTS_DIR / "selection_latest.json"
    if not latest.is_file():
        return {}
    try:
        data = json.loads(latest.read_text(encoding="utf-8"))
        items = data.get("items", [])
        return {
            str(it["card_id"]): str(it["provider_id"])
            for it in items
            if isinstance(it, dict) and "card_id" in it and "provider_id" in it
        }
    except Exception:
        return {}


def _build_client_catalog(cat: dict) -> dict:
    cards_slim = []
    for c in cat["cards"]:
        cards_slim.append(
            {
                "card_id": c["card_id"],
                "pool": c["pool"],
                "pool_label": c["pool_label"],
                "snake_name": c["snake_name"],
                "title_zh": c["title_zh"],
                "default_provider_id": c["default_provider_id"],
                "options": [
                    {
                        "provider_id": o["provider_id"],
                        "provider_name": o["provider_name"],
                        "pck_id": o["pck_id"],
                        "source_ctex_path": o["source_ctex_path"],
                    }
                    for o in c["options"]
                ],
            }
        )
    return {
        "pools": cat["pools"],
        "providers": [
            {
                "provider_id": p["provider_id"],
                "name": p["name"],
                "source": p["source"],
                "size_mb": p["size_mb"],
                "matched_count": p["matched_count"],
            }
            for p in cat["providers"]
        ],
        "cards": cards_slim,
        "skin_changer_loaded": cat["skin_changer_loaded"],
        "encrypted_skipped": cat.get("encrypted_skipped", []),
        "saved_selections": _load_saved_selection_map(),
    }


def _resolve_selection_items(
    cat: dict, selections_map: Dict[str, str], include_vanilla: bool = False
) -> list:
    items = []
    for c in cat["cards"]:
        cid = c["card_id"]
        pid = selections_map.get(cid, c["default_provider_id"])
        if not include_vanilla and pid == "vanilla":
            continue
        opt = next((o for o in c["options"] if o["provider_id"] == pid), None)
        if opt is None:
            continue
        items.append(
            {
                "card_id": cid,
                "pool": c["pool"],
                "snake_name": c["snake_name"],
                "title_zh": c["title_zh"],
                "provider_id": opt["provider_id"],
                "provider_name": opt["provider_name"],
                "source_pck": opt["source_pck"],
                "source_import_path": opt["source_import_path"],
                "source_ctex_path": opt["source_ctex_path"],
                "target_import_path": c["target_import_path"],
                "target_uid": c["target_uid"],
            }
        )
    return items


def _save_export_files(items: list, mod_id: str, mod_name: str) -> dict:
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    provider_counts: Dict[str, int] = {}
    for it in items:
        pname = it["provider_name"]
        provider_counts[pname] = provider_counts.get(pname, 0) + 1

    payload = {
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "mod_id": mod_id,
        "mod_name": mod_name,
        "selected_count": len(items),
        "provider_summary": provider_counts,
        "items": items,
    }
    text = json.dumps(payload, ensure_ascii=False, indent=2)
    latest_path = EXPORTS_DIR / "selection_latest.json"
    stamped_path = EXPORTS_DIR / f"selection_{ts}.json"
    latest_path.write_text(text, encoding="utf-8")
    stamped_path.write_text(text, encoding="utf-8")
    return {
        "latest_path": str(latest_path),
        "stamped_path": str(stamped_path),
        "selected_count": len(items),
        "provider_summary": provider_counts,
        "payload": payload,
    }


class CardArtHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args) -> None:
        # 仅记录非静态图片请求，避免刷屏
        if args and "/api/image" in str(args[0]):
            return
        super().log_message(format, *args)

    def _send_bytes(
        self,
        status: int,
        data: bytes,
        content_type: str,
        extra_headers: Optional[Dict[str, str]] = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if extra_headers:
            for k, v in extra_headers.items():
                self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, status: int, obj: dict) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self._send_bytes(status, raw, "application/json; charset=utf-8")

    def _read_json_body(self) -> dict:
        length = int(self.headers.get("Content-Length", "0") or "0")
        raw = self.rfile.read(length) if length > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        qs = parse_qs(parsed.query)

        if path == "/" or path == "/index.html":
            index_file = WEB_DIR / "index.html"
            if not index_file.is_file():
                self._send_bytes(
                    HTTPStatus.NOT_FOUND, b"index.html not found", "text/plain; charset=utf-8"
                )
                return
            self._send_bytes(
                HTTPStatus.OK,
                index_file.read_bytes(),
                "text/html; charset=utf-8",
            )
            return

        if path == "/api/catalog":
            refresh = qs.get("refresh", ["0"])[0] == "1"
            cat = _get_catalog(force_refresh=refresh)
            self._send_json(HTTPStatus.OK, _build_client_catalog(cat))
            return

        if path == "/api/image":
            pck_id = qs.get("pck_id", [""])[0]
            ctex = qs.get("ctex", [""])[0]
            cat = _get_catalog()
            pck_path = cat["pck_registry"].get(pck_id)
            if not pck_path or not ctex:
                self._send_bytes(HTTPStatus.NOT_FOUND, b"not found", "text/plain")
                return
            idx = _get_pck_index(pck_path)
            entry = idx.get(ctex)
            if not entry:
                self._send_bytes(HTTPStatus.NOT_FOUND, b"ctex not found", "text/plain")
                return
            raw_ctex = pck_utils.read_pck_bytes(pck_path, *entry)
            extracted = pck_utils.extract_image_from_ctex(raw_ctex)
            if not extracted:
                self._send_bytes(
                    HTTPStatus.UNPROCESSABLE_ENTITY,
                    b"unsupported texture",
                    "text/plain",
                )
                return
            img_bytes, mime = extracted
            self._send_bytes(
                HTTPStatus.OK,
                img_bytes,
                mime,
                extra_headers={"Cache-Control": "public, max-age=86400"},
            )
            return

        self._send_bytes(HTTPStatus.NOT_FOUND, b"Not Found", "text/plain")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        try:
            body = self._read_json_body()
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"无效 JSON: {exc}"})
            return

        selections_map = body.get("selections", {})
        if not isinstance(selections_map, dict):
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": "selections 必须是字典"})
            return

        include_vanilla = bool(body.get("include_vanilla", False))
        mod_id = str(body.get("mod_id") or "MergedCardArt").strip() or "MergedCardArt"
        mod_name = str(body.get("mod_name") or "精选卡图合集").strip() or "精选卡图合集"

        cat = _get_catalog()
        items = _resolve_selection_items(
            cat, selections_map, include_vanilla=include_vanilla
        )

        if path == "/api/export":
            res = _save_export_files(items, mod_id, mod_name)
            self._send_json(HTTPStatus.OK, res)
            return

        if path == "/api/build_pck":
            export_res = _save_export_files(items, mod_id, mod_name)
            out_mod_dir = str(OUTPUT_DIR / mod_id)
            build_res = pck_utils.build_merged_pck(
                items,
                out_mod_dir,
                mod_id=mod_id,
                mod_name=mod_name,
            )
            installed_dir = None
            if body.get("install_to_mods"):
                game_dir = os.environ.get("STS2_GAME_DIR", scanner.DEFAULT_GAME_DIR)
                target_dir = os.path.join(game_dir, "mods", mod_id)
                os.makedirs(target_dir, exist_ok=True)
                shutil.copy2(build_res["pck_path"], os.path.join(target_dir, f"{mod_id}.pck"))
                shutil.copy2(
                    build_res["manifest_path"], os.path.join(target_dir, f"{mod_id}.json")
                )
                dll_out = os.path.join(out_mod_dir, f"{mod_id}.dll")
                if os.path.isfile(dll_out):
                    shutil.copy2(dll_out, os.path.join(target_dir, f"{mod_id}.dll"))
                installed_dir = target_dir

            self._send_json(
                HTTPStatus.OK,
                {
                    "export": {
                        "latest_path": export_res["latest_path"],
                        "stamped_path": export_res["stamped_path"],
                        "selected_count": export_res["selected_count"],
                        "provider_summary": export_res["provider_summary"],
                    },
                    "build": build_res,
                    "installed_dir": installed_dir,
                },
            )
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "未知接口"})


def main() -> None:
    parser = argparse.ArgumentParser(description="STS2 卡图精选与合并工具")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18642)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    print("正在预扫描 STS2 原版与已安装卡图 Mod，请稍候...")
    cat = _get_catalog()
    print(
        f"扫描完成: 共 {len(cat['cards'])} 张卡牌, {len(cat['providers'])} 个来源包 "
        f"(SkinChanger 配置: {'已加载' if cat['skin_changer_loaded'] else '未读取到'})"
    )

    server = None
    port = args.port
    for offset in range(10):
        try:
            server = ThreadingHTTPServer((args.host, port + offset), CardArtHandler)
            port = port + offset
            break
        except OSError:
            continue
    if server is None:
        raise RuntimeError("无法绑定本地端口 18642-18651")

    url = f"http://{args.host}:{port}/"
    print(f"服务已启动: {url}")
    print("按 Ctrl+C 可关闭服务。")
    if not args.no_browser:
        webbrowser.open(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n正在关闭服务...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
