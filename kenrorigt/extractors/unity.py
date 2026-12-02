"""Game Unity: trích chữ trong asset + hiển thị bản dịch bằng plugin XUnity.AutoTranslator.

Unity đóng gói chữ trong file asset nhị phân, sửa trực tiếp rất dễ làm hỏng game. KenroriGT làm theo cách patch:

1. Trích xuất: dò các chuỗi tiếng Nhật/Trung/Hàn trong file asset (chuỗi Unity lưu dạng độ dài 4 byte +
   UTF-8), trong TextAsset (kịch bản, CSV, JSON) và trong StreamingAssets. Bundle nén (data.unity3d,
   AssetBundle) đọc được nếu cài UnityPy. Câu đã có trong file dịch của XUnity cũng được nhập vào.
2. Khi chơi: XUnity.AutoTranslator gửi từng câu hiện trên màn hình về KenroriGT (CustomTranslate);
   KenroriGT dịch, trả về cho game và thêm câu đó vào dự án để soát lại.
3. Chèn: ghi bản dịch đã soát ra BepInEx/Translation/<lang>/Text/KenroriGT.txt. XUnity thay chữ khi
   game hiển thị, nên không file nào của game bị sửa. Gỡ = xoá các file của KenroriGT (và plugin nếu
   KenroriGT đã cài).
"""
from __future__ import annotations

import hashlib
import json
import mmap
import re
import shutil
import struct
import zipfile
from pathlib import Path

from ..project import Entry, Project

MODE = "patch"
OUR_FILE = "KenroriGT.txt"           # bản dịch đã soát (tên không bắt đầu bằng "_": XUnity coi đó là file tự sinh)
LIVE_FILE = "_KenroriGT_live.txt"    # XUnity tự ghi khi dịch lúc chơi
MANIFEST = "kenrorigt_unity.json"    # nằm trong BepInEx/: ghi lại những gì KenroriGT đã thêm vào game
CONFIG = Path("BepInEx/config/AutoTranslatorConfig.ini")

SEED_RE = re.compile(rb"[\xe3-\xe9\xea-\xed][\x80-\xbf]{2}")
LANG_RE = {
    "ja": re.compile(r"[\u3040-\u30ff\u4e00-\u9fff]"),
    "zh": re.compile(r"[\u4e00-\u9fff]"),
    "ko": re.compile(r"[\uac00-\ud7af]"),
}
SKIP_RE = re.compile(r"\.(png|jpe?g|tga|psd|wav|ogg|mp3|prefab|asset|mat|anim|controller|unity|shader|cs|dll)$"
                     r"|^Assets/|^Packages/", re.I)
PUNCT_RE = re.compile(r"[。！？!?、…「」『』（）～♪]")
QUOTED_RE = re.compile(r'"((?:[^"\\\n]|\\.)*)"')
TEXT_EXT = {".txt", ".csv", ".tsv", ".json", ".nani", ".ks", ".xml", ".yaml", ".yml", ".lua", ".ini"}
MAX_STR = 1 << 20


def lang_re(src: str) -> re.Pattern:
    return LANG_RE.get(src.split("-")[0], LANG_RE["ja"])


# ---------------------------------------------------------------- tìm thư mục
def data_dir(root: Path) -> Path | None:
    for d in sorted(root.glob("*_Data")):
        if d.is_dir() and ((d / "globalgamemanagers").exists() or (d / "data.unity3d").exists()
                           or (d / "Managed").is_dir() or (d / "il2cpp_data").is_dir()):
            return d
    return None


# ---------------------------------------------------------------- dò chuỗi trong dữ liệu nhị phân
def _is_text_byte(b: int) -> bool:
    return b >= 0x20 or b in (9, 10, 13)


def scan_strings(buf) -> list[str]:
    """Tìm chuỗi Unity (int32 độ dài + UTF-8) có chứa chữ CJK trong một khối bytes/mmap."""
    out: list[str] = []
    n = len(buf)
    pos = 0
    while True:
        m = SEED_RE.search(buf, pos)
        if not m:
            break
        seed = m.start()
        # Lùi về đầu chuỗi: byte 0 cao nhất của độ dài (chuỗi < 16 MB) luôn chặn lại ở đây.
        c = seed
        lo = max(4, seed - 65536)
        while c > lo and _is_text_byte(buf[c - 1]):
            c -= 1
        ok = False
        if c >= 4:
            (length,) = struct.unpack_from("<i", buf, c - 4)
            if c + length > seed and 0 < length <= MAX_STR and c + length <= n:
                try:
                    s = bytes(buf[c:c + length]).decode("utf-8")
                    ok = True
                except UnicodeDecodeError:
                    ok = False
        if ok:
            out.append(s)
            pos = c + length
        else:
            pos = seed + 3
    return out


