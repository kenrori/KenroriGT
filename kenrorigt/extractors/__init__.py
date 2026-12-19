"""Bộ trích xuất / chèn bản dịch theo engine."""
from __future__ import annotations

from pathlib import Path

from ..project import Project, game_key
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
            "Hãy dùng chế độ dịch màn hình (kenrori-localize screen) hoặc công cụ gợi ý trong `kenrori-localize detect`."
        )
    return mod


def extract(engine_id: str, root: str | Path, src: str = "ja", tgt: str = "vi") -> Project:
    mod = get(engine_id)
    project = unity.extract(root, src=src, tgt=tgt) if mod is unity else mod.extract(root)
    project.engine = engine_id
    project.source_lang, project.target_lang = src, tgt
    project.installation = game_key(Path(root), engine_id)
    return project


def mode(engine_id: str) -> str:
    """"patch": bản dịch nằm riêng, file gốc không đổi. "replace": sửa file gốc (có nhật ký và bản sao lưu)."""
    return get(engine_id).MODE


def remove(proj: Project) -> list[Path]:
    """Gỡ bản dịch khỏi game, đưa game về đúng bản gốc."""
    return get(proj.engine).remove(proj)


README_PATCH = """Bản dịch {lang} cho {game}
Tạo bởi Kenrori Localize — engine: {engine}

CÀI ĐẶT
  Đóng game. Giải nén vào thư mục tạm, đối chiếu SHA-256 với SHA256SUMS.txt.
  Chỉ sao chép tệp mới. Nếu trùng tên, dừng để kiểm tra phiên bản và sao lưu riêng.
  Ghi lại tệp đã tạo và tệp đã thay thế cùng bản sao gốc đúng phiên bản.
  {install}

GỠ BẢN DỊCH
  Chỉ gỡ tệp đã ghi nhận khi cài và còn khớp SHA-256. Nếu khác, dừng để kiểm tra.
  Xóa riêng tệp đã tạo. Khôi phục tệp đã thay bằng bản sao gốc đã xác minh.
  {uninstall}
"""
INSTALL = {
    "renpy": ("Chép tệp dịch và font đi kèm vào game/.", "Kiểm tra tệp zz_kenrorigt_{lang}.rpy và font."),
    "rpgmaker_mv": ("Chép các tệp trong {out}/ và plugin vào đúng vị trí. Sao lưu js/plugins.js. "
                    'Trong mảng $plugins, thêm {{"name":"KenroriGT_{lang}","status":true,"description":"",'
                    '"parameters":{{}}}} ở cuối, ngăn cách bằng dấu phẩy nếu đã có plugin khác.',
                    "Gỡ riêng mục KenroriGT_{lang} trong js/plugins.js. Giữ nguyên các plugin khác và thư mục chung."),
    "tyrano": ("Đối chiếu bản game sạch và sao lưu từng tệp .ks trước khi thay.",
               "Khôi phục từng tệp .ks đã thay từ bản sao đúng phiên bản."),
    "unity": ("Cần XUnity.AutoTranslator và BepInEx phù hợp. Kiểm tra cấu hình trước khi dùng.",
              "Giữ nguyên thư mục BepInEx dùng chung, các mod và cấu hình riêng. "
              "Chỉ gỡ từng tệp plugin nếu chính lần cài này tạo ra và mod khác không cần."),
}
INSTALL["rpgmaker_mz"] = INSTALL["rpgmaker_mv"]


def export_patch(proj: Project, zip_path: str | Path) -> Path:
    """Đóng gói các file của bản dịch (đường dẫn tương đối như trong game) thành .zip để chia sẻ."""
    import zipfile
    import hashlib

    root = Path(proj.root)
    files = get(proj.engine).patch_files(proj)
    if not files:
        raise ValueError("Chưa có bản dịch trong game. Hãy chèn bản dịch vào game trước.")
    out_dir = ""
    if proj.engine.startswith("rpgmaker"):
        out_dir = next((f.parent.relative_to(root).as_posix() for f in files if f.suffix == ".json"), "data_" + proj.target_lang)
    install, uninstall = (t.format(lang=proj.target_lang, out=out_dir) for t in INSTALL[proj.engine])
    zip_path = Path(zip_path)
    if zip_path.suffix.lower() != ".zip" or zip_path.is_symlink():
        raise ValueError("Hãy chọn một đường dẫn ZIP riêng.")
    zip_path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as z:
        sums = []
        for f in files:
            data = f.read_bytes()
            name = f.relative_to(root).as_posix()
            sums.append(f"{hashlib.sha256(data).hexdigest()}  {name}")
            z.writestr(name, data)
        for arc, data in getattr(get(proj.engine), "patch_extra", lambda _p: {})(proj).items():
            sums.append(f"{hashlib.sha256(data.encode()).hexdigest()}  {arc}")
            z.writestr(arc, data)
        z.writestr("SHA256SUMS.txt", "\n".join(sums) + "\n")
        z.writestr("README_kenrori-localize.txt", README_PATCH.format(
            lang=proj.target_lang, game=root.name, engine=proj.engine, install=install, uninstall=uninstall))
    return zip_path


def inject(proj: Project, **opts) -> list[Path]:
    mod = get(proj.engine)
    if mod is renpy:
        return renpy.inject(proj, font=opts.get("font"))
    if mod is rpgmaker_mv:
        return rpgmaker_mv.inject(proj, wrap=opts.get("wrap"))
    return mod.inject(proj)
