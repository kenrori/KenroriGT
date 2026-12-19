import json
from pathlib import Path

import pytest
from PIL import Image, ImageDraw

from kenrorigt import engines, structure, translators
from kenrorigt.cli import main
from kenrorigt.extractors import renpy, rpgmaker_mv, tyrano
from kenrorigt.lookup import LookupResult, match_engine_name
from kenrorigt.project import Project
from kenrorigt.screen.pipeline import StableFrameDetector, TextDeduper, Worker, wait_result


def touch(root: Path, rel: str, content: bytes | str = b"x"):
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(content.encode() if isinstance(content, str) else content)
    return p


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    monkeypatch.setattr(translators, "CACHE_PATH", tmp_path / "home" / "cache.sqlite")


# ---------------- nhận diện engine ----------------
@pytest.mark.parametrize("files,expected", [
    (["renpy/__init__.py", "game/script.rpy", "game/archive.rpa"], "renpy"),
    (["www/js/rpg_core.js", "www/data/System.json", "nw.dll"], "rpgmaker_mv"),
    (["js/rmmz_core.js", "data/System.json"], "rpgmaker_mz"),
    (["Game.rgss3a", "System/RGSS301.dll", "Game.ini"], "rpgmaker_vxace"),
    (["data.xp3", "patch.xp3"], "kirikiri"),
    (["Scene.pck", "Gameexe.dat"], "siglus"),
    (["Game_Data/globalgamemanagers", "UnityPlayer.dll"], "unity"),
    (["Data.wolf"], "wolf"),
    (["data/scenario/first.ks", "tyrano/libs.js"], "tyrano"),
    (["nscript.dat", "arc.nsa"], "nscripter"),
    (["data.win", "options.ini"], "gamemaker"),
    (["MyGame/Content/Paks/MyGame-Windows.pak", "Engine/Binaries/ThirdParty/x.dll"], "unreal"),
])
def test_detect(tmp_path, files, expected):
    for f in files:
        touch(tmp_path, f)
    assert engines.detect(tmp_path)[0].engine.id == expected


def test_detect_by_exe_marker(tmp_path):
    touch(tmp_path, "game.exe", b"MZ" + b"\0" * 100 + b"TVP(KIRIKIRI) Z core")
    det = engines.detect(tmp_path)[0]
    assert det.engine.id == "kirikiri"
    assert any("exe" in ev for ev in det.evidence)


def test_detect_empty(tmp_path):
    assert engines.detect(tmp_path) == []


def test_structure(tmp_path):
    touch(tmp_path, "data.xp3", b"XP3\r\n \n\x1a\x8b\x67\x01" + b"\0" * 2000)
    touch(tmp_path, "scenario/a.ks", "hello")
    out = structure.tree(tmp_path)
    assert "data.xp3" in out and "scenario/" in out
    st = structure.stats(tmp_path)
    assert st["total_files"] == 2 and st["archives"][0][0] == "data.xp3"
    assert "KiriKiri XP3" in structure.peek(tmp_path / "data.xp3")


# ---------------- tra theo tên ----------------
def test_match_engine_name():
    assert match_engine_name("KiriKiri").id == "kirikiri"
    assert match_engine_name("Engine:Unity").id == "unity"
    assert match_engine_name("RPG Maker VX Ace").id == "rpgmaker_vxace"
    assert match_engine_name("Ren'Py").id == "renpy"
    assert match_engine_name("Something Custom") is None


def test_lookup_vndb_parsing(monkeypatch):
    from kenrorigt import lookup

    class R:
        def raise_for_status(self): pass
        def json(self):
            return {"results": [
                {"title": "Steins;Gate", "engine": "N2System", "platforms": ["win"], "vns": [{"id": "v2002", "title": "Steins;Gate"}]},
                {"title": "Steins;Gate (EN)", "engine": "KiriKiri", "platforms": ["win"], "vns": [{"id": "v2002", "title": "Steins;Gate"}]},
                {"title": "Steins;Gate Steam", "engine": "KiriKiri", "platforms": ["win"], "vns": [{"id": "v2002", "title": "Steins;Gate"}]},
            ]}

    class S:
        def post(self, *a, **k): return R()

    res = lookup.lookup_vndb("steins gate", S())
    assert isinstance(res, LookupResult)
    assert res.engines[0] == "KiriKiri" and res.known_engine.id == "kirikiri" and res.is_vn


