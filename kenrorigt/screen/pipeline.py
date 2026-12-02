"""Logic dịch màn hình, tách khỏi giao diện để dễ kiểm thử.

Luồng OCR: chụp vùng khung thoại -> đợi chữ chạy xong (ảnh đứng yên) -> nếu khác câu trước thì
OCR -> dịch -> hiển thị. Luồng clipboard: Textractor/LunaHook chép câu thoại vào clipboard ->
đọc -> dịch -> hiển thị (chính xác hơn OCR vì lấy text thẳng từ bộ nhớ game).
"""
from __future__ import annotations

import datetime as dt
import queue
import threading
import time
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageChops


def image_diff(a: Image.Image | None, b: Image.Image | None) -> float:
    """Mức khác biệt 0..1 giữa hai ảnh khung thoại.

    Tính trên các điểm "mực" (lệch nhiều so với màu nền) thay vì toàn ảnh, để một dòng chữ
    nhỏ trong khung lớn vẫn được nhận ra là đã đổi câu.
    """
    if a is None or b is None or a.size != b.size:
        return 1.0
    size = (160, 60)
    pa = a.convert("L").resize(size).tobytes()
    pb = b.convert("L").resize(size).tobytes()
    bg_a = sorted(pa)[len(pa) // 2]
    bg_b = sorted(pb)[len(pb) // 2]
    ink = changed = 0
    for x, y in zip(pa, pb):
        if abs(x - bg_a) > 40 or abs(y - bg_b) > 40:
            ink += 1
            if abs(x - y) > 40:
                changed += 1
    return changed / max(ink, 30)


class StableFrameDetector:
    """Báo khi khung thoại đã ĐỔI so với câu trước VÀ đã đứng yên (chữ chạy xong)."""

    def __init__(self, change_threshold: float = 0.15, settle_frames: int = 2):
        self.change_threshold = change_threshold
        self.settle_frames = settle_frames
        self.last_frame: Image.Image | None = None
        self.last_emitted: Image.Image | None = None
        self.still = 0

    def feed(self, frame: Image.Image) -> bool:
        moving = image_diff(self.last_frame, frame) > self.change_threshold
        self.last_frame = frame
        self.still = 0 if moving else self.still + 1
        if self.still >= self.settle_frames and image_diff(self.last_emitted, frame) > self.change_threshold:
            self.last_emitted = frame
            return True
        return False


class TextDeduper:
    """Bỏ qua câu trùng và câu rỗng (Textractor hay gửi lặp)."""

    def __init__(self, min_len: int = 1, max_len: int = 1000):
        self.last = ""
        self.min_len, self.max_len = min_len, max_len

    def accept(self, text: str) -> bool:
        t = (text or "").strip()
        if not (self.min_len <= len(t) <= self.max_len) or t == self.last:
            return False
        self.last = t
        return True


@dataclass
class Result:
    original: str
    translation: str
    error: str = ""


class Worker:
    """Luồng nền: nhận câu gốc (hoặc ảnh) và trả bản dịch qua hàng đợi, không làm đơ giao diện."""

    def __init__(self, translator, ocr=None, log_path: str | Path | None = None):
        self.translator, self.ocr = translator, ocr
        self.inbox: queue.Queue = queue.Queue()
        self.outbox: queue.Queue[Result] = queue.Queue()
        self.log_path = Path(log_path) if log_path else None
        threading.Thread(target=self._run, daemon=True).start()

    def submit_text(self, text: str) -> None:
        self._drop_stale()
        self.inbox.put(("text", text))

    def submit_image(self, img: Image.Image) -> None:
        self._drop_stale()
        self.inbox.put(("image", img))

    def _drop_stale(self) -> None:
        # Người chơi bấm qua nhanh: chỉ dịch câu mới nhất.
        while not self.inbox.empty():
            try:
                self.inbox.get_nowait()
            except queue.Empty:
                break

    def _run(self) -> None:
        while True:
            kind, payload = self.inbox.get()
            try:
                if kind == "image" and self.ocr is not None and self.ocr.engine in ("ai", "claude"):
                    from .ocr import to_png

                    orig, tl = self.translator.ocr_translate_image(to_png(payload))
                else:
                    orig = self.ocr.read(payload) if kind == "image" else payload
                    if not orig.strip():
                        continue
                    fn = getattr(self.translator, "translate_live", self.translator.translate)
                    tl = fn(orig)
                if orig.strip():
                    self.outbox.put(Result(orig, tl))
                    self._log(orig, tl)
            except Exception as e:  # hiển thị lỗi trên overlay thay vì làm sập
                self.outbox.put(Result(payload if isinstance(payload, str) else "", "", str(e)))

    def _log(self, orig: str, tl: str) -> None:
        if self.log_path:
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(f"[{dt.datetime.now():%H:%M:%S}] {orig}\n    → {tl}\n")


def wait_result(worker: Worker, timeout: float = 5.0) -> Result | None:
    end = time.time() + timeout
    while time.time() < end:
        try:
            return worker.outbox.get(timeout=0.05)
        except queue.Empty:
            pass
    return None
