"""Các dịch vụ dịch mà Kenrori Localize dùng được.

Ba nhóm:
- AI hiểu ngữ cảnh (LLM): Claude, ChatGPT/OpenAI, Gemini, DeepSeek, Grok, Mistral, Qwen,
  OpenRouter, Groq, và bất kỳ dịch vụ nào có API kiểu OpenAI.
- Máy dịch: DeepL, Google Dịch.
- Chạy trên máy: Ollama, LM Studio.

Tất cả có chung giao diện `translate_batch(texts, speakers) -> list[str]`, có cache SQLite
để không dịch lại câu đã dịch, và bảng thuật ngữ (glossary) để giữ tên riêng nhất quán.
Các dịch vụ ngoài Claude được gọi thẳng qua HTTP (requests), không cần cài SDK riêng.
"""
from __future__ import annotations

import base64
import hashlib
import json
import os
import re
import sqlite3
import threading
from dataclasses import dataclass, field
from pathlib import Path

import requests

LANG_NAMES = {
    "ja": "Japanese", "zh": "Chinese", "zh-CN": "Simplified Chinese", "zh-TW": "Traditional Chinese",
    "ko": "Korean", "en": "English", "vi": "Vietnamese", "auto": "the source language",
}

# Mã điều khiển trong game cần giữ nguyên: \C[2] \N[1] \V[3] \! \. \| \{ \}, [r] [l] [p],
# {b}{/b}, %s %d {0}, <br>.
CODE_RE = re.compile(
    r"(\\[A-Za-z]+\[[^\]]*\]|\\[!.|{}<>^$G]|\[[a-zA-Z_][^\]\n]{0,40}\]|\{/?[a-zA-Z_#][^}\n]{0,30}\}"
    r"|%[sd]|\{\d+\}|<br\s*/?>)"
)

CACHE_PATH = Path(os.environ.get("KENRORIGT_HOME", Path.home() / ".kenrorigt")) / "cache.sqlite"
TIMEOUT = 180


# ======================================================================
# Danh sách nhà cung cấp
# ======================================================================
@dataclass(frozen=True)
class Provider:
    id: str
    name: str
    group: str                     # ai | mt | local
    kind: str                      # claude | openai | gemini | deepl | google | echo
    blurb: str
    default_model: str = ""
    base_url: str = ""
    key_env: tuple[str, ...] = ()  # biến môi trường chứa key (nếu không nhập trong app)
    key_url: str = ""              # trang lấy API key
    needs_key: bool = True
    json_mode: bool = True         # hỗ trợ response_format json_object
    vision: bool = False           # đọc được ảnh (dùng cho "AI đọc màn hình")
    batch_size: int = 40
    custom_url: bool = False       # người dùng tự nhập địa chỉ API
    examples: tuple[str, ...] = field(default=())  # gợi ý tên model, có thể đã cũ: bấm "Tải danh sách model"


