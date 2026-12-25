"""Иконки оружия из файлов установленной CS2: белые силуэты, которые игра рисует в килфиде.

SVG лежат в pak01_dir.vpk (panorama/images/icons/equipment/*.vsvg_c, внутри ресурса исходный SVG). Один раз
выкладываются в кэш и дальше берутся оттуда, своих копий картинок Valve в репозитории нет.
"""

from __future__ import annotations

import os
from pathlib import Path

import vpk

from tools.extract_poc_data import CACHE_DIR, find_cs2_dir

ICON_DIR = CACHE_DIR / "weapon_icons"
ICONS_DONE_MARK = ".complete-v2"
VPK_ICON_PREFIXES = ("panorama/images/icons/equipment/", "panorama/images/hud/deathnotice/")
VPK_ICON_SUFFIX = ".vsvg_c"
WEAPON_ICON_FILES = {
    "Glock-18": "glock",
    "USP-S": "usp_silencer",
    "P2000": "hkp2000",
    "Desert Eagle": "deagle",
    "Five-SeveN": "fiveseven",
    "Tec-9": "tec9",
    "CZ75-Auto": "cz75a",
    "Dual Berettas": "elite",
    "R8 Revolver": "revolver",
    "MAC-10": "mac10",
    "MP5-SD": "mp5sd",
    "UMP-45": "ump45",
    "PP-Bizon": "bizon",
    "AK-47": "ak47",
    "M4A4": "m4a1",
    "M4A1-S": "m4a1_silencer",
    "Galil AR": "galilar",
    "SG 553": "sg556",
    "SSG 08": "ssg08",
    "SCAR-20": "scar20",
    "MAG-7": "mag7",
    "Sawed-Off": "sawedoff",
    "Zeus x27": "taser",
    "High Explosive Grenade": "hegrenade",
    "Smoke Grenade": "smokegrenade",
    "Incendiary Grenade": "incgrenade",
    "Decoy Grenade": "decoy",
    "C4 Explosive": "c4",
    "Karambit": "knife_karambit",
    "M9 Bayonet": "knife_m9_bayonet",
    "Huntsman Knife": "knife_tactical",
    "Shadow Daggers": "knife_push",
    "Navaja Knife": "knife_gypsy_jackknife",
    "Talon Knife": "knife_widowmaker",
    "Classic Knife": "knife_css",
    "Paracord Knife": "knife_cord",
    "Survival Knife": "knife_canis",
    "Nomad Knife": "knife_outdoor",
}


def ensure_icons(cs2_dir: Path | None = None, out_dir: Path = ICON_DIR) -> bool:
    """SVG иконок снаряжения и значков киллфида в кэше; при первом вызове выкладывает их из pak01_dir.vpk CS2."""
    if (out_dir / ICONS_DONE_MARK).exists():
        return True
    cs2_dir = cs2_dir or find_cs2_dir()
    if cs2_dir is None:
        return False
    try:
        pak = vpk.open(str(cs2_dir / "game" / "csgo" / "pak01_dir.vpk"))
        out_dir.mkdir(parents=True, exist_ok=True)
        for path in pak:
            prefix = next((p for p in VPK_ICON_PREFIXES if path.startswith(p)), None)
            if prefix is None or not path.endswith(VPK_ICON_SUFFIX):
                continue
            data = pak.get_file(path).read()
            start, end = data.find(b"<svg"), data.rfind(b"</svg>")
            if start < 0 or end < start:
                continue
            name = path[len(prefix):-len(VPK_ICON_SUFFIX)]
            tmp = out_dir / f"{name}.svg.part"
            tmp.write_bytes(data[start:end + len(b"</svg>")])
            os.replace(tmp, out_dir / f"{name}.svg")
        (out_dir / ICONS_DONE_MARK).write_text("ok", encoding="utf-8")
    except (OSError, ValueError):
        return False
    return True


def icon_path(weapon: str, icon_dir: Path = ICON_DIR) -> Path | None:
    """Файл иконки по названию оружия из демки ("AK-47", "Butterfly Knife", "knife_t"); нож без своей иконки - общий нож."""
    if not weapon:
        return None
    low = weapon.lower()
    names = [WEAPON_ICON_FILES.get(weapon, ""), low, "".join(ch for ch in low if ch.isalnum() or ch == "_")]
    if low.endswith(" knife"):
        names.append("knife_" + low[: -len(" knife")].replace(" ", "_"))
    if "knife" in low or "bayonet" in low:
        names.append("knife")
    for name in names:
        if name and (icon_dir / f"{name}.svg").exists():
            return icon_dir / f"{name}.svg"
    return None
