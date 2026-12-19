"""Nhận diện engine game từ thư mục cài đặt.

Mỗi engine có một bộ "dấu vân tay": file/thư mục đặc trưng (glob, không phân
biệt hoa thường) và chuỗi byte nằm trong file .exe. Mỗi dấu hiệu khớp được cộng
điểm; engine có điểm cao nhất thắng.
"""
from __future__ import annotations

import fnmatch
import os
from dataclasses import dataclass, field
from pathlib import Path

# Số byte tối đa đọc từ mỗi .exe để tìm chuỗi đặc trưng.
EXE_SCAN_BYTES = 32 * 1024 * 1024
MAX_FILES_INDEXED = 200_000


@dataclass
class Engine:
    id: str
    name: str
    is_vn: bool                      # engine chủ yếu dùng cho Visual Novel
    files: dict[str, int]            # glob (đường dẫn tương đối) -> điểm
    exe_markers: dict[bytes, int] = field(default_factory=dict)
    extractor: str | None = None     # id extractor tích hợp sẵn trong kenrorigt
    method: str = "hook"             # file | plugin | hook | ocr
    tools: list[str] = field(default_factory=list)
    notes: str = ""


ENGINES: list[Engine] = [
    Engine(
        "renpy", "Ren'Py", True,
        {"renpy/*": 6, "game/*.rpy": 5, "game/*.rpyc": 5, "game/*.rpa": 5,
         "*.rpa": 3, "lib/py*-*/*": 1, "game/script_version.txt": 3},
        {b"Ren'Py": 3, b"renpy": 2},
        extractor="renpy", method="file",
        tools=["unrpa (giải nén .rpa)", "unrpyc (dịch ngược .rpyc)",
               "Hệ thống tl/ có sẵn của Ren'Py (renpy.sh . translate vietnamese)"],
        notes="Nếu chỉ có .rpa/.rpyc: giải nén bằng unrpa, dịch ngược bằng unrpyc rồi chạy `kenrori-localize extract`.",
    ),
    Engine(
        "rpgmaker_mv", "RPG Maker MV", False,
        {"www/js/rpg_core.js": 8, "www/data/System.json": 4, "www/js/plugins.js": 2,
         "js/rpg_core.js": 8, "data/System.json": 1, "nw.dll": 1, "www/img/system/*.rpgmvp": 2},
        {b"RPG Maker MV": 2},
        extractor="rpgmaker_mv", method="file",
        tools=["Translator++", "Petschko RPG-Maker-MV-Decrypter (ảnh .rpgmvp)"],
    ),
    Engine(
        "rpgmaker_mz", "RPG Maker MZ", False,
        {"js/rmmz_core.js": 9, "www/js/rmmz_core.js": 9, "data/System.json": 1,
         "img/system/*.png_": 2},
        extractor="rpgmaker_mv", method="file",
        tools=["Translator++"],
    ),
    Engine(
        "rpgmaker_vxace", "RPG Maker VX Ace", False,
        {"Game.rgss3a": 9, "Data/*.rvdata2": 8, "System/RGSS3*.dll": 6, "RGSS30*.dll": 6},
        {b"RGSS3": 2},
        method="file",
        tools=["RPGMakerDecrypter (giải .rgss3a)", "Translator++", "RPG Maker Trans"],
        notes="Dữ liệu là Ruby Marshal (.rvdata2) — dùng Translator++ hoặc RPG Maker Trans.",
    ),
    Engine(
        "rpgmaker_vx", "RPG Maker VX", False,
        {"Game.rgss2a": 9, "Data/*.rvdata": 8, "RGSS2*.dll": 6},
        method="file", tools=["RPGMakerDecrypter", "Translator++"],
    ),
    Engine(
        "rpgmaker_xp", "RPG Maker XP", False,
        {"Game.rgssad": 9, "Data/*.rxdata": 8, "RGSS1*.dll": 6, "RGSS10*.dll": 6},
        method="file", tools=["RPGMakerDecrypter", "Translator++"],
    ),
    Engine(
        "wolf", "WOLF RPG Editor", False,
        {"Data.wolf": 9, "Data/*.wolf": 8, "Data/BasicData/*.dat": 4},
        {b"WOLF RPG": 3},
        method="file", tools=["WolfDec (giải .wolf)", "WolfTrans", "Translator++"],
    ),
    Engine(
        "tyrano", "TyranoScript / TyranoBuilder", True,
        {"data/scenario/*.ks": 8, "tyrano/*": 6, "resources/app/data/scenario/*.ks": 8,
         "resources/app.asar": 1, "data/system/Config.tjs": 3},
        {b"tyrano": 2},
        extractor="tyrano", method="file",
        tools=["asar extract (nếu dữ liệu nằm trong app.asar)"],
    ),
    Engine(
        "kirikiri", "KiriKiri / KAG (krkr2, krkrZ)", True,
        {"*.xp3": 8, "data.xp3": 3, "patch*.xp3": 2, "plugin/*.dll": 1},
        {b"TVP(KIRIKIRI)": 6, b"KIRIKIRI": 4, b"krkr": 2, b"XP3\r\n": 2},
        method="hook",
        tools=["GARbro (mở .xp3)", "KrkrExtract / KrkrzExtract", "Textractor (hook text)"],
        notes="Phần lớn game krkrZ có mã hoá .xp3. Cách nhanh nhất: Textractor + `kenrori-localize screen --mode clipboard`.",
    ),
    Engine(
        "siglus", "SiglusEngine (Key/Visual Arts)", True,
        {"Scene.pck": 9, "Gameexe.dat": 7, "SiglusEngine*.exe": 8},
        {b"SiglusEngine": 6},
        tools=["SiglusExtract", "Textractor"],
    ),
    Engine(
        "reallive", "RealLive / AVG2000", True,
        {"Seen.txt": 8, "Gameexe.ini": 6, "g00/*": 3},
        {b"RealLive": 6},
        tools=["RLDev / Kprl", "Textractor"],
    ),
    Engine(
        "nscripter", "NScripter / ONScripter", True,
        {"nscript.dat": 9, "0.txt": 3, "00.txt": 3, "arc.nsa": 7, "*.nsa": 5, "*.sar": 4},
        {b"NScripter": 6},
        tools=["nsaout (giải .nsa)", "ONScripter-EN", "Textractor"],
    ),
    Engine(
        "bgi", "BGI / Ethornell (Buriko General Interpreter)", True,
        {"BGI.gdb": 9, "sysprg.arc": 7, "data01*.arc": 4, "BGI.exe": 6},
        {b"BGI": 1, b"Buriko": 5},
        tools=["GARbro", "BGI Script Tools", "Textractor"],
    ),
    Engine(
        "catsystem2", "CatSystem2", True,
        {"*.int": 5, "cs2.exe": 6, "config/startup.xml": 3, "scene.int": 7},
        {b"CatSystem2": 6, b"CS2": 1},
        tools=["GARbro", "CatSystem2 Toolkit", "Textractor"],
    ),
    Engine(
        "yuris", "YU-RIS", True,
        {"*.ypf": 8, "ysbin.ypf": 9, "pac/*.ypf": 8},
        {b"YU-RIS": 6, b"yu-ris": 4},
        tools=["GARbro", "YSCM tools", "Textractor"],
    ),
    Engine(
        "artemis", "Artemis Engine", True,
        {"*.pfs": 8, "root.pfs": 9, "system.ini": 1},
        {b"Artemis": 3},
        tools=["GARbro", "Textractor"],
    ),
    Engine(
        "majiro", "Majiro Script Engine", True,
        {"scenario.arc": 7, "*.mjo": 8},
        {b"Majiro": 6},
        tools=["GARbro", "MajiroTools", "Textractor"],
    ),
    Engine(
        "qlie", "QLIE", True,
        {"GameData/*.pack": 8, "GameData/data*.pack": 9},
        {b"QLIE": 3},
        tools=["GARbro", "Textractor"],
    ),
    Engine(
        "softpal", "Softpal / Unison Shift (PAL)", True,
        {"pal.dll": 8, "data.pac": 2, "script.src": 6},
        tools=["GARbro", "Textractor"],
    ),
    Engine(
        "advhd", "AdvHD (Willplus)", True,
        {"Rio.arc": 9, "Rio*.arc": 7, "AdvHD.exe": 9},
        {b"AdvHD": 6},
        tools=["GARbro", "Textractor"],
    ),
    Engine(
        "livemaker", "LiveMaker", True,
        {"*.lsb": 6, "live.dll": 6},
        {b"LiveMaker": 6},
        tools=["pylivemaker", "Textractor"],
    ),
    Engine(
        "lightvn", "Light.vn", True,
        {"*.vndat": 8, "LightApp.exe": 6},
        tools=["Light.vn tools", "Textractor"],
    ),
    Engine(
        "unity", "Unity", False,
        {"UnityPlayer.dll": 9, "*_Data/globalgamemanagers": 6, "*_Data/data.unity3d": 5,
         "*_Data/Managed/Assembly-CSharp.dll": 5, "*_Data/il2cpp_data/*": 3,
         "GameAssembly.dll": 3, "*_Data/StreamingAssets/*": 1},
        {b"UnityPlayer": 3},
        extractor="unity", method="plugin",
        tools=["BepInEx + XUnity.AutoTranslator (Kenrori Localize cài giúp)",
               "AssetStudio / UABEA (xem, sửa asset bằng tay)", "Il2CppDumper (nếu IL2CPP)"],
        notes="Có thể là VN làm bằng Unity (Naninovel, Fungus, Utage...). Kenrori Localize lấy chữ trong asset và chữ hiện ra "
              "khi chơi, bạn dịch và soát rồi chèn dạng patch qua XUnity.AutoTranslator. File gốc không bị sửa.",
    ),
    Engine(
        "unreal", "Unreal Engine", False,
        {"Engine/Binaries/*": 6, "*/Content/Paks/*.pak": 8, "Engine/Content/*": 3,
         "*/Content/Localization/*/*.locres": 5},
        {b"UnrealEngine": 3, b"Unreal Engine": 3},
        method="plugin",
        tools=["FModel / UnrealPak / repak", "UnrealLocres (.locres)", "UE4SS"],
    ),
    Engine(
        "godot", "Godot Engine", False,
        {"*.pck": 6, "project.godot": 6, "data.pck": 3},
        {b"Godot Engine": 6, b"GDPC": 3},
        method="file",
        tools=["gdsdecomp / GDRE Tools", "Godot .po/.csv translation"],
    ),
    Engine(
        "gamemaker", "GameMaker (Studio)", False,
        {"data.win": 9, "options.ini": 1, "*.yydebug": 2},
        {b"GameMaker": 4, b"YoYo": 3},
        tools=["UndertaleModTool"],
    ),
    Engine(
        "nwjs", "NW.js / Electron (HTML5)", False,
        {"package.json": 1, "nw.dll": 3, "resources/app.asar": 4, "locales/*.pak": 1,
         "nw.pak": 3, "resources.pak": 1},
        {b"Electron": 2, b"nwjs": 2},
        method="file",
        tools=["asar extract", "Sửa trực tiếp file JS/JSON"],
        notes="Engine HTML5 bọc ngoài; có thể là RPG Maker, Tyrano, Construct... xem các kết quả khác.",
    ),
    Engine(
        "construct", "Construct 2/3", False,
        {"www/c2runtime.js": 9, "c2runtime.js": 9, "scripts/c3runtime.js": 9, "data.js": 1},
        method="file", tools=["Sửa data.js / lang JSON"],
    ),
    Engine(
        "pixelgm", "Pixel Game Maker MV", False,
        {"Resources/data/info.json": 6, "Resources/img/*": 1},
        method="file", tools=["Translator++"],
    ),
    Engine(
        "srpg", "SRPG Studio", False,
        {"data.dts": 9, "runtime.rts": 9},
        tools=["SRPG Studio Unpacker", "Textractor"],
    ),
    Engine(
        "smilegm", "Smile Game Builder", False,
        {"*.sgbpack": 9, "SmileGameBuilder*": 4},
        tools=["Textractor"],
    ),
]