PROVIDERS: dict[str, Provider] = {p.id: p for p in [
    Provider("claude", "Claude (Anthropic)", "ai", "claude",
             "Hiểu ngữ cảnh, xưng hô tự nhiên, giữ đúng mã điều khiển.",
             default_model="claude-opus-5-5", key_env=("ANTHROPIC_API_KEY",),
             key_url="https://console.anthropic.com/settings/keys", vision=True,
             examples=("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-fable-5-2")),
    Provider("openai", "ChatGPT (OpenAI)", "ai", "openai",
             "Các model GPT của OpenAI.",
             default_model="gpt-5-mini", base_url="https://api.openai.com/v1", key_env=("OPENAI_API_KEY",),
             key_url="https://platform.openai.com/api-keys", vision=True,
             examples=("gpt-5", "gpt-5-mini", "gpt-4.1")),
    Provider("gemini", "Gemini (Google)", "ai", "gemini",
             "Model Gemini của Google AI Studio, có gói miễn phí giới hạn.",
             default_model="gemini-2.5-flash", base_url="https://generativelanguage.googleapis.com/v1beta",
             key_env=("GEMINI_API_KEY", "GOOGLE_API_KEY"), key_url="https://aistudio.google.com/apikey",
             vision=True, examples=("gemini-2.5-pro", "gemini-2.5-flash")),
    Provider("deepseek", "DeepSeek", "ai", "openai",
             "Rẻ, giỏi tiếng Trung.",
             default_model="deepseek-chat", base_url="https://api.deepseek.com/v1", key_env=("DEEPSEEK_API_KEY",),
             key_url="https://platform.deepseek.com/api_keys", examples=("deepseek-chat", "deepseek-reasoner")),
    Provider("xai", "Grok (xAI)", "ai", "openai",
             "Các model Grok của xAI.",
             default_model="grok-4", base_url="https://api.x.ai/v1", key_env=("XAI_API_KEY",),
             key_url="https://console.x.ai", vision=True, examples=("grok-4",)),
    Provider("mistral", "Mistral", "ai", "openai",
             "Model của Mistral AI (Pháp).",
             default_model="mistral-large-latest", base_url="https://api.mistral.ai/v1",
             key_env=("MISTRAL_API_KEY",), key_url="https://console.mistral.ai/api-keys",
             examples=("mistral-large-latest", "mistral-small-latest")),
    Provider("qwen", "Qwen (Alibaba)", "ai", "openai",
             "Model Qwen qua DashScope quốc tế, giỏi tiếng Trung và Nhật.",
             default_model="qwen-plus", base_url="https://dashscope-intl.aliyuncs.com/compatible-mode/v1",
             key_env=("DASHSCOPE_API_KEY",), key_url="https://modelstudio.console.alibabacloud.com",
             examples=("qwen-max", "qwen-plus", "qwen-turbo")),
    Provider("openrouter", "OpenRouter", "ai", "openai",
             "Một key dùng được hàng trăm model của nhiều hãng.",
             default_model="openai/gpt-5-mini", base_url="https://openrouter.ai/api/v1",
             key_env=("OPENROUTER_API_KEY",), key_url="https://openrouter.ai/keys", vision=True,
             examples=("anthropic/claude-opus-5.5", "google/gemini-2.5-flash", "deepseek/deepseek-chat")),
    Provider("groq", "Groq", "ai", "openai",
             "Chạy model mở (Llama, Qwen…) rất nhanh, có gói miễn phí.",
             default_model="llama-3.3-70b-versatile", base_url="https://api.groq.com/openai/v1",
             key_env=("GROQ_API_KEY",), key_url="https://console.groq.com/keys",
             examples=("llama-3.3-70b-versatile",)),
    Provider("custom", "Dịch vụ khác (API kiểu OpenAI)", "ai", "openai",
             "Bất kỳ dịch vụ nào có API /chat/completions giống OpenAI.",
             key_env=("CUSTOM_API_KEY",), needs_key=False, json_mode=False, custom_url=True),
    Provider("deepl", "DeepL", "mt", "deepl",
             "Máy dịch chất lượng cao, gói miễn phí 500.000 ký tự/tháng. Không hiểu ngữ cảnh nhân vật.",
             key_env=("DEEPL_AUTH_KEY",), key_url="https://www.deepl.com/your-account/keys", batch_size=40),
    Provider("google", "Google Dịch", "mt", "google",
             "Miễn phí, không cần key. Dịch sát chữ, đôi khi bị giới hạn.",
             needs_key=False, batch_size=1),
    Provider("ollama", "Ollama", "local", "openai",
             "Chạy model trên máy bạn: miễn phí, offline. Cần cài Ollama và tải model.",
             default_model="qwen2.5:7b", base_url="http://localhost:11434/v1", needs_key=False,
             json_mode=False, batch_size=10, custom_url=True, examples=("qwen2.5:7b", "qwen2.5:14b", "gemma3:12b")),
    Provider("lmstudio", "LM Studio", "local", "openai",
             "Chạy model trên máy bằng LM Studio (bật Local Server).",
             base_url="http://localhost:1234/v1", needs_key=False, json_mode=False, batch_size=10,
             custom_url=True),
    Provider("echo", "Thử nghiệm (không dịch)", "local", "echo",
             "Chỉ thêm [vi] trước câu gốc, để thử quy trình.", needs_key=False),
]}
ALIASES = {"chatgpt": "openai", "gpt": "openai", "grok": "xai", "google-translate": "google"}


