"""RPG Maker MV / MZ: dữ liệu nằm trong data/*.json (hoặc www/data/*.json).

Lời thoại: event command 401 (dòng hội thoại, gom các dòng liền nhau thành một câu),
405 (chữ cuộn), 102 (lựa chọn), 101 (tên người nói ở MZ). Thêm tên/mô tả trong database.
"""
from __future__ import annotations

import json
import re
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
    root = Path(root)
    for cand in (root / "www" / "data", root / "data"):
        if (cand / "System.json").is_file():
            return cand
    # Game nằm trong thư mục con (vd. data/www/data/System.json): tìm System.json cạnh thư mục js/.
    for depth in range(1, 5):
        for sysjson in sorted(root.glob("/".join(["*"] * depth) + "/System.json")):
            if (sysjson.parent.parent / "js").is_dir():
                return sysjson.parent
    raise FileNotFoundError("Không thấy data/System.json — đây có phải game RPG Maker MV/MZ? "
                            "Nếu thư mục www/ hoặc data/ bị mã hoá/đóng gói (package.nw, Enigma), cần giải nén trước.")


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


# Bản dịch KHÔNG ghi đè data/ gốc: các file đã dịch nằm ở data_<lang>/ cạnh data/, và plugin
# KenroriGT_<lang>.js chuyển hướng game đọc file từ đó. Tắt/xoá plugin là về bản gốc.
MODE = "patch"
PLUGIN_TEMPLATE = """//=============================================================================
// {name}.js
// Bản dịch ({lang}) tạo bởi KenroriGT (Kenrori Game Translation).
// Tắt plugin này trong plugins.js (hoặc dùng "Gỡ bản dịch") để chơi bản gốc.
//=============================================================================
/*:
 * @target MZ
 * @plugindesc Bản dịch {lang} tạo bởi KenroriGT. Tắt plugin để chơi bản gốc.
 * @author KenroriGT
 */
(function () {{
  "use strict";
  var FILES = {files};
  var _load = DataManager.loadDataFile;
  DataManager.loadDataFile = function (name, src) {{
    if (FILES[src]) {{
      return _load.call(this, name, "../{folder}/" + src);
    }}
    return _load.call(this, name, src);
  }};
}})();
"""


def _paths(proj: Project) -> dict:
    root = Path(proj.root)
    ddir = data_dir(root)
    lang = re.sub(r"[^\w-]", "", proj.target_lang) or "tl"
    name = f"KenroriGT_{lang}"
    return {
        "root": root, "data": ddir, "out": ddir.parent / f"{ddir.name}_{lang}",
        "plugins_js": ddir.parent / "js" / "plugins.js",
        "plugin": ddir.parent / "js" / "plugins" / f"{name}.js", "name": name, "lang": lang,
    }


def _read_plugins(path: Path) -> tuple[str, list]:
    text = path.read_text(encoding="utf-8-sig")
    m = re.search(r"\$plugins\s*=\s*(\[.*\])\s*;?\s*$", text, re.S)
    if not m:
        raise ValueError(f"Không đọc được danh sách plugin trong {path}")
    return text[: m.start(1)], json.loads(m.group(1))


def _write_plugins(path: Path, head: str, plugins: list) -> None:
    body = "[\n" + ",\n".join(json.dumps(p, ensure_ascii=False) for p in plugins) + "\n];\n"
    path.write_text(head + body, encoding="utf-8")


def _set_plugin(paths: dict, enabled: bool) -> None:
    pj = paths["plugins_js"]
    if not pj.exists():
        if not enabled:
            return
        pj.parent.mkdir(parents=True, exist_ok=True)
        pj.write_text("// Generated by RPG Maker.\n// Do not edit this file directly.\nvar $plugins =\n[];\n", encoding="utf-8")
    head, plugins = _read_plugins(pj)
    plugins = [p for p in plugins if p.get("name") != paths["name"]]
    if enabled:
        # Đặt cuối danh sách để chạy sau các plugin khác.
        plugins.append({"name": paths["name"], "status": True,
                        "description": "Bản dịch tạo bởi KenroriGT", "parameters": {}})
    _write_plugins(pj, head, plugins)


def inject(proj: Project, wrap: int | None = None) -> list[Path]:
    """Ghi bản dịch thành patch: data_<lang>/*.json + plugin chuyển hướng. data/ gốc không đổi."""
    paths = _paths(proj)
    root, ddir, out = paths["root"], paths["data"], paths["out"]
    by_file: dict[str, list[Entry]] = {}
    for e in proj.entries:
        if e.translation:
            by_file.setdefault(e.file, []).append(e)
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    written = []
    for rel, entries in by_file.items():
        src = root / rel
        # Bản cũ (trước khi KenroriGT chuyển sang dạng patch) có thể đã ghi đè: lấy lại gốc từ .bak.
        bak = src.with_suffix(src.suffix + ".bak")
        data = json.loads((bak if bak.exists() else src).read_text(encoding="utf-8-sig"))
        for e in entries:
            if len(e.loc) == 1:
                _set(data, e.loc[0], e.translation)
            else:
                for loc, line in zip(e.loc, _fit_lines(e.translation, len(e.loc), wrap)):
                    _set(data, loc, line)
        dst = out / src.name
        dst.write_text(json.dumps(data, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
        written.append(dst)
    files = {p.name: 1 for p in written}
    paths["plugin"].parent.mkdir(parents=True, exist_ok=True)
    paths["plugin"].write_text(PLUGIN_TEMPLATE.format(
        name=paths["name"], lang=paths["lang"], folder=out.name,
        files=json.dumps(files, ensure_ascii=False)), encoding="utf-8")
    _set_plugin(paths, True)
    return written + [paths["plugin"], paths["plugins_js"]]


def remove(proj: Project) -> list[Path]:
    """Gỡ patch: xoá data_<lang>/, plugin và dòng đăng ký plugin. Khôi phục file bị ghi đè bởi bản cũ."""
    paths = _paths(proj)
    removed = []
    if paths["out"].exists():
        shutil.rmtree(paths["out"])
        removed.append(paths["out"])
    if paths["plugin"].exists():
        paths["plugin"].unlink()
        removed.append(paths["plugin"])
    _set_plugin(paths, False)
    for bak in paths["data"].glob("*.json.bak"):
        shutil.move(bak, bak.with_suffix(""))
        removed.append(bak)
    return removed


def patch_files(proj: Project) -> list[Path]:
    paths = _paths(proj)
    files = sorted(paths["out"].glob("*.json")) if paths["out"].exists() else []
    return files + [p for p in (paths["plugin"], paths["plugins_js"]) if p.exists()]
