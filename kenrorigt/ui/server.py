"""Giao diện web chạy trên máy: `kenrorigt ui`.

Máy chủ chỉ nghe ở 127.0.0.1 và yêu cầu token ngẫu nhiên trong mỗi request API, để trang web
khác mở trong trình duyệt không thể gọi vào (vì API này đọc/ghi file và chạy overlay).
"""
from __future__ import annotations

import json
import os
import re
import secrets
import string
import subprocess
import sys
import threading
import traceback
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from .. import engines, extractors, structure, translators
from ..project import Project

STATIC = Path(__file__).parent / "static"
HOME = Path(os.environ.get("KENRORIGT_HOME", Path.home() / ".kenrorigt"))
PROJECTS = HOME / "projects"
SETTINGS = HOME / "settings.json"

DEFAULT_SETTINGS = {
    "backend": "claude", "model": "", "effort": "medium", "src": "ja", "tgt": "vi",
    "style": "", "glossary": {}, "api_key": "",
    "screen_mode": "clipboard", "ocr": "winocr",
}
JOBS: dict[str, dict] = {}
SCREEN: dict[str, subprocess.Popen | None] = {"proc": None}
LOCK = threading.Lock()


# ---------------- tiện ích ----------------
def load_settings() -> dict:
    try:
        return {**DEFAULT_SETTINGS, **json.loads(SETTINGS.read_text(encoding="utf-8"))}
    except (OSError, ValueError):
        return dict(DEFAULT_SETTINGS)


def save_settings(s: dict) -> None:
    HOME.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps(s, ensure_ascii=False, indent=1), encoding="utf-8")


def public_settings(s: dict) -> dict:
    out = {k: v for k, v in s.items() if k != "api_key"}
    out["has_api_key"] = bool(s.get("api_key") or os.environ.get("ANTHROPIC_API_KEY"))
    out["api_key_from_env"] = bool(os.environ.get("ANTHROPIC_API_KEY"))
    return out


def slug(name: str) -> str:
    s = re.sub(r"[^\w.-]+", "-", name, flags=re.UNICODE).strip("-.")
    return s[:60] or "game"


def project_path(name: str) -> Path:
    if not re.fullmatch(r"[\w.-]+", name, flags=re.UNICODE) or ".." in name:
        raise ValueError("Tên dự án không hợp lệ")
    return PROJECTS / f"{name}.json"


def make_translator(s: dict) -> translators.Translator:
    if s.get("api_key") and not os.environ.get("ANTHROPIC_API_KEY"):
        os.environ["ANTHROPIC_API_KEY"] = s["api_key"]
    kw = {}
    if s["backend"] == "claude":
        kw = {"model": s.get("model") or "claude-opus-5-5", "effort": s.get("effort") or "medium"}
    elif s["backend"] == "ollama" and s.get("model"):
        kw = {"model": s["model"]}
    tr = translators.make(s["backend"], s["src"], s["tgt"], style=s.get("style", ""), **kw)
    tr.glossary = dict(s.get("glossary") or {})
    return tr


# ---------------- các thao tác ----------------
def api_scan(body: dict) -> dict:
    target = (body.get("target") or "").strip().strip('"')
    if not target:
        raise ValueError("Nhập tên game hoặc đường dẫn thư mục game.")
    p = Path(target).expanduser()
    if p.is_dir():
        dets = engines.detect(p)
        st = structure.stats(p)
        return {
            "kind": "folder", "path": str(p.resolve()), "name": p.resolve().name,
            "detections": [engine_dict(d.engine) | {"score": d.score, "confidence": d.confidence,
                                                    "evidence": d.evidence} for d in dets],
            "tree": structure.tree(p, max_depth=2, max_entries=14),
            "stats": {
                "total_files": st["total_files"], "total_size": structure.human(st["total_size"]),
                "by_ext": [{"ext": e, "count": n, "size": s, "size_h": structure.human(s)}
                           for e, n, s in st["by_ext"][:10]],
                "archives": [{"path": r, "size": structure.human(s)} for r, s in st["archives"][:8]],
                "scripts": [{"path": r, "size": structure.human(s)} for r, s in st["scripts"][:8]],
            },
        }
    if re.match(r"^([a-zA-Z]:[\\/]|/|~|\\\\)", target):
        raise ValueError(f"Không tìm thấy thư mục {target}. Kiểm tra lại đường dẫn.")
    from .. import lookup

    results = lookup.lookup(target)
    return {"kind": "name", "query": target, "results": [
        {"source": r.source, "title": r.title, "engines": r.engines, "is_vn": r.is_vn,
         "extra": {k: v for k, v in r.extra.items() if v},
         "engine": engine_dict(r.known_engine) if r.known_engine else None}
        for r in results]}


