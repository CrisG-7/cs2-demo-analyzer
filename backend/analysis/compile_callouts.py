"""从项目点位库和同目录的 display.json 生成双语名称。只有已校准的六图导出轮廓。"""

import json
import sys
from collections import defaultdict
from pathlib import Path

from analysis.radar import MAPS


def point_names(m, display):
    """点位以地图、来源版本和 ID 对应，不用文字或坐标配对。"""
    chinese = (m["zh"] or {}).get("points", [])
    english = [p for g in m["en"] for p in g["points"]]
    zh = {p["id"]: p["name"] for p in chinese}
    en = {p["id"]: p["name"] for p in english}
    if len(zh.keys() | en.keys()) != len(chinese) + len(english):
        raise ValueError(f"{m['id']} 点位 ID 重复")
    current = {p["id"] for g in m["en"] if g["priority"] == 1 for p in g["points"]}
    same = defaultdict(list)
    for link in m["links"]:
        if link["relation"] != "same":
            continue
        for key in link["enIds"]:
            if key in current:
                same[link["zhId"]].append(key)
                same[key].append(link["zhId"])

    def translation(key, original, lang):
        override = display.get("display" + lang, {})
        if key in override:
            return override[key]
        if key in original:
            return original[key]
        if key in same:
            # Ancient 甜甜圈同界 Donut/Cube，Tomb 是指南中另行标注的别称。
            if key == "ancient-1746776447901" and "ancient-013" in same[key]:
                return override.get("ancient-013", en["ancient-013"])
            values = {override.get(other, original[other]) for other in same[key]}
            if len(values) != 1:
                raise ValueError(f"{m['id']} 同点名称需消歧：{key}")
            return values.pop()
        return display["to" + lang].get(key)

    result = {}
    for key in (*zh, *en):
        pair = {"zh": translation(key, zh, "Zh"), "en": translation(key, en, "En")}
        if not all(pair.values()):
            raise ValueError(f"{m['id']} 点位缺少双语名称：{key}")
        result[key] = pair
    return result


def compile_maps(data, display):
    points = {}
    names = {"commonAreas": display["commonAreas"], "maps": {}}
    for m in data["maps"]:
        name = m["id"]
        local = display["maps"][name]
        pairs = point_names(m, local)
        areas = local.get("areas", {})
        if pairs.keys() & (areas.keys() | display["commonAreas"].keys()):
            raise ValueError(f"{name} 点位与大区 ID 冲突")
        if name in MAPS:
            points[name] = [
                {"id": p["id"], **pairs.pop(p["id"]), "floor": p["floor"], "polygon": p["polygon"]}
                for p in m["zh"]["points"]
            ]
        # 未校准图和英语原图只提供名称。历史版 ID 自带所属版本，不按同名复用当前版翻译。
        names["maps"][name] = {"areas": areas, "points": pairs}
    if points.keys() != MAPS.keys():
        raise ValueError("点位库缺少已校准的地图")
    return points, names


if __name__ == "__main__":
    source = Path(sys.argv[1])
    data = json.loads(source.read_text())
    display = json.loads(source.with_name("display.json").read_text())
    points, names = compile_maps(data, display)
    Path(__file__).with_name("callouts.json").write_text(json.dumps(points, ensure_ascii=False, separators=(",", ":"))
                                                       .replace('},{"id"', '},\n{"id"') + "\n")
    Path(__file__).with_name("display_names.json").write_text(json.dumps(names, ensure_ascii=False, indent=2) + "\n")
