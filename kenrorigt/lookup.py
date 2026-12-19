"""Tra engine của game qua tên (không cần cài game).

- VNDB (api.vndb.org/kana): cơ sở dữ liệu Visual Novel, có trường `engine` trên từng bản phát hành.
- PCGamingWiki (Cargo API): trường `Engines` cho game PC nói chung.
"""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field

import requests

from .engines import ENGINES, Engine

UA = "kenrori-localize/0.3 (game translation helper)"
VNDB_URL = "https://api.vndb.org/kana/release"
PCGW_URL = "https://www.pcgamingwiki.com/w/api.php"
TIMEOUT = 15


@dataclass
class LookupResult:
    source: str
    title: str
    engines: list[str]
    is_vn: bool
    extra: dict = field(default_factory=dict)

    @property
    def known_engine(self) -> Engine | None:
        for raw in self.engines:
            eng = match_engine_name(raw)
            if eng:
                return eng
        return None


# Tên engine trong VNDB/PCGW -> id nội bộ.
_ALIASES = {
    "ren'py": "renpy", "renpy": "renpy",
    "kirikiri": "kirikiri", "krkr": "kirikiri", "kag": "kirikiri",
    "rpg maker mv": "rpgmaker_mv", "rpg maker mz": "rpgmaker_mz",
    "rpg maker vx ace": "rpgmaker_vxace", "rpg maker vx": "rpgmaker_vx", "rpg maker xp": "rpgmaker_xp",
    "wolf rpg": "wolf", "tyrano": "tyrano", "siglus": "siglus", "reallive": "reallive",
    "nscripter": "nscripter", "onscripter": "nscripter", "bgi": "bgi", "ethornell": "bgi",
    "catsystem": "catsystem2", "yu-ris": "yuris", "yuris": "yuris", "artemis": "artemis",
    "majiro": "majiro", "qlie": "qlie", "softpal": "softpal", "advhd": "advhd",
    "livemaker": "livemaker", "light.vn": "lightvn", "unity": "unity", "unreal": "unreal",
    "godot": "godot", "gamemaker": "gamemaker", "game maker": "gamemaker",
    "construct": "construct", "srpg studio": "srpg", "naninovel": "unity", "electron": "nwjs",
}


def match_engine_name(raw: str) -> Engine | None:
    s = raw.lower().replace("engine:", "").strip()
    # Ưu tiên alias dài nhất (vd. "rpg maker vx ace" trước "rpg maker vx").
    for alias in sorted(_ALIASES, key=len, reverse=True):
        if alias in s:
            eid = _ALIASES[alias]
            return next(e for e in ENGINES if e.id == eid)
    return None


def lookup_vndb(name: str, session: requests.Session | None = None) -> LookupResult | None:
    s = session or requests.Session()
    body = {
        "filters": ["vn", "=", ["search", "=", name]],
        "fields": "title,engine,platforms,released,vns.id,vns.title",
        "results": 50,
        "sort": "released",
    }
    r = s.post(VNDB_URL, json=body, headers={"User-Agent": UA}, timeout=TIMEOUT)
    r.raise_for_status()
    rel = r.json().get("results", [])
    if not rel:
        return None
    # Gom theo VN đầu tiên khớp, đếm engine qua các bản phát hành.
    first_vn = rel[0]["vns"][0] if rel[0].get("vns") else {"id": None, "title": rel[0]["title"]}
    same = [x for x in rel if any(v.get("id") == first_vn.get("id") for v in x.get("vns", []))] or rel
    engines = Counter(x["engine"] for x in same if x.get("engine"))
    return LookupResult(
        source="VNDB",
        title=first_vn.get("title") or rel[0]["title"],
        engines=[e for e, _ in engines.most_common()],
        is_vn=True,
        extra={"vndb_id": first_vn.get("id"),
               "platforms": sorted({p for x in same for p in x.get("platforms", [])})},
    )


def lookup_pcgw(name: str, session: requests.Session | None = None) -> LookupResult | None:
    s = session or requests.Session()
    safe = re.sub(r'["\\]', "", name)
    params = {
        "action": "cargoquery", "format": "json", "limit": 5,
        "tables": "Infobox_game",
        "fields": "Infobox_game._pageName=Page,Infobox_game.Engines=Engines,Infobox_game.Steam_AppID=Steam",
        "where": f'Infobox_game._pageName LIKE "%{safe}%"',
    }
    r = s.get(PCGW_URL, params=params, headers={"User-Agent": UA}, timeout=TIMEOUT)
    r.raise_for_status()
    rows = [x["title"] for x in r.json().get("cargoquery", [])]
    if not rows:
        return None
    # Ưu tiên trang trùng tên chính xác.
    rows.sort(key=lambda x: (x["Page"].lower() != name.lower(), len(x["Page"])))
    row = rows[0]
    engines = [e.replace("Engine:", "").strip() for e in (row.get("Engines") or "").split(",") if e.strip()]
    eng = next((match_engine_name(e) for e in engines if match_engine_name(e)), None)
    return LookupResult(
        source="PCGamingWiki", title=row["Page"], engines=engines,
        is_vn=bool(eng and eng.is_vn), extra={"steam_appid": row.get("Steam")},
    )


def lookup(name: str) -> list[LookupResult]:
    """Hỏi lần lượt VNDB và PCGamingWiki, trả về mọi kết quả tìm được."""
    out: list[LookupResult] = []
    errors: list[str] = []
    s = requests.Session()
    for fn in (lookup_vndb, lookup_pcgw):
        try:
            res = fn(name, s)
            if res:
                out.append(res)
        except requests.RequestException as e:
            errors.append(f"{'VNDB' if fn is lookup_vndb else 'PCGamingWiki'} ({type(e).__name__})")
    if not out and errors:
        raise ConnectionError("Không kết nối được tới " + ", ".join(errors) + " — kiểm tra mạng/proxy.")
    return out
