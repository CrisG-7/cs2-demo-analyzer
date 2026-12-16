"""build 10955。报点、原始地点和雷达分区分别保留，禁止按最近文字匹配。"""

import json
from pathlib import Path

from analysis.polygons import candidates, index

POINTS = json.loads(Path(__file__).with_name("callouts.json").read_text())
CHANNELS = json.loads(Path(__file__).with_name("channels.json").read_text())
NAMES = json.loads(Path(__file__).with_name("display_names.json").read_text())
GRIDS = {name: index(points) for name, points in POINTS.items()}

# 本方出生区按校准点位 ID 排除，既不依赖译名，也不连带排除同一游戏大区内的其他地点。
SPAWNS = {
    "de_dust2": {"CT": "dust2-1746456458454", "T": "dust2-1746892602156"},
    "de_mirage": {"CT": "mirage-1746511676569", "T": "mirage-1746511661449"},
    "de_inferno": {"CT": "inferno-1746606592942", "T": "inferno-1746606670479"},
    "de_nuke": {"CT": "nuke-1746770640559", "T": "nuke-1746770613188"},
    "de_cache": {"CT": "cache-1777629870890", "T": "cache-1777630256920"},
    "de_anubis": {"CT": "anubis-1746895787179", "T": "anubis-1746897206194"},
}


def locate(name, uv, z, area, side=None):
    """常去点调用时传阵营以排除己方出生区。地图取样不排除。"""
    if name not in GRIDS or not uv or not area or (side and area == side + "Spawn"):
        return None
    result = None
    for p in candidates(GRIDS[name], *uv):
        if side and p["id"] == SPAWNS[name].get(side):
            return None
        channel = CHANNELS[name][p["id"]]
        if (not result and area in channel["areas"]
                and channel.get("min", -10000) <= z <= channel.get("max", 10000)):
            result = p["id"]
    return result


def labels(name):
    """按本图分别查大区标识和原始点位 ID。显示名不参与位置判断或到访统计。"""
    local = NAMES["maps"].get(name, {})
    return {
        "upper": {"zh": "上层", "en": "Upper"}, "lower": {"zh": "下层", "en": "Lower"},
        **NAMES["commonAreas"],
        **local.get("areas", {}),
        **local.get("points", {}),
        **{p["id"]: {"zh": p["zh"], "en": p["en"]} for p in POINTS.get(name, ())},
    }
