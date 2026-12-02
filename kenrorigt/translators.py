"""Các backend dịch: Claude (Anthropic API), Google (miễn phí, không chính thức), Ollama (chạy local).

Tất cả có chung giao diện `translate_batch(texts, speakers) -> list[str]`, có cache SQLite
để không dịch lại câu đã dịch, và bảng thuật ngữ (glossary) để giữ tên riêng nhất quán.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import sqlite3
import threading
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


class Cache:
    def __init__(self, path: Path = CACHE_PATH):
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


class Translator:
    name = "base"
    batch_size = 40

    def __init__(self, src: str = "ja", tgt: str = "vi", glossary: dict[str, str] | None = None,
                 cache: Cache | None = None, style: str = ""):
        self.src, self.tgt = src, tgt
        self.glossary = glossary or {}
        self.cache = cache
        self.style = style

    # Lớp con cài đặt hàm này.
    def _translate(self, texts: list[str], speakers: list[str]) -> list[str]:
        raise NotImplementedError

    def translate_batch(self, texts: list[str], speakers: list[str] | None = None) -> list[str]:
        speakers = speakers or [""] * len(texts)
        out: list[str | None] = [None] * len(texts)
        todo: list[int] = []
        for i, t in enumerate(texts):
            if self.cache:
                hit = self.cache.get(Cache.key(self.name, self.src, self.tgt, t))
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
                    self.cache.put(Cache.key(self.name, self.src, self.tgt, texts[i]), r)
        return [o or "" for o in out]

    def translate(self, text: str, speaker: str = "") -> str:
        return self.translate_batch([text], [speaker])[0]

    def _apply_glossary(self, text: str) -> str:
        for k, v in self.glossary.items():
            text = text.replace(k, v)
        return text


class ClaudeTranslator(Translator):
    """Dịch bằng Claude: hiểu ngữ cảnh hội thoại, xưng hô, giữ nguyên mã điều khiển."""

    name = "claude"
    batch_size = 40

    def __init__(self, *a, model: str = "claude-opus-5-5", effort: str = "medium", **kw):
        super().__init__(*a, **kw)
        import anthropic  # import trễ để các backend khác không cần cài anthropic

        self.anthropic = anthropic
        self.client = anthropic.Anthropic()
        self.model = model
        self.effort = effort
        self.history: list[tuple[str, str]] = []  # vài câu gần nhất làm ngữ cảnh (chế độ màn hình)

    def _system(self) -> str:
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

    def _call(self, items: list[dict], context: list[tuple[str, str]]) -> list[str]:
        payload = {"items": items}
        if context:
            payload["previous_lines_for_context_only"] = [{"text": a, "translation": b} for a, b in context]
        schema = {
            "type": "object",
            "properties": {"translations": {"type": "array", "items": {"type": "string"}}},
            "required": ["translations"],
            "additionalProperties": False,
        }
        with self.client.beta.messages.stream(
            model=self.model,
            max_tokens=32000,
            system=[{"type": "text", "text": self._system(), "cache_control": {"type": "ephemeral"}}],
            messages=[{"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
            output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": schema}},
            # Nội dung game người lớn/bạo lực đôi khi bị từ chối: tự chuyển sang model dự phòng.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        ) as stream:
            msg = stream.get_final_message()
        if msg.stop_reason == "refusal":
            raise RuntimeError("Claude từ chối dịch đoạn này (stop_reason=refusal).")
        if msg.stop_reason == "max_tokens":
            raise RuntimeError("Phản hồi bị cắt (max_tokens) — hãy giảm batch size.")
        text = next(b.text for b in msg.content if b.type == "text")
        return json.loads(text)["translations"]

    def _translate(self, texts, speakers):
        items = [{"id": i, "speaker": s, "text": t} if s else {"id": i, "text": t}
                 for i, (t, s) in enumerate(zip(texts, speakers))]
        res = self._call(items, self.history[-6:])
        if len(res) != len(texts):
            # Hiếm khi xảy ra: dịch lại từng câu cho chắc.
            res = [self._call([it], [])[0] for it in items]
        return res

    def translate_live(self, text: str, speaker: str = "") -> str:
        """Dùng cho dịch màn hình: nhớ vài câu trước để dịch có mạch."""
        out = self.translate(text, speaker)
        self.history.append((text, out))
        self.history = self.history[-12:]
        return out

    def ocr_translate_image(self, png_bytes: bytes) -> tuple[str, str]:
        """Đọc chữ trong ảnh chụp khung thoại và dịch trong một lần gọi."""
        import base64

        schema = {
            "type": "object",
            "properties": {"original": {"type": "string"}, "translation": {"type": "string"}},
            "required": ["original", "translation"],
            "additionalProperties": False,
        }
        msg = self.client.beta.messages.create(
            model=self.model,
            max_tokens=4000,
            system=self._system(),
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
            r.raise_for_status()
            res = "".join(seg[0] for seg in r.json()[0] if seg and seg[0])
            out.append(unmask(res, codes))
        return out


class OllamaTranslator(Translator):
    """Model chạy trên máy (Ollama) — miễn phí, offline; chất lượng tuỳ model (vd. qwen2.5)."""

    name = "ollama"
    batch_size = 1

    def __init__(self, *a, model: str = "qwen2.5:7b", host: str = "http://localhost:11434", **kw):
        super().__init__(*a, **kw)
        self.model, self.host = model, host

    def _translate(self, texts, speakers):
        out = []
        src = LANG_NAMES.get(self.src, self.src)
        tgt = LANG_NAMES.get(self.tgt, self.tgt)
        for t, s in zip(texts, speakers):
            masked, codes = mask(t)
            gl = "".join(f"\n{k} = {v}" for k, v in self.glossary.items())
            prompt = (f"Translate this game dialogue from {src} to {tgt}. Keep ⟦n⟧ tokens unchanged. "
                      f"Reply with the translation only.{(' Glossary:' + gl) if gl else ''}\n"
                      f"{(s + ': ') if s else ''}{masked}")
            r = requests.post(f"{self.host}/api/generate",
                              json={"model": self.model, "prompt": prompt, "stream": False}, timeout=120)
            r.raise_for_status()
            out.append(unmask(r.json()["response"].strip(), codes))
        return out


class EchoTranslator(Translator):
    """Không dịch — dùng để thử quy trình extract/inject."""

    name = "echo"

    def _translate(self, texts, speakers):
        return [f"[{self.tgt}] {t}" for t in texts]


BACKENDS = {"claude": ClaudeTranslator, "google": GoogleTranslator,
            "ollama": OllamaTranslator, "echo": EchoTranslator}


def make(backend: str, src: str, tgt: str, glossary_path: str | None = None, use_cache: bool = True,
         **kw) -> Translator:
    glossary = {}
    if glossary_path:
        glossary = json.loads(Path(glossary_path).read_text(encoding="utf-8"))
    cls = BACKENDS[backend]
    cache = Cache() if use_cache and backend != "echo" else None
    return cls(src, tgt, glossary=glossary, cache=cache, **kw)
