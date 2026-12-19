"""TyranoScript / TyranoBuilder: kịch bản .ks dạng text.

Dòng bắt đầu bằng [ @ * ; là lệnh/nhãn/chú thích; `#Tên` đặt người nói;
các dòng còn lại là lời thoại (có thể kèm tag nội dòng như [r] [l] [p]).
Lựa chọn: [glink ... text="..."] và [button ... text="..."].
"""
from __future__ import annotations

import re
from pathlib import Path

from ..installation import Installation, conflict
from ..project import Entry, Project, digest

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
    root = Path(root).resolve()
    proj = Project(engine="tyrano", root=str(root.resolve()))
    if Installation(proj, check_owner=False).selected("translation"):
        conflict("hãy gỡ bản dịch trước khi trích xuất lại")
    for d in scenario_dirs(root):
        for path in sorted(d.rglob("*.ks")):
            proj.remember(path)
            rel = path.relative_to(root).as_posix()
            label = ""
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
                if not in_script and s.startswith("*"):
                    label = s
                elif not in_script and (s.startswith("@") or TAG_ONLY_RE.match(s)):
                    label = digest([label, s])
                if in_script or not s or s.startswith((";", "*", "@")):
                    continue
                if s.startswith("#"):
                    speaker = s[1:].split(":")[0].strip()
                    continue
                for m in ATTR_RE.finditer(s):
                    proj.entries.append(Entry(
                        id=f"{rel}:{i + 1}:{m.start(1)}", file=rel, text=m.group(1),
                        kind="choice", context=digest([label, speaker, s]),
                        loc=[i, "attr", m.group(1)]))
                if s.startswith("[") and (TAG_ONLY_RE.match(s) or ATTR_RE.search(s)):
                    continue
                proj.entries.append(Entry(
                    id=f"{rel}:{i + 1}", file=rel, text=s, speaker=speaker, kind="dialogue",
                    context=label, loc=[i, "line"]))
    return proj


MODE = "replace"


def _installation(proj):
    tx = Installation(proj)
    for e in proj.entries:
        if tx.path(e.file + ".bak").exists():
            conflict(f"{e.file}.bak không rõ nguồn")
    return tx


def inject(proj: Project, backup: bool = True) -> list[Path]:
    tx = _installation(proj)
    by_file: dict[str, list[Entry]] = {}
    for e in proj.entries:
        if e.translation:
            by_file.setdefault(e.file, []).append(e)
    plan = {}
    for rel, entries in by_file.items():
        path = tx.path(rel)
        if path.suffix != ".ks" or not any(d in path.parents for d in scenario_dirs(tx.root)):
            conflict(rel)
        raw = tx.original(rel)
        if not raw or rel not in proj.source_hashes:
            conflict(f"{rel} thiếu dấu vết bản gốc, hãy trích xuất lại")
        try:
            text = raw.decode("utf-8-sig")
        except UnicodeDecodeError:
            text = raw.decode("cp932")
        lines = text.split("\n")
        for e in entries:
            idx, mode = e.loc[:2]
            line = lines[idx]
            if mode == "line" and line.strip() == e.text:
                lines[idx] = line.replace(e.text, e.translation.replace("\n", "[r]"), 1)
            elif mode == "attr" and '"' not in e.translation:
                match = next((m for m in ATTR_RE.finditer(line) if m[1] == e.text), None)
                if match is None:
                    conflict(rel)
                lines[idx] = line[:match.start(1)] + e.translation + line[match.end(1):]
            else:
                conflict(rel)
        enc = "utf-8-sig" if raw.startswith(b"\xef\xbb\xbf") else "utf-8"
        plan[rel] = ("\n".join(lines).encode(enc), "translation")
    return tx.apply(plan, replace=plan, sources=proj.source_hashes)


def remove(proj: Project) -> list[Path]:
    return _installation(proj).apply({})


def patch_files(proj: Project) -> list[Path]:
    return _installation(proj).selected("translation")