# ---------------- Ren'Py ----------------
RPY = '''\
define e = Character("Eileen")
label start:
    scene bg room
    "This is narration."
    e happy "Hello, \\"world\\"!"
    e "Hello, \\"world\\"!"
    show eileen happy at left
    play music "audio/theme.ogg"
    menu:
        "Go left":
            jump left
        "Go right" if flag:
            jump right
    $ name = _("Player")
    return
screen info():
    text "Score"
    add "gui/bg.png"
'''


def test_renpy_extract_inject(tmp_path):
    touch(tmp_path, "game/script.rpy", RPY)
    touch(tmp_path, "game/tl/french/script.rpy", 'e "Bonjour"')
    proj = renpy.extract(tmp_path)
    texts = {e.text: e for e in proj.entries}
    assert set(texts) == {"This is narration.", 'Hello, "world"!', "Go left", "Go right", "Player", "Score"}
    assert texts['Hello, "world"!'].speaker == "e"
    assert texts["Go left"].kind == "choice"
    assert texts["Player"].kind == "ui"
    assert "audio/theme.ogg" not in texts and "gui/bg.png" not in texts
    for e in proj.entries:
        e.translation = "VI:" + e.text
    proj.target_lang = "vi"
    out = renpy.inject(proj)[0]
    code = out.read_text(encoding="utf-8")
    assert out.name == "zz_kenrorigt_vi.rpy"
    assert '"Hello, \\"world\\"!": "VI:Hello, \\"world\\"!"' in code
    assert "config.say_menu_text_filter" in code
    # Đoạn python trong file sinh ra phải hợp lệ cú pháp.
    body = code.split("init 999 python:\n", 1)[1]
    compile("\n".join(l[4:] for l in body.splitlines()), "zz", "exec")


# ---------------- RPG Maker MV ----------------
def mv_game(root: Path):
    touch(root, "www/js/rpg_core.js", "")
    touch(root, "www/js/plugins.js", '// Generated by RPG Maker.\n// Do not edit this file directly.\nvar $plugins =\n[\n{"name":"Other","status":true,"description":"","parameters":{}}\n];\n')
    touch(root, "www/data/System.json", json.dumps({
        "gameTitle": "勇者の旅", "elements": ["", "炎"], "skillTypes": ["", "魔法"],
        "weaponTypes": [""], "armorTypes": [""], "equipTypes": ["", "武器"],
        "terms": {"basic": ["レベル"], "commands": ["戦う", None], "params": ["最大HP"],
                  "messages": {"victory": "%1の勝利！"}}}, ensure_ascii=False))
    touch(root, "www/data/Actors.json", json.dumps([None, {"name": "ハロルド", "nickname": "", "profile": "勇者"}], ensure_ascii=False))
    touch(root, "www/data/Map001.json", json.dumps({"displayName": "村", "events": [None, {"pages": [{"list": [
        {"code": 101, "parameters": ["Actor1", 0, 0, 2]},
        {"code": 401, "parameters": ["こんにちは、\\N[1]さん。"]},
        {"code": 401, "parameters": ["いい天気ですね。"]},
        {"code": 102, "parameters": [["はい", "いいえ"], 1]},
        {"code": 402, "parameters": [0, "はい"]},
        {"code": 0, "parameters": []},
    ]}]}]}, ensure_ascii=False))


