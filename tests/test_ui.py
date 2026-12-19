import json
import threading
import time
import urllib.parse
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from kenrorigt.ui import server
from test_kenrorigt import mv_game


@pytest.fixture
def srv(tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setattr(server, "HOME", home)
    monkeypatch.setattr(server, "PROJECTS", home / "projects")
    monkeypatch.setattr(server, "SETTINGS", home / "settings.json")
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), server.make_handler("tok"))
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"

    def call(path, body=None, token="tok"):
        req = urllib.request.Request(base + path, headers={"X-Token": token, "Content-Type": "application/json"},
                                     data=None if body is None else json.dumps(body).encode())
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    yield call, base
    httpd.shutdown()


def test_index_has_token(srv):
    _, base = srv
    html = urllib.request.urlopen(base + "/").read().decode()
    assert 'GT_TOKEN = "tok"' in html


def test_rejects_bad_token(srv):
    call, _ = srv
    code, data = call("/api/settings", token="wrong")
    assert code == 403 and "error" in data


def test_full_flow(srv, tmp_path):
    call, _ = srv
    game = tmp_path / "HeroJourney"
    mv_game(game)
    code, r = call("/api/scan", {"target": str(game)})
    assert code == 200 and r["detections"][0]["id"] == "rpgmaker_mv" and r["detections"][0]["extractor"]
    code, r = call("/api/scan", {"target": str(tmp_path / "nope")})
    assert code == 400 and "Không tìm thấy" in r["error"]

    code, p = call("/api/extract", {"path": str(game)})
    assert code == 200 and p["name"] == "HeroJourney" and p["total"] > 0

    call("/api/settings", {"backend": "echo"})
    _, job = call("/api/translate", {"name": "HeroJourney", "limit": 3})
    for _ in range(50):
        _, j = call(f"/api/job?id={job['job']}")
        if j["state"] != "running":
            break
        time.sleep(0.05)
    assert j["state"] == "done" and j["done"] == 3

    _, page = call("/api/entries?name=HeroJourney&status=done")
    assert page["count"] == 3
    first = page["entries"][0]
    call("/api/entry", {"name": "HeroJourney", "id": first["id"], "translation": "Làng Khởi Đầu"})
    _, page = call("/api/entries?name=HeroJourney&q=" + urllib.parse.quote("khởi"))
    assert page["entries"][0]["translation"] == "Làng Khởi Đầu"

    code, r = call("/api/inject", {"name": "HeroJourney"})
    assert code == 200 and r["files"]
    patched = game / "www/data_vi" / first["file"].split("/")[-1]
    assert "Làng Khởi Đầu" in patched.read_text(encoding="utf-8")
    assert "Làng Khởi Đầu" not in (game / first["file"]).read_text(encoding="utf-8")
    assert r["mode"] == "patch"

    code, r = call("/api/patch", {"name": "HeroJourney"})
    assert code == 200 and r["path"].endswith(".zip")
    code, r = call("/api/remove", {"name": "HeroJourney"})
    assert code == 200 and not (game / "www/data_vi").exists()

    # trích xuất lại giữ bản dịch cũ
    _, p = call("/api/extract", {"path": str(game)})
    assert p["done"] == 3


def test_project_name_traversal(srv):
    call, _ = srv
    code, r = call("/api/entries?name=../../etc/passwd")
    assert code == 400


def test_settings_hide_key(srv):
    call, _ = srv
    _, s = call("/api/settings", {"api_key": "sk-ant-secret", "glossary": {"ハロルド": "Harold"}})
    assert "api_key" not in s and s["has_api_key"] and s["glossary"] == {"ハロルド": "Harold"}


def test_extract_subdir_and_manual_engine(srv, tmp_path):
    from test_kenrorigt import mz_in_nwjs_subdir

    call, _ = srv
    mz_in_nwjs_subdir(tmp_path / "YARISUTE")
    code, r = call("/api/scan", {"target": str(tmp_path / "YARISUTE")})
    assert code == 200 and r["detections"][0]["id"] == "rpgmaker_mz" and r["detections"][0]["subdir"] == "data"
    code, p = call("/api/extract", {"path": str(tmp_path / "YARISUTE"), "engine": "rpgmaker_mz"})
    assert code == 200 and p["name"] == "YARISUTE" and p["total"] > 0 and p["root"].endswith("data")
    code, r = call("/api/extract", {"path": str(tmp_path / "YARISUTE"), "engine": "nwjs"})
    assert code == 400 and "Chưa có bộ trích xuất" in r["error"]


def test_same_folder_name_projects_are_isolated(srv, tmp_path):
    call, _ = srv
    a = tmp_path / "a" / "Game"
    b = tmp_path / "b" / "Game"
    mv_game(a)
    mv_game(b)
    call("/api/settings", {"backend": "echo", "style": "school", "glossary": {"A": "One"}})
    code, p = call("/api/extract", {"path": str(a)})
    assert code == 200
    _, page = call("/api/entries?name=" + p["name"])
    entry = page["entries"][0]
    call("/api/entry", {"name": p["name"], "id": entry["id"], "translation": "Only A"})
    call("/api/settings", {"style": "fantasy", "glossary": {"A": "Two"}})
    code, q = call("/api/extract", {"path": str(b)})
    assert code == 200 and p["name"] != q["name"] and q["done"] == 0
    assert q["translation_settings"]["style"] == "fantasy"
    code, p2 = call("/api/extract", {"path": str(a)})
    assert code == 200 and p2["name"] == p["name"] and p2["done"] == 1
    assert p2["translation_settings"]["style"] == "school"
    assert p2["translation_settings"]["glossary"] == {"A": "One"}
    _, page = call("/api/entries?name=" + p["name"])
    assert page["entries"][0]["translation"] == "Only A"
    code, q2 = call("/api/project/settings", {"name": q["name"], "style": "custom",
                                              "glossary": {"B": "Three"}, "backend": "echo"})
    assert code == 200 and q2["translation_settings"]["style"] == "custom"
    _, page = call("/api/entries?name=" + p["name"])
    assert page["summary"]["translation_settings"]["style"] == "school"
    _, projects = call("/api/projects")
    assert len(projects["projects"]) == 2
