"""Cửa sổ dịch nổi (luôn ở trên cùng) để vừa chơi Visual Novel vừa đọc bản dịch.

Chế độ:
  ocr        chọn vùng khung thoại trên màn hình, tự OCR + dịch mỗi khi chữ đổi.
  clipboard  dùng cùng Textractor/LunaHook (bật "Copy to Clipboard"), dịch mỗi khi clipboard đổi.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

from .pipeline import StableFrameDetector, TextDeduper, Worker

CONFIG = Path.home() / ".kenrorigt" / "overlay.json"


def _dpi_aware() -> None:
    # Trên Windows có scale 125–150%, thiếu dòng này thì toạ độ chọn vùng sẽ lệch so với ảnh chụp.
    if sys.platform == "win32":
        try:
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass


def _load_cfg() -> dict:
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_cfg(cfg: dict) -> None:
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(cfg), encoding="utf-8")


class Overlay:
    def __init__(self, worker: Worker, mode: str, interval_ms: int = 250, show_original: bool = True):
        import tkinter as tk

        _dpi_aware()
        self.tk = tk
        self.worker, self.mode, self.interval = worker, mode, interval_ms
        self.cfg = _load_cfg()
        self.region = self.cfg.get("region")
        self.paused = False
        self.show_original = show_original
        self.font_size = self.cfg.get("font_size", 16)
        self.detector = StableFrameDetector()
        self.deduper = TextDeduper()
        self._sct = None

        self.root = root = tk.Tk()
        root.title("Kenrori Localize")
        root.attributes("-topmost", True)
        root.attributes("-alpha", self.cfg.get("alpha", 0.88))
        root.configure(bg="#111")
        root.geometry(self.cfg.get("geometry", "900x170+200+60"))

        bar = tk.Frame(root, bg="#222")
        bar.pack(fill="x")
        btn = dict(bg="#333", fg="#eee", relief="flat", padx=8, activebackground="#555")
        if mode == "ocr":
            tk.Button(bar, text="Chọn vùng", command=self.select_region, **btn).pack(side="left")
            tk.Button(bar, text="Dịch ngay", command=self.force, **btn).pack(side="left")
        self.pause_btn = tk.Button(bar, text="Tạm dừng", command=self.toggle_pause, **btn)
        self.pause_btn.pack(side="left")
        tk.Button(bar, text="Gốc", command=self.toggle_original, **btn).pack(side="left")
        tk.Button(bar, text="A+", command=lambda: self.zoom(2), **btn).pack(side="left")
        tk.Button(bar, text="A-", command=lambda: self.zoom(-2), **btn).pack(side="left")
        self.status = tk.Label(bar, text="", bg="#222", fg="#8a8", anchor="w")
        self.status.pack(side="left", fill="x", expand=True, padx=8)
        tk.Button(bar, text="✕", command=self.quit, **btn).pack(side="right")

        self.orig_lbl = tk.Label(root, text="", bg="#111", fg="#999", justify="left", anchor="w")
        self.tl_lbl = tk.Label(root, text="Đang chờ câu thoại…", bg="#111", fg="#fff",
                               justify="left", anchor="nw")
        self._layout()
        root.bind("<Configure>", lambda e: self._rewrap())
        root.bind("<Escape>", lambda e: self.quit())
        # Kéo để di chuyển cửa sổ.
        for w in (bar, self.tl_lbl, self.orig_lbl):
            w.bind("<ButtonPress-1>", self._drag_start)
            w.bind("<B1-Motion>", self._drag_move)

        if mode == "ocr" and not self.region:
            root.after(300, self.select_region)
        root.after(self.interval, self.tick)
        root.after(100, self.poll_results)

    # ---------- giao diện ----------
    def _layout(self):
        self.orig_lbl.pack_forget()
        self.tl_lbl.pack_forget()
        fam = self.cfg.get("font", "Segoe UI" if sys.platform == "win32" else "DejaVu Sans")
        self.orig_lbl.configure(font=(fam, max(9, self.font_size - 4)))
        self.tl_lbl.configure(font=(fam, self.font_size))
        if self.show_original:
            self.orig_lbl.pack(fill="x", padx=10, pady=(6, 0))
        self.tl_lbl.pack(fill="both", expand=True, padx=10, pady=6)
        self._rewrap()

    def _rewrap(self):
        w = max(200, self.root.winfo_width() - 24)
        self.orig_lbl.configure(wraplength=w)
        self.tl_lbl.configure(wraplength=w)

    def _drag_start(self, e):
        self._dx, self._dy = e.x_root - self.root.winfo_x(), e.y_root - self.root.winfo_y()

    def _drag_move(self, e):
        self.root.geometry(f"+{e.x_root - self._dx}+{e.y_root - self._dy}")

    def zoom(self, d):
        self.font_size = max(8, min(48, self.font_size + d))
        self._layout()

    def toggle_original(self):
        self.show_original = not self.show_original
        self._layout()

    def toggle_pause(self):
        self.paused = not self.paused
        self.pause_btn.configure(text="Tiếp tục" if self.paused else "Tạm dừng")

    def quit(self):
        self.cfg.update(geometry=self.root.geometry(), font_size=self.font_size, region=self.region)
        _save_cfg(self.cfg)
        self.root.destroy()

    # ---------- chọn vùng ----------
    def select_region(self):
        tk = self.tk
        sel = tk.Toplevel(self.root)
        sel.attributes("-fullscreen", True)
        sel.attributes("-alpha", 0.3)
        sel.attributes("-topmost", True)
        sel.configure(bg="black", cursor="crosshair")
        cv = tk.Canvas(sel, bg="black", highlightthickness=0)
        cv.pack(fill="both", expand=True)
        cv.create_text(sel.winfo_screenwidth() // 2, 40, fill="white", font=("Arial", 18),
                       text="Kéo chuột quanh KHUNG THOẠI của game (Esc để huỷ)")
        st = {}

        def down(e):
            st["x"], st["y"] = e.x_root, e.y_root
            st["r"] = cv.create_rectangle(e.x, e.y, e.x, e.y, outline="red", width=3)
            st["ox"], st["oy"] = e.x, e.y

        def move(e):
            if "r" in st:
                cv.coords(st["r"], st["ox"], st["oy"], e.x, e.y)

        def up(e):
            x1, y1 = min(st["x"], e.x_root), min(st["y"], e.y_root)
            x2, y2 = max(st["x"], e.x_root), max(st["y"], e.y_root)
            sel.destroy()
            if x2 - x1 > 20 and y2 - y1 > 10:
                self.region = [x1, y1, x2 - x1, y2 - y1]
                self.detector = StableFrameDetector()
                self.status.configure(text=f"Vùng: {self.region}")

        cv.bind("<ButtonPress-1>", down)
        cv.bind("<B1-Motion>", move)
        cv.bind("<ButtonRelease-1>", up)
        sel.bind("<Escape>", lambda e: sel.destroy())
        sel.focus_force()

    # ---------- vòng lặp ----------
    def grab(self):
        import mss
        from PIL import Image

        if self._sct is None:
            self._sct = mss.mss()
        x, y, w, h = self.region
        shot = self._sct.grab({"left": x, "top": y, "width": w, "height": h})
        return Image.frombytes("RGB", shot.size, shot.bgra, "raw", "BGRX")

    def force(self):
        if self.region:
            self.worker.submit_image(self.grab())
            self.status.configure(text="Đang dịch…")

    def tick(self):
        try:
            if not self.paused:
                if self.mode == "ocr" and self.region:
                    if self.detector.feed(self.grab()):
                        self.worker.submit_image(self.detector.last_emitted)
                        self.status.configure(text="Đang dịch…")
                elif self.mode == "clipboard":
                    try:
                        text = self.root.clipboard_get()
                    except self.tk.TclError:
                        text = ""
                    if self.deduper.accept(text):
                        self.worker.submit_text(text)
                        self.status.configure(text="Đang dịch…")
        except Exception as e:
            self.status.configure(text=f"Lỗi: {e}")
        self.root.after(self.interval, self.tick)

    def poll_results(self):
        import queue

        try:
            while True:
                r = self.worker.outbox.get_nowait()
                if r.error:
                    self.status.configure(text=f"Lỗi: {r.error[:120]}")
                else:
                    self.orig_lbl.configure(text=r.original)
                    self.tl_lbl.configure(text=r.translation)
                    self.status.configure(text="")
        except queue.Empty:
            pass
        self.root.after(100, self.poll_results)

    def run(self):
        self.root.mainloop()