def test_rpgmaker_mv(tmp_path):
    mv_game(tmp_path)
    assert engines.detect(tmp_path)[0].engine.id == "rpgmaker_mv"
    proj = rpgmaker_mv.extract(tmp_path)
    dlg = [e for e in proj.entries if e.kind == "dialogue"]
    assert len(dlg) == 1 and dlg[0].text == "こんにちは、\\N[1]さん。\nいい天気ですね。" and len(dlg[0].loc) == 2
    assert {"はい", "いいえ", "ハロルド", "勇者", "勇者の旅", "%1の勝利！", "村"} <= {e.text for e in proj.entries}

    for e in proj.entries:
        e.translation = {"こんにちは、\\N[1]さん。\nいい天気ですね。": "Chào \\N[1]. Hôm nay trời thật đẹp nhỉ, đi dạo không?",
                         "はい": "Có"}.get(e.text, "")
    original = (tmp_path / "www/data/Map001.json").read_bytes()
    rpgmaker_mv.inject(proj, wrap=25)
    # Bản gốc không bị đụng tới.
    assert (tmp_path / "www/data/Map001.json").read_bytes() == original
    data = json.loads((tmp_path / "www/data_vi/Map001.json").read_text(encoding="utf-8"))
    lst = data["events"][1]["pages"][0]["list"]
    assert lst[1]["parameters"][0] == "Chào \\N[1]. Hôm nay trời"
    assert lst[2]["parameters"][0] == "thật đẹp nhỉ, đi dạo không?"
    assert lst[3]["parameters"][0] == ["Có", "いいえ"]
    assert lst[4]["parameters"][1] == "Có"
    # Chỉ file có bản dịch được chép sang, plugin được đăng ký đúng một lần.
    assert sorted(p.name for p in (tmp_path / "www/data_vi").iterdir()) == ["Map001.json"]
    plugin = (tmp_path / "www/js/plugins/KenroriGT_vi.js").read_text(encoding="utf-8")
    assert '"Map001.json": 1' in plugin and "../data_vi/" in plugin
    rpgmaker_mv.inject(proj, wrap=25)
    _, plugins = rpgmaker_mv._read_plugins(tmp_path / "www/js/plugins.js")
    assert [p["name"] for p in plugins] == ["Other", "KenroriGT_vi"]

    rpgmaker_mv.remove(proj)
    assert not (tmp_path / "www/data_vi").exists() and not (tmp_path / "www/js/plugins/KenroriGT_vi.js").exists()
    _, plugins = rpgmaker_mv._read_plugins(tmp_path / "www/js/plugins.js")
    assert [p["name"] for p in plugins] == ["Other"]
    assert (tmp_path / "www/data/Map001.json").read_bytes() == original


def test_rpgmaker_plugin_redirect_runs(tmp_path):
    """Chạy thử plugin sinh ra bằng Node với DataManager giả lập."""
    import shutil
    import subprocess

    if not shutil.which("node"):
        pytest.skip("cần node")
    mv_game(tmp_path)
    proj = rpgmaker_mv.extract(tmp_path)
    proj.entries[0].translation = "x"
    rpgmaker_mv.inject(proj)
    code = (tmp_path / "www/js/plugins/KenroriGT_vi.js").read_text(encoding="utf-8")
    harness = ("var calls=[];var DataManager={loadDataFile:function(n,s){calls.push('data/'+s);}};" + code +
               "DataManager.loadDataFile('$dataActors','Actors.json');DataManager.loadDataFile('$dataSystem','System.json');"
               "console.log(JSON.stringify(calls));")
    out = subprocess.run(["node", "-e", harness], capture_output=True, text=True, check=True).stdout
    translated = proj.entries[0].file.split("/")[-1]
    expected = [("data/../data_vi/" if f == translated else "data/") + f for f in ("Actors.json", "System.json")]
    assert json.loads(out) == expected


def test_export_patch(tmp_path):
    import zipfile

    from kenrorigt import extractors

    mv_game(tmp_path / "g")
    proj = rpgmaker_mv.extract(tmp_path / "g")
    for e in proj.entries:
        e.translation = "VI"
    extractors.inject(proj)
    z = extractors.export_patch(proj, tmp_path / "patch.zip")
    names = zipfile.ZipFile(z).namelist()
    assert "www/data_vi/Map001.json" in names and "www/js/plugins/KenroriGT_vi.js" in names
    assert "www/js/plugins.js" not in names and "README_kenrori-localize.txt" in names
    assert "KenroriGT_vi" in zipfile.ZipFile(z).read("README_kenrori-localize.txt").decode()
    assert "www/data/Map001.json" not in names


def test_renpy_remove_and_font(tmp_path):
    touch(tmp_path, "game/script.rpy", RPY)
    font = touch(tmp_path / "fonts", "Vi.ttf", b"FONT")
    proj = renpy.extract(tmp_path)
    proj.entries[0].translation = "VI"
    renpy.inject(proj, font=str(font))
    assert (tmp_path / "game/Vi.ttf").read_bytes() == b"FONT"
    assert [p.name for p in renpy.patch_files(proj)] == ["zz_kenrorigt_vi.rpy", "Vi.ttf"]
    renpy.inject(proj, font=str(font))  # chèn lại không báo lỗi trùng font của chính mình
    renpy.remove(proj)
    assert sorted(p.name for p in (tmp_path / "game").iterdir()) == ["script.rpy"]
    touch(tmp_path, "game/Vi.ttf", b"GAME FONT")
    with pytest.raises(ValueError):
        renpy.inject(proj, font=str(font))
    assert (tmp_path / "game/Vi.ttf").read_bytes() == b"GAME FONT"