ENGINE_BY_ID = {e.id: e for e in ENGINES}


@dataclass
class Detection:
    engine: Engine
    score: int
    evidence: list[str]
    root: str = ""      # thư mục chứa game thật (có thể là thư mục con của thư mục người dùng chọn)
    subdir: str = ""    # đường dẫn tương đối của thư mục đó, "" nếu là chính thư mục đã chọn

    @property
    def confidence(self) -> str:
        if self.score >= 12:
            return "cao"
        if self.score >= 6:
            return "trung bình"
        return "thấp"


def _index_files(root: Path) -> list[str]:
    """Danh sách đường dẫn tương đối (dạng posix, chữ thường) của mọi file và thư mục."""
    out: list[str] = []
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = os.path.relpath(dirpath, root)
        rel_dir = "" if rel_dir == "." else rel_dir.replace(os.sep, "/") + "/"
        # Bỏ qua thư mục quá sâu (save, cache trình duyệt...) để chạy nhanh.
        if rel_dir.count("/") > 6:
            dirnames[:] = []
            continue
        for name in dirnames:
            out.append((rel_dir + name + "/").lower())
        for name in filenames:
            out.append((rel_dir + name).lower())
        if len(out) > MAX_FILES_INDEXED:
            break
    return out


def _match(pattern: str, paths: list[str]) -> str | None:
    pat = pattern.lower()
    for p in paths:
        q = p.rstrip("/")
        if fnmatch.fnmatchcase(q, pat) or fnmatch.fnmatchcase(p, pat):
            return p
    return None