# ---------------------------------------------------------------- tách câu từ chuỗi tìm được
def split_candidates(s: str, rx: re.Pattern, lines: bool = False) -> list[tuple[str, str]]:
    """Một chuỗi có thể là một câu, hoặc cả file kịch bản/CSV/JSON (TextAsset). Trả về [(speaker, text)]."""
    s = s.replace("\r\n", "\n")
    if not lines and ("\n" not in s or len(s) < 120):
        t = s.strip()
        return [("", t)] if _keep(t, rx) else []
    out = []
    for line in s.split("\n"):
        line = line.strip()
        if not line or not rx.search(line) or line.startswith(("@", "#", "//", ";", "<!--")):
            continue
        if '":' in line or line.startswith('"') and line.endswith(('",', '"')) and "\t" not in line:
            cells = [_json_unescape(q) for q in QUOTED_RE.findall(line)]
        elif "\t" in line:
            cells = line.split("\t")
        elif line.count(",") >= 2 and not PUNCT_RE.search(line.split(",")[0] or "x"):
            cells = line.split(",")
        else:
            cells = [line]
        for cell in cells:
            cell = cell.strip().strip('"').strip()
            speaker = ""
            m = re.match(r"^([A-Za-z_][\w.]{0,23}|[^\s:：「」]{1,10})[:：]\s*(.+)$", cell)
            if m and not PUNCT_RE.search(m.group(1)):
                speaker, cell = m.group(1), m.group(2).strip()
            if _keep(cell, rx):
                out.append((speaker, cell))
    return out


def _json_unescape(q: str) -> str:
    try:
        return json.loads(f'"{q}"')
    except ValueError:
        return q


def _keep(t: str, rx: re.Pattern) -> bool:
    if not t or not rx.search(t) or SKIP_RE.search(t):
        return False
    if len(t) > 300 and " " not in t and not PUNCT_RE.search(t):
        return False  # bảng ký tự để tạo font, không phải câu
    return len(t) <= 2000


def _kind(t: str) -> str:
    return "dialogue" if PUNCT_RE.search(t) or len(t) >= 15 else "ui"


def entry_id(text: str) -> str:
    return "u" + hashlib.sha1(text.encode("utf-8")).hexdigest()[:12]


# ---------------------------------------------------------------- định dạng file dịch của XUnity
def xu_escape(s: str) -> str:
    return (s.replace("\\", "\\\\").replace("\r", "\\r").replace("\n", "\\n").replace("=", "\\="))


def xu_unescape(s: str) -> str:
    out, i = [], 0
    while i < len(s):
        ch = s[i]
        if ch == "\\" and i + 1 < len(s):
            nxt = s[i + 1]
            out.append({"n": "\n", "r": "\r", "t": "\t", "=": "=", "\\": "\\"}.get(nxt, "\\" + nxt))
            i += 2
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def _split_eq(line: str) -> tuple[str, str] | None:
    i = 0
    while i < len(line):
        if line[i] == "\\":
            i += 2
            continue
        if line[i] == "=":
            return line[:i], line[i + 1:]
        i += 1
    return None


def read_xunity(path: Path) -> list[tuple[str, str]]:
    pairs = []
    for line in path.read_text(encoding="utf-8-sig", errors="replace").splitlines():
        if not line.strip() or line.startswith("//") or line.startswith(("r:", "sr:")):
            continue
        kv = _split_eq(line)
        if kv:
            pairs.append((xu_unescape(kv[0]), xu_unescape(kv[1])))
    return pairs


def write_xunity(path: Path, pairs: list[tuple[str, str]], header: str = "") -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [f"// {h}" for h in header.splitlines()] if header else []
    lines += [f"{xu_escape(a)}={xu_escape(b)}" for a, b in pairs]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def translation_dirs(root: Path) -> list[Path]:
    dirs = []
    for base in (root / "BepInEx" / "Translation", root / "AutoTranslator" / "Translation"):
        if base.is_dir():
            dirs += [d / "Text" for d in base.iterdir() if (d / "Text").is_dir()]
    return dirs


