"""Giao diện web chạy trên máy: `kenrori-localize ui`.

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
import time
import traceback
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import requests

from .. import engines, extractors, structure, translators
from ..project import Entry, Project

STATIC = Path(__file__).parent / "static"
HOME = Path(os.environ.get("KENRORIGT_HOME", Path.home() / ".kenrorigt"))
PROJECTS = HOME / "projects"
SETTINGS = HOME / "settings.json"

DEFAULT_SETTINGS = {
    "backend": "claude", "effort": "medium", "src": "ja", "tgt": "vi",
    "style": "", "glossary": {}, "screen_mode": "clipboard", "ocr": "winocr",
    "models": {},      # dịch vụ -> model đã chọn
    "base_urls": {},   # dịch vụ -> địa chỉ API (Ollama, LM Studio, dịch vụ khác)
    "api_keys": {},    # dịch vụ -> API key (chỉ lưu trên máy, không bao giờ gửi ra giao diện)
    "bridge_port": 5317,   # cổng nhận chữ từ XUnity.AutoTranslator khi chơi game Unity
    "bridge_secret": "",
}
SECRET = "api_keys"
TEST_TEXT = "おはようございます。今日もいい天気ですね。"
JOBS: dict[str, dict] = {}
SCREEN: dict[str, subprocess.Popen | None] = {"proc": None}
LOCK = threading.Lock()


# ---------------- tiện ích ----------------
def load_settings() -> dict:
    try:
        raw = json.loads(SETTINGS.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raw = {}
    out = {**DEFAULT_SETTINGS, **{k: v for k, v in raw.items() if k in DEFAULT_SETTINGS}}
    for k in ("models", "base_urls", "api_keys"):
        out[k] = dict(out.get(k) or {})
    # Bản 0.1 chỉ có Claude: chuyển "model"/"api_key" cũ sang mục của Claude.
    if raw.get("model") and "claude" not in out["models"] and raw.get("backend", "claude") == "claude":
        out["models"]["claude"] = raw["model"]
    if raw.get("api_key") and "claude" not in out["api_keys"]:
        out["api_keys"]["claude"] = raw["api_key"]
    if out["backend"] not in translators.PROVIDERS:
        out["backend"] = translators.ALIASES.get(out["backend"], "claude")
    return out


def save_settings(s: dict) -> None:
    HOME.mkdir(parents=True, exist_ok=True)
    SETTINGS.write_text(json.dumps({k: s[k] for k in DEFAULT_SETTINGS if k in s}, ensure_ascii=False, indent=1),
                        encoding="utf-8")


def key_status(s: dict, pid: str) -> str:
    """'saved' (đã lưu trong app), 'env' (lấy từ biến môi trường), 'none' (chưa có), 'free' (không cần key)."""
    p = translators.PROVIDERS[pid]
    if s["api_keys"].get(pid):
        return "saved"
    if translators.env_key(p):
        return "env"
    return "none" if p.needs_key else "free"


def public_settings(s: dict) -> dict:
    out = {k: v for k, v in s.items() if k not in (SECRET, "bridge_secret")}
    out["keys"] = {pid: key_status(s, pid) for pid in translators.PROVIDERS}
    cur = s["backend"]
    out["model"] = s["models"].get(cur) or translators.PROVIDERS[cur].default_model
    out["has_api_key"] = out["keys"][cur] != "none"
    return out


def slug(name: str) -> str:
    s = re.sub(r"[^\w.-]+", "-", name, flags=re.UNICODE).strip("-.")
    return s[:60] or "game"


def project_path(name: str) -> Path:
    if not re.fullmatch(r"[\w.-]+", name, flags=re.UNICODE) or ".." in name:
        raise ValueError("Tên dự án không hợp lệ")
    return PROJECTS / f"{name}.json"


def translator_opts(s: dict, pid: str | None = None) -> dict:
    pid = pid or s["backend"]
    return dict(model=s["models"].get(pid, ""), api_key=s["api_keys"].get(pid, ""),
                base_url=s["base_urls"].get(pid, ""), effort=s.get("effort") or "medium")


def make_translator(s: dict, pid: str | None = None, use_cache: bool = True,
                    cache_scope: str = "") -> translators.Translator:
    pid = pid or s["backend"]
    return translators.make(pid, s["src"], s["tgt"], use_cache=use_cache, style=s.get("style", ""),
                            glossary=dict(s.get("glossary") or {}), cache_scope=cache_scope, **translator_opts(s, pid))


# ---------------- các thao tác ----------------
def api_scan(body: dict) -> dict:
    target = (body.get("target") or "").strip().strip('"')
    if not target:
        raise ValueError("Nhập tên game hoặc đường dẫn thư mục game.")
    p = Path(target).expanduser()
    if p.is_dir():
        dets = engines.detect(p, top=5)
        st = structure.stats(p)
        return {
            "kind": "folder", "path": str(p.resolve()), "name": p.resolve().name,
            "detections": [engine_dict(d.engine) | {"score": d.score, "confidence": d.confidence,
                                                    "evidence": d.evidence, "subdir": d.subdir} for d in dets],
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


def default_project_options(s: dict) -> dict:
    # API key và endpoint luôn ở cài đặt toàn cục, không ghi vào file dự án.
    return {"style": str(s.get("style") or ""), "glossary": dict(s.get("glossary") or {}),
            "backend": "", "model": ""}


def project_options(proj: Project, s: dict) -> dict:
    if proj.translation_settings is None:
        return default_project_options(s)
    return {"style": "", "glossary": {}, "backend": "", "model": "", **proj.translation_settings}


def project_translator(proj: Project, name: str) -> translators.Translator:
    s = load_settings()
    options = project_options(proj, s)
    pid = options["backend"] or s["backend"]
    s = {**s, "src": proj.source_lang, "tgt": proj.target_lang,
         "style": options["style"], "glossary": options["glossary"],
         "models": dict(s["models"])}
    if options["model"]:
        s["models"][pid] = options["model"]
    return make_translator(s, pid, cache_scope=proj.project_id)


def find_project(root: Path, engine: str, label: str, src: str, tgt: str) -> tuple[str, Project | None]:
    # Tên file cũ vẫn mở được, nhưng tên thư mục giống nhau không phải cùng một game.
    for p in sorted(PROJECTS.glob("*.json")):
        try:
            old = Project.load(p)
            if old.matches(root, engine, src, tgt):
                return p.stem, old
        except (OSError, ValueError, TypeError, KeyError):
            # Không ghi đè cả file hỏng/không đọc được.
            continue
    name = slug(label)
    if project_path(name).exists():
        while True:
            candidate = f"{name[:47]}-{uuid.uuid4().hex[:12]}"
            if not project_path(candidate).exists():
                name = candidate
                break
    return name, None


def ensure_project_idle(name: str) -> None:
    if any(j["name"] == name and j["state"] == "running" for j in JOBS.values()):
        raise ValueError("Dự án đang dịch; hãy dừng hoặc đợi tác vụ hoàn thành.")
    if BRIDGE.get("project") == name:
        raise ValueError("Dự án đang ghi chữ Unity; hãy dừng ghi chữ trước.")


def api_extract(body: dict) -> dict:
    root = Path(body["path"])
    if not root.is_dir():
        raise ValueError(f"Không tìm thấy thư mục {root}.")
    eng = body.get("engine")
    if eng:
        extractors.get(eng)  # báo lỗi rõ nếu engine này chưa trích xuất được
        d = engines.detect_engine(root, eng)
    else:
        dets = [d for d in engines.detect(root, top=10) if d.engine.extractor]
        if not dets:
            raise ValueError("Không nhận ra engine nào Kenrori Localize trích xuất được. Hãy tự chọn engine.")
        d = dets[0]
        eng = d.engine.id
    game_root = (Path(d.root) if d else root).resolve()
    s = load_settings()
    PROJECTS.mkdir(parents=True, exist_ok=True)
    with LOCK:
        src, tgt = s["src"], s["tgt"]
        name, old = find_project(game_root, eng, root.name, src, tgt)
        ensure_project_idle(name)
        proj = extractors.extract(eng, game_root, src=src, tgt=tgt)
        if old:
            proj.inherit(old)
        proj.translation_settings = project_options(old, s) if old else default_project_options(s)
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
    return {"name": name, "project_id": proj.project_id, "review": len(proj.history),
            "engine": proj.engine, "root": proj.root, "done": done, "total": total, "mode": mode,
            "kinds": kinds, "src": proj.source_lang, "tgt": proj.target_lang,
            "translation_settings": project_options(proj, load_settings())}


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
                         "speaker": e.speaker, "kind": e.kind, "signature": proj.signature(e)} for e in page]}


def api_save_entry(body: dict) -> dict:
    with LOCK:
        path = project_path(body["name"])
        proj = Project.load(path)
        e = next((e for e in proj.entries if e.id == body["id"]), None)
        if e is None:
            raise ValueError("Không tìm thấy dòng này.")
        if body.get("signature", proj.signature(e)) != proj.signature(e):
            raise ValueError("Câu đã thay đổi. Hãy mở lại dự án.")
        e.translation = body.get("translation", "")
        proj.save(path)
    return {"ok": True}


def api_project_settings(body: dict) -> dict:
    name = body["name"]
    with LOCK:
        ensure_project_idle(name)
        path = project_path(name)
        proj = Project.load(path)
        options = project_options(proj, load_settings())
        for k in ("style", "model", "backend"):
            if k in body:
                if not isinstance(body[k], str):
                    raise ValueError(f"{k} phải là chuỗi.")
                options[k] = body[k].strip()
        if options["backend"]:
            options["backend"] = translators.get_provider(options["backend"]).id
        if "glossary" in body:
            glossary = body["glossary"]
            if not isinstance(glossary, dict) or not all(isinstance(k, str) and isinstance(v, str)
                                                         for k, v in glossary.items()):
                raise ValueError("Từ điển phải là JSON gồm các cặp chuỗi.")
            options["glossary"] = glossary
        proj.translation_settings = options
        proj.save(path)
    return project_summary(name, proj)


def api_translate(body: dict) -> dict:
    name = body["name"]
    path = project_path(name)
    with LOCK:
        ensure_project_idle(name)
        proj = Project.load(path)
        if proj.translation_settings is None:
            proj.translation_settings = default_project_options(load_settings())
            proj.save(path)
        tr = project_translator(proj, name)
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
                        current = by_id.get(e.id)
                        if (current is not None and fresh.signature(current) == proj.signature(e)
                                and current.translation == e.translation):
                            current.translation = r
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
    z = extractors.export_patch(proj, HOME / "patches" / f"{name}_{proj.target_lang}_kenrori-localize.zip")
    return {"path": str(z), "folder": str(z.parent)}


def api_open_folder(body: dict) -> dict:
    """Mở thư mục chứa patch trong Explorer/Finder."""
    folder = Path(body["path"])
    if not folder.is_dir() or (HOME / "patches").resolve() not in [folder.resolve(), *folder.resolve().parents]:
        raise ValueError("Chỉ mở được thư mục patch của Kenrori Localize.")
    if sys.platform == "win32":
        os.startfile(folder)  # noqa: S606
    else:
        subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(folder)])
    return {"ok": True}


def api_delete_project(body: dict) -> dict:
    with LOCK:
        ensure_project_idle(body["name"])
        project_path(body["name"]).unlink(missing_ok=True)
    return {"ok": True}


def api_settings_get(_q) -> dict:
    return public_settings(load_settings())


def api_settings_set(body: dict) -> dict:
    s = load_settings()
    for k in ("backend", "effort", "src", "tgt", "style", "glossary", "screen_mode", "ocr"):
        if k in body:
            s[k] = body[k]
    s["backend"] = translators.get_provider(s["backend"]).id
    pid = s["backend"]
    # model / địa chỉ / key gửi lên áp dụng cho dịch vụ đang chọn (hoặc "provider" nếu có).
    target = translators.get_provider(body.get("provider") or pid).id
    if "model" in body:
        s["models"][target] = str(body["model"]).strip()
    if "base_url" in body:
        s["base_urls"][target] = str(body["base_url"]).strip()
    if body.get("api_key"):
        s["api_keys"][target] = str(body["api_key"]).strip()
    if body.get("clear_api_key"):
        s["api_keys"].pop(target, None)
    save_settings(s)
    return public_settings(s)


def api_providers(_q) -> dict:
    groups = [("ai", "AI hiểu ngữ cảnh"), ("mt", "Máy dịch"), ("local", "Chạy trên máy")]
    rows = [{"id": p.id, "name": p.name, "group": p.group, "blurb": p.blurb, "default_model": p.default_model,
             "base_url": p.base_url, "key_url": p.key_url, "key_env": list(p.key_env), "needs_key": p.needs_key,
             "vision": p.vision, "custom_url": p.custom_url, "has_models": p.kind in ("claude", "openai", "gemini"),
             "examples": list(p.examples)} for p in translators.PROVIDERS.values()]
    return {"groups": [{"id": g, "name": n} for g, n in groups], "providers": rows}


def api_models(body: dict) -> dict:
    s = load_settings()
    pid = translators.get_provider(body.get("provider") or s["backend"]).id
    if body.get("base_url") is not None:
        s["base_urls"][pid] = body["base_url"]
    tr = make_translator(s, pid, use_cache=False)
    if not hasattr(tr, "list_models"):
        return {"models": []}
    try:
        return {"models": tr.list_models()}
    except requests.RequestException as e:
        raise ConnectionError(f"Không kết nối được tới {translators.PROVIDERS[pid].name}: {e}") from e


def api_test(body: dict) -> dict:
    """Dịch thử một câu để kiểm tra key/model, không dùng cache."""
    s = load_settings()
    pid = translators.get_provider(body.get("provider") or s["backend"]).id
    tr = make_translator(s, pid, use_cache=False)
    text = body.get("text") or TEST_TEXT
    t0 = time.time()
    try:
        out = tr.translate(text)
    except requests.RequestException as e:
        raise ConnectionError(f"Không kết nối được tới {translators.PROVIDERS[pid].name}: {e}") from e
    except translators.TranslateError:
        raise
    except Exception as e:  # noqa: BLE001  (lỗi từ SDK của Anthropic: key sai, hết hạn mức…)
        raise translators.TranslateError(f"{translators.PROVIDERS[pid].name}: {type(e).__name__}: {e}") from e
    return {"text": text, "translation": out, "seconds": round(time.time() - t0, 1),
            "model": getattr(tr, "model", "")}


def api_screen_start(body: dict) -> dict:
    api_screen_stop({})
    s = load_settings()
    for k in ("screen_mode", "ocr", "src", "tgt"):
        if body.get(k):
            s[k] = body[k]
    save_settings(s)
    pid = s["backend"]
    if s["screen_mode"] == "ocr" and s["ocr"] in ("ai", "claude") and not translators.PROVIDERS[pid].vision:
        raise ValueError(f"{translators.PROVIDERS[pid].name} không đọc được ảnh. Chọn OCR khác hoặc đổi sang "
                         "dịch vụ AI có đọc ảnh (Claude, ChatGPT, Gemini, Grok, OpenRouter).")
    # Bản .exe (PyInstaller) tự gọi lại chính nó; bản cài bằng pip thì chạy qua python -m.
    launcher = [sys.executable] if getattr(sys, "frozen", False) else [sys.executable, "-m", "kenrorigt"]
    args = [*launcher, "screen", "--mode", s["screen_mode"], "--backend", pid, "--from", s["src"], "--to", s["tgt"],
            "--effort", "low"]
    if s["screen_mode"] == "ocr":
        args += ["--ocr", s["ocr"]]
    opts = translator_opts(s, pid)
    if opts["model"]:
        args += ["--model", opts["model"]]
    if opts["base_url"]:
        args += ["--base-url", opts["base_url"]]
    if s.get("glossary"):
        gpath = HOME / "glossary.json"
        gpath.write_text(json.dumps(s["glossary"], ensure_ascii=False), encoding="utf-8")
        args += ["--glossary", str(gpath)]
    env = dict(os.environ)
    # Key truyền qua biến môi trường của tiến trình con, không bao giờ nằm trên dòng lệnh.
    p = translators.PROVIDERS[pid]
    if opts["api_key"] and p.key_env:
        env[p.key_env[0]] = opts["api_key"]
    log = HOME / "overlay.log"
    HOME.mkdir(parents=True, exist_ok=True)
    log.write_text("", encoding="utf-8")
    env["KENRORIGT_LOG"] = str(log)  # bản .exe không có console: ghi lỗi của cửa sổ dịch vào đây
    SCREEN["proc"] = subprocess.Popen(args, env=env, stdout=open(log, "a", encoding="utf-8"),
                                      stderr=subprocess.STDOUT)
    return {"running": True}


# ---------------- Unity: plugin XUnity.AutoTranslator + cầu nối dịch khi chơi ----------------
BRIDGE: dict = {"httpd": None, "project": None, "count": 0, "last": "", "error": "", "tr": None}


def unity_root(name: str) -> tuple[Project, Path]:
    proj = Project.load(project_path(name))
    if proj.engine != "unity":
        raise ValueError("Dự án này không phải game Unity.")
    return proj, Path(proj.root)


def bridge_url(s: dict) -> str:
    return f"http://127.0.0.1:{s['bridge_port']}/xunity/{s['bridge_secret']}"


def bridge_settings() -> dict:
    s = load_settings()
    # URL của game trước không được gửi câu vào game đang mở.
    s["bridge_secret"] = secrets.token_urlsafe(24)
    save_settings(s)
    return s


def bridge_translate(text: str, name: str, tr, secret: str) -> str:
    """XUnity gửi một câu đang hiện trong game: dịch (hoặc dùng bản đã sửa) và ghi vào dự án."""
    from ..extractors import unity

    path = project_path(name)
    with LOCK:
        if BRIDGE.get("secret") != secret or BRIDGE["project"] != name:
            raise ValueError("Phiên Unity đã kết thúc.")
        proj = Project.load(path)
        hit = next((e for e in proj.entries if e.text == text), None)
    if hit is not None and hit.translation:
        return hit.translation
    out = getattr(tr, "translate_live", tr.translate)(text)
    with LOCK:
        if BRIDGE.get("secret") != secret or BRIDGE["project"] != name:
            raise ValueError("Phiên Unity đã kết thúc.")
        proj = Project.load(path)
        e = next((e for e in proj.entries if e.text == text), None)
        if e is None:
            proj.entries.append(Entry(id=unity.entry_id(text), file="(khi chơi)", text=text, translation=out,
                                      kind=unity._kind(text)))
        elif not e.translation:
            e.translation = out
        proj.save(path)
    BRIDGE["count"] += 1
    BRIDGE["last"] = text
    return out


def make_bridge_handler(secret: str, name: str, tr):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            u = urlparse(self.path)
            if (u.path.rstrip("/") != f"/xunity/{secret}" or BRIDGE.get("secret") != secret
                    or BRIDGE["project"] != name):
                self.send_response(404)
                self.end_headers()
                return
            text = (parse_qs(u.query).get("text") or [""])[0]
            try:
                out = bridge_translate(text, name, tr, secret) if text.strip() else text
                code = 200
                BRIDGE["error"] = ""
            except Exception as e:  # noqa: BLE001 — báo lỗi để XUnity không lưu bản dịch hỏng
                out, code = f"{type(e).__name__}: {e}", 500
                BRIDGE["error"] = out
            data = out.encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    return H


def stop_bridge() -> None:
    with LOCK:
        httpd = BRIDGE["httpd"]
        BRIDGE.update(httpd=None, project=None, tr=None, secret=None)
    if httpd:
        httpd.shutdown()
        httpd.server_close()


def api_unity_status(q: dict) -> dict:
    from ..extractors import unity

    name = q["name"][0]
    proj, root = unity_root(name)
    on = BRIDGE["project"] == name and BRIDGE["httpd"] is not None
    return {**unity.plugin_status(root), "bridge": on, "count": BRIDGE["count"] if on else 0,
            "last": BRIDGE["last"] if on else "", "error": BRIDGE["error"] if on else "",
            "total": len(proj.entries), "provider": translators.PROVIDERS[project_options(proj, load_settings())["backend"] or load_settings()["backend"]].name}


def api_unity_install(body: dict) -> dict:
    from ..extractors import unity

    _, root = unity_root(body["name"])
    try:
        zips = unity.download_plugin(root, HOME / "downloads")
    except requests.RequestException as e:
        raise ConnectionError(f"Không tải được plugin từ GitHub: {e}") from e
    files = unity.install_plugin(root, zips)
    return {"files": len(files), "zips": [z.name for z in zips], **unity.plugin_status(root)}


def api_unity_bridge(body: dict) -> dict:
    from ..extractors import unity

    name = body["name"]
    proj, root = unity_root(name)
    if not body.get("on"):
        if BRIDGE["project"] == name:
            stop_bridge()
        unity.configure(root, proj.source_lang, proj.target_lang)  # tắt dịch qua Kenrori Localize
        return {"bridge": False}
    stop_bridge()
    with LOCK:
        ensure_project_idle(name)
    s = bridge_settings()
    tr = project_translator(proj, name)  # cấu hình và cache riêng cho game
    try:
        httpd = ThreadingHTTPServer(("127.0.0.1", int(s["bridge_port"])), make_bridge_handler(s["bridge_secret"], name, tr))
    except OSError as e:
        raise ValueError(f"Cổng {s['bridge_port']} đang bận ({e.strerror}). Đóng chương trình đang dùng cổng này "
                         "hoặc đổi bridge_port trong settings.json.") from e
    with LOCK:
        BRIDGE.update(httpd=httpd, project=name, count=0, last="", error="", tr=tr, secret=s["bridge_secret"])
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    unity.configure(root, proj.source_lang, proj.target_lang, endpoint="CustomTranslate", url=bridge_url(s))
    return {"bridge": True, "url": f"http://127.0.0.1:{s['bridge_port']}/xunity/…"}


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
       "/api/engines": api_engines, "/api/providers": api_providers, "/api/unity": api_unity_status}
POST = {"/api/scan": api_scan, "/api/extract": api_extract, "/api/entry": api_save_entry,
        "/api/translate": api_translate, "/api/cancel": api_cancel, "/api/inject": api_inject,
        "/api/settings": api_settings_set, "/api/project/settings": api_project_settings,
        "/api/screen/start": api_screen_start,
        "/api/screen/stop": api_screen_stop, "/api/project/delete": api_delete_project,
        "/api/remove": api_remove, "/api/patch": api_patch, "/api/open-folder": api_open_folder,
        "/api/models": api_models, "/api/test": api_test,
        "/api/unity/install": api_unity_install, "/api/unity/bridge": api_unity_bridge}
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
                return self._json(403, {"error": "Phiên không hợp lệ. Mở lại giao diện bằng lệnh kenrori-localize ui."})
            fn = table.get(urlparse(self.path).path)
            if not fn:
                return self._json(404, {"error": "Không có API này."})
            try:
                self._json(200, fn(arg()))
            except (ValueError, KeyError, FileNotFoundError, NotADirectoryError, ConnectionError,
                    translators.TranslateError, ImportError) as e:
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
    print(f"Kenrori Localize đang chạy tại {url}  (Ctrl+C để thoát)")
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
        stop_bridge()


def _open_app_window(httpd, url: str) -> bool:
    """Mở cửa sổ ứng dụng riêng bằng pywebview. Trả về False nếu không được (dùng trình duyệt thay thế)."""
    try:
        import webview  # pywebview; trên Windows dùng WebView2 có sẵn trong Windows 10/11
    except ImportError:
        return False
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    try:
        webview.create_window("Kenrori Localize", url,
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
