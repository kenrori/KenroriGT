import csv
import json
from uuid import UUID

import pytest

from kenrorigt.cli import main
from kenrorigt.project import Project
from kenrorigt.ui import server
from kenrorigt.extractors import unity
from test_unity import unity_game


def scan(root, script, **opts):
    path = root / "data/scenario/start.ks"
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(script, encoding="utf-8")
    result = server.api_extract(dict(path=str(root), engine="tyrano", **opts))
    return server.project_path(result["name"])


def translate(path):
    p = Project.load(path)
    p.entries[0].translation = "Hồi 100 HP"
    p.save(path)
    return p


@pytest.mark.parametrize("names", [("Game", "Game"), ("A B", "A+B")])
def test_isolated(tmp_path, names):
    a, b = [tmp_path / folder / name for folder, name in zip("AB", names)]
    path = scan(a, "Heal 100 HP")
    original = translate(path)
    other = Project.load(scan(b, "Exit"))
    assert other.progress() == (0, 1)
    assert scan(a, "Heal 100 HP") == path
    assert Project.load(path).progress() == (1, 1)
    assert UUID(Project.load(path).project_id) == UUID(original.project_id) != UUID(other.project_id)
    assert len(server.api_projects({})["projects"]) == 2


def test_languages(tmp_path):
    path = scan(tmp_path, "Heal 100 HP")
    translate(path)
    server.api_settings_set({"tgt": "de"})
    other = scan(tmp_path, "Heal 100 HP")
    assert other != path and Project.load(other).progress() == (0, 1)
    assert main(["translate", str(path), "--backend", "echo", "--to", "en"]) == 1
    assert main(["extract", str(tmp_path), "--engine", "tyrano", "-o", str(path), "--to", "de"]) == 1
    assert Project.load(path).progress() == (1, 1)


@pytest.mark.parametrize("changed", ["*a\n#Ken\nHeal 150 HP", "*a\n#Joe\nHeal 100 HP",
                                      "*b\n#Ken\nHeal 100 HP", "*a\n#Ken\nHeal 100 HP\nHeal 100 HP"])
def test_review(tmp_path, changed):
    path = scan(tmp_path, "*a\n#Ken\nHeal 100 HP")
    translate(path)
    new = Project.load(scan(tmp_path, changed))
    assert new.progress()[0] == 0
    assert new.history[0]["translation"] == "Hồi 100 HP"


def test_anchor(tmp_path):
    path = scan(tmp_path, "Heal 100 HP\nExit")
    translate(path)
    p = Project.load(scan(tmp_path, "New\nHeal 100 HP\nExit"))
    assert [e.translation for e in p.entries] == ["", "Hồi 100 HP", ""]


def test_old_csv(tmp_path, capsys):
    path = scan(tmp_path, "Heal 100 HP")
    f = tmp_path / "old.csv"
    with f.open("w", encoding="utf8", newline="") as stream:
        w = csv.writer(stream)
        w.writerow(["id", "speaker", "kind", "text", "translation"])
        w.writerow([Project.load(path).entries[0].id, "", "dialogue", "Heal 100 HP", "Hồi 100 HP"])
    scan(tmp_path, "Heal 150 HP")
    assert main(["import", str(path), str(f)]) == 1
    assert "xung đột" in capsys.readouterr().out
    assert Project.load(path).progress() == (0, 1)
    scan(tmp_path, "Heal 100 HP")
    assert main(["import", str(path), str(f), "--confirm-legacy"]) == 0
    assert Project.load(path).progress() == (1, 1)


def test_cross_project_and_duplicate_csv(tmp_path):
    p = translate(scan(tmp_path / "A", "Heal 100 HP"))
    out = tmp_path / "p.csv"
    p.export_csv(out)
    q = Project.load(scan(tmp_path / "B", "Heal 100 HP"))
    assert q.import_csv(out) == 0
    q.export_csv(out)
    lines = out.read_text(encoding="utf-8-sig").splitlines()
    out.write_text("\n".join([*lines, lines[1]]), encoding="utf-8")
    assert p.import_csv(out) == 0 and p.entries[0].translation


def test_legacy_json(tmp_path):
    f = tmp_path / "p.json"
    f.write_text(json.dumps(dict(engine="tyrano", root=str(tmp_path), entries=[])))
    p = Project.load(f)
    assert Project.load(f).project_id == p.project_id
    p.save(f)
    assert Project.load(f).project_id == p.project_id


def test_unity_live(tmp_path):
    root = unity_game(tmp_path / "Game")
    body = dict(path=str(root), engine="unity")
    path = server.project_path(server.api_extract(body)["name"])
    from kenrorigt.project import Entry
    p = Project.load(path)
    p.entries.append(Entry(unity.entry_id("Live"), "(khi chơi)", "Live", "Trực tiếp"))
    p.save(path)
    server.api_extract(body)
    assert Project.load(path).entries[-1].translation == "Trực tiếp"


def test_replaced_game_and_stale_edit(tmp_path):
    root = tmp_path / "Game"
    path = scan(root, "Heal 100 HP")
    original = translate(path)
    entry = original.entries[0]
    scan(root, "Heal 150 HP")
    with pytest.raises(ValueError):
        server.api_save_entry(dict(name=path.stem, id=entry.id, signature=original.signature(entry),
                                   translation="Hồi 100 HP"))
    (root / "package.json").write_text('{"name":"new game"}')
    assert scan(root, "Heal 100 HP") != path


def test_branch_context(tmp_path):
    path = scan(tmp_path, '[if exp="f.a"]\nHeal 100 HP\n[endif]')
    translate(path)
    assert Project.load(scan(tmp_path, '[if exp="f.b"]\nHeal 100 HP\n[endif]')).progress() == (0, 1)