# ---------------------------------------------------------------- trích xuất
def asset_files(dd: Path) -> list[Path]:
    files = []
    for f in sorted(dd.rglob("*")):
        if not f.is_file() or f.suffix.lower() in (".ress", ".resource", ".dll", ".json", ".bank", ".mp4"):
            continue
        name = f.name.lower()
        if (name.endswith(".assets") or name.startswith("level") or name == "data.unity3d"
                or f.suffix.lower() in (".bundle", ".unity3d", ".ab") or _is_bundle(f)):
            files.append(f)
    return files


def _is_bundle(f: Path) -> bool:
    try:
        with open(f, "rb") as fh:
            return fh.read(8).startswith((b"UnityFS", b"UnityWeb", b"UnityRaw"))
    except OSError:
        return False


def unitypy_available() -> bool:
    try:
        import UnityPy  # noqa: F401
    except ImportError:
        return False
    return True


def _scan_file(f: Path) -> list[str]:
    if f.stat().st_size == 0:
        return []
    if _is_bundle(f) and unitypy_available():
        import UnityPy

        found: list[str] = []
        try:
            env = UnityPy.load(str(f))
            for obj in env.objects:
                try:
                    found += scan_strings(obj.get_raw_data())
                except Exception:  # noqa: BLE001 — bỏ qua object lỗi
                    continue
            return found
        except Exception:  # noqa: BLE001 — bundle lạ: thử dò thẳng như file thường
            pass
    with open(f, "rb") as fh, mmap.mmap(fh.fileno(), 0, access=mmap.ACCESS_READ) as mm:
        return scan_strings(mm)


def extract(root: str | Path, src: str = "ja", tgt: str = "vi") -> Project:
    root = Path(root)
    dd = data_dir(root)
    if dd is None:
        raise ValueError(f"Không thấy thư mục *_Data của game Unity trong {root}.")
    rx = lang_re(src)
    proj = Project(engine="unity", root=str(root.resolve()), source_lang=src, target_lang=tgt)
    seen: dict[str, Entry] = {}

    def add(text: str, file: str, speaker: str = "", translation: str = "") -> None:
        e = seen.get(text)
        if e is None:
            e = Entry(id=entry_id(text), file=file, text=text, speaker=speaker, kind=_kind(text))
            seen[text] = e
            proj.entries.append(e)
        if translation and not e.translation and translation != text:
            e.translation = translation

    if src.split("-")[0] in LANG_RE:  # nguồn tiếng Anh: quá nhiều chuỗi rác, chỉ lấy chữ khi chơi
        for f in asset_files(dd):
            rel = f.relative_to(root).as_posix()
            for s in _scan_file(f):
                for speaker, t in split_candidates(s, rx):
                    add(t, rel, speaker)
        sa = dd / "StreamingAssets"
        if sa.is_dir():
            for f in sorted(sa.rglob("*")):
                if f.is_file() and f.suffix.lower() in TEXT_EXT and f.stat().st_size < 50 << 20:
                    s = f.read_bytes().decode("utf-8", errors="ignore")
                    for speaker, t in split_candidates(s, rx, lines=True):
                        add(t, f.relative_to(root).as_posix(), speaker)

    # Câu đã có trong file dịch của XUnity (chơi trước đó, hoặc bản dịch có sẵn).
    for d in translation_dirs(root):
        lang = d.parent.name
        for f in sorted(d.glob("*.txt")):
            for a, b in read_xunity(f):
                if a.strip():
                    add(a, "(khi chơi)", translation=b if lang == tgt else "")
    return proj


# ---------------------------------------------------------------- cấu hình XUnity
def set_ini(text: str, section: str, key: str, value: str) -> str:
    lines = text.splitlines()
    sec_start = next((i for i, l in enumerate(lines) if l.strip().lower() == f"[{section.lower()}]"), None)
    if sec_start is None:
        if lines and lines[-1].strip():
            lines.append("")
        lines += [f"[{section}]", f"{key}={value}"]
        return "\n".join(lines) + "\n"
    end = next((i for i in range(sec_start + 1, len(lines)) if lines[i].strip().startswith("[")), len(lines))
    for i in range(sec_start + 1, end):
        k = lines[i].split("=", 1)[0].strip()
        if "=" in lines[i] and k.lower() == key.lower():
            lines[i] = f"{key}={value}"
            return "\n".join(lines) + "\n"
    ins = end
    while ins > sec_start + 1 and not lines[ins - 1].strip():
        ins -= 1
    lines.insert(ins, f"{key}={value}")
    return "\n".join(lines) + "\n"


