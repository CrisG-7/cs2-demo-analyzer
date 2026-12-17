"""武器的通用写法（AK-47、AWP、Desert Eagle），中英文相同。"""

from __future__ import annotations

import re

NAMES = {
    # 手枪
    "cz75a": "CZ75-Auto",
    "deagle": "Desert Eagle",
    "elite": "Dual Berettas",
    "fiveseven": "Five-SeveN",
    "glock": "Glock-18",
    "hkp2000": "P2000",
    "p250": "P250",
    "revolver": "R8 Revolver",
    "tec9": "Tec-9",
    "usp_silencer": "USP-S",
    # 冲锋枪
    "bizon": "PP-Bizon",
    "mac10": "MAC-10",
    "mp5sd": "MP5-SD",
    "mp7": "MP7",
    "mp9": "MP9",
    "p90": "P90",
    "ump45": "UMP-45",
    # 步枪和狙击枪
    "ak47": "AK-47",
    "aug": "AUG",
    "awp": "AWP",
    "famas": "FAMAS",
    "g3sg1": "G3SG1",
    "galilar": "Galil AR",
    "m4a1": "M4A4",
    "m4a1_silencer": "M4A1-S",
    "scar20": "SCAR-20",
    "sg556": "SG 553",
    "ssg08": "SSG 08",
    # 霰弹枪和机枪
    "m249": "M249",
    "mag7": "MAG-7",
    "negev": "Negev",
    "nova": "Nova",
    "sawedoff": "Sawed-Off",
    "xm1014": "XM1014",
    # 道具和其他
    "decoy": "Decoy Grenade",
    "flashbang": "Flashbang",
    "hegrenade": "HE Grenade",
    "inferno": "Molotov",
    "molotov": "Molotov",
    "incgrenade": "Incendiary Grenade",
    "smokegrenade": "Smoke Grenade",
    "planted_c4": "C4",
    "taser": "Zeus x27",
}

# 完美平台的皮肤会在武器名后面加后缀，例如 ak47_txz02、m4a1_silencer_vip。
_SKIN_SUFFIX = re.compile(r"_(txz\d+|vip)$")


def weapon_key(raw: str | None) -> str:
    """去掉平台前后缀，保留实际事件名作为图标与统计标识。"""
    return _SKIN_SUFFIX.sub("", (raw or "").removeprefix("weapon_"))


def weapon_name(raw: str | None) -> str:
    """demo 里的武器名换成通用写法。没见过的原样返回。"""
    name = weapon_key(raw)
    if name.startswith(("knife", "bayonet")):
        return "Knife"
    return NAMES.get(name, name)