def engine_dict(e: engines.Engine) -> dict:
    return {"id": e.id, "name": e.name, "is_vn": e.is_vn, "method": e.method,
            "extractor": bool(e.extractor), "tools": e.tools, "notes": e.notes}


def api_browse(q: dict) -> dict:
    path = (q.get("path") or [""])[0]
    if not path:
        if sys.platform == "win32":
            drives = [f"{d}:\\" for d in string.ascii_uppercase if Path(f"{d}:\\").exists()]
            return {"path": "", "parent": None, "dirs": [{"name": d, "path": d} for d in drives]}
        path = str(Path.home())
    p = Path(path).expanduser().resolve()
    dirs = []
    try:
        for c in sorted(p.iterdir(), key=lambda c: c.name.lower()):
            if c.is_dir() and not c.name.startswith((".", "$")):
                dirs.append({"name": c.name, "path": str(c)})
    except OSError as e:
        raise ValueError(f"Không mở được {p}: {e.strerror}")
    parent = str(p.parent) if p.parent != p else ("" if sys.platform == "win32" else None)
    return {"path": str(p), "parent": parent, "dirs": dirs[:500]}


def api_extract(body: dict) -> dict:
    root = Path(body["path"])
    eng = body.get("engine")
    if not eng:
        dets = engines.detect(root)
        if not dets:
            raise ValueError("Không nhận ra engine của thư mục này.")
        eng = dets[0].engine.id
    proj = extractors.extract(eng, root)
    s = load_settings()
    proj.source_lang, proj.target_lang = s["src"], s["tgt"]
    PROJECTS.mkdir(parents=True, exist_ok=True)
    name = slug(root.name)
    old = project_path(name)
    if old.exists():
        # Giữ lại bản dịch cũ nếu trích xuất lại cùng game.
        prev = {e.id: e.translation for e in Project.load(old).entries if e.translation}
        for e in proj.entries:
            e.translation = prev.get(e.id, "")
    proj.save(project_path(name))
    return project_summary(name, proj)


def project_summary(name: str, proj: Project) -> dict:
    done, total = proj.progress()
    kinds: dict[str, int] = {}
    for e in proj.entries:
        kinds[e.kind] = kinds.get(e.kind, 0) + 1
    try:
        mode = extractors.mode(proj.engine)
    except KeyError:
        mode = ""
    return {"name": name, "engine": proj.engine, "root": proj.root, "done": done, "total": total, "mode": mode,
            "kinds": kinds, "src": proj.source_lang, "tgt": proj.target_lang}


def api_projects(_q) -> dict:
    out = []
    for p in sorted(PROJECTS.glob("*.json"), key=lambda p: -p.stat().st_mtime) if PROJECTS.exists() else []:
        try:
            out.append(project_summary(p.stem, Project.load(p)))
        except (ValueError, KeyError, TypeError):
            continue
    return {"projects": out}


def api_entries(q: dict) -> dict:
    name = q["name"][0]
    proj = Project.load(project_path(name))
    kind = (q.get("kind") or [""])[0]
    text = (q.get("q") or [""])[0].lower()
    status = (q.get("status") or [""])[0]
    offset = int((q.get("offset") or ["0"])[0])
    limit = min(int((q.get("limit") or ["100"])[0]), 500)
    rows = proj.entries
    if kind:
        rows = [e for e in rows if e.kind == kind]
    if status == "todo":
        rows = [e for e in rows if not e.translation]
    elif status == "done":
        rows = [e for e in rows if e.translation]
    if text:
        rows = [e for e in rows if text in e.text.lower() or text in e.translation.lower()
                or text in e.speaker.lower()]
    page = rows[offset:offset + limit]
    return {"summary": project_summary(name, proj), "count": len(rows), "offset": offset,
            "entries": [{"id": e.id, "file": e.file, "text": e.text, "translation": e.translation,
                         "speaker": e.speaker, "kind": e.kind} for e in page]}


def api_save_entry(body: dict) -> dict:
    with LOCK:
        path = project_path(body["name"])
        proj = Project.load(path)
        e = next((e for e in proj.entries if e.id == body["id"]), None)
        if e is None:
            raise ValueError("Không tìm thấy dòng này.")
        e.translation = body.get("translation", "")
        proj.save(path)
    return {"ok": True}