def get_provider(pid: str) -> Provider:
    pid = ALIASES.get(pid, pid)
    if pid not in PROVIDERS:
        raise KeyError(f"Không có dịch vụ dịch '{pid}'. Chọn một trong: {', '.join(PROVIDERS)}")
    return PROVIDERS[pid]


def env_key(p: Provider) -> str:
    return next((os.environ[k] for k in p.key_env if os.environ.get(k)), "")


# ======================================================================
# Tiện ích chung
# ======================================================================
def mask(text: str) -> tuple[str, list[str]]:
    codes: list[str] = []

    def sub(m):
        codes.append(m.group(0))
        return f"⟦{len(codes) - 1}⟧"

    return CODE_RE.sub(sub, text), codes


def unmask(text: str, codes: list[str]) -> str:
    def sub(m):
        i = int(m.group(1))
        return codes[i] if i < len(codes) else m.group(0)

    return re.sub(r"⟦\s*(\d+)\s*⟧", sub, text)


def parse_translations(text: str, n: int) -> list[str] | None:
    """Đọc {"translations": [...]} (hoặc một mảng) từ câu trả lời của model; None nếu sai dạng/sai số lượng."""
    t = text.strip()
    t = re.sub(r"^```(?:json)?\s*|\s*```$", "", t)
    for cand in (t, *re.findall(r"\{.*\}|\[.*\]", t, re.S)):
        try:
            data = json.loads(cand)
        except ValueError:
            continue
        if isinstance(data, dict):
            data = data.get("translations")
        if isinstance(data, list) and len(data) == n and all(isinstance(x, str) for x in data):
            return data
    return None


class TranslateError(RuntimeError):
    pass


def _http_error(r: requests.Response, who: str) -> TranslateError:
    try:
        body = r.json()
        msg = body.get("error", body)
        if isinstance(msg, dict):
            msg = msg.get("message") or json.dumps(msg, ensure_ascii=False)
    except ValueError:
        msg = r.text[:300]
    hint = {401: " (API key sai hoặc chưa nhập)", 403: " (key không có quyền)", 404: " (sai tên model hoặc địa chỉ API)",
            429: " (vượt giới hạn hoặc hết hạn mức, thử lại sau)"}.get(r.status_code, "")
    return TranslateError(f"{who} lỗi {r.status_code}{hint}: {msg}")


class Cache:
    def __init__(self, path: Path | None = None):
        path = path or CACHE_PATH
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS tl (k TEXT PRIMARY KEY, v TEXT)")
        self.lock = threading.Lock()

    @staticmethod
    def key(backend: str, src: str, tgt: str, text: str) -> str:
        return hashlib.sha1(f"{backend}|{src}|{tgt}|{text}".encode()).hexdigest()

    def get(self, k: str) -> str | None:
        with self.lock:
            row = self.db.execute("SELECT v FROM tl WHERE k=?", (k,)).fetchone()
        return row[0] if row else None

    def put(self, k: str, v: str) -> None:
        with self.lock:
            self.db.execute("INSERT OR REPLACE INTO tl VALUES (?,?)", (k, v))
            self.db.commit()


