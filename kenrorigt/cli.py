"""Dòng lệnh Kenrori Localize."""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from . import engines, structure

HOME_DL = Path(os.environ.get("KENRORIGT_HOME", Path.home() / ".kenrorigt")) / "downloads"

VN_ADVICE = """\
→ Đây là Visual Novel: có thể vừa chơi vừa dịch bằng overlay:
    kenrori-localize screen --mode clipboard   (khuyên dùng, kèm Textractor/LunaHook: lấy text thẳng từ game)
    kenrori-localize screen --mode ocr         (không cần hook: chọn vùng khung thoại, OCR + dịch)"""


def _print_engine(det: engines.Detection | None, eng: engines.Engine) -> None:
    head = f"Engine: {eng.name}"
    if det:
        head += f"   (độ tin cậy {det.confidence}, điểm {det.score})"
    print(head)
    if det:
        for ev in det.evidence[:6]:
            print(f"   · {ev}")
    method = {"file": "trích xuất lời thoại, dịch rồi chèn lại dạng patch", "plugin": "plugin dịch trong game",
              "hook": "hook text / dịch màn hình", "ocr": "dịch màn hình (OCR)"}[eng.method]
    print(f"Cách dịch phù hợp: {method}")
    if eng.extractor:
        print(f"   ✓ Kenrori Localize hỗ trợ trích xuất trực tiếp:  kenrori-localize extract <thư mục game>")
    if eng.tools:
        print("Công cụ gợi ý: " + "; ".join(eng.tools))
    if eng.notes:
        print("Ghi chú: " + eng.notes)
    if eng.is_vn:
        print(VN_ADVICE)


def cmd_detect(a) -> int:
    dets = engines.detect(a.path)
    if not dets:
        print("Không nhận ra engine. Xem cấu trúc bằng: kenrori-localize tree", a.path)
        print("Bạn vẫn có thể dịch bằng overlay: kenrori-localize screen --mode ocr")
        return 1
    _print_engine(dets[0], dets[0].engine)
    others = [d for d in dets[1:] if d.score >= 4]
    if others:
        print("\nKhả năng khác: " + ", ".join(f"{d.engine.name} ({d.score})" for d in others))
    return 0


def cmd_lookup(a) -> int:
    from . import lookup

    try:
        results = lookup.lookup(a.name)
    except ConnectionError as e:
        print(e)
        return 2
    if not results:
        print(f"Không tìm thấy '{a.name}' trên VNDB / PCGamingWiki. Hãy thử tên tiếng Anh/Nhật, "
              "hoặc trỏ thẳng tới thư mục game: kenrori-localize scan <thư mục>")
        return 1
    for r in results:
        print(f"[{r.source}] {r.title}")
        print(f"   Engine ghi nhận: {', '.join(r.engines) or 'chưa có dữ liệu'}")
        for k, v in r.extra.items():
            if v:
                print(f"   {k}: {v}")
        eng = r.known_engine
        if eng:
            print()
            _print_engine(None, eng)
        elif r.is_vn:
            print(VN_ADVICE)
        print()
    return 0


def cmd_scan(a) -> int:
    if Path(a.target).is_dir():
        rc = cmd_detect(argparse.Namespace(path=a.target))
        print("\n" + structure.tree(a.target, max_depth=2, max_entries=15))
        print("\n" + structure.format_stats(structure.stats(a.target), limit=8))
        return rc
    return cmd_lookup(argparse.Namespace(name=a.target))


def cmd_tree(a) -> int:
    print(structure.tree(a.path, a.depth, a.max))
    print()
    print(structure.format_stats(structure.stats(a.path)))
    return 0


def cmd_peek(a) -> int:
    print(structure.peek(a.file, a.bytes))
    return 0


def cmd_engines(a) -> int:
    for e in engines.ENGINES:
        tag = "VN " if e.is_vn else "   "
        ext = "✓ extract" if e.extractor else ""
        print(f"{tag}{e.id:<16} {e.name:<45} {ext}")
    return 0


