"""Các dịch vụ dịch ngoài Claude: gọi HTTP được giả lập, không cần key thật hay mạng."""
import json

import pytest

from kenrorigt import translators
from kenrorigt.cli import main
from kenrorigt.ui import server


class Resp:
    def __init__(self, data, status=200):
        self._data, self.status_code = data, status
        self.ok = status < 400
        self.text = json.dumps(data)

    def json(self):
        return self._data


@pytest.fixture(autouse=True)
def no_env_keys(monkeypatch, tmp_path):
    monkeypatch.setattr(translators, "CACHE_PATH", tmp_path / "cache.sqlite")
    for p in translators.PROVIDERS.values():
        for k in p.key_env:
            monkeypatch.delenv(k, raising=False)


def chat_reply(content, finish="stop"):
    return Resp({"choices": [{"message": {"content": content}, "finish_reason": finish}]})


def test_registry_complete():
    for p in translators.PROVIDERS.values():
        assert p.group in ("ai", "mt", "local") and p.kind in ("claude", "openai", "gemini", "deepl", "google", "echo")
        if p.kind == "openai" and not p.custom_url:
            assert p.base_url.startswith("https://") and p.default_model and p.key_env
    assert translators.get_provider("chatgpt").id == "openai"
    with pytest.raises(KeyError):
        translators.get_provider("khong-co")


def test_parse_translations():
    assert translators.parse_translations('{"translations": ["a", "b"]}', 2) == ["a", "b"]
    assert translators.parse_translations('```json\n{"translations": ["a"]}\n```', 1) == ["a"]
    assert translators.parse_translations('Here you go: ["x", "y"]', 2) == ["x", "y"]
    assert translators.parse_translations('{"translations": ["a"]}', 2) is None
    assert translators.parse_translations("not json", 1) is None


def test_missing_key_message():
    with pytest.raises(translators.TranslateError, match="chưa có API key"):
        translators.make("openai", "ja", "vi", use_cache=False)


def test_openai_compatible(monkeypatch):
    sent = []

    def post(self, url, json=None, headers=None, timeout=None):
        sent.append((url, json, headers))
        user = json["messages"][1]["content"]
        n = len(__import__("json").loads(user.split("\n\n")[0])["items"])
        return chat_reply(__import__("json").dumps({"translations": [f"dịch {i}" for i in range(n)]}))

    monkeypatch.setattr(translators.requests.Session, "post", post)
    tr = translators.make("deepseek", "ja", "vi", api_key="sk-test", glossary={"ハロルド": "Harold"})
    assert tr.translate_batch(["こんにちは", "\\C[2]やあ"], ["ハロルド", ""]) == ["dịch 0", "dịch 1"]
    url, body, headers = sent[0]
    assert url == "https://api.deepseek.com/v1/chat/completions"
    assert body["model"] == "deepseek-chat" and body["response_format"] == {"type": "json_object"}
    assert headers["Authorization"] == "Bearer sk-test"
    system = body["messages"][0]["content"]
    assert "Vietnamese" in system and "ハロルド → Harold" in system
    # lần sau lấy từ cache, không gọi lại
    tr.translate_batch(["こんにちは"], ["ハロルド"])
    assert len(sent) == 1


def test_openai_fallback_one_by_one(monkeypatch):
    """Model nhỏ trả sai số câu: dịch lại từng câu một; bỏ <think> của model suy nghĩ."""
    calls = []

    def post(self, url, json=None, headers=None, timeout=None):
        calls.append(json)
        if len(calls) == 1:
            return chat_reply('{"translations": ["chỉ một"]}')
        return chat_reply(f"<think>hmm</think>câu {len(calls) - 1}")

    monkeypatch.setattr(translators.requests.Session, "post", post)
    tr = translators.make("ollama", "ja", "vi", use_cache=False)
    assert tr.base_url == "http://localhost:11434/v1" and "Authorization" not in tr._headers()
    assert tr.translate_batch(["一", "二"]) == ["câu 1", "câu 2"]
    assert "response_format" not in calls[0]  # Ollama: không ép json_object