# ======================================================================
# Lớp cơ sở
# ======================================================================
class Translator:
    name = "base"
    batch_size = 40
    vision = False

    def __init__(self, src: str = "ja", tgt: str = "vi", glossary: dict[str, str] | None = None,
                 cache: Cache | None = None, style: str = "", cache_scope: str = ""):
        self.src, self.tgt = src, tgt
        self.glossary = glossary or {}
        self.cache = cache
        self.style = style
        self.cache_scope = cache_scope

    @property
    def cache_name(self) -> str:
        """Bản dịch được cache riêng theo dịch vụ + model."""
        model = getattr(self, "model", "")
        return f"{self.name}:{model}" if model else self.name

    def _translate(self, texts: list[str], speakers: list[str]) -> list[str]:
        raise NotImplementedError

    def _cache_key(self, text: str, speaker: str) -> str:
        # Không dùng lại bản dịch của dự án, người nói hoặc cấu hình khác.
        context = json.dumps({"scope": self.cache_scope, "speaker": speaker,
                              "style": self.style, "glossary": self.glossary,
                              "endpoint": getattr(self, "base_url", ""),
                              "effort": getattr(self, "effort", "")},
                             ensure_ascii=False, sort_keys=True)
        return Cache.key(self.cache_name, self.src, self.tgt, json.dumps([context, text], ensure_ascii=False))

    def translate_batch(self, texts: list[str], speakers: list[str] | None = None) -> list[str]:
        speakers = speakers or [""] * len(texts)
        out: list[str | None] = [None] * len(texts)
        todo: list[int] = []
        for i, t in enumerate(texts):
            if self.cache:
                hit = self.cache.get(self._cache_key(t, speakers[i]))
                if hit is not None:
                    out[i] = hit
                    continue
            todo.append(i)
        for start in range(0, len(todo), self.batch_size):
            idx = todo[start:start + self.batch_size]
            res = self._translate([texts[i] for i in idx], [speakers[i] for i in idx])
            for i, r in zip(idx, res):
                out[i] = r
                if self.cache and r:
                    self.cache.put(self._cache_key(texts[i], speakers[i]), r)
        return [o or "" for o in out]

    def translate(self, text: str, speaker: str = "") -> str:
        return self.translate_batch([text], [speaker])[0]

    def _apply_glossary(self, text: str) -> str:
        for k, v in self.glossary.items():
            text = text.replace(k, v)
        return text


# ======================================================================
# AI (LLM): chung cách viết prompt, gửi theo lô dạng JSON, nhớ ngữ cảnh khi dịch màn hình
# ======================================================================
class LLMTranslator(Translator):
    json_mode = True

    def __init__(self, *a, model: str = "", **kw):
        super().__init__(*a, **kw)
        self.model = model
        self.history: list[tuple[str, str]] = []

    def system_prompt(self) -> str:
        src = LANG_NAMES.get(self.src, self.src)
        tgt = LANG_NAMES.get(self.tgt, self.tgt)
        parts = [
            f"You translate video game text (visual novels, RPGs) from {src} into natural, fluent {tgt}.",
            "Rules:",
            "- Translate every item; keep the same order and count. Never merge or split items.",
            "- Keep game control codes and markup exactly as written, in a sensible position: "
            "things like \\C[2], \\N[1], \\V[3], \\!, \\|, [r], [l], [p], {b}, {/b}, {i}, %s, {0}, <br>, and [variables].",
            "- Keep line breaks (\\n) roughly where they are when the item has several lines.",
            "- Match each character's voice and the relationship between speakers; pick pronouns "
            "accordingly (for Vietnamese: tôi/tớ/mình/anh/em/cậu/ông/bà... as fits).",
            "- Keep honorifics such as -san/-chan/-senpai only if they read naturally; otherwise render the nuance.",
            "- Output only the translations, no notes.",
        ]
        if self.glossary:
            parts.append("Glossary (always use these renderings):")
            parts += [f"- {k} → {v}" for k, v in self.glossary.items()]
        if self.style:
            parts.append(f"Style notes: {self.style}")
        return "\n".join(parts)

    def batch_message(self, items: list[dict], context: list[tuple[str, str]]) -> str:
        payload: dict = {"items": items}
        if context:
            payload["previous_lines_for_context_only"] = [{"text": a, "translation": b} for a, b in context]
        return (json.dumps(payload, ensure_ascii=False) +
                '\n\nReply with JSON only: {"translations": ["...", ...]} with exactly '
                f"{len(items)} strings, in the same order as items.")

    # Lớp con cài đặt: gửi một lượt hỏi, trả về chữ model trả lời.
    def complete(self, system: str, user: str, want_json: bool) -> str:
        raise NotImplementedError

    def complete_image(self, system: str, png: bytes, instruction: str) -> str:
        raise NotImplementedError

    def _translate(self, texts, speakers):
        items = [{"id": i, "speaker": s, "text": t} if s else {"id": i, "text": t}
                 for i, (t, s) in enumerate(zip(texts, speakers))]
        reply = self.complete(self.system_prompt(), self.batch_message(items, self.history[-6:]), True)
        res = parse_translations(reply, len(texts))
        if res is None:
            # Model trả sai dạng hoặc sai số câu (hay gặp ở model nhỏ): dịch từng câu.
            res = [self._translate_one(t, s) for t, s in zip(texts, speakers)]
        return res

    def _translate_one(self, text: str, speaker: str) -> str:
        line = f"{speaker}: {text}" if speaker else text
        msg = ("Translate this one game line. Reply with only the translated text"
               f"{' (without the speaker name)' if speaker else ''}, nothing else.\n\n{line}")
        out = self.complete(self.system_prompt(), msg, False).strip()
        return re.sub(r"^```\w*\s*|\s*```$", "", out).strip()

    def translate_live(self, text: str, speaker: str = "") -> str:
        """Dùng cho dịch màn hình: nhớ vài câu trước để dịch có mạch."""
        out = self.translate(text, speaker)
        self.history.append((text, out))
        self.history = self.history[-12:]
        return out

    def ocr_translate_image(self, png_bytes: bytes) -> tuple[str, str]:
        """Đọc chữ trong ảnh chụp khung thoại và dịch trong một lần gọi."""
        instruction = ("This is a screenshot of a game's text box. Transcribe the dialogue text (and speaker "
                       "name, if shown, as 'Name: text'), then translate it. Reply with JSON only: "
                       '{"original": "...", "translation": "..."}. If there is no readable text, use empty strings.')
        reply = self.complete_image(self.system_prompt(), png_bytes, instruction)
        t = re.sub(r"^```(?:json)?\s*|\s*```$", "", reply.strip())
        m = re.search(r"\{.*\}", t, re.S)
        try:
            data = json.loads(m.group(0) if m else t)
            return str(data.get("original", "")), str(data.get("translation", ""))
        except (ValueError, AttributeError):
            return "", t