def cmd_extract(a) -> int:
    from . import extractors

    eng = a.engine
    if eng:
        extractors.get(eng)
        d = engines.detect_engine(a.path, eng)
    else:
        dets = [d for d in engines.detect(a.path, top=10) if d.engine.extractor]
        if not dets:
            print("Không nhận ra engine trích xuất được; chỉ định bằng --engine.")
            return 1
        d = dets[0]
        eng = d.engine.id
    root = d.root if d else a.path
    if d and d.subdir:
        print(f"Game nằm trong thư mục con: {d.subdir}")
    proj = extractors.extract(eng, root, src=a.src, tgt=a.to)
    proj.source_lang, proj.target_lang = a.src, a.to
    if Path(a.out).exists():
        from .project import Project
        proj.inherit(Project.load(a.out))
        print(f"{len(proj.history)} bản cũ cần xem lại trong history.")
    proj.save(a.out)
    kinds: dict[str, int] = {}
    for e in proj.entries:
        kinds[e.kind] = kinds.get(e.kind, 0) + 1
    print(f"Engine {proj.engine}: {len(proj.entries)} mục " +
          "(" + ", ".join(f"{k}: {v}" for k, v in kinds.items()) + f") → {a.out}")
    return 0


def make_translator(a, src, tgt, **kw):
    from . import translators

    # Key lấy từ --api-key, hoặc biến môi trường của dịch vụ (vd. OPENAI_API_KEY).
    return translators.make(a.backend, src, tgt, a.glossary, model=a.model or "", effort=a.effort,
                            api_key=a.api_key or "", base_url=a.base_url or "", **kw)


def cmd_providers(a) -> int:
    from .translators import PROVIDERS, env_key

    groups = {"ai": "AI hiểu ngữ cảnh", "mt": "Máy dịch", "local": "Chạy trên máy"}
    for g, title in groups.items():
        print(f"\n{title}:")
        for p in PROVIDERS.values():
            if p.group != g:
                continue
            key = "không cần key" if not p.needs_key else ("có key" if env_key(p) else f"key: {'/'.join(p.key_env)}")
            extra = f", model mặc định {p.default_model}" if p.default_model else ""
            vis = ", đọc ảnh" if p.vision else ""
            print(f"  {p.id:<11} {p.name} ({key}{extra}{vis})")
    return 0


def cmd_models(a) -> int:
    tr = make_translator(a, "ja", "vi")
    if not hasattr(tr, "list_models"):
        print("Dịch vụ này không có danh sách model.")
        return 1
    for m in tr.list_models():
        print(m)
    return 0


def cmd_translate(a) -> int:
    from . import translators
    from .project import Project

    proj = Project.load(a.project)
    src = a.src or proj.source_lang
    tgt = a.to or proj.target_lang
    if (src, tgt) != (proj.source_lang, proj.target_lang):
        raise ValueError("Cặp ngôn ngữ khác dự án. Hãy trích xuất ra tệp khác.")
    tr = make_translator(a, src, tgt, style=a.style, cache_scope=proj.project_id)
    if a.batch:
        tr.batch_size = a.batch
    todo = [e for e in proj.entries if a.redo or not e.translation]
    if a.kinds:
        allowed = set(a.kinds.split(","))
        todo = [e for e in todo if e.kind in allowed]
    if a.limit:
        todo = todo[: a.limit]
    print(f"Dịch {len(todo)} mục bằng {a.backend} ({src} → {tgt})…")
    step = max(tr.batch_size, 1)
    for i in range(0, len(todo), step):
        chunk = todo[i:i + step]
        res = tr.translate_batch([e.text for e in chunk], [e.speaker for e in chunk])
        for e, r in zip(chunk, res):
            e.translation = r
        proj.save(a.project)  # lưu sau mỗi lô để dừng giữa chừng không mất công
        done, total = proj.progress()
        print(f"  {done}/{total}", end="\r", flush=True)
    print(f"\nXong. Tiến độ: {proj.progress()[0]}/{len(proj.entries)}")
    return 0