def test_openai_retries_without_json_mode(monkeypatch):
    calls = []

    def post(self, url, json=None, headers=None, timeout=None):
        calls.append(dict(json))
        if "response_format" in json:
            return Resp({"error": {"message": "response_format not supported"}}, 400)
        return chat_reply('{"translations": ["ok"]}')

    monkeypatch.setattr(translators.requests.Session, "post", post)
    tr = translators.make("openai", "ja", "vi", api_key="k", model="gpt-x", use_cache=False)
    assert tr.translate("テスト") == "ok"
    assert len(calls) == 2 and calls[0]["model"] == "gpt-x"


def test_http_error_hint(monkeypatch):
    monkeypatch.setattr(translators.requests.Session, "post",
                        lambda *a, **k: Resp({"error": {"message": "Incorrect API key"}}, 401))
    tr = translators.make("openai", "ja", "vi", api_key="bad", use_cache=False)
    with pytest.raises(translators.TranslateError, match="401.*API key sai"):
        tr.translate("テスト")


def test_openai_vision(monkeypatch):
    sent = {}

    def post(self, url, json=None, headers=None, timeout=None):
        sent.update(json)
        return chat_reply('{"original": "先輩", "translation": "Tiền bối"}')

    monkeypatch.setattr(translators.requests.Session, "post", post)
    tr = translators.make("openai", "ja", "vi", api_key="k", use_cache=False)
    assert tr.vision and tr.ocr_translate_image(b"\x89PNG") == ("先輩", "Tiền bối")
    part = sent["messages"][1]["content"][0]
    assert part["type"] == "image_url" and part["image_url"]["url"].startswith("data:image/png;base64,")


def test_gemini(monkeypatch):
    sent = {}

    def post(self, url, json=None, headers=None, timeout=None):
        sent.update(url=url, body=json, headers=headers)
        return Resp({"candidates": [{"content": {"parts": [
            {"text": "nghĩ…", "thought": True}, {"text": '{"translations": ["Xin chào"]}'}]}}]})

    monkeypatch.setattr(translators.requests.Session, "post", post)
    monkeypatch.setenv("GEMINI_API_KEY", "g-key")
    tr = translators.make("gemini", "ja", "vi", model="models/gemini-2.5-pro", use_cache=False)
    assert tr.translate("こんにちは") == "Xin chào"
    assert sent["url"].endswith("/models/gemini-2.5-pro:generateContent")
    assert sent["headers"]["x-goog-api-key"] == "g-key"
    assert sent["body"]["generationConfig"]["responseMimeType"] == "application/json"


def test_gemini_blocked(monkeypatch):
    monkeypatch.setattr(translators.requests.Session, "post",
                        lambda *a, **k: Resp({"promptFeedback": {"blockReason": "SAFETY"}}))
    tr = translators.make("gemini", "ja", "vi", api_key="k", use_cache=False)
    with pytest.raises(translators.TranslateError, match="SAFETY"):
        tr.translate("x")


def test_deepl(monkeypatch):
    sent = {}

    def post(url, json=None, headers=None, timeout=None):
        sent.update(url=url, body=json, headers=headers)
        return Resp({"translations": [{"text": t.replace("やあ", "Chào") } for t in json["text"]]})

    monkeypatch.setattr(translators.requests, "post", post)
    tr = translators.make("deepl", "ja", "vi", api_key="abc:fx", use_cache=False)
    assert tr.translate("\\C[2]やあ") == "\\C[2]Chào"
    assert sent["url"].startswith("https://api-free.deepl.com")
    assert sent["headers"]["Authorization"] == "DeepL-Auth-Key abc:fx"
    assert sent["body"]["target_lang"] == "VI" and sent["body"]["source_lang"] == "JA"
    assert "⟦0⟧" in sent["body"]["text"][0]


def test_cache_separate_per_model(monkeypatch):
    replies = iter(['{"translations": ["A"]}', '{"translations": ["B"]}'])
    monkeypatch.setattr(translators.requests.Session, "post", lambda *a, **k: chat_reply(next(replies)))
    a = translators.make("openai", "ja", "vi", api_key="k", model="m1")
    b = translators.make("openai", "ja", "vi", api_key="k", model="m2")
    assert a.translate("同じ") == "A" and b.translate("同じ") == "B"


def test_cli_providers(capsys):
    assert main(["providers"]) == 0
    out = capsys.readouterr().out
    assert "openai" in out and "gemini" in out and "deepl" in out and "Máy dịch" in out


def test_cli_bad_backend(capsys):
    with pytest.raises(SystemExit):
        main(["translate", "x.json", "--backend", "khong-co"])


