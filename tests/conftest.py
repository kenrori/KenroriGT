"""Isolate even imports during pytest collection from the user's projects."""
import os
import tempfile

import pytest

_collection_home = tempfile.TemporaryDirectory()
os.environ["KENRORIGT_HOME"] = _collection_home.name


@pytest.fixture(autouse=True)
def isolated_project_home(tmp_path, monkeypatch):
    from kenrorigt import cli, translators
    from kenrorigt.ui import server

    home = tmp_path / "home"
    monkeypatch.setenv("KENRORIGT_HOME", str(home))
    monkeypatch.setattr(server, "HOME", home)
    monkeypatch.setattr(server, "PROJECTS", home / "projects")
    monkeypatch.setattr(server, "SETTINGS", home / "settings.json")
    monkeypatch.setattr(cli, "HOME_DL", home / "downloads")
    monkeypatch.setattr(translators, "CACHE_PATH", home / "cache.sqlite")
