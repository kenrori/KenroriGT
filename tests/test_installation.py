import json
import os
import zipfile

import pytest

from kenrorigt import extractors
from kenrorigt.cli import main
from kenrorigt.extractors import rpgmaker_mv, tyrano, unity
from kenrorigt.ui import server
from test_kenrorigt import mv_game
from test_unity import make_zip, unity_game


def script(root):
    f = root / "data/scenario/start.ks"
    f.parent.mkdir(parents=True)
    f.write_bytes(b"\xef\xbb\xbfHeal 100 HP\r\nExit\r\n")
    p = tyrano.extract(root)
    p.entries[0].translation = "Hồi 100 HP"
    return f, p


@pytest.mark.parametrize("operation", ["inject", "remove", "patch_files"])
def test_external_update(tmp_path, operation):
    f, p = script(tmp_path)
    tyrano.inject(p)
    f.write_bytes(b"Heal 200 HP")
    with pytest.raises(ValueError, match="Xung đột"):
        getattr(tyrano, operation)(p)
    assert f.read_bytes() == b"Heal 200 HP"


def test_legacy_cli(tmp_path):
    f, p = script(tmp_path)
    old = f.with_suffix(".ks.bak")
    old.write_bytes(b"old")
    before = f.read_bytes()
    out = tmp_path / "project.json"
    p.save(out)
    for cmd in ("inject", "remove"):
        assert main([cmd, str(out)]) == 1
        assert f.read_bytes() == before and old.read_bytes() == b"old"


def test_tyrano_cli_update_and_double_remove(tmp_path):
    f, p = script(tmp_path)
    original = f.read_bytes()
    out = tmp_path / "project.json"
    for translation in ("P1", "P2"):
        p.entries[0].translation = translation
        p.save(out)
        assert main(["inject", str(out)]) == 0
        assert f.read_bytes() == original.replace(b"Heal 100 HP", translation.encode())
    for _ in range(2):
        assert main(["remove", str(out)]) == 0
        assert f.read_bytes() == original


@pytest.mark.parametrize("missing", [True, False])
def test_backup_damage(tmp_path, missing):
    f, p = script(tmp_path)
    original = f.read_bytes()
    tyrano.inject(p)
    patched = f.read_bytes()
    backup = next(b for b in tmp_path.rglob("*") if b.is_file() and b.read_bytes() == original)
    if missing:
        backup.unlink()
    else:
        backup.write_bytes(b"bad")
    with pytest.raises(ValueError):
        tyrano.remove(p)
    assert f.read_bytes() == patched


def test_rpg_ui(tmp_path):
    root = tmp_path / "Game"
    mv_game(root)
    foreign = root / "www/data_vi/foreign.json"
    foreign.parent.mkdir()
    backup = root / "www/data/Items.json.bak"
    save = root / "www/save/file1.rpgsave"
    save.parent.mkdir()
    plugin = root / "www/js/plugins.js"
    for path in [foreign, backup, save]:
        path.write_bytes(b"mine")
    original = plugin.read_bytes()
    name = server.api_extract({"path": str(root)})["name"]
    body = {"name": name}
    first = server.api_entries({"name": [name]})["entries"][0]
    for tr in ("P1", "P2"):
        server.api_save_entry(dict(body, id=first["id"], translation=tr))
        server.api_inject(body)
        assert foreign.read_bytes() == b"mine"
    with zipfile.ZipFile(server.api_patch(body)["path"]) as z:
        assert not any(f.endswith(("foreign.json", "plugins.js", ".bak", ".rpgsave")) for f in z.namelist())
    for _ in range(2):
        server.api_remove(body)
        assert plugin.read_bytes() == original
        assert all(p.read_bytes() == b"mine" for p in [foreign, backup, save])
        assert not (root / "www/data/Items.json").exists()


def test_rpg_external_plugin_edit(tmp_path):
    mv_game(tmp_path)
    p = rpgmaker_mv.extract(tmp_path)
    p.entries[0].translation = "P1"
    extractors.inject(p)
    plugin = tmp_path / "www/js/plugins.js"
    plugin.write_bytes(b"external mod")
    with pytest.raises(ValueError, match="Xung đột"):
        extractors.remove(p)
    assert plugin.read_bytes() == b"external mod"
    assert (tmp_path / "www/js/plugins/KenroriGT_vi.js").exists()


def test_interrupted_install(tmp_path, monkeypatch):
    root = tmp_path / "G"
    mv_game(root)
    p = rpgmaker_mv.extract(root)
    p.entries[0].translation = "P1"
    original = (root / "www/js/plugins.js").read_bytes()
    replace = os.replace

    def fail(src, dst):
        if str(dst).endswith("plugins.js"):
            raise OSError("fixture")
        return replace(src, dst)

    with monkeypatch.context() as m:
        m.setattr(os, "replace", fail)
        with pytest.raises(OSError):
            extractors.inject(p)
    assert (root / "www/js/plugins.js").read_bytes() == original
    assert not (root / "www/js/plugins/KenroriGT_vi.js").exists()
    assert not list((root / "www/data_vi").glob("*.json"))
    extractors.inject(p)
    extractors.remove(p)


def test_unity_foreign_and_guide(tmp_path):
    root = unity_game(tmp_path / "Game")
    plugin = make_zip(tmp_path / "Plugin.zip", {"BepInEx/core/BepInEx.dll": "ours"})
    unity.install_plugin(root, [plugin])
    mod = root / "BepInEx/plugins/foreign.dll"
    mod.parent.mkdir(exist_ok=True)
    mod.write_bytes(b"mine")
    p = unity.extract(root)
    p.entries[0].translation = "P1"
    extractors.inject(p)
    with zipfile.ZipFile(extractors.export_patch(p, tmp_path / "out.zip")) as z:
        assert not any("foreign" in f for f in z.namelist())
        guide = z.read(next(f for f in z.namelist() if "README" in f)).decode()
        assert "Xoá thư mục BepInEx" not in guide and "SHA-256" in guide
    for _ in range(2):
        extractors.remove(p)
        assert mod.read_bytes() == b"mine"


def test_legacy_unity_manifest_is_not_authority(tmp_path):
    root = unity_game(tmp_path / "Game")
    manifest = root / "BepInEx" / unity.MANIFEST
    manifest.parent.mkdir()
    manifest.write_text(json.dumps({"plugin": {"created_bepinex": True, "files": ["Game.exe"]}}))
    with pytest.raises(ValueError, match="Xung đột"):
        unity.uninstall_plugin(root)
    assert (root / "Game.exe").exists() and manifest.exists()