def get_ini(text: str, section: str, key: str) -> str | None:
    cur = None
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("[") and s.endswith("]"):
            cur = s[1:-1].lower()
        elif cur == section.lower() and "=" in s and s.split("=", 1)[0].strip().lower() == key.lower():
            return s.split("=", 1)[1].strip()
    return None


def load_manifest(root: Path) -> dict:
    try:
        return json.loads((root / "BepInEx" / MANIFEST).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_manifest(root: Path, m: dict) -> None:
    p = root / "BepInEx" / MANIFEST
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(m, ensure_ascii=False, indent=1), encoding="utf-8")


def configure(root: Path, src: str, tgt: str, endpoint: str = "", url: str = "") -> Path:
    """Đặt ngôn ngữ và file dịch cho XUnity. endpoint="CustomTranslate" + url để dịch lúc chơi qua KenroriGT."""
    root = Path(root)
    cfg = root / CONFIG
    m = load_manifest(root)
    if "config" not in m:
        if cfg.exists():
            backup = cfg.with_name(cfg.name + ".kenrorigt.bak")
            if not backup.exists():
                shutil.copy2(cfg, backup)
            m["config"] = "backup"
        else:
            m["config"] = "created"
        save_manifest(root, m)
    text = cfg.read_text(encoding="utf-8-sig") if cfg.exists() else ""
    text = set_ini(text, "Service", "Endpoint", endpoint)
    text = set_ini(text, "General", "Language", tgt)
    text = set_ini(text, "General", "FromLanguage", src)
    text = set_ini(text, "Files", "Directory", r"Translation\{Lang}\Text")
    text = set_ini(text, "Files", "OutputFile", rf"Translation\{{Lang}}\Text\{LIVE_FILE}")
    text = set_ini(text, "Custom", "Url", url)
    cfg.parent.mkdir(parents=True, exist_ok=True)
    cfg.write_text(text, encoding="utf-8")
    return cfg


def patch_config(src: str, tgt: str) -> str:
    """Cấu hình đi kèm patch chia sẻ: chỉ dùng file dịch, không gọi dịch vụ nào."""
    text = ""
    for sec, k, v in [("Service", "Endpoint", ""), ("General", "Language", tgt), ("General", "FromLanguage", src),
                      ("Files", "Directory", r"Translation\{Lang}\Text"),
                      ("Files", "OutputFile", rf"Translation\{{Lang}}\Text\{LIVE_FILE}")]:
        text = set_ini(text, sec, k, v)
    return text


# ---------------------------------------------------------------- chèn / gỡ
def _paths(proj: Project) -> tuple[Path, Path, Path]:
    root = Path(proj.root)
    tdir = root / "BepInEx" / "Translation" / proj.target_lang / "Text"
    return root, tdir / OUR_FILE, tdir / LIVE_FILE


def inject(proj: Project) -> list[Path]:
    root, ours, live = _paths(proj)
    pairs = [(e.text, e.translation) for e in proj.entries if e.translation and e.translation != e.text]
    if not pairs:
        raise ValueError("Chưa có câu nào được dịch.")
    write_xunity(ours, pairs)
    out = [ours]
    # Bản dịch tự động lúc chơi bị thay bằng bản đã soát: bỏ các câu trùng khỏi file live.
    if live.exists():
        keys = {a for a, _ in pairs}
        rest = [(a, b) for a, b in read_xunity(live) if a not in keys]
        write_xunity(live, rest)
        out.append(live)
    cfg = root / CONFIG
    ini = cfg.read_text(encoding="utf-8-sig") if cfg.exists() else ""
    out.append(configure(root, proj.source_lang, proj.target_lang,
                         endpoint=get_ini(ini, "Service", "Endpoint") or "",
                         url=get_ini(ini, "Custom", "Url") or ""))
    return out