class ClaudeTranslator(LLMTranslator):
    """Claude qua SDK chính thức của Anthropic: structured output + tự chuyển model khi bị từ chối."""

    name = "claude"
    batch_size = 40
    vision = True

    def __init__(self, *a, model: str = "", effort: str = "medium", api_key: str = "", **kw):
        super().__init__(*a, model=model or "claude-opus-5-5", **kw)
        import anthropic  # import trễ để các dịch vụ khác không cần cài anthropic

        self.anthropic = anthropic
        self.client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
        self.effort = effort

    def _system(self) -> str:  # giữ tên cũ cho tương thích
        return self.system_prompt()

    def _call(self, items: list[dict], context: list[tuple[str, str]]) -> list[str]:
        schema = {
            "type": "object",
            "properties": {"translations": {"type": "array", "items": {"type": "string"}}},
            "required": ["translations"],
            "additionalProperties": False,
        }
        payload = {"items": items}
        if context:
            payload["previous_lines_for_context_only"] = [{"text": a, "translation": b} for a, b in context]
        with self.client.beta.messages.stream(
            model=self.model,
            max_tokens=32000,
            system=[{"type": "text", "text": self.system_prompt(), "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
            output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": schema}},
            # Nội dung game người lớn/bạo lực đôi khi bị từ chối: tự chuyển sang model dự phòng.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        ) as stream:
            msg = stream.get_final_message()
        if msg.stop_reason == "refusal":
            raise TranslateError("Claude từ chối dịch đoạn này (stop_reason=refusal).")
        if msg.stop_reason == "max_tokens":
            raise TranslateError("Phản hồi bị cắt (max_tokens) — hãy giảm số câu mỗi lô.")
        text = next(b.text for b in msg.content if b.type == "text")
        return json.loads(text)["translations"]

    def _translate(self, texts, speakers):
        items = [{"id": i, "speaker": s, "text": t} if s else {"id": i, "text": t}
                 for i, (t, s) in enumerate(zip(texts, speakers))]
        res = self._call(items, self.history[-6:])
        if len(res) != len(texts):
            res = [self._call([it], [])[0] for it in items]
        return res

    def complete(self, system: str, user: str, want_json: bool) -> str:
        msg = self.client.beta.messages.create(
            model=self.model, max_tokens=16000, system=system,
            messages=[{"role": "user", "content": user}],
            output_config={"effort": self.effort},
            betas=["server-side-fallback-2026-07-01"], fallbacks="default",
        )
        return "".join(b.text for b in msg.content if b.type == "text")

    def ocr_translate_image(self, png_bytes: bytes) -> tuple[str, str]:
        schema = {
            "type": "object",
            "properties": {"original": {"type": "string"}, "translation": {"type": "string"}},
            "required": ["original", "translation"],
            "additionalProperties": False,
        }
        msg = self.client.beta.messages.create(
            model=self.model,
            max_tokens=4000,
            system=self.system_prompt(),
            messages=[{"role": "user", "content": [
                {"type": "image", "source": {"type": "base64", "media_type": "image/png",
                                             "data": base64.b64encode(png_bytes).decode()}},
                {"type": "text", "text": "This is a screenshot of a game's text box. Transcribe the "
                 "dialogue text (and speaker name, if shown, as 'Name: text') into `original`, then "
                 "translate it into `translation`. If there is no readable text, return empty strings."},
            ]}],
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
        if msg.stop_reason == "refusal":
            return "", "(Claude từ chối đoạn này)"
        data = json.loads(next(b.text for b in msg.content if b.type == "text"))
        return data["original"], data["translation"]

    def list_models(self) -> list[str]:
        return [m.id for m in self.client.models.list()]


class OpenAICompatTranslator(LLMTranslator):
    """Mọi dịch vụ có API /chat/completions kiểu OpenAI: OpenAI, DeepSeek, Grok, Mistral, Qwen,
    OpenRouter, Groq, Ollama, LM Studio, và dịch vụ tự nhập địa chỉ."""

    def __init__(self, *a, provider: Provider, model: str = "", api_key: str = "", base_url: str = "", **kw):
        super().__init__(*a, model=model or provider.default_model, **kw)
        self.provider = provider
        self.name = provider.id
        self.batch_size = provider.batch_size
        self.json_mode = provider.json_mode
        self.vision = provider.vision
        self.base_url = (base_url or provider.base_url).rstrip("/")
        self.api_key = api_key or env_key(provider)
        if not self.base_url:
            raise TranslateError(f"{provider.name}: chưa nhập địa chỉ API (vd. https://.../v1).")
        if provider.needs_key and not self.api_key:
            raise TranslateError(f"{provider.name}: chưa có API key. Lấy key tại {provider.key_url}")
        self.session = requests.Session()

    def _headers(self) -> dict:
        h = {"Content-Type": "application/json"}
        if self.api_key:
            h["Authorization"] = f"Bearer {self.api_key}"
        if self.provider.id == "openrouter":
            h["X-Title"] = "Kenrori Localize"
        return h

    def _chat(self, messages: list[dict], want_json: bool) -> str:
        body: dict = {"model": self.model, "messages": messages}
        if want_json and self.json_mode:
            body["response_format"] = {"type": "json_object"}
        r = self.session.post(f"{self.base_url}/chat/completions", json=body, headers=self._headers(),
                              timeout=TIMEOUT)
        if r.status_code == 400 and "response_format" in body:
            # Một số model không nhận json_object: thử lại không ép định dạng.
            body.pop("response_format")
            r = self.session.post(f"{self.base_url}/chat/completions", json=body, headers=self._headers(),
                                  timeout=TIMEOUT)
        if not r.ok:
            raise _http_error(r, self.provider.name)
        choice = r.json()["choices"][0]
        if choice.get("finish_reason") == "content_filter":
            raise TranslateError(f"{self.provider.name} chặn nội dung đoạn này (content_filter).")
        content = choice["message"].get("content") or ""
        if isinstance(content, list):
            content = "".join(c.get("text", "") for c in content if isinstance(c, dict))
        # Model có chế độ suy nghĩ (vd. DeepSeek R1, Qwen3) đôi khi để lại <think>…</think>.
        return re.sub(r"<think>.*?</think>", "", content, flags=re.S).strip()

    def complete(self, system: str, user: str, want_json: bool) -> str:
        return self._chat([{"role": "system", "content": system}, {"role": "user", "content": user}], want_json)

    def complete_image(self, system: str, png: bytes, instruction: str) -> str:
        url = "data:image/png;base64," + base64.b64encode(png).decode()
        return self._chat([{"role": "system", "content": system}, {"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": url}}, {"type": "text", "text": instruction}]}], True)

    def list_models(self) -> list[str]:
        r = self.session.get(f"{self.base_url}/models", headers=self._headers(), timeout=30)
        if not r.ok:
            raise _http_error(r, self.provider.name)
        data = r.json()
        rows = data.get("data", data.get("models", [])) if isinstance(data, dict) else data
        return sorted({(m.get("id") or m.get("name")) for m in rows if isinstance(m, dict)} - {None})


class GeminiTranslator(LLMTranslator):
    """Gemini qua REST API của Google AI Studio."""

    name = "gemini"

    def __init__(self, *a, model: str = "", api_key: str = "", base_url: str = "", **kw):
        p = PROVIDERS["gemini"]
        super().__init__(*a, model=model or p.default_model, **kw)
        self.vision = True
        self.base_url = (base_url or p.base_url).rstrip("/")
        self.api_key = api_key or env_key(p)
        if not self.api_key:
            raise TranslateError(f"Gemini: chưa có API key. Lấy key tại {p.key_url}")
        self.session = requests.Session()

    def _generate(self, system: str, parts: list[dict], want_json: bool) -> str:
        body: dict = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [{"role": "user", "parts": parts}],
        }
        if want_json:
            body["generationConfig"] = {"responseMimeType": "application/json"}
        model = self.model.removeprefix("models/")
        r = self.session.post(f"{self.base_url}/models/{model}:generateContent", json=body,
                              headers={"x-goog-api-key": self.api_key}, timeout=TIMEOUT)
        if not r.ok:
            raise _http_error(r, "Gemini")
        data = r.json()
        cands = data.get("candidates") or []
        if not cands:
            reason = (data.get("promptFeedback") or {}).get("blockReason", "không rõ")
            raise TranslateError(f"Gemini chặn nội dung đoạn này ({reason}).")
        if cands[0].get("finishReason") in ("SAFETY", "PROHIBITED_CONTENT", "BLOCKLIST"):
            raise TranslateError(f"Gemini chặn nội dung đoạn này ({cands[0]['finishReason']}).")
        return "".join(p.get("text", "") for p in (cands[0].get("content") or {}).get("parts", [])
                       if not p.get("thought"))

    def complete(self, system: str, user: str, want_json: bool) -> str:
        return self._generate(system, [{"text": user}], want_json)

    def complete_image(self, system: str, png: bytes, instruction: str) -> str:
        return self._generate(system, [{"inline_data": {"mime_type": "image/png",
                                                         "data": base64.b64encode(png).decode()}},
                                       {"text": instruction}], True)

    def list_models(self) -> list[str]:
        r = self.session.get(f"{self.base_url}/models", headers={"x-goog-api-key": self.api_key},
                             params={"pageSize": 1000}, timeout=30)
        if not r.ok:
            raise _http_error(r, "Gemini")
        return sorted(m["name"].removeprefix("models/") for m in r.json().get("models", [])
                      if "generateContent" in m.get("supportedGenerationMethods", []))