def api_translate(body: dict) -> dict:
    name = body["name"]
    path = project_path(name)
    s = load_settings()
    tr = make_translator(s)  # báo lỗi cấu hình ngay, trước khi chạy nền
    job_id = uuid.uuid4().hex[:10]
    job = {"id": job_id, "name": name, "state": "running", "done": 0, "total": 0, "error": "", "cancel": False}
    JOBS[job_id] = job

    def run():
        try:
            proj = Project.load(path)
            ids = set(body.get("ids") or [])
            todo = [e for e in proj.entries
                    if (ids and e.id in ids) or (not ids and (body.get("redo") or not e.translation))]
            if body.get("kind"):
                todo = [e for e in todo if e.kind == body["kind"]]
            if body.get("limit"):
                todo = todo[: int(body["limit"])]
            job["total"] = len(todo)
            step = max(tr.batch_size, 1)
            for i in range(0, len(todo), step):
                if job["cancel"]:
                    job["state"] = "cancelled"
                    return
                chunk = todo[i:i + step]
                res = tr.translate_batch([e.text for e in chunk], [e.speaker for e in chunk])
                with LOCK:
                    # Đọc lại để không ghi đè sửa tay của người dùng trong lúc dịch.
                    fresh = Project.load(path)
                    by_id = {e.id: e for e in fresh.entries}
                    for e, r in zip(chunk, res):
                        if e.id in by_id:
                            by_id[e.id].translation = r
                    fresh.save(path)
                job["done"] += len(chunk)
            job["state"] = "done"
        except Exception as e:  # noqa: BLE001 — hiện lỗi cho người dùng
            job["state"], job["error"] = "error", f"{type(e).__name__}: {e}"

    threading.Thread(target=run, daemon=True).start()
    return {"job": job_id}


def api_job(q: dict) -> dict:
    job = JOBS.get(q["id"][0])
    if not job:
        raise ValueError("Không có tác vụ này.")
    return {k: v for k, v in job.items() if k != "cancel"}


def api_cancel(body: dict) -> dict:
    if body.get("id") in JOBS:
        JOBS[body["id"]]["cancel"] = True
    return {"ok": True}


def api_inject(body: dict) -> dict:
    proj = Project.load(project_path(body["name"]))
    files = extractors.inject(proj, wrap=body.get("wrap") or None, font=body.get("font") or None)
    return {"files": [str(f) for f in files], "mode": extractors.mode(proj.engine)}


def api_remove(body: dict) -> dict:
    files = extractors.remove(Project.load(project_path(body["name"])))
    return {"count": len(files)}


def api_patch(body: dict) -> dict:
    name = body["name"]
    proj = Project.load(project_path(name))
    z = extractors.export_patch(proj, HOME / "patches" / f"{name}_{proj.target_lang}_KenroriGT.zip")
    return {"path": str(z), "folder": str(z.parent)}


def api_open_folder(body: dict) -> dict:
    """Mở thư mục chứa patch trong Explorer/Finder."""
    folder = Path(body["path"])
    if not folder.is_dir() or (HOME / "patches").resolve() not in [folder.resolve(), *folder.resolve().parents]:
        raise ValueError("Chỉ mở được thư mục patch của KenroriGT.")
    if sys.platform == "win32":
        os.startfile(folder)  # noqa: S606
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(folder)])
    return {"ok": True}


def api_delete_project(body: dict) -> dict:
    project_path(body["name"]).unlink(missing_ok=True)
    return {"ok": True}


def api_settings_get(_q) -> dict:
    return public_settings(load_settings())


def api_settings_set(body: dict) -> dict:
    s = load_settings()
    for k in DEFAULT_SETTINGS:
        if k in body and k != "api_key":
            s[k] = body[k]
    if body.get("api_key"):
        s["api_key"] = body["api_key"].strip()
    if body.get("clear_api_key"):
        s["api_key"] = ""
    save_settings(s)
    return public_settings(s)


def api_screen_start(body: dict) -> dict:
    api_screen_stop({})
    s = {**load_settings(), **{k: v for k, v in body.items() if v not in (None, "")}}
    save_settings({k: s[k] for k in DEFAULT_SETTINGS})
    # Bản .exe (PyInstaller) tự gọi lại chính nó; bản cài bằng pip thì chạy qua python -m.
    launcher = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, "-m", "kenrorigt"]
    args = [*launcher, "screen", "--mode", s["screen_mode"],
            "--backend", s["backend"], "--from", s["src"], "--to", s["tgt"]]
    if s["screen_mode"] == "ocr":
        args += ["--ocr", s["ocr"]]
    if s.get("model"):
        args += ["--model", s["model"]]
    if s.get("glossary"):
        gpath = HOME / "glossary.json"
        gpath.write_text(json.dumps(s["glossary"], ensure_ascii=False), encoding="utf-8")
        args += ["--glossary", str(gpath)]
    env = dict(os.environ)
    if s.get("api_key") and not env.get("ANTHROPIC_API_KEY"):
        env["ANTHROPIC_API_KEY"] = s["api_key"]
    log = HOME / "overlay.log"
    HOME.mkdir(parents=True, exist_ok=True)
    log.write_text("", encoding="utf-8")
    env["KENRORIGT_LOG"] = str(log)  # bản .exe không có console: ghi lỗi của cửa sổ dịch vào đây
    SCREEN["proc"] = subprocess.Popen(args, env=env, stdout=open(log, "a", encoding="utf-8"),
                                      stderr=subprocess.STDOUT)
    return {"running": True}