def remove(proj: Project) -> list[Path]:
    root = Path(proj.root)
    removed: list[Path] = []
    for d in translation_dirs(root):
        for name in (OUR_FILE, LIVE_FILE):
            if (d / name).exists():
                (d / name).unlink()
                removed.append(d / name)
    m = load_manifest(root)
    cfg = root / CONFIG
    backup = cfg.with_name(cfg.name + ".kenrorigt.bak")
    if m.get("config") == "backup" and backup.exists():
        shutil.copy2(backup, cfg)
        backup.unlink()
        removed.append(cfg)
    elif m.get("config") == "created" and cfg.exists() and not m.get("plugin"):
        cfg.unlink()
        removed.append(cfg)
    if m.get("plugin"):
        removed += uninstall_plugin(root)
    else:
        (root / "BepInEx" / MANIFEST).unlink(missing_ok=True)
        _prune(root / "BepInEx", root)
    return removed


def _prune(d: Path, stop: Path) -> None:
    """Xoá thư mục rỗng từ d ngược lên (không quá stop)."""
    for sub in sorted([p for p in d.rglob("*") if p.is_dir()], key=lambda p: -len(p.parts)) if d.is_dir() else []:
        if not any(sub.iterdir()):
            sub.rmdir()
    while d != stop and d.is_dir() and not any(d.iterdir()):
        d.rmdir()
        d = d.parent


def patch_files(proj: Project) -> list[Path]:
    root, ours, _ = _paths(proj)
    if not ours.exists():
        return []
    files = [ours]
    for rel in load_manifest(root).get("plugin", {}).get("files", []):
        f = root / rel
        if f.is_file():
            files.append(f)
    return files


def patch_extra(proj: Project) -> dict[str, str]:
    return {CONFIG.as_posix(): patch_config(proj.source_lang, proj.target_lang)}


# ---------------------------------------------------------------- cài plugin BepInEx + XUnity.AutoTranslator
def game_info(root: Path) -> dict:
    root = Path(root)
    backend = "il2cpp" if (root / "GameAssembly.dll").exists() else "mono"
    arch = "x64"
    exes = [e for e in root.glob("*.exe") if not e.name.lower().startswith("unitycrashhandler")]
    for exe in exes[:1]:
        try:
            with open(exe, "rb") as f:
                head = f.read(4096)
            (pe,) = struct.unpack_from("<I", head, 0x3C)
            (machine,) = struct.unpack_from("<H", head, pe + 4)
            arch = {0x14C: "x86", 0x8664: "x64"}.get(machine, "x64")
        except (OSError, struct.error):
            pass
    return {"backend": backend, "arch": arch, "exe": exes[0].name if exes else ""}


def plugin_status(root: Path) -> dict:
    root = Path(root)
    bep = root / "BepInEx"
    xunity = any(bep.glob("plugins/**/XUnity.AutoTranslator.Plugin.Core.dll")) if bep.is_dir() else False
    m = load_manifest(root)
    info = game_info(root)
    return {**info, "bepinex": (bep / "core").is_dir(), "xunity": xunity,
            "installed_by_us": bool(m.get("plugin")), "unitypy": unitypy_available()}


BEPINEX_REPO = "BepInEx/BepInEx"
XUNITY_REPO = "bbepis/XUnity.AutoTranslator"


def pick_asset(releases: list[dict], pattern: str) -> tuple[str, str] | None:
    rx = re.compile(pattern, re.I)
    for rel in releases:
        for a in rel.get("assets", []):
            if rx.match(a.get("name", "")):
                return a["name"], a["browser_download_url"]
    return None


def asset_patterns(backend: str, arch: str) -> tuple[str, str]:
    if backend == "il2cpp":
        return (rf"^BepInEx-Unity\.IL2CPP-win-{arch}-6\.[\w.+-]+\.zip$",
                r"^XUnity\.AutoTranslator-BepInEx-IL2CPP-\d[\d.]*\.zip$")
    return rf"^BepInEx_(win_)?{arch}_5\.[\d.]+\.zip$", r"^XUnity\.AutoTranslator-BepInEx-\d[\d.]*\.zip$"


def _releases(repo: str, session) -> list[dict]:
    r = session.get(f"https://api.github.com/repos/{repo}/releases", params={"per_page": 30}, timeout=30,
                    headers={"Accept": "application/vnd.github+json", "User-Agent": "KenroriGT"})
    if not r.ok:
        raise ConnectionError(f"Không lấy được danh sách bản phát hành của {repo} (HTTP {r.status_code}).")
    return r.json()