def test_fit_lines():
    assert rpgmaker_mv._fit_lines("a\nb\nc", 2, None) == ["a", "b c"]
    assert rpgmaker_mv._fit_lines("a", 3, None) == ["a", "", ""]


# ---------------- Tyrano ----------------
KS = """*start
[cm]
#あかね
こんにちは！[l][r]
今日はいい天気だね。[p]
; comment
[glink text="学校へ行く" target=*school]
[iscript]
var x = "not text";
[endscript]
#
ナレーション。[p]
"""


def test_tyrano(tmp_path):
    touch(tmp_path, "data/scenario/first.ks", KS.encode("cp932"))
    proj = tyrano.extract(tmp_path)
    texts = [(e.text, e.speaker, e.kind) for e in proj.entries]
    assert ("こんにちは！[l][r]", "あかね", "dialogue") in texts
    assert ("学校へ行く", "", "choice") in texts
    assert ("ナレーション。[p]", "", "dialogue") in texts
    assert not any("not text" in t for t, _, _ in texts)
    for e in proj.entries:
        e.translation = "VI " + e.text
    tyrano.inject(proj)
    out = (tmp_path / "data/scenario/first.ks").read_text(encoding="utf-8")
    assert "VI こんにちは！[l][r]" in out and 'text="VI 学校へ行く"' in out and "[iscript]" in out
    tyrano.remove(proj)
    assert (tmp_path / "data/scenario/first.ks").read_bytes() == KS.encode("cp932")
    assert not (tmp_path / "data/scenario/first.ks.bak").exists()


# ---------------- dịch ----------------
def test_mask_roundtrip():
    s = "\\C[2]ハロルド\\C[0]は[r]%sを手に入れた{b}！{/b}"
    m, codes = translators.mask(s)
    assert "\\C[2]" not in m and len(codes) == 6
    assert translators.unmask(m, codes) == s


def test_cache_and_echo(tmp_path):
    cache = translators.Cache(tmp_path / "c.sqlite")

    class Counting(translators.Translator):
        name = "count"
        calls = 0

        def _translate(self, texts, speakers):
            Counting.calls += 1
            return [t.upper() for t in texts]

    tr = Counting("en", "vi", cache=cache)
    assert tr.translate_batch(["a", "b"]) == ["A", "B"]
    assert tr.translate_batch(["a", "b", "c"]) == ["A", "B", "C"]
    assert Counting.calls == 2  # lần 2 chỉ dịch "c"


def test_claude_translator_request(monkeypatch):
    """Kiểm tra request gửi lên Claude và cách đọc phản hồi (không gọi mạng)."""
    import anthropic

    captured = {}

    class Block:
        type = "text"
        text = json.dumps({"translations": ["Xin chào", "Tạm biệt"]})

    class Msg:
        stop_reason = "end_turn"
        content = [Block()]

    class Stream:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def get_final_message(self): return Msg()

    class FakeMessages:
        def stream(self, **kw):
            captured.update(kw)
            return Stream()

    class FakeClient:
        def __init__(self, *a, **k):
            self.beta = type("B", (), {"messages": FakeMessages()})()

    monkeypatch.setattr(anthropic, "Anthropic", FakeClient)
    tr = translators.ClaudeTranslator("ja", "vi", glossary={"ハロルド": "Harold"})
    assert tr.translate_batch(["こんにちは", "さようなら"], ["e", ""]) == ["Xin chào", "Tạm biệt"]
    assert captured["model"] == "claude-opus-5-5"
    assert captured["fallbacks"] == "default"
    assert captured["output_config"]["format"]["type"] == "json_schema"
    assert "ハロルド → Harold" in captured["system"][0]["text"]
    items = json.loads(captured["messages"][0]["content"])["items"]
    assert items[0] == {"id": 0, "speaker": "e", "text": "こんにちは"}


