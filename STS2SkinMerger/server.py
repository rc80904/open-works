"""STS2 Boss 合集 & 先古之民选皮合并工具本地 HTTP 服务。"""

from __future__ import annotations

import argparse
from datetime import datetime
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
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

_LOCK = threading.Lock()
_CATALOG: Optional[dict] = None
_PCK_INDICES: Dict[str, dict] = {}
_IMG_MAP: Dict[str, dict] = {}


def _reg_img(desc: dict) -> str:
    tok = f"img_{len(_IMG_MAP)}"
    _IMG_MAP[tok] = desc
    return f"/api/img?id={tok}"


def _build_client_payload(cat: dict) -> dict:
    _IMG_MAP.clear()
    bosses_raw = cat["bosses"]
    boss_items = []
    for b in bosses_raw["items"]:
        previews = []
        if b["preview_ctex"] and bosses_raw["source_pck"]:
            previews.append(
                {
                    "label": "主立绘",
                    "url": _reg_img(
                        {
                            "kind": "pck_ctex",
                            "pck_path": bosses_raw["source_pck"],
                            "ctex": b["preview_ctex"],
                        }
                    ),
                }
            )
        for tex in b["all_textures"][:4]:
            if tex["ctex"] != b["preview_ctex"]:
                previews.append(
                    {
                        "label": tex["label"],
                        "url": _reg_img(
                            {
                                "kind": "pck_ctex",
                                "pck_path": bosses_raw["source_pck"],
                                "ctex": tex["ctex"],
                            }
                        ),
                    }
                )

        existing_info = None
        if b["existing_skin"]:
            ex = b["existing_skin"]
            existing_info = {
                "source_label": ex["source_label"],
                "url": _reg_img(ex),
            }

        boss_items.append(
            {
                "boss_id": b["boss_id"],
                "name_zh": b["name_zh"],
                "file_count": b["file_count"],
                "default_selected": b["default_selected"],
                "previews": previews,
                "existing_skin": existing_info,
            }
        )

    ancients_raw = cat["ancients"]
    ancient_items = []
    for a in ancients_raw["items"]:
        opts = []
        for o in a["options"]:
            opts.append(
                {
                    "option_id": o["option_id"],
                    "label": o["label"],
                    "skip_copy": o["skip_copy"],
                    "url": _reg_img(o),
                }
            )
        ancient_items.append(
            {
                "ancient_id": a["ancient_id"],
                "name_zh": a["name_zh"],
                "default_option_id": a["default_option_id"],
                "options": opts,
            }
        )

    return {
        "bosses": {
            "source_pck": bosses_raw["source_pck"],
            "duplicate_pcks": bosses_raw["duplicate_pcks"],
            "items": boss_items,
        },
        "ancients": {
            "source_dirs": ancients_raw["source_dirs"],
            "neow_dynamic_dir": ancients_raw["neow_dynamic_dir"],
            "items": ancient_items,
        },
    }


_CLIENT_CACHE: Optional[dict] = None


def _get_state(force_refresh: bool = False) -> tuple[dict, dict]:
    global _CATALOG, _CLIENT_CACHE
    with _LOCK:
        if _CATALOG is None or force_refresh:
            _PCK_INDICES.clear()
            _CATALOG = scanner.scan_all()
            _CLIENT_CACHE = _build_client_payload(_CATALOG)
        return _CATALOG, _CLIENT_CACHE


def _get_pck_idx(pck_path: str) -> dict:
    with _LOCK:
        if pck_path not in _PCK_INDICES:
            _PCK_INDICES[pck_path] = pck_utils.read_pck_index(pck_path)
        return _PCK_INDICES[pck_path]


