"""Ren'Py: trích lời thoại/lựa chọn từ .rpy và chèn bản dịch KHÔNG sửa file gốc.

Bản dịch được ghi vào game/zz_kenrorigt_<lang>.rpy dưới dạng bảng tra
`config.say_menu_text_filter` (lời thoại + menu) và `config.replace_text`
(chữ giao diện), nên gỡ ra chỉ cần xoá file đó.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..project import Entry, Project

STRING = r'"(?:[^"\\]|\\.)*"'
# [nhân vật [thuộc tính...]] "chuỗi" [with x] [:]
SAY_RE = re.compile(
    rf'^(?P<indent>\s*)(?:(?P<who>[A-Za-z_][\w.]*)(?:\s+[\w-]+)*\s+)?(?P<str>{STRING})'
    rf'(?:\s+with\s+\w+)?(?:\s+id\s+\w+)?(?:\s+if\s+[^:#]+)?\s*(?P<colon>:)?\s*(?:#.*)?$'
)
UI_RE = re.compile(rf'_\(\s*(?P<str>{STRING})\s*\)')

SKIP_WORDS = {
    "define", "default", "image", "show", "scene", "hide", "play", "queue", "stop", "jump",
    "call", "label", "screen", "style", "init", "transform", "return", "if", "elif", "else",
    "while", "translate", "old", "new", "voice", "add", "imagebutton", "idle", "hover",
    "insensitive", "selected_idle", "selected_hover", "background", "font", "use", "key",
    "action", "at", "python", "nvl", "window", "pause", "renpy", "sound", "music", "audio",
    "frame", "foreground", "ground", "xalign", "yalign", "style_prefix", "variant",
}
UI_WORDS = {"text", "textbutton", "label", "tooltip"}
PATH_RE = re.compile(r'\.(png|jpe?g|webp|ogg|mp3|wav|opus|ttf|otf|webm|avi|rpy|rpyc)$|^[\w/.-]+/[\w/.-]+$', re.I)


def unescape(lit: str) -> str:
    """Chuyển literal "..." của Ren'Py thành chuỗi mà Ren'Py thực sự dùng lúc chạy."""
    body = lit[1:-1]
    out, i = [], 0
    while i < len(body):
        c = body[i]
        if c == "\\" and i + 1 < len(body):
            n = body[i + 1]
            out.append({"n": "\n", '"': '"', "'": "'", "\\": "\\", "%": "%", " ": " "}.get(n, "\\" + n))
            i += 2
        else:
            out.append(c)
            i += 1
    # Ren'Py gộp khoảng trắng liên tiếp thành một dấu cách.
    return re.sub(r"[ \t]+", " ", "".join(out))


def _script_files(root: Path) -> list[Path]:
    game = root / "game" if (root / "game").is_dir() else root
    files = []
    for p in sorted(game.rglob("*.rpy")):
        rel = p.relative_to(game).as_posix()
        if rel.startswith(("tl/", "renpy/")) or p.name.startswith("zz_kenrorigt_"):
            continue
        files.append(p)
    return files


def extract(root: str | Path) -> Project:
    root = Path(root)
    proj = Project(engine="renpy", root=str(root.resolve()))
    seen: set[str] = set()
    for path in _script_files(root):
        rel = path.relative_to(root).as_posix()
        in_python = False
        py_indent = 0
        for lineno, line in enumerate(path.read_text(encoding="utf-8-sig", errors="replace").splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith("#"):
                continue
            indent = len(line) - len(line.lstrip())
            if in_python and indent > py_indent:
                for m in UI_RE.finditer(line):
                    _add(proj, seen, rel, lineno, unescape(m["str"]), "", "ui")
                continue
            in_python = False
            if re.match(r"^(init\s+(-?\d+\s+)?)?python\b.*:\s*$", stripped) or stripped.startswith("$"):
                if not stripped.startswith("$"):
                    in_python, py_indent = True, indent
                for m in UI_RE.finditer(line):
                    _add(proj, seen, rel, lineno, unescape(m["str"]), "", "ui")
                continue
            m = SAY_RE.match(line)
            if m:
                who = m["who"] or ""
                text = unescape(m["str"])
                head = who.split(".")[0]
                if head in SKIP_WORDS or (head in UI_WORDS and PATH_RE.search(text)):
                    pass
                elif PATH_RE.search(text) or not text.strip():
                    pass
                else:
                    kind = "choice" if m["colon"] and not who else ("ui" if head in UI_WORDS else "dialogue")
                    _add(proj, seen, rel, lineno, text, "" if kind != "dialogue" else who, kind)
                    continue
            for m in UI_RE.finditer(line):
                _add(proj, seen, rel, lineno, unescape(m["str"]), "", "ui")
    return proj


def _add(proj: Project, seen: set[str], rel: str, lineno: int, text: str, who: str, kind: str) -> None:
    # Bảng tra theo nội dung, nên mỗi câu gốc chỉ cần một mục.
    if text in seen:
        return
    seen.add(text)
    proj.entries.append(Entry(id=f"{rel}:{lineno}", file=rel, text=text, speaker=who, kind=kind, loc=[lineno]))


MODE = "patch"
FONT_MARK = "# font: "


def _patch_path(proj: Project) -> Path:
    root = Path(proj.root)
    game = root / "game" if (root / "game").is_dir() else root
    return game / f"zz_kenrorigt_{proj.target_lang}.rpy"


def patch_files(proj: Project) -> list[Path]:
    out = _patch_path(proj)
    if not out.exists():
        return []
    files = [out]
    for line in out.read_text(encoding="utf-8").splitlines()[:3]:
        if line.startswith(FONT_MARK) and (out.parent / line[len(FONT_MARK):]).exists():
            files.append(out.parent / line[len(FONT_MARK):])
    return files


def remove(proj: Project) -> list[Path]:
    files = patch_files(proj)
    for f in files:
        f.unlink()
    return files


def _lit(s: str) -> str:
    # JSON string là literal hợp lệ của Python (Ren'Py bật unicode_literals cả ở bản py2).
    return json.dumps(s, ensure_ascii=False)


def inject(proj: Project, font: str | None = None) -> list[Path]:
    out = _patch_path(proj)
    game = out.parent
    ours = {p.name for p in patch_files(proj)[1:]}  # font do lần chèn trước của KenroriGT chép vào
    copied_font = None
    if font:
        # Font gốc của nhiều game Nhật/Trung không có dấu tiếng Việt: chép font vào game/.
        target = game / Path(font).name
        if target.exists() and target.name not in ours:
            raise ValueError(f"Game đã có file {target.name}; hãy đổi tên file font rồi thử lại.")
        target.write_bytes(Path(font).read_bytes())
        copied_font = target
    for name in ours - ({copied_font.name} if copied_font else set()):
        (game / name).unlink(missing_ok=True)  # font cũ không còn dùng
    pairs = [(e.text, e.translation) for e in proj.entries if e.translation and e.translation != e.text]
    lines = [
        "# Tự sinh bởi KenroriGT (Kenrori Game Translation) — xoá file này để quay về bản gốc.",
        *([FONT_MARK + copied_font.name] if copied_font else []),
        "init 999 python:",
        "    _kenrorigt_tl = {",
    ]
    lines += [f"        {_lit(a)}: {_lit(b)}," for a, b in pairs]
    lines += [
        "    }",
        "    def _kenrorigt_lookup(s):",
        "        return _kenrorigt_tl.get(s, s)",
        "    _kenrorigt_prev_filter = config.say_menu_text_filter",
        "    if _kenrorigt_prev_filter:",
        "        config.say_menu_text_filter = lambda s: _kenrorigt_lookup(_kenrorigt_prev_filter(s))",
        "    else:",
        "        config.say_menu_text_filter = _kenrorigt_lookup",
        "    try:",
        "        _kenrorigt_prev_replace = config.replace_text",
        "        if _kenrorigt_prev_replace:",
        "            config.replace_text = lambda s: _kenrorigt_lookup(_kenrorigt_prev_replace(s))",
        "        else:",
        "            config.replace_text = _kenrorigt_lookup",
        "    except Exception:",
        "        pass",
    ]
    if copied_font:
        fname = copied_font.name
        lines += [
            "",
            "init 999 python:",
            f"    for _s in ('default', 'say_dialogue', 'say_label', 'say_thought', 'button_text',"
            f" 'choice_button_text', 'nvl_dialogue', 'input', 'label_text', 'text', 'menu_choice'):",
            "        try:",
            f"            getattr(style, _s).font = {_lit(fname)}",
            "        except Exception:",
            "            pass",
        ]
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return [out] + ([copied_font] if copied_font else [])