# ---------------- màn hình ----------------
def frame(text: str) -> Image.Image:
    img = Image.new("RGB", (400, 80), "black")
    ImageDraw.Draw(img).text((10, 30), text, fill="white")
    return img


def test_stable_frame_detector():
    d = StableFrameDetector(settle_frames=2)
    a, b = frame("Hello there, this is line one"), frame("Another completely different line!!")
    assert [d.feed(x) for x in (a, a, a, a)] == [False, False, True, False]
    assert [d.feed(x) for x in (b, b, b)] == [False, False, True]


def test_deduper():
    d = TextDeduper()
    assert d.accept("abc") and not d.accept("abc") and not d.accept("  ") and d.accept("xyz")


def test_worker_text():
    w = Worker(translators.EchoTranslator("ja", "vi"))
    w.submit_text("こんにちは")
    r = wait_result(w)
    assert r and r.translation == "[vi] こんにちは"


# ---------------- CLI end-to-end ----------------
def test_cli_flow(tmp_path, capsys):
    mv_game(tmp_path / "g")
    pj = tmp_path / "p.json"
    assert main(["scan", str(tmp_path / "g")]) == 0
    assert "RPG Maker MV" in capsys.readouterr().out
    assert main(["extract", str(tmp_path / "g"), "-o", str(pj)]) == 0
    assert main(["translate", str(pj), "--backend", "echo"]) == 0
    csv = tmp_path / "p.csv"
    assert main(["export", str(pj), str(csv)]) == 0
    csv.write_text(csv.read_text(encoding="utf-8-sig").replace("[vi] はい", "Vâng"), encoding="utf-8-sig")
    assert main(["import", str(pj), str(csv)]) == 0
    assert main(["inject", str(pj)]) == 0
    data = json.loads((tmp_path / "g/www/data_vi/Map001.json").read_text(encoding="utf-8"))
    assert data["events"][1]["pages"][0]["list"][3]["parameters"][0] == ["Vâng", "[vi] いいえ"]
    assert main(["patch", str(pj), str(tmp_path / "p.zip")]) == 0 and (tmp_path / "p.zip").exists()
    assert main(["remove", str(pj)]) == 0
    assert not (tmp_path / "g/www/data_vi").exists()
    assert Project.load(pj).progress()[0] == len(Project.load(pj).entries)


def mz_in_nwjs_subdir(root: Path) -> Path:
    """Như game Steam thật: thư mục ngoài chỉ có launcher, NW.js + RPG Maker MZ nằm trong data/."""
    touch(root, "Launcher.exe", "MZ")
    sub = root / "data"
    for f in ("nw.dll", "package.json", "resources.pak", "locales/ja.pak", "YM.exe"):
        touch(sub, f, "nwjs")
    mv_game(sub / "tmp")  # tái dùng dữ liệu mẫu rồi chuyển sang cấu trúc MZ (js/, data/ ngay trong data/)
    (sub / "tmp/www/js").rename(sub / "js")
    (sub / "tmp/www/data").rename(sub / "data")
    (sub / "js/rpg_core.js").rename(sub / "js/rmmz_core.js")
    return sub


def test_detect_game_in_subdir(tmp_path):
    sub = mz_in_nwjs_subdir(tmp_path / "YARISUTE")
    top = engines.detect(tmp_path / "YARISUTE")[0]
    assert top.engine.id == "rpgmaker_mz" and top.subdir == "data" and Path(top.root) == sub.resolve()
    assert any("data/js/rmmz_core.js" in e for e in top.evidence)
    # tự chọn engine: vẫn tìm ra thư mục con
    assert Path(engines.detect_engine(tmp_path / "YARISUTE", "rpgmaker_mz").root) == sub.resolve()
    # chọn tay ở thư mục ngoài cùng: extractor tự tìm data/
    assert rpgmaker_mv.data_dir(tmp_path / "YARISUTE") == sub / "data"


def test_cli_extract_subdir(tmp_path, capsys):
    sub = mz_in_nwjs_subdir(tmp_path / "G")
    out = tmp_path / "p.json"
    assert main(["extract", str(tmp_path / "G"), "-o", str(out)]) == 0
    assert "thư mục con: data" in capsys.readouterr().out
    proj = Project.load(out)
    assert proj.engine == "rpgmaker_mz" and Path(proj.root).resolve() == sub.resolve() and proj.entries
