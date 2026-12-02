"""Các engine OCR cho chế độ dịch màn hình. Mỗi engine import trễ để chỉ cần cài cái mình dùng.

- winocr     : OCR có sẵn của Windows 10/11 (pip install winocr; cần gói ngôn ngữ Nhật trong Windows)
- manga-ocr  : chính xác nhất cho tiếng Nhật dọc/ngang (pip install manga-ocr; nặng, cần torch)
- rapidocr   : nhanh, tốt cho Trung/Nhật (pip install rapidocr-onnxruntime)
- tesseract  : phổ biến (cài Tesseract + gói jpn/chi_sim; pip install pytesseract)
- ai         : gửi ảnh cho AI (Claude, GPT, Gemini, Grok…) đọc + dịch luôn một lần (chính xác, tốn phí API)
"""
from __future__ import annotations

import io

from PIL import Image, ImageOps

TESS_LANG = {"ja": "jpn", "zh": "chi_sim", "zh-CN": "chi_sim", "zh-TW": "chi_tra", "ko": "kor", "en": "eng"}
WIN_LANG = {"ja": "ja", "zh": "zh-Hans-CN", "zh-CN": "zh-Hans-CN", "zh-TW": "zh-Hant-TW", "ko": "ko", "en": "en-US"}


def preprocess(img: Image.Image, scale: float = 2.0) -> Image.Image:
    g = ImageOps.grayscale(img)
    if scale != 1:
        g = g.resize((int(g.width * scale), int(g.height * scale)), Image.LANCZOS)
    # Chữ sáng trên nền tối (rất phổ biến ở VN) -> đảo màu cho OCR dễ đọc.
    if sum(g.getdata()) / (g.width * g.height) < 110:
        g = ImageOps.invert(g)
    return ImageOps.autocontrast(g)


def clean(text: str, lang: str) -> str:
    text = text.strip()
    if lang in ("ja", "zh", "zh-CN", "zh-TW"):
        # OCR hay chèn khoảng trắng giữa các chữ CJK.
        text = "".join(text.split())
    return text


class OCR:
    def __init__(self, engine: str, lang: str):
        self.engine, self.lang = engine, lang
        self._impl = None
        if engine == "manga-ocr":
            from manga_ocr import MangaOcr

            self._impl = MangaOcr()
        elif engine == "rapidocr":
            from rapidocr_onnxruntime import RapidOCR

            self._impl = RapidOCR()
        elif engine == "tesseract":
            import pytesseract

            self._impl = pytesseract
        elif engine == "winocr":
            import winocr

            self._impl = winocr
        elif engine in ("ai", "claude"):
            self.engine = "ai"
        else:
            raise ValueError(f"OCR engine không hỗ trợ: {engine}")

    def read(self, img: Image.Image) -> str:
        if self.engine == "manga-ocr":
            return clean(self._impl(img), self.lang)
        if self.engine == "rapidocr":
            import numpy as np

            result, _ = self._impl(np.array(img.convert("RGB")))
            return clean("".join(r[1] for r in (result or [])), self.lang)
        if self.engine == "tesseract":
            lang = TESS_LANG.get(self.lang, "eng")
            return clean(self._impl.image_to_string(preprocess(img), lang=lang), self.lang)
        if self.engine == "winocr":
            res = self._impl.recognize_pil_sync(img.convert("RGBA"), WIN_LANG.get(self.lang, "en-US"))
            return clean(res["text"], self.lang)
        raise RuntimeError("Engine 'ai' đọc ảnh trực tiếp qua translator.ocr_translate_image")


def to_png(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()
