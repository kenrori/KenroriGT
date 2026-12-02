"""RPG Maker MV / MZ: dữ liệu nằm trong data/*.json (hoặc www/data/*.json).

Lời thoại: event command 401 (dòng hội thoại, gom các dòng liền nhau thành một câu),
405 (chữ cuộn), 102 (lựa chọn), 101 (tên người nói ở MZ). Thêm tên/mô tả trong database.
"""
from __future__ import annotations

import json
import shutil
import textwrap
from pathlib import Path

from ..project import Entry, Project

DB_FIELDS = {
    "Actors.json": ["name", "nickname", "profile"],
    "Classes.json": ["name"],
    "Items.json": ["name", "description"],
    "Weapons.json": ["name", "description"],
    "Armors.json": ["name", "description"],
    "Skills.json": ["name", "description", "message1", "message2"],
    "States.json": ["name", "message1", "message2", "message3", "message4"],
    "Enemies.json": ["name"],
    "Troops.json": ["name"],
}


def data_dir(root: Path) -> Path:
    for cand in (root / "www" / "data", root / "data"):
        if (cand / "System.json").is_file():
            return cand
    raise FileNotFoundError("Không thấy data/System.json — đây có phải game RPG Maker MV/MZ?")


def _set(obj, loc, value):
    for k in loc[:-1]:
        obj = obj[k]
    obj[loc[-1]] = value


def _add(proj, file, loc, text, kind, speaker=""):
    if isinstance(text, str) and text.strip():
        proj.entries.append(Entry(
            id=f"{file}:{'/'.join(map(str, loc[0]))}", file=file, text=text,
            speaker=speaker, kind=kind, loc=loc,
        ))


def _walk_commands(proj, file, cmds, base):
    i, speaker = 0, ""
    while i < len(cmds):
        c = cmds[i]
        code, params = c.get("code"), c.get("parameters", [])
        if code == 101:
            # MZ: parameters[4] là tên hiển thị trong khung thoại.
            speaker = params[4] if len(params) > 4 and isinstance(params[4], str) else ""
            if speaker:
                _add(proj, file, [base + [i, "parameters", 4]], speaker, "name")
        elif code in (401, 405):
            # Gom các dòng liền nhau cùng mã thành một câu để dịch có ngữ cảnh.
            locs, lines = [], []
            while i < len(cmds) and cmds[i].get("code") == code:
                locs.append(base + [i, "parameters", 0])
                lines.append(cmds[i]["parameters"][0])
                i += 1
            _add(proj, file, locs, "\n".join(lines), "dialogue", speaker)
            continue
        elif code == 102:
            for j, choice in enumerate(params[0] if params else []):
                _add(proj, file, [base + [i, "parameters", 0, j]], choice, "choice")
        elif code == 402 and len(params) > 1:
            _add(proj, file, [base + [i, "parameters", 1]], params[1], "choice")
        elif code in (320, 324, 325) and len(params) > 1:  # đổi tên / biệt danh / tiểu sử
            _add(proj, file, [base + [i, "parameters", 1]], params[1], "name")
        i += 1


def extract(root: str | Path) -> Project:
    root = Path(root)
    ddir = data_dir(root)
    engine = "rpgmaker_mz" if (root / "js" / "rmmz_core.js").exists() else "rpgmaker_mv"
    proj = Project(engine=engine, root=str(root.resolve()))
    for path in sorted(ddir.glob("*.json")):
        rel = path.relative_to(root).as_posix()
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        name = path.name
        if name.startswith("Map") and name != "MapInfos.json" and isinstance(data, dict):
            _add(proj, rel, [["displayName"]], data.get("displayName"), "name")
            for ei, ev in enumerate(data.get("events") or []):
                for pi, page in enumerate((ev or {}).get("pages", [])):
                    _walk_commands(proj, rel, page.get("list", []), ["events", ei, "pages", pi, "list"])
        elif name == "CommonEvents.json":
            for ci, ce in enumerate(data):
                if ce:
                    _walk_commands(proj, rel, ce.get("list", []), [ci, "list"])
        elif name in DB_FIELDS:
            for k, item in enumerate(data):
                if not item:
                    continue
                for fld in DB_FIELDS[name]:
                    _add(proj, rel, [[k, fld]], item.get(fld), "db")
                if name == "Troops.json":
                    for pi, page in enumerate(item.get("pages", [])):
                        _walk_commands(proj, rel, page.get("list", []), [k, "pages", pi, "list"])
        elif name == "System.json":
            _add(proj, rel, [["gameTitle"]], data.get("gameTitle"), "ui")
            for key in ("elements", "skillTypes", "weaponTypes", "armorTypes", "equipTypes"):
                for k, v in enumerate(data.get(key) or []):
                    _add(proj, rel, [[key, k]], v, "ui")
            terms = data.get("terms", {})
            for key in ("basic", "commands", "params"):
                for k, v in enumerate(terms.get(key) or []):
                    _add(proj, rel, [["terms", key, k]], v, "ui")
            for k, v in (terms.get("messages") or {}).items():
                _add(proj, rel, [["terms", "messages", k]], v, "ui")
    return proj


def _fit_lines(text: str, slots: int, wrap: int | None) -> list[str]:
    lines = text.split("\n")
    if wrap:
        lines = [w for ln in lines for w in (textwrap.wrap(ln, wrap) or [""])]
    if len(lines) > slots:
        # Không đủ dòng: dồn phần dư vào dòng cuối (không chèn thêm command để giữ chỉ số).
        lines = lines[: slots - 1] + [" ".join(lines[slots - 1:])]
    return lines + [""] * (slots - len(lines))


def inject(proj: Project, wrap: int | None = None, backup: bool = True) -> list[Path]:
    root = Path(proj.root)
    by_file: dict[str, list[Entry]] = {}
    for e in proj.entries:
        if e.translation:
            by_file.setdefault(e.file, []).append(e)
    written = []
    for rel, entries in by_file.items():
        path = root / rel
        bak = path.with_suffix(path.suffix + ".bak")
        if backup and not bak.exists():
            shutil.copy2(path, bak)
        # Luôn dịch từ bản gốc (.bak) để chạy inject nhiều lần không bị lẫn.
        src = bak if bak.exists() else path
        data = json.loads(src.read_text(encoding="utf-8-sig"))
        for e in entries:
            if len(e.loc) == 1:
                _set(data, e.loc[0], e.translation)
            else:
                for loc, line in zip(e.loc, _fit_lines(e.translation, len(e.loc), wrap)):
                    _set(data, loc, line)
        path.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        written.append(path)
    return written