def _scan_exes(root: Path, paths: list[str]) -> dict[str, bytes]:
    blobs: dict[str, bytes] = {}
    exes = [p for p in paths if p.endswith(".exe") and p.count("/") <= 1]
    for rel in exes[:8]:
        try:
            with open(root / rel, "rb") as f:
                blobs[rel] = f.read(EXE_SCAN_BYTES)
        except OSError:
            # Đường dẫn đã bị hạ chữ thường; tìm lại tên thật trên hệ thống phân biệt hoa thường.
            real = _find_case_insensitive(root, rel)
            if real:
                with open(real, "rb") as f:
                    blobs[rel] = f.read(EXE_SCAN_BYTES)
    return blobs


def _find_case_insensitive(root: Path, rel: str) -> Path | None:
    cur = root
    for part in rel.split("/"):
        try:
            match = next((c for c in cur.iterdir() if c.name.lower() == part), None)
        except OSError:
            return None
        if match is None:
            return None
        cur = match
    return cur


MAX_SUBDIR_DEPTH = 3
ROOT_HINTS = ("package.json", "index.html", "game/", "www/", "js/", "data/")


def _candidate_prefixes(paths: list[str]) -> list[str]:
    """Thư mục con có thể là gốc của game (game nằm trong data/, app/, Game/…). "" là chính thư mục đã chọn."""
    found: set[str] = set()
    for p in paths:
        q = p.rstrip("/")
        parts = q.split("/")
        if len(parts) < 2 or len(parts) - 1 > MAX_SUBDIR_DEPTH:
            continue
        name = parts[-1] + ("/" if p.endswith("/") else "")
        if name in ROOT_HINTS or name.endswith(".exe") or name.endswith("_data/"):
            found.add("/".join(parts[:-1]) + "/")
    return [""] + sorted(found, key=lambda x: (x.count("/"), x))[:15]