# ======================================================================
# Máy dịch
# ======================================================================
DEEPL_LANG = {"ja": "JA", "zh": "ZH", "zh-CN": "ZH-HANS", "zh-TW": "ZH-HANT", "ko": "KO", "en": "EN", "vi": "VI"}


class DeepLTranslator(Translator):
    name = "deepl"
    batch_size = 40

    def __init__(self, *a, api_key: str = "", **kw):
        super().__init__(*a, **kw)
        self.api_key = api_key or env_key(PROVIDERS["deepl"])
        if not self.api_key:
            raise TranslateError(f"DeepL: chưa có API key. Lấy key tại {PROVIDERS['deepl'].key_url}")
        # Key gói miễn phí kết thúc bằng ":fx" và dùng địa chỉ riêng.
        self.url = ("https://api-free.deepl.com/v2/translate" if self.api_key.endswith(":fx")
                    else "https://api.deepl.com/v2/translate")

    def _translate(self, texts, speakers):
        masked = [mask(self._apply_glossary(t)) for t in texts]
        body = {"text": [m for m, _ in masked], "target_lang": DEEPL_LANG.get(self.tgt, self.tgt.upper())}
        if self.src != "auto":
            body["source_lang"] = DEEPL_LANG.get(self.src, self.src.upper()).split("-")[0]
        r = requests.post(self.url, json=body, headers={"Authorization": f"DeepL-Auth-Key {self.api_key}"},
                          timeout=60)
        if not r.ok:
            raise _http_error(r, "DeepL")
        out = [t["text"] for t in r.json()["translations"]]
        return [unmask(o, codes) for o, (_, codes) in zip(out, masked)]


