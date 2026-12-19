# -*- mode: python ; coding: utf-8 -*-
# Đóng gói Kenrori Localize thành một file .exe duy nhất:  pyinstaller packaging/kenrori-localize.spec
import os
import sys

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

ROOT = os.path.abspath(os.path.join(SPECPATH, ".."))
hidden = collect_submodules("kenrorigt")
if sys.platform == "win32":
    # OCR có sẵn của Windows (winocr) dùng các module winrt nạp động.
    for pkg in ("winocr", "winrt"):
        try:
            hidden += collect_submodules(pkg)
        except Exception:
            pass

# UnityPy: đọc bundle nén của game Unity (data.unity3d, AssetBundle). Không có thì vẫn chạy, chỉ bỏ qua bundle nén.
datas_extra = []
try:
    hidden += collect_submodules("UnityPy")
    datas_extra += collect_data_files("UnityPy")
except Exception:
    pass

a = Analysis(
    [os.path.join(SPECPATH, "entry.py")],
    pathex=[ROOT],
    datas=[(os.path.join(ROOT, "kenrorigt", "ui", "static"), os.path.join("kenrorigt", "ui", "static"))] + datas_extra,
    hiddenimports=hidden,
    # Các OCR nặng (cần torch/onnx) không đưa vào .exe; ai cần thì cài bản pip.
    excludes=["torch", "manga_ocr", "rapidocr_onnxruntime", "onnxruntime", "matplotlib", "pytest"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="kenrori-localize",
    console=False,
    icon=os.path.join(SPECPATH, "icon.ico"),
    upx=False,
    version=os.path.join(SPECPATH, "version_info.txt") if os.path.exists(os.path.join(SPECPATH, "version_info.txt")) else None,
)