def _score(paths: list[str], blobs: dict[str, bytes]) -> list[Detection]:
    results: list[Detection] = []
    for eng in ENGINES:
        score, evidence, hits = 0, [], set()
        for pattern, pts in eng.files.items():
            if pts <= 0:
                continue
            hit = _match(pattern, paths)
            if hit and hit not in hits:  # một file chỉ tính điểm một lần
                hits.add(hit)
                score += pts
                evidence.append(f"file: {hit}")
        for marker, pts in eng.exe_markers.items():
            if pts <= 0:
                continue
            for exe, blob in blobs.items():
                if marker in blob:
                    score += pts
                    evidence.append(f"exe: {exe} chứa {marker.decode('latin-1')!r}")
                    break
        if score > 0:
            results.append(Detection(eng, score, evidence))
    return results


def detect(root: str | os.PathLike, top: int = 3) -> list[Detection]:
    """Nhận diện engine. Dò cả thư mục con (tối đa 3 cấp), vì nhiều game để phần chạy thật trong data/, app/…"""
    root = Path(root)
    if not root.is_dir():
        raise NotADirectoryError(f"Không phải thư mục: {root}")
    paths = _index_files(root)
    best: dict[str, Detection] = {}
    for prefix in _candidate_prefixes(paths):
        if prefix:
            sub = [p[len(prefix):] for p in paths if p.startswith(prefix) and len(p) > len(prefix)]
            subroot = _find_case_insensitive(root, prefix.rstrip("/"))
            if subroot is None or not subroot.is_dir():
                continue
        else:
            sub, subroot = paths, root
        for d in _score(sub, _scan_exes(subroot, sub)):
            d.root = str(subroot.resolve())
            d.subdir = prefix.rstrip("/")
            if prefix:
                d.evidence = [e.replace("file: ", f"file: {prefix}", 1).replace("exe: ", f"exe: {prefix}", 1)
                              for e in d.evidence]
            old = best.get(d.engine.id)
            if old is None or d.score > old.score:
                best[d.engine.id] = d
    results = sorted(best.values(), key=lambda d: (-d.score, d.subdir.count("/") if d.subdir else -1))
    return results[:top]


def detect_engine(root: str | os.PathLike, engine_id: str) -> Detection | None:
    """Thư mục gốc thật của game cho một engine người dùng tự chọn (None nếu không thấy dấu hiệu)."""
    return next((d for d in detect(root, top=len(ENGINES)) if d.engine.id == engine_id), None)


def resolve_case(root: str | os.PathLike, rel: str) -> Path | None:
    """Tìm đường dẫn thật (giữ hoa thường) từ đường dẫn tương đối đã hạ chữ thường."""
    return _find_case_insensitive(Path(root), rel.rstrip("/"))
