"""Bộ trích xuất / chèn bản dịch theo engine."""
from __future__ import annotations

from pathlib import Path

from ..project import Project
from . import renpy, rpgmaker_mv, tyrano, unity

EXTRACTORS = {
    "renpy": renpy,
    "rpgmaker_mv": rpgmaker_mv,
    "rpgmaker_mz": rpgmaker_mv,
    "tyrano": tyrano,
    "unity": unity,
}


def get(engine_id: str):
    mod = EXTRACTORS.get(engine_id)
    if mod is None:
        raise KeyError(
            f"Chưa có bộ trích xuất cho engine '{engine_id}'. "
            "Hãy dùng chế độ dịch màn hình (kenrorigt screen) hoặc công cụ gợi ý trong `kenrorigt detect`."
        )
    return mod


def extract(engine_id: str, root: str | Path, src: str = "ja", tgt: str = "vi") -> Project:
    mod = get(engine_id)
    if mod is unity:
        return unity.extract(root, src=src, tgt=tgt)
    return mod.extract(root)


def mode(engine_id: str) -> str:
    """"patch": bản dịch nằm riêng, file gốc không đổi. "replace": sửa file gốc (có sao lưu .bak)."""
    return get(engine_id).MODE


def remove(proj: Project) -> list[Path]:
    """Gỡ bản dịch khỏi game, đưa game về đúng bản gốc."""
    return get(proj.engine).remove(proj)


README_PATCH = """Bản dịch {lang} cho {game}
Tạo bởi KenroriGT (Kenrori Game Translation) — engine: {engine}

CÀI ĐẶT
  Giải nén toàn bộ vào thư mục game (nơi có file .exe), chọn "Ghi đè" khi được hỏi.
  {install}

GỠ BẢN DỊCH
  {uninstall}
"""
INSTALL = {
    "renpy": ("File gốc của game không bị thay đổi.",
              "Xoá file game/zz_kenrorigt_{lang}.rpy (và file font đi kèm nếu có)."),
    "rpgmaker_mv": ("Dữ liệu gốc trong thư mục data/ không bị thay đổi; bản dịch nằm trong {out}/ "
                    "và được bật bằng plugin KenroriGT_{lang}.",
                    "Mở js/plugins.js, đổi \"status\":true của KenroriGT_{lang} thành false, "
                    "hoặc xoá thư mục {out}/ và file js/plugins/KenroriGT_{lang}.js."),
    "tyrano": ("Patch này thay thế một số file kịch bản .ks. Hãy sao lưu thư mục data/scenario trước khi cài.",
               "Chép lại các file .ks từ bản sao lưu."),
}
INSTALL["rpgmaker_mz"] = INSTALL["rpgmaker_mv"]
INSTALL["unity"] = (
    "File gốc của game không bị thay đổi. Bản dịch nằm trong BepInEx/Translation/{lang}/Text/KenroriGT.txt và "
    "được plugin XUnity.AutoTranslator hiển thị khi chơi. Nếu patch không kèm BepInEx, hãy cài BepInEx và "
    "XUnity.AutoTranslator trước. Trong game: Alt+T bật/tắt bản dịch, Alt+0 mở bảng của XUnity.",
    "Xoá thư mục BepInEx và các file winhttp.dll, doorstop_config.ini, .doorstop_version (nếu có) "
    "trong thư mục game.")


def export_patch(proj: Project, zip_path: str | Path) -> Path:
    """Đóng gói các file của bản dịch (đường dẫn tương đối như trong game) thành .zip để chia sẻ."""
    import zipfile

    root = Path(proj.root)
    files = get(proj.engine).patch_files(proj)
    if not files:
        raise ValueError("Chưa có bản dịch trong game. Hãy chèn bản dịch vào game trước.")
    out_dir = ""
    if proj.engine.startswith("rpgmaker"):
        out_dir = next((f.parent.relative_to(root).as_posix() for f in files if f.suffix == ".json"), "data_" + proj.target_lang)
    install, uninstall = (t.format(lang=proj.target_lang, out=out_dir) for t in INSTALL[proj.engine])
    zip_path = Path(zip_path)
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        for f in files:
            z.write(f, f.relative_to(root).as_posix())
        for arc, data in getattr(get(proj.engine), "patch_extra", lambda _p: {})(proj).items():
            z.writestr(arc, data)
        z.writestr("README_KenroriGT.txt", README_PATCH.format(
            lang=proj.target_lang, game=root.name, engine=proj.engine, install=install, uninstall=uninstall))
    return zip_path


def inject(proj: Project, **opts) -> list[Path]:
    mod = get(proj.engine)
    if mod is renpy:
        return renpy.inject(proj, font=opts.get("font"))
    if mod is rpgmaker_mv:
        return rpgmaker_mv.inject(proj, wrap=opts.get("wrap"))
    return mod.inject(proj)
