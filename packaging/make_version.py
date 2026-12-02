"""Sinh packaging/version_info.txt (thông tin phiên bản hiện trong Properties của file .exe)."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
version = re.search(r'__version__ = "([^"]+)"', (ROOT / "kenrorigt" / "__init__.py").read_text(encoding="utf-8"))[1]
nums = tuple(int(x) for x in re.findall(r"\d+", version)[:4]) + (0,) * 4
v4 = nums[:4]
(Path(__file__).parent / "version_info.txt").write_text(f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers={v4}, prodvers={v4}, mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('CompanyName', 'Kenrori'),
      StringStruct('FileDescription', 'KenroriGT - Kenrori Game Translation'),
      StringStruct('FileVersion', '{version}'),
      StringStruct('InternalName', 'KenroriGT'),
      StringStruct('OriginalFilename', 'KenroriGT.exe'),
      StringStruct('ProductName', 'Kenrori Game Translation'),
      StringStruct('ProductVersion', '{version}')])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
""", encoding="utf-8")
print("version", version)