BE_BUILDS = "https://builds.bepinex.dev/projects/bepinex_be"


def pick_be_build(html: str, arch: str) -> tuple[str, str] | None:
    """Bản BepInEx 6 bleeding edge mới nhất cho IL2CPP (trang builds liệt kê bản mới trước)."""
    m = re.search(rf'href="([^"]*?(BepInEx-Unity\.IL2CPP-win-{arch}-6\.0\.0-be\.[^"/]+?\.zip))"', html)
    if not m:
        return None
    url = m.group(1)
    if url.startswith("/"):
        url = "https://builds.bepinex.dev" + url
    from urllib.parse import unquote

    return unquote(m.group(2)), url


def download_plugin(root: Path, cache: Path, session=None) -> list[Path]:
    """Tải BepInEx + XUnity.AutoTranslator hợp với game (Mono/IL2CPP, x64/x86).

    Mono: BepInEx 5 từ GitHub. IL2CPP: XUnity cần BepInEx 6 bản bleeding edge (builds.bepinex.dev);
    không lấy được thì dùng bản 6 pre-release trên GitHub."""
    import requests

    session = session or requests.Session()
    info = game_info(root)
    pats = asset_patterns(info["backend"], info["arch"])
    out = []
    for repo, pat in zip((BEPINEX_REPO, XUNITY_REPO), pats):
        hit = None
        if repo == BEPINEX_REPO and info["backend"] == "il2cpp":
            try:
                r = session.get(BE_BUILDS, timeout=30, headers={"User-Agent": "KenroriGT"})
                hit = pick_be_build(r.text, info["arch"]) if r.ok else None
            except requests.RequestException:
                hit = None
        hit = hit or pick_asset(_releases(repo, session), pat)
        if not hit:
            raise ValueError(f"Không tìm thấy bản {repo} hợp với game ({info['backend']}, {info['arch']}).")
        name, url = hit
        dest = cache / name
        if not dest.exists():
            cache.mkdir(parents=True, exist_ok=True)
            r = session.get(url, timeout=300, headers={"User-Agent": "KenroriGT"})
            if not r.ok:
                raise ConnectionError(f"Tải {name} thất bại (HTTP {r.status_code}).")
            tmp = dest.with_suffix(".part")
            tmp.write_bytes(r.content)
            tmp.replace(dest)
        out.append(dest)
    return out


def install_plugin(root: Path, zips: list[Path]) -> list[str]:
    """Giải nén các zip plugin vào thư mục game. Chỉ thêm file mới, ghi lại để gỡ được sạch."""
    root = Path(root).resolve()
    m = load_manifest(root)
    created: list[str] = list(m.get("plugin", {}).get("files", []))
    had_bepinex = (root / "BepInEx").exists() and not m.get("plugin", {}).get("created_bepinex")
    for z in zips:
        with zipfile.ZipFile(z) as zf:
            for info in zf.infolist():
                name = info.filename.replace("\\", "/")
                if info.is_dir() or not name.strip("/"):
                    continue
                dest = (root / name).resolve()
                if root not in dest.parents:
                    raise ValueError(f"File không an toàn trong {Path(z).name}: {name}")
                rel = dest.relative_to(root).as_posix()
                if dest.exists() and rel not in created:
                    continue  # không đè file đã có sẵn trong game
                dest.parent.mkdir(parents=True, exist_ok=True)
                with zf.open(info) as src, open(dest, "wb") as fh:
                    shutil.copyfileobj(src, fh)
                if rel not in created:
                    created.append(rel)
    m = load_manifest(root)
    m["plugin"] = {"files": created, "created_bepinex": not had_bepinex}
    save_manifest(root, m)
    return created


def uninstall_plugin(root: Path) -> list[Path]:
    root = Path(root)
    m = load_manifest(root)
    plug = m.get("plugin") or {}
    removed = []
    if plug.get("created_bepinex") and (root / "BepInEx").is_dir():
        removed.append(root / "BepInEx")
        shutil.rmtree(root / "BepInEx")
    for rel in plug.get("files", []):
        f = root / rel
        if f.is_file():
            f.unlink()
            removed.append(f)
    (root / "BepInEx" / MANIFEST).unlink(missing_ok=True)
    for rel in plug.get("files", []):
        _prune((root / rel).parent, root)
    return removed