def api_screen_status(_q) -> dict:
    p = SCREEN["proc"]
    running = bool(p and p.poll() is None)
    out = {"running": running}
    if p and not running:
        try:
            out["log"] = (HOME / "overlay.log").read_text(encoding="utf-8")[-1500:]
        except OSError:
            pass
        out["exit_code"] = p.returncode
    return out


def api_screen_stop(_b) -> dict:
    p = SCREEN["proc"]
    if p and p.poll() is None:
        p.terminate()
    return {"running": False}


def api_engines(_q) -> dict:
    return {"engines": [engine_dict(e) for e in engines.ENGINES]}


GET = {"/api/browse": api_browse, "/api/projects": api_projects, "/api/entries": api_entries,
       "/api/job": api_job, "/api/settings": api_settings_get, "/api/screen": api_screen_status,
       "/api/engines": api_engines}
POST = {"/api/scan": api_scan, "/api/extract": api_extract, "/api/entry": api_save_entry,
        "/api/translate": api_translate, "/api/cancel": api_cancel, "/api/inject": api_inject,
        "/api/settings": api_settings_set, "/api/screen/start": api_screen_start,
        "/api/screen/stop": api_screen_stop, "/api/project/delete": api_delete_project,
        "/api/remove": api_remove, "/api/patch": api_patch, "/api/open-folder": api_open_folder}
MIME = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png"}


def make_handler(token: str):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, code: int, body: bytes, ctype: str) -> None:
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code: int, data: dict) -> None:
            self._send(code, json.dumps(data, ensure_ascii=False).encode(), "application/json; charset=utf-8")

        def _api(self, table: dict, arg) -> None:
            if self.headers.get("X-Token") != token:
                return self._json(403, {"error": "Phiên không hợp lệ. Mở lại giao diện bằng lệnh kenrorigt ui."})
            fn = table.get(urlparse(self.path).path)
            if not fn:
                return self._json(404, {"error": "Không có API này."})
            try:
                self._json(200, fn(arg()))
            except (ValueError, KeyError, FileNotFoundError, NotADirectoryError, ConnectionError) as e:
                msg = str(e) if not isinstance(e, KeyError) else f"Thiếu hoặc sai: {e}"
                self._json(400, {"error": msg})
            except Exception as e:  # noqa: BLE001
                traceback.print_exc()
                self._json(500, {"error": f"{type(e).__name__}: {e}"})

        def do_GET(self):
            u = urlparse(self.path)
            if u.path.startswith("/api/"):
                return self._api(GET, lambda: parse_qs(u.query))
            rel = "index.html" if u.path in ("/", "") else u.path.lstrip("/")
            f = (STATIC / rel).resolve()
            if STATIC.resolve() not in f.parents or not f.is_file():
                return self._send(404, b"not found", "text/plain")
            body = f.read_bytes()
            if f.name == "index.html":
                body = body.replace(b"__TOKEN__", token.encode())
            self._send(200, body, MIME.get(f.suffix, "application/octet-stream"))

        def do_POST(self):
            n = int(self.headers.get("Content-Length") or 0)

            def body():
                return json.loads(self.rfile.read(n) or b"{}")

            self._api(POST, body)

    return Handler


def serve(port: int = 0, open_window: bool = True) -> None:
    token = secrets.token_urlsafe(16)
    httpd = ThreadingHTTPServer(("127.0.0.1", port), make_handler(token))
    url = f"http://127.0.0.1:{httpd.server_address[1]}/"
    print(f"KenroriGT đang chạy tại {url}  (Ctrl+C để thoát)")
    try:
        if open_window and _open_app_window(httpd, url):
            return
        if open_window:
            import webbrowser

            webbrowser.open(url)
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
    finally:
        api_screen_stop({})


def _open_app_window(httpd, url: str) -> bool:
    """Mở cửa sổ ứng dụng riêng bằng pywebview. Trả về False nếu không được (dùng trình duyệt thay thế)."""
    try:
        import webview  # pywebview; trên Windows dùng WebView2 có sẵn trong Windows 10/11
    except ImportError:
        return False
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        webview.create_window("KenroriGT – Kenrori Game Translation", url,
                              width=1240, height=820, min_size=(900, 600))
        webview.start()
        return True
    except Exception:  # noqa: BLE001 — thiếu WebView2/.NET: quay về trình duyệt
        traceback.print_exc()
        import webbrowser

        webbrowser.open(url)
        # Máy chủ đã chạy ở luồng nền; giữ tiến trình sống cho tới khi người dùng tắt.
        threading.Event().wait()
        return True