def cmd_inject(a) -> int:
    from . import extractors
    from .project import Project

    proj = Project.load(a.project)
    files = extractors.inject(proj, wrap=a.wrap, font=a.font)
    if extractors.mode(proj.engine) == "patch":
        print("Đã chèn bản dịch dạng patch: file gốc của game không bị thay đổi.")
    else:
        print("Đã chèn bản dịch vào file kịch bản; bản gốc được sao lưu theo bản game và kiểm tra SHA-256 "
              "(gỡ bằng: kenrori-localize remove).")
    print(f"Đã ghi {len(files)} file:")
    for f in files[:20]:
        print("  ", f)
    return 0


def cmd_remove(a) -> int:
    from . import extractors
    from .project import Project

    files = extractors.remove(Project.load(a.project))
    print(f"Đã xử lý yêu cầu gỡ theo nhật ký ({len(files)} mục được xoá/khôi phục).")
    return 0


def cmd_patch(a) -> int:
    from . import extractors
    from .project import Project

    z = extractors.export_patch(Project.load(a.project), a.zip)
    print("Đã tạo patch:", z)
    return 0


def cmd_export(a) -> int:
    from .project import Project

    Project.load(a.project).export_csv(a.csv)
    print("Đã xuất", a.csv)
    return 0


def cmd_import(a) -> int:
    from .project import Project

    proj = Project.load(a.project)
    conflicts = []
    n = proj.import_csv(a.csv, confirm_legacy=a.confirm_legacy, conflicts=conflicts)
    if conflicts:
        print(f"CSV xung đột ở dòng {conflicts[:20]} (tổng {len(conflicts)}). Chưa ghi thay đổi.")
        print("CSV cũ chỉ dùng --confirm-legacy sau khi kiểm tra game, cảnh và ngôn ngữ.")
        return 1
    proj.save(a.project)
    print(f"Đã cập nhật {n} bản dịch.")
    return 0


def cmd_screen(a) -> int:
    from . import translators
    from .screen.overlay import Overlay
    from .screen.pipeline import Worker

    tr = make_translator(a, a.src, a.to)
    ocr = None
    if a.mode == "ocr":
        from .screen.ocr import OCR

        if a.ocr == "claude":
            a.ocr = "ai"
        if a.ocr == "ai" and not tr.vision:
            print(f"--ocr ai cần dịch vụ AI đọc được ảnh ({', '.join(translators.vision_providers())})")
            return 1
        ocr = OCR(a.ocr, a.src)
    worker = Worker(tr, ocr, log_path=a.log)
    Overlay(worker, a.mode, interval_ms=a.interval, show_original=not a.hide_original).run()
    return 0


def cmd_unity_plugin(a) -> int:
    from pathlib import Path as _P

    from .extractors import unity

    root = _P(a.path)
    if unity.data_dir(root) is None:
        print("Đây không phải thư mục game Unity (không thấy *_Data).")
        return 1
    if a.remove:
        removed = unity.uninstall_plugin(root)
        print(f"Đã gỡ plugin ({len(removed)} mục).")
        return 0
    info = unity.game_info(root)
    print(f"Game Unity {'IL2CPP' if info['backend'] == 'il2cpp' else 'Mono'} {info['arch']}")
    zips = [_P(z) for z in a.zip] if a.zip else unity.download_plugin(root, HOME_DL)
    files = unity.install_plugin(root, zips)
    print(f"Đã cài BepInEx + XUnity.AutoTranslator ({len(files)} file). Mở game một lần để plugin khởi tạo.")
    return 0


def cmd_ui(a) -> int:
    from .ui.server import serve

    serve(port=a.port, open_window=not a.no_window)
    return 0


