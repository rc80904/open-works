import argparse
import cgi
import io
import json
import mimetypes
import os
import re
import shutil
import sys
import threading
import urllib.parse
import webbrowser
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from pdf_parser import parse_pdf_bytes
from proper_nouns import TOKEN_RE

APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
DATA_DIR = APP_DIR / "data"
STORE_PATH = DATA_DIR / "vocab_store.json"
DEFAULT_LIBRARY_ROOT = APP_DIR / "library"

STORE_LOCK = threading.Lock()


def default_store() -> dict:
    return {
        "version": 2,
        "known": {},
        "unknown": {},
        "proper": {},
        "completedDocs": {},
    }


def load_store() -> dict:
    with STORE_LOCK:
        if not STORE_PATH.exists():
            return default_store()
        try:
            data = json.loads(STORE_PATH.read_text(encoding="utf-8"))
            if not isinstance(data, dict):
                return default_store()
            base = default_store()
            base.update(data)
            if not isinstance(base.get("proper"), dict):
                base["proper"] = {}
            return base
        except Exception:
            return default_store()


def save_store(payload: dict) -> dict:
    with STORE_LOCK:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        normalized = {
            "version": 2,
            "known": payload.get("known") if isinstance(payload.get("known"), dict) else {},
            "unknown": payload.get("unknown") if isinstance(payload.get("unknown"), dict) else {},
            "proper": payload.get("proper") if isinstance(payload.get("proper"), dict) else {},
            "completedDocs": payload.get("completedDocs") if isinstance(payload.get("completedDocs"), dict) else {},
        }
        tmp_path = STORE_PATH.with_suffix(".json.tmp")
        tmp_path.write_text(json.dumps(normalized, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp_path, STORE_PATH)
        return normalized


def _normalize_word(raw: str) -> str:
    return raw.lower().replace("’", "'").strip("'-")


def migrate_store_proper_nouns(library_root: Path) -> tuple[dict, dict]:
    """Scan completed (or library) PDFs and move pure proper nouns out of known/unknown into proper."""
    store = load_store()
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    backup_path = DATA_DIR / "vocab_store.pre_proper_backup.json"
    if STORE_PATH.exists() and not backup_path.exists():
        shutil.copy2(STORE_PATH, backup_path)

    completed_keys = list((store.get("completedDocs") or {}).keys())
    target_files: list[tuple[str, Path]] = []
    root_resolved = library_root.resolve() if library_root.exists() else None

    if root_resolved:
        for rel in completed_keys:
            cand = (root_resolved / rel).resolve()
            if cand.is_relative_to(root_resolved) and cand.is_file() and cand.suffix.lower() == ".pdf":
                target_files.append((rel, cand))
        if not target_files:
            for pdf_path in sorted(root_resolved.rglob("*.pdf")):
                target_files.append((pdf_path.relative_to(root_resolved).as_posix(), pdf_path))

    normal_words: set[str] = set()
    proper_words: dict[str, dict] = {}

    for rel, pdf_path in target_files:
        parsed = parse_pdf_bytes(pdf_path.read_bytes(), pdf_path.name)
        for sent in parsed.get("sentences", []):
            text = sent.get("en") or ""
            spans = sent.get("properSpans") or []
            for m in TOKEN_RE.finditer(text):
                raw = m.group(0)
                norm = _normalize_word(raw)
                if not norm or not re.search(r"[a-z]", norm):
                    continue
                matched_span = None
                for sp in spans:
                    if m.start() >= sp["start"] and m.end() <= sp["end"]:
                        matched_span = sp
                        break
                if matched_span:
                    if norm not in proper_words:
                        proper_words[norm] = {
                            "display": raw,
                            "category": matched_span.get("category", "PROPER"),
                            "source": pdf_path.name,
                        }
                else:
                    normal_words.add(norm)

    pure_proper = {w: meta for w, meta in proper_words.items() if w not in normal_words}
    now_iso = datetime.now(timezone.utc).isoformat()

    moved_known = 0
    moved_unknown = 0
    known = dict(store.get("known") or {})
    unknown = dict(store.get("unknown") or {})
    proper = dict(store.get("proper") or {})

    for w, meta in pure_proper.items():
        moved_from = None
        orig_source = meta["source"]
        if w in known:
            orig_source = (known[w] or {}).get("source") or orig_source
            del known[w]
            moved_known += 1
            moved_from = "known"
        if w in unknown:
            orig_source = (unknown[w] or {}).get("source") or orig_source
            del unknown[w]
            moved_unknown += 1
            moved_from = "unknown" if moved_from is None else "both"

        existing_p = proper.get(w) or {}
        proper[w] = {
            "display": existing_p.get("display") or meta["display"],
            "category": existing_p.get("category") or meta["category"],
            "source": existing_p.get("source") or orig_source,
            "addedAt": existing_p.get("addedAt") or now_iso,
            **({"movedFrom": moved_from} if moved_from else {}),
        }

    store["version"] = 2
    store["known"] = known
    store["unknown"] = unknown
    store["proper"] = proper
    saved = save_store(store)
    stats = {
        "scannedDocs": len(target_files),
        "movedFromKnown": moved_known,
        "movedFromUnknown": moved_unknown,
        "totalProper": len(saved["proper"]),
        "knownCount": len(saved["known"]),
        "unknownCount": len(saved["unknown"]),
    }
    return saved, stats


def scan_library(library_root: Path) -> dict:
    if not library_root.exists():
        return {"root": str(library_root), "exists": False, "books": []}

    books_map: dict[str, dict[str, list[dict]]] = {}
    for pdf_path in sorted(library_root.rglob("*.pdf")):
        rel = pdf_path.relative_to(library_root)
        parts = rel.parts
        book = parts[0] if len(parts) >= 2 else "未分类"
        test = parts[1] if len(parts) >= 3 else "默认"
        books_map.setdefault(book, {}).setdefault(test, []).append(
            {
                "name": pdf_path.stem,
                "filename": pdf_path.name,
                "relPath": rel.as_posix(),
                "size": pdf_path.stat().st_size,
            }
        )

    books = []
    for book_name in sorted(books_map.keys()):
        tests = []
        for test_name in sorted(books_map[book_name].keys()):
            tests.append({"test": test_name, "files": books_map[book_name][test_name]})
        books.append({"book": book_name, "tests": tests})

    return {"root": str(library_root), "exists": True, "books": books}


class VocabHandler(BaseHTTPRequestHandler):
    library_root: Path = DEFAULT_LIBRARY_ROOT

    def log_message(self, format: str, *args) -> None:
        # Keep console output clean
        return

    def _send_json(self, status: int, data: dict) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_file(self, file_path: Path) -> None:
        if not file_path.exists() or not file_path.is_file():
            self._send_json(404, {"error": "File not found"})
            return
        mime, _ = mimetypes.guess_type(str(file_path))
        if file_path.suffix == ".js":
            mime = "application/javascript"
        elif file_path.suffix == ".css":
            mime = "text/css"
        elif file_path.suffix == ".html":
            mime = "text/html"
        elif not mime:
            mime = "application/octet-stream"

        content = file_path.read_bytes()
        self.send_response(200)
        if mime.startswith("text/") or mime in ("application/javascript", "application/json"):
            self.send_header("Content-Type", f"{mime}; charset=utf-8")
        else:
            self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(content)

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "/api/health":
            self._send_json(200, {"ok": True, "libraryRoot": str(self.library_root)})
            return

        if path == "/api/library":
            self._send_json(200, scan_library(self.library_root))
            return

        if path == "/api/parse-library-pdf":
            rel = (qs.get("path") or [""])[0]
            if not rel:
                self._send_json(400, {"error": "Missing path parameter"})
                return
            try:
                root_resolved = self.library_root.resolve()
                target = (root_resolved / rel).resolve()
                if not target.is_relative_to(root_resolved) or target.suffix.lower() != ".pdf" or not target.exists():
                    self._send_json(404, {"error": "PDF not found in library"})
                    return
                result = parse_pdf_bytes(target.read_bytes(), target.name)
                result["relPath"] = rel
                self._send_json(200, result)
            except Exception as exc:
                self._send_json(500, {"error": f"Failed to parse PDF: {exc}"})
            return

        if path == "/api/store":
            self._send_json(200, load_store())
            return

        # Serve static files
        rel_static = "index.html" if path == "/" else path.lstrip("/")
        try:
            static_root = STATIC_DIR.resolve()
            target = (static_root / rel_static).resolve()
            if not target.is_relative_to(static_root):
                self._send_json(403, {"error": "Forbidden"})
                return
            self._send_file(target)
        except Exception:
            self._send_json(404, {"error": "Not found"})

    def do_POST(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path

        content_len = int(self.headers.get("Content-Length", "0") or "0")
        if content_len < 0 or content_len > 64 * 1024 * 1024:
            self._send_json(400, {"error": "Invalid Content-Length"})
            return

        raw_body = self.rfile.read(content_len) if content_len > 0 else b""

        if path == "/api/migrate-proper":
            try:
                saved, stats = migrate_store_proper_nouns(self.library_root)
                self._send_json(200, {"ok": True, "store": saved, "stats": stats})
            except Exception as exc:
                self._send_json(500, {"error": f"Failed to migrate proper nouns: {exc}"})
            return

        if content_len == 0:
            self._send_json(400, {"error": "Empty request body"})
            return

        if path == "/api/store":
            try:
                payload = json.loads(raw_body.decode("utf-8"))
                saved = save_store(payload)
                self._send_json(
                    200,
                    {
                        "ok": True,
                        "knownCount": len(saved["known"]),
                        "unknownCount": len(saved["unknown"]),
                        "properCount": len(saved["proper"]),
                    },
                )
            except Exception as exc:
                self._send_json(400, {"error": f"Invalid store JSON: {exc}"})
            return

        if path == "/api/parse-pdf":
            ctype = self.headers.get("Content-Type", "")
            filename = urllib.parse.unquote(self.headers.get("X-Filename", "uploaded.pdf"))
            pdf_bytes = b""

            if "multipart/form-data" in ctype:
                environ = {
                    "REQUEST_METHOD": "POST",
                    "CONTENT_TYPE": ctype,
                    "CONTENT_LENGTH": str(len(raw_body)),
                }
                form = cgi.FieldStorage(fp=io.BytesIO(raw_body), headers=self.headers, environ=environ)
                if "file" not in form:
                    self._send_json(400, {"error": "Missing 'file' field"})
                    return
                field = form["file"]
                pdf_bytes = field.file.read()
                if getattr(field, "filename", None):
                    filename = Path(field.filename).name
            else:
                pdf_bytes = raw_body

            if not pdf_bytes.startswith(b"%PDF-"):
                self._send_json(400, {"error": "Uploaded file is not a valid PDF"})
                return

            try:
                result = parse_pdf_bytes(pdf_bytes, filename)
                self._send_json(200, result)
            except Exception as exc:
                self._send_json(500, {"error": f"Failed to parse PDF: {exc}"})
            return

        self._send_json(404, {"error": "Endpoint not found"})


def main() -> None:
    parser = argparse.ArgumentParser(description="IELTS Reading Vocab Snowball Local Server")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--library", default=str(DEFAULT_LIBRARY_ROOT))
    parser.add_argument("--open", action="store_true", help="Open browser automatically")
    args = parser.parse_args()

    VocabHandler.library_root = Path(args.library)
    server = ThreadingHTTPServer((args.host, args.port), VocabHandler)
    url = f"http://{args.host}:{args.port}"
    print(f"IELTS Vocab Snowball running at {url} (library: {VocabHandler.library_root})", flush=True)

    if args.open:
        threading.Timer(0.6, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
