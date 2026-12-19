"""Điểm khởi chạy của bản kenrori-localize.exe (đóng gói bằng PyInstaller, không có cửa sổ console).

- Mở không tham số  -> giao diện đồ hoạ.
- Chạy từ cmd kèm tham số (vd. `kenrori-localize.exe scan "D:\\Games\\X"`) -> in kết quả ra cmd đó.
- Mọi thông báo/lỗi khác ghi vào ~/.kenrorigt/kenrori-localize.log (hoặc file trong KENRORIGT_LOG).
"""
import os
import sys
from pathlib import Path


def _setup_output() -> None:
    if sys.stdout is not None and sys.stderr is not None:
        return
    if len(sys.argv) > 1 and sys.platform == "win32" and not os.environ.get("KENRORIGT_LOG"):
        import ctypes

        if ctypes.windll.kernel32.AttachConsole(-1):  # gắn vào cmd đang mở
            out = open("CONOUT$", "w", encoding="utf-8", buffering=1)
            sys.stdout = sys.stdout or out
            sys.stderr = sys.stderr or out
            return
    log = os.environ.get("KENRORIGT_LOG")
    if not log:
        home = Path(os.environ.get("KENRORIGT_HOME", Path.home() / ".kenrorigt"))
        home.mkdir(parents=True, exist_ok=True)
        log = home / "kenrori-localize.log"
    f = open(log, "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or f
    sys.stderr = sys.stderr or f


_setup_output()

from kenrorigt.cli import main  # noqa: E402

sys.exit(main())
