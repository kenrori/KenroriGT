"""Xem cấu trúc thư mục game: cây thư mục, thống kê định dạng, các gói dữ liệu lớn."""
from __future__ import annotations

import os
from collections import Counter, defaultdict
from pathlib import Path

ARCHIVE_EXTS = {
    ".rpa", ".xp3", ".pck", ".pak", ".arc", ".nsa", ".sar", ".ypf", ".pfs", ".pack",
    ".rgss3a", ".rgss2a", ".rgssad", ".wolf", ".asar", ".dat", ".int", ".pac", ".win",
    ".assets", ".unity3d", ".bundle", ".vndat", ".dts",
}
SCRIPT_EXTS = {
    ".rpy", ".rpyc", ".ks", ".tjs", ".json", ".js", ".txt", ".csv", ".po", ".xml",
    ".ini", ".lua", ".ss", ".scn", ".mjo", ".lsb", ".locres", ".rvdata2", ".rxdata", ".rvdata",
}


def human(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1024:
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TB"


def tree(root: str | os.PathLike, max_depth: int = 2, max_entries: int = 25) -> str:
    root = Path(root)
    lines = [f"{root.name}/"]

    def walk(d: Path, prefix: str, depth: int) -> None:
        try:
            entries = sorted(d.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower()))
        except OSError:
            return
        shown = entries[:max_entries]
        for i, p in enumerate(shown):
            last = i == len(shown) - 1 and len(entries) <= max_entries
            branch = "└── " if last else "├── "
            if p.is_dir():
                lines.append(f"{prefix}{branch}{p.name}/")
                if depth < max_depth:
                    walk(p, prefix + ("    " if last else "│   "), depth + 1)
            else:
                try:
                    size = human(p.stat().st_size)
                except OSError:
                    size = "?"
                lines.append(f"{prefix}{branch}{p.name}  ({size})")
        if len(entries) > max_entries:
            lines.append(f"{prefix}└── … còn {len(entries) - max_entries} mục nữa")

    walk(root, "", 1)
    return "\n".join(lines)


def stats(root: str | os.PathLike) -> dict:
    root = Path(root)
    count: Counter[str] = Counter()
    size: defaultdict[str, int] = defaultdict(int)
    archives: list[tuple[str, int]] = []
    scripts: list[tuple[str, int]] = []
    total_files = total_size = 0
    for dirpath, _, filenames in os.walk(root):
        for name in filenames:
            p = Path(dirpath) / name
            try:
                s = p.stat().st_size
            except OSError:
                continue
            ext = p.suffix.lower() or "(không đuôi)"
            count[ext] += 1
            size[ext] += s
            total_files += 1
            total_size += s
            rel = str(p.relative_to(root))
            if ext in ARCHIVE_EXTS:
                archives.append((rel, s))
            elif ext in SCRIPT_EXTS:
                scripts.append((rel, s))
    archives.sort(key=lambda x: -x[1])
    scripts.sort(key=lambda x: -x[1])
    return {
        "total_files": total_files,
        "total_size": total_size,
        "by_ext": sorted(((e, count[e], size[e]) for e in count), key=lambda x: -x[2]),
        "archives": archives,
        "scripts": scripts,
    }


def format_stats(st: dict, limit: int = 15) -> str:
    out = [f"Tổng: {st['total_files']} file, {human(st['total_size'])}", "", "Định dạng (theo dung lượng):"]
    for ext, n, s in st["by_ext"][:limit]:
        out.append(f"  {ext:<14} {n:>7} file  {human(s):>10}")
    if st["archives"]:
        out += ["", "Gói dữ liệu / archive lớn nhất:"]
        out += [f"  {human(s):>10}  {rel}" for rel, s in st["archives"][:limit]]
    if st["scripts"]:
        out += ["", "File script / text có thể chứa lời thoại:"]
        out += [f"  {human(s):>10}  {rel}" for rel, s in st["scripts"][:limit]]
    return "\n".join(out)


def peek(path: str | os.PathLike, n: int = 256) -> str:
    """Hex dump phần đầu file + đoán định dạng theo magic bytes."""
    with open(path, "rb") as f:
        head = f.read(n)
    magic = {
        b"RPA-3.0": "Ren'Py archive RPA-3", b"RPA-2.0": "Ren'Py archive RPA-2",
        b"XP3\r\n \n\x1a\x8b\x67\x01": "KiriKiri XP3", b"GDPC": "Godot PCK",
        b"UnityFS": "Unity AssetBundle", b"\xe1\x12\x6f\x5a": "Unreal PAK (cuối file)",
        b"PK\x03\x04": "ZIP", b"RGSSAD\x00": "RPG Maker RGSS archive",
        b"YPF\x00": "YU-RIS YPF", b"pf8": "Artemis PFS", b"pf6": "Artemis PFS",
        b"FORM": "GameMaker data.win (IFF FORM)", b"MZ": "Windows PE (.exe/.dll)",
        b"BurikoCompiledScriptVer1.00": "BGI script", b"\x89PNG": "PNG", b"OggS": "OGG",
        b"{": "JSON (có thể)", b"[": "JSON (có thể)",
    }
    guess = next((v for k, v in magic.items() if head.startswith(k)), "không rõ")
    lines = [f"Định dạng đoán: {guess}"]
    for off in range(0, len(head), 16):
        chunk = head[off:off + 16]
        hexs = " ".join(f"{b:02x}" for b in chunk)
        text = "".join(chr(b) if 32 <= b < 127 else "." for b in chunk)
        lines.append(f"{off:08x}  {hexs:<48}  {text}")
    return "\n".join(lines)