class GoogleTranslator(Translator):
    """Endpoint web miễn phí của Google Translate (không chính thức, có thể bị giới hạn)."""

    name = "google"
    batch_size = 1
    URL = "https://translate.googleapis.com/translate_a/single"

    def _translate(self, texts, speakers):
        out = []
        for t in texts:
            masked, codes = mask(self._apply_glossary(t))
            r = requests.get(self.URL, params={"client": "gtx", "sl": self.src, "tl": self.tgt,
                                               "dt": "t", "q": masked}, timeout=20)
            if not r.ok:
                raise _http_error(r, "Google Dịch")
            res = "".join(seg[0] for seg in r.json()[0] if seg and seg[0])
            out.append(unmask(res, codes))
        return out


class EchoTranslator(Translator):
    """Không dịch — dùng để thử quy trình extract/inject."""

    name = "echo"

    def _translate(self, texts, speakers):
        return [f"[{self.tgt}] {t}" for t in texts]


# Giữ tên cũ cho mã đang dùng.
def OllamaTranslator(*a, model: str = "", host: str = "", **kw):  # noqa: N802
    base = f"{host.rstrip('/')}/v1" if host else ""
    return OpenAICompatTranslator(*a, provider=PROVIDERS["ollama"], model=model, base_url=base, **kw)


