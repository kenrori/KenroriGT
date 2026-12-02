"""Bộ trích xuất / chèn bản dịch theo engine."""
from __future__ import annotations

from pathlib import Path

from ..project import Project
from . import renpy, rpgmaker_mv, tyrano

EXTRACTORS = {
    "renpy": renpy,
    "rpgmaker_mv": rpgmaker_mv,
    "rpgmaker_mz": rpgmaker_mv,
    "tyrano": tyrano,
}


def get(engine_id: str):
    mod = EXTRACTORS.get(engine_id)
    if mod is None:
        raise KeyError(
            f"Chưa có bộ trích xuất cho engine '{engine_id}'. "
            "Hãy dùng chế độ dịch màn hình (gametrans screen) hoặc công cụ gợi ý trong `gametrans detect`."
        )
    return mod


def extract(engine_id: str, root: str | Path) -> Project:
    return get(engine_id).extract(root)


def inject(proj: Project, **opts) -> list[Path]:
    mod = get(proj.engine)
    if mod is renpy:
        return renpy.inject(proj, font=opts.get("font"))
    if mod is rpgmaker_mv:
        return rpgmaker_mv.inject(proj, wrap=opts.get("wrap"))
    return mod.inject(proj)
