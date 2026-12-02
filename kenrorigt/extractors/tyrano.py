"""TyranoScript / TyranoBuilder: kịch bản .ks dạng text.

Dòng bắt đầu bằng [ @ * ; là lệnh/nhãn/chú thích; `#Tên` đặt người nói;
các dòng còn lại là lời thoại (có thể kèm tag nội dòng như [r] [l] [p]).
Lựa chọn: [glink ... text="..."] và [button ... text="..."].
"""
from __future__ import annotations

import re
import shutil
from pathlib import Path

from ..project import Entry, Project

ATTR_RE = re.compile(r'\[(?:glink|button|ptext|mtext)\b[^\]]*?\btext\s*=\s*"([^"]*)"')
TAG_ONLY_RE = re.compile(r"^(\s*\[[^\]]*\]\s*)+$")


def scenario_dirs(root: Path) -> list[Path]:
    cands = [root / "data" / "scenario", root / "resources" / "app" / "data" / "scenario",
             root / "www" / "data" / "scenario"]
    dirs = [c for c in cands if c.is_dir()]
    if not dirs:
        raise FileNotFoundError("Không thấy data/scenario/*.ks (nếu game dùng app.asar, hãy giải nén trước).")
    return dirs


def _read(path: Path) -> list[str]:
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "cp932"):
        try:
            return raw.decode(enc).split("\n")
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace").split("\n")


def extract(root: str | Path) -> Project:
    root = Path(root)
    proj = Project(engine="tyrano", root=str(root.resolve()))
    for d in scenario_dirs(root):
        for path in sorted(d.rglob("*.ks")):
            rel = path.relative_to(root).as_posix()
            speaker, in_script, in_comment = "", False, False
            for i, line in enumerate(_read(path)):
                s = line.strip().rstrip("\r")
                if s.startswith(("[iscript", "@iscript")):
                    in_script = True
                if s.startswith(("[endscript", "@endscript")):
                    in_script = False
                    continue
                if s.startswith("/*"):
                    in_comment = True
                if in_comment:
                    in_comment = not s.endswith("*/")
                    continue
                if in_script or not s or s.startswith((";", "*", "@")):
                    continue
                if s.startswith("#"):
                    speaker = s[1:].split(":")[0].strip()
                    continue
                for m in ATTR_RE.finditer(s):
                    proj.entries.append(Entry(
                        id=f"{rel}:{i + 1}:{m.start(1)}", file=rel, text=m.group(1),
                        kind="choice", loc=[i, "attr", m.group(1)]))
                if s.startswith("[") and (TAG_ONLY_RE.match(s) or ATTR_RE.search(s)):
                    continue
                proj.entries.append(Entry(
                    id=f"{rel}:{i + 1}", file=rel, text=s, speaker=speaker, kind="dialogue",
                    loc=[i, "line"]))
    return proj


def inject(proj: Project, backup: bool = True) -> list[Path]:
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
        lines = _read(bak if bak.exists() else path)
        for e in entries:
            idx, mode = e.loc[0], e.loc[1]
            if mode == "line":
                indent = lines[idx][: len(lines[idx]) - len(lines[idx].lstrip())]
                lines[idx] = indent + e.translation.replace("\n", "[r]")
            else:
                lines[idx] = lines[idx].replace(f'text="{e.loc[2]}"', f'text="{e.translation}"', 1)
        path.write_text("\n".join(lines), encoding="utf-8")
        written.append(path)
    return written


# TyranoScript nạp kịch bản theo đường dẫn cố định, nên bản dịch phải ghi vào chính file .ks.
# File gốc luôn được sao lưu (.ks.bak) và `remove` khôi phục lại đúng như cũ.
MODE = "replace"


def _changed(proj: Project) -> list[Path]:
    root = Path(proj.root)
    return sorted({root / e.file for e in proj.entries if (root / (e.file + ".bak")).exists()})


def remove(proj: Project) -> list[Path]:
    restored = []
    for path in _changed(proj):
        shutil.move(path.with_suffix(path.suffix + ".bak"), path)
        restored.append(path)
    return restored


def patch_files(proj: Project) -> list[Path]:
    return _changed(proj)