BACKENDS = {"claude": ClaudeTranslator, "google": GoogleTranslator, "ollama": OllamaTranslator,
            "echo": EchoTranslator, "deepl": DeepLTranslator, "gemini": GeminiTranslator}


def make(backend: str, src: str, tgt: str, glossary_path: str | None = None, use_cache: bool = True,
         *, model: str = "", api_key: str = "", base_url: str = "", effort: str = "medium",
         style: str = "", glossary: dict | None = None, cache_scope: str = "") -> Translator:
    p = get_provider(backend)
    if glossary is None:
        glossary = json.loads(Path(glossary_path).read_text(encoding="utf-8")) if glossary_path else {}
    cache = Cache() if use_cache and p.kind != "echo" else None
    common = dict(glossary=glossary, cache=cache, style=style, cache_scope=cache_scope)
    if p.kind == "claude":
        return ClaudeTranslator(src, tgt, model=model, effort=effort, api_key=api_key, **common)
    if p.kind == "openai":
        return OpenAICompatTranslator(src, tgt, provider=p, model=model, api_key=api_key, base_url=base_url, **common)
    if p.kind == "gemini":
        return GeminiTranslator(src, tgt, model=model, api_key=api_key, base_url=base_url, **common)
    if p.kind == "deepl":
        return DeepLTranslator(src, tgt, api_key=api_key, **common)
    if p.kind == "google":
        return GoogleTranslator(src, tgt, **common)
    return EchoTranslator(src, tgt, **common)


def vision_providers() -> list[str]:
    return [p.id for p in PROVIDERS.values() if p.vision]