def cmd_selftest(a) -> int:
    """Kiểm tra các thành phần có trong bản cài (dùng khi đóng gói .exe)."""
    import importlib

    from .ui import server

    ok = True
    for mod, required in [("anthropic", True), ("requests", True), ("PIL", True), ("mss", True),
                          ("tkinter", True), ("webview", False), ("winocr", False), ("pytesseract", False), ("UnityPy", False)]:
        try:
            importlib.import_module(mod)
            print(f"  có       {mod}")
        except Exception as e:  # noqa: BLE001
            print(f"  {'THIẾU' if required else 'không có'}  {mod}  ({type(e).__name__})")
            ok = ok and not required
    index = server.STATIC / "index.html"
    print(f"  {'có' if index.is_file() else 'THIẾU'}       giao diện ({index})")
    ok = ok and index.is_file()
    print("Kết quả:", "OK" if ok else "LỖI")
    return 0 if ok else 1


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="kenrori-localize", description="Kenrori Localize: nhận diện engine & dịch game.")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("ui", help="Mở giao diện đồ hoạ")
    s.add_argument("--port", type=int, default=0)
    s.add_argument("--no-window", action="store_true", help="chỉ chạy máy chủ, không mở cửa sổ")
    s.set_defaults(fn=cmd_ui)

    s = sub.add_parser("selftest", help="Kiểm tra các thành phần đã cài")
    s.set_defaults(fn=cmd_selftest)

    s = sub.add_parser("scan", help="Gõ TÊN GAME hoặc đường dẫn THƯ MỤC GAME → engine + cách dịch")
    s.add_argument("target")
    s.set_defaults(fn=cmd_scan)

    s = sub.add_parser("detect", help="Nhận diện engine từ thư mục game")
    s.add_argument("path")
    s.set_defaults(fn=cmd_detect)

    s = sub.add_parser("lookup", help="Tra engine theo tên game (VNDB, PCGamingWiki)")
    s.add_argument("name")
    s.set_defaults(fn=cmd_lookup)

    s = sub.add_parser("tree", help="Xem cấu trúc thư mục + thống kê định dạng")
    s.add_argument("path")
    s.add_argument("--depth", type=int, default=3)
    s.add_argument("--max", type=int, default=30, help="số mục tối đa mỗi thư mục")
    s.set_defaults(fn=cmd_tree)

    s = sub.add_parser("peek", help="Xem phần đầu một file (hex + đoán định dạng)")
    s.add_argument("file")
    s.add_argument("--bytes", type=int, default=256)
    s.set_defaults(fn=cmd_peek)

    s = sub.add_parser("engines", help="Danh sách engine nhận diện được")
    s.set_defaults(fn=cmd_engines)

    s = sub.add_parser("extract", help="Trích lời thoại ra file dự án JSON")
    s.add_argument("path")
    s.add_argument("-o", "--out", default="project.json")
    s.add_argument("--engine", help="bỏ qua tự nhận diện (renpy, rpgmaker_mv, rpgmaker_mz, tyrano)")
    s.add_argument("--from", dest="src", default="ja")
    s.add_argument("--to", default="vi")
    s.set_defaults(fn=cmd_extract)

    from .translators import PROVIDERS, get_provider

    def _backend(v):
        try:
            return get_provider(v).id
        except KeyError as e:
            raise argparse.ArgumentTypeError(str(e.args[0]))

    def add_tr_opts(s, need_src_default=True):
        s.add_argument("--backend", default="claude", type=_backend,
                       help=f"dịch vụ dịch: {', '.join(PROVIDERS)} (xem lệnh 'providers')")
        s.add_argument("--model", help="tên model, vd. claude-opus-5-5, gpt-5-mini, gemini-2.5-flash, qwen2.5:7b")
        s.add_argument("--api-key", help="API key (nên dùng biến môi trường thay vì gõ ở đây)")
        s.add_argument("--base-url", help="địa chỉ API cho Ollama/LM Studio/dịch vụ kiểu OpenAI")
        s.add_argument("--effort", default="medium", choices=["low", "medium", "high", "xhigh", "max"],
                       help="độ kỹ khi dịch bằng Claude")
        s.add_argument("--glossary", help='file JSON {"Tên gốc": "Tên dịch"}')

    s = sub.add_parser("providers", help="Danh sách dịch vụ dịch / AI hỗ trợ")
    s.set_defaults(fn=cmd_providers)

    s = sub.add_parser("models", help="Liệt kê model của một dịch vụ (cần key)")
    add_tr_opts(s)
    s.set_defaults(fn=cmd_models)

    s = sub.add_parser("translate", help="Dịch file dự án")
    s.add_argument("project")
    add_tr_opts(s)
    s.add_argument("--from", dest="src")
    s.add_argument("--to")
    s.add_argument("--style", default="", help="ghi chú văn phong, vd. 'giọng hài hước, xưng tớ-cậu'")
    s.add_argument("--batch", type=int, help="số câu mỗi lần gọi")
    s.add_argument("--kinds", help="chỉ dịch loại: dialogue,choice,name,ui,db")
    s.add_argument("--limit", type=int, help="chỉ dịch N mục đầu (để thử)")
    s.add_argument("--redo", action="store_true", help="dịch lại cả mục đã có bản dịch")
    s.set_defaults(fn=cmd_translate)

    s = sub.add_parser("inject", help="Chèn bản dịch vào game (dạng patch, không đổi file gốc nếu engine cho phép)")
    s.add_argument("project")
    s.add_argument("--wrap", type=int, help="RPG Maker: ngắt dòng ở N ký tự")
    s.add_argument("--font", help="Ren'Py: file .ttf có dấu tiếng Việt để thay font game")
    s.set_defaults(fn=cmd_inject)

    s = sub.add_parser("remove", help="Gỡ bản dịch khỏi game, trả game về bản gốc")
    s.add_argument("project")
    s.set_defaults(fn=cmd_remove)

    s = sub.add_parser("patch", help="Đóng gói bản dịch đã chèn thành file .zip để chia sẻ")
    s.add_argument("project")
    s.add_argument("zip")
    s.set_defaults(fn=cmd_patch)

    s = sub.add_parser("export", help="Xuất file dự án ra CSV để hiệu đính")
    s.add_argument("project")
    s.add_argument("csv")
    s.set_defaults(fn=cmd_export)

    s = sub.add_parser("import", help="Nhập lại CSV đã hiệu đính")
    s.add_argument("project")
    s.add_argument("csv")
    s.add_argument("--confirm-legacy", action="store_true", help="Đã xác minh nguồn và ngữ cảnh CSV cũ")
    s.set_defaults(fn=cmd_import)

    s = sub.add_parser("unity-plugin", help="Cài (hoặc gỡ) BepInEx + XUnity.AutoTranslator vào game Unity")
    s.add_argument("path")
    s.add_argument("--zip", action="append", help="dùng file zip đã tải sẵn thay vì tải từ GitHub (dùng 2 lần)")
    s.add_argument("--remove", action="store_true", help="gỡ plugin do Kenrori Localize đã cài")
    s.set_defaults(fn=cmd_unity_plugin)

    s = sub.add_parser("screen", help="Overlay dịch trực tiếp khi chơi (Visual Novel)")
    s.add_argument("--mode", choices=["clipboard", "ocr"], default="clipboard")
    s.add_argument("--ocr", choices=["winocr", "manga-ocr", "rapidocr", "tesseract", "ai", "claude"], default="winocr",
                   help="ai = gửi ảnh cho AI (Claude/GPT/Gemini…) đọc và dịch luôn")
    add_tr_opts(s)
    s.add_argument("--from", dest="src", default="ja")
    s.add_argument("--to", default="vi")
    s.add_argument("--interval", type=int, default=250, help="ms giữa các lần kiểm tra")
    s.add_argument("--hide-original", action="store_true")
    s.add_argument("--log", help="ghi lịch sử câu đã dịch ra file")
    s.set_defaults(fn=cmd_screen, effort="low")
    return p


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    a = build_parser().parse_args(argv if argv is not None else (sys.argv[1:] or ["ui"]))
    try:
        return a.fn(a)
    except (OSError, KeyError, ValueError, RuntimeError, ImportError) as e:
        print(f"Lỗi: {e}")
        return 1