def build_boss_mod(
    cat: dict,
    selected_boss_ids: list[str],
    install_to_mods: bool = False,
    remove_old_local: bool = False,
) -> dict:
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    bosses_raw = cat["bosses"]
    selected_set = set(selected_boss_ids)
    chosen = [b for b in bosses_raw["items"] if b["boss_id"] in selected_set]

    export_payload = {
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "selected_boss_ids": [b["boss_id"] for b in chosen],
        "selected_names": [b["name_zh"] for b in chosen],
    }
    (EXPORTS_DIR / "boss_selection_latest.json").write_text(
        json.dumps(export_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (EXPORTS_DIR / f"boss_selection_{ts}.json").write_text(
        json.dumps(export_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    result: dict = {
        "selected_count": len(chosen),
        "selected_names": [b["name_zh"] for b in chosen],
        "export_path": str(EXPORTS_DIR / "boss_selection_latest.json"),
        "build": None,
        "installed_dir": None,
        "removed_old": [],
    }

    if chosen and bosses_raw["source_pck"]:
        imports = []
        for b in chosen:
            imports.extend(b["import_paths"])
        out_dir = str(OUTPUT_DIR / "PrivateBossSkin")
        if os.path.isdir(out_dir):
            shutil.rmtree(out_dir, ignore_errors=True)
        bres = pck_utils.pack_pck_subset(
            bosses_raw["source_pck"],
            imports,
            out_dir,
            mod_id="PrivateBossSkin",
            mod_name="私人自用Boss合集",
            description="仅保留勾选 Boss 的精简 BossSkin 合集（"
            + "、".join(b["name_zh"] for b in chosen)
            + "）。",
        )
        result["build"] = bres

        if install_to_mods:
            dst = os.path.join(cat["mods_dir"], "PrivateBossSkin")
            os.makedirs(dst, exist_ok=True)
            shutil.copy2(bres["pck_path"], os.path.join(dst, "PrivateBossSkin.pck"))
            shutil.copy2(
                bres["manifest_path"], os.path.join(dst, "PrivateBossSkin.json")
            )
            result["installed_dir"] = dst

    if remove_old_local:
        old_local = os.path.join(cat["mods_dir"], "test", "BossSkin")
        if os.path.isdir(old_local):
            shutil.rmtree(old_local)
            result["removed_old"].append(old_local)

    return result


def build_ancients_mod(
    cat: dict,
    selections: dict[str, str],
    install_to_mods: bool = False,
) -> dict:
    EXPORTS_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    ancients_raw = cat["ancients"]

    chosen_records = []
    for a in ancients_raw["items"]:
        aid = a["ancient_id"]
        oid = selections.get(aid, "none")
        if oid == "none":
            chosen_records.append(
                {
                    "ancient_id": aid,
                    "name_zh": a["name_zh"],
                    "option_id": "none",
                    "label": "原版 / 不使用",
                    "file_path": None,
                    "skip_copy": True,
                }
            )
            continue
        opt = next((o for o in a["options"] if o["option_id"] == oid), None)
        if opt:
            chosen_records.append(
                {
                    "ancient_id": aid,
                    "name_zh": a["name_zh"],
                    "option_id": opt["option_id"],
                    "label": opt["label"],
                    "file_path": opt.get("file_path"),
                    "skip_copy": opt.get("skip_copy", False),
                }
            )

    export_payload = {
        "exported_at": datetime.now().isoformat(timespec="seconds"),
        "items": chosen_records,
    }
    (EXPORTS_DIR / "ancients_selection_latest.json").write_text(
        json.dumps(export_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (EXPORTS_DIR / f"ancients_selection_{ts}.json").write_text(
        json.dumps(export_payload, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    out_dir = OUTPUT_DIR / "PrivateAncients"
    if out_dir.exists():
        shutil.rmtree(out_dir, ignore_errors=True)
    img_out = out_dir / "images"
    img_out.mkdir(parents=True, exist_ok=True)

    copied = 0
    for rec in chosen_records:
        if rec["skip_copy"] or not rec["file_path"]:
            continue
        if os.path.isfile(rec["file_path"]):
            shutil.copy2(rec["file_path"], img_out / f"{rec['ancient_id']}.png")
            copied += 1

    dll_tmpl = ancients_raw.get("dll_template")
    if copied > 0 and dll_tmpl and os.path.isfile(dll_tmpl):
        shutil.copy2(dll_tmpl, out_dir / "PrivateAncients.dll")

    manifest = {
        "id": "PrivateAncients",
        "name": "私人自用先古之民合集",
        "author": "STS2SkinMerger",
        "description": f"由 STS2SkinMerger 合并导出的先古之民自定义合集（共 {copied} 位静态立绘）。",
        "version": "1.0.0",
        "has_pck": False,
        "has_dll": copied > 0,
        "dependencies": [],
        "affects_gameplay": False,
    }
    (out_dir / "PrivateAncients.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )

    installed_dir = None
    if install_to_mods and copied > 0:
        dst = Path(cat["mods_dir"]) / "PrivateAncients"
        if dst.exists():
            shutil.rmtree(dst, ignore_errors=True)
        shutil.copytree(out_dir, dst)
        installed_dir = str(dst)

    return {
        "copied_count": copied,
        "items": chosen_records,
        "output_dir": str(out_dir),
        "export_path": str(EXPORTS_DIR / "ancients_selection_latest.json"),
        "installed_dir": installed_dir,
    }


class SkinMergerHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args) -> None:
        if args and "/api/img" in str(args[0]):
            return
        super().log_message(format, *args)

    def _send(
        self, status: int, data: bytes, content_type: str, cache: str = "no-store"
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", cache)
        self.end_headers()
        self.wfile.write(data)

    def _send_json(self, status: int, obj: dict) -> None:
        self._send(
            status,
            json.dumps(obj, ensure_ascii=False).encode("utf-8"),
            "application/json; charset=utf-8",
        )

    def _read_json(self) -> dict:
        n = int(self.headers.get("Content-Length", "0") or "0")
        raw = self.rfile.read(n) if n > 0 else b"{}"
        return json.loads(raw.decode("utf-8"))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        qs = parse_qs(parsed.query)

        if parsed.path in ("/", "/index.html"):
            idx = WEB_DIR / "index.html"
            if not idx.is_file():
                self._send(HTTPStatus.NOT_FOUND, b"index.html missing", "text/plain")
                return
            self._send(HTTPStatus.OK, idx.read_bytes(), "text/html; charset=utf-8")
            return

        if parsed.path == "/api/catalog":
            refresh = qs.get("refresh", ["0"])[0] == "1"
            _, client = _get_state(force_refresh=refresh)
            self._send_json(HTTPStatus.OK, client)
            return

        if parsed.path == "/api/img":
            tok = qs.get("id", [""])[0]
            _get_state()
            desc = _IMG_MAP.get(tok)
            if not desc:
                self._send(HTTPStatus.NOT_FOUND, b"not found", "text/plain")
                return
            if desc["kind"] == "file":
                fp = desc.get("file_path") or desc.get("path")
                if not fp or not os.path.isfile(fp):
                    self._send(HTTPStatus.NOT_FOUND, b"file missing", "text/plain")
                    return
                mime = mimetypes.guess_type(fp)[0] or "image/png"
                self._send(
                    HTTPStatus.OK,
                    Path(fp).read_bytes(),
                    mime,
                    cache="public, max-age=86400",
                )
                return
            if desc["kind"] == "pck_ctex":
                pck = desc["pck_path"]
                ctex = desc["ctex"]
                idx = _get_pck_idx(pck)
                entry = idx.get(ctex)
                if not entry:
                    self._send(HTTPStatus.NOT_FOUND, b"ctex missing", "text/plain")
                    return
                raw = pck_utils.read_pck_bytes(pck, *entry)
                ext = pck_utils.extract_image_from_bytes(raw)
                if not ext:
                    self._send(HTTPStatus.UNPROCESSABLE_ENTITY, b"bad tex", "text/plain")
                    return
                self._send(
                    HTTPStatus.OK, ext[0], ext[1], cache="public, max-age=86400"
                )
                return

        self._send(HTTPStatus.NOT_FOUND, b"Not Found", "text/plain")

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        try:
            body = self._read_json()
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"error": f"无效 JSON: {exc}"})
            return

        cat, _ = _get_state()

        if parsed.path == "/api/build_boss":
            res = build_boss_mod(
                cat,
                body.get("boss_ids", []),
                install_to_mods=bool(body.get("install_to_mods", False)),
                remove_old_local=bool(body.get("remove_old_local", False)),
            )
            self._send_json(HTTPStatus.OK, res)
            return

        if parsed.path == "/api/build_ancients":
            res = build_ancients_mod(
                cat,
                body.get("selections", {}),
                install_to_mods=bool(body.get("install_to_mods", False)),
            )
            self._send_json(HTTPStatus.OK, res)
            return

        if parsed.path == "/api/build_all":
            boss_res = build_boss_mod(
                cat,
                body.get("boss_ids", []),
                install_to_mods=bool(body.get("install_to_mods", False)),
                remove_old_local=bool(body.get("remove_old_local", False)),
            )
            anc_res = build_ancients_mod(
                cat,
                body.get("ancient_selections", {}),
                install_to_mods=bool(body.get("install_to_mods", False)),
            )
            self._send_json(
                HTTPStatus.OK, {"boss": boss_res, "ancients": anc_res}
            )
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"error": "未知接口"})


def main() -> None:
    parser = argparse.ArgumentParser(description="STS2 Boss 与先古之民选皮合并工具")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=18652)
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()

    print("正在扫描 Boss 合集与先古之民皮肤...")
    cat, _ = _get_state()
    print(
        f"扫描完成: Boss={len(cat['bosses']['items'])} 位, "
        f"先古之民={len(cat['ancients']['items'])} 位"
    )

    server = None
    port = args.port
    for offset in range(10):
        try:
            server = ThreadingHTTPServer((args.host, port + offset), SkinMergerHandler)
            port = port + offset
            break
        except OSError:
            continue
    if server is None:
        raise RuntimeError("无法绑定本地端口 18652-18661")

    url = f"http://{args.host}:{port}/"
    print(f"服务已启动: {url}")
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
