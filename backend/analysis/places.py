"""build 10955。报点、原始地点和雷达分区分别保留，禁止按最近文字匹配。"""

import json
from pathlib import Path

from analysis.polygons import candidates, index

POINTS = json.loads(Path(__file__).with_name("callouts.json").read_text())
CHANNELS = json.loads(Path(__file__).with_name("channels.json").read_text())
GRIDS = {name: index(points) for name, points in POINTS.items()}


def locate(name, uv, z, area, side=None):
    """常去点调用时传阵营以排除己方出生区。地图取样不排除。"""
    if not uv or not area or (side and area == side + "Spawn"):
        return None
    result = None
    for p in candidates(GRIDS[name], *uv):
        if side and p["en"] == side + " Spawn":
            return None
        channel = CHANNELS[name][p["id"]]
        if (not result and area in channel["areas"]
                and channel.get("min", -10000) <= z <= channel.get("max", 10000)):
            result = p["id"]
    return result


# 已校准入口/通道引用对应报点。未能确认等同的游戏原名由调用方原样展示。
ALIASES = {
    "de_mirage": {
        "TRamp": "A1", "PalaceInterior": "A二楼", "Connector": "拱门", "Jungle": "Jungle",
        "Apartments": "B二楼", "Catwalk": "B小", "Shop": "超市", "Underpass": "下水道",
        "SnipersNest": "VIP", "Ladder": "小黑屋", "TopofMid": "中远匪口", "Truck": "白车",
    },
    "de_dust2": {
        "LongA": "A大", "LongDoors": "A门", "Catwalk": "A小", "ExtendedA": "A小", "Hole": "狗洞",
        "UpperTunnel": "B通/B2", "BDoors": "B门", "LowerTunnel": "B1", "ShortStairs": "A小楼梯",
    },
    "de_cache": {
        "AMain": "A厅", "Squeaky": "蓝门", "Highway": "A小", "BMain": "B门", "Checkers": "管房",
        "TreeRoom": "B1", "Connector": "警中/VIP", "Garage": "匪中厅", "BHalls": "B厅",
    },
    "de_inferno": {
        "Banana": "香蕉道", "Arch": "拱门", "Apartments": "A二楼", "Ruins": "教堂",
        "Library": "书房", "SecondMid": "侧道", "Underpass": "下水道", "Balcony": "阳台",
    },
    "de_anubis": {
        "Main": "A通", "Walkway": "A小/连接", "Heaven": "天堂", "Bridge": "桥上", "Canal": "水下",
        "OutsideLong": "B通", "Connector": "黑屋", "MidDoors": "中门",
    },
    "de_nuke": {
        "Squeaky": "铁门", "Hut": "黄房", "Mini": "正门", "Rafters": "屋檐", "Decon": "单开门/死门",
        "Observation": "观测室", "Lobby": "匪厅", "Trophy": "陈列室", "Heaven": "三楼",
    },
}


def labels(name):
    result = {
        "upper": {"zh": "上层", "en": "Upper"}, "lower": {"zh": "下层", "en": "Lower"},
        "BombsiteA": {"zh": "A点", "en": "A site"}, "BombsiteB": {"zh": "B点", "en": "B site"},
        "Middle": {"zh": "中路", "en": "Middle"}, "Mid": {"zh": "中路", "en": "Mid"},
        "Ramp": {"zh": "斜坡", "en": "Ramp"}, "Outside": {"zh": "外场", "en": "Outside"},
    }
    for p in POINTS.get(name, ()):
        value = result[p["id"]] = {"zh": p["zh"], "en": p["en"]}
        for raw, zh in ALIASES[name].items():
            if zh == p["zh"]:
                result[raw] = value
        if p["en"] in ("CT Spawn", "T Spawn"):
            result[p["en"].replace(" ", "")] = value
    return result