# ---------------- giao diện ----------------
@pytest.fixture
def home(tmp_path, monkeypatch):
    h = tmp_path / "home"
    monkeypatch.setattr(server, "HOME", h)
    monkeypatch.setattr(server, "PROJECTS", h / "projects")
    monkeypatch.setattr(server, "SETTINGS", h / "settings.json")
    return h


def test_settings_migrate_v01(home):
    home.mkdir()
    (home / "settings.json").write_text(json.dumps(
        {"backend": "claude", "model": "claude-sonnet-5-5", "api_key": "sk-old", "effort": "high"}))
    s = server.load_settings()
    assert s["models"]["claude"] == "claude-sonnet-5-5" and s["api_keys"]["claude"] == "sk-old"
    pub = server.public_settings(s)
    assert "api_keys" not in pub and pub["keys"]["claude"] == "saved" and pub["model"] == "claude-sonnet-5-5"
    assert "sk-old" not in json.dumps(pub)


def test_settings_per_provider(home):
    server.api_settings_set({"backend": "openai", "provider": "openai", "api_key": "sk-o", "model": "gpt-x"})
    pub = server.api_settings_set({"backend": "ollama", "provider": "ollama", "base_url": "http://pc:11434/v1"})
    assert pub["backend"] == "ollama" and pub["keys"]["openai"] == "saved" and pub["keys"]["ollama"] == "free"
    assert pub["models"]["openai"] == "gpt-x" and pub["base_urls"]["ollama"] == "http://pc:11434/v1"
    assert "sk-o" not in json.dumps(pub)
    pub = server.api_settings_set({"provider": "openai", "clear_api_key": True})
    assert pub["keys"]["openai"] == "none"


def test_api_providers_and_test(home):
    rows = server.api_providers({})["providers"]
    ids = {r["id"] for r in rows}
    assert {"claude", "openai", "gemini", "deepseek", "deepl", "google", "ollama", "lmstudio", "custom"} <= ids
    assert all("api_key" not in r for r in rows)
    server.api_settings_set({"backend": "echo"})
    r = server.api_test({})
    assert r["translation"] == f"[vi] {server.TEST_TEXT}"
    with pytest.raises(translators.TranslateError):
        server.api_test({"provider": "openai"})


def test_screen_start_key_in_env_not_argv(home, monkeypatch):
    seen = {}

    class FakePopen:
        def __init__(self, args, env=None, **kw):
            seen.update(args=args, env=env)

        def poll(self):
            return None

    monkeypatch.setattr(server.subprocess, "Popen", FakePopen)
    server.api_settings_set({"backend": "gemini", "provider": "gemini", "api_key": "g-secret", "model": "gemini-x"})
    server.api_screen_start({"screen_mode": "ocr", "ocr": "ai"})
    assert "g-secret" not in " ".join(seen["args"])
    assert seen["env"]["GEMINI_API_KEY"] == "g-secret"
    assert seen["args"][seen["args"].index("--backend") + 1] == "gemini"
    assert seen["args"][seen["args"].index("--model") + 1] == "gemini-x"
    server.SCREEN["proc"] = None
    server.api_settings_set({"backend": "deepseek", "provider": "deepseek", "api_key": "d"})
    with pytest.raises(ValueError, match="không đọc được ảnh"):
        server.api_screen_start({"screen_mode": "ocr", "ocr": "ai"})


def test_cache_separate_per_project_and_speaker(tmp_path):
    class Counting(translators.Translator):
        name = "count"
        calls = 0

        def _translate(self, texts, speakers):
            Counting.calls += 1
            return [f"{self.cache_scope}:{self.style}:{s}:{t}" for t, s in zip(texts, speakers)]

    cache = translators.Cache(tmp_path / "project-cache.sqlite")
    a = Counting("ja", "vi", cache=cache, cache_scope="game-a", style="school")
    b = Counting("ja", "vi", cache=cache, cache_scope="game-b", style="school")
    c = Counting("ja", "vi", cache=cache, cache_scope="game-a", style="fantasy")
    assert a.translate("同じ", "A") != b.translate("同じ", "A")
    assert a.translate("同じ", "A") != a.translate("同じ", "B")
    assert a.translate("同じ", "A") != c.translate("同じ", "A")
    assert Counting.calls == 4
