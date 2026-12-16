"""旧 v9 单局入口的补算。只读取本场逐局事实，不导入旧展示、轨迹图或汇总。"""

import json
from collections import defaultdict
from math import isfinite

from analysis import rules
from analysis.plant import plant_info
from analysis.report import REPORT_VERSION


class LegacyRoutes:
    """两队共用进攻依据。换队后即使只剩新版缓存，也能复核同一份旧单局记录。"""

    def __init__(self, overview):
        self.attacks = {r["round"]: team for r in overview["rounds"]
                        for team, info in r["teams"].items() if info["side"] == "T"}
        self.map = None
        self.rows = defaultdict(list)
        self.saved = {}

    def add(self, record):
        self.map = record.map_name
        try:
            report = json.loads(record.report_json)
        except json.JSONDecodeError:
            return
        if not isinstance(report, dict):
            return
        if report.get("version") == REPORT_VERSION:
            # 已迁移侧只提供已核对的原子事实，空值表示该局曾有冲突。
            retained = report.get("_v9")
            if isinstance(retained, dict):
                for number, entry in retained.items():
                    self.rows[number].append(entry)
            return
        if report.get("version") != 9 or not record.advanced_json:
            return
        try:
            advanced = json.loads(record.advanced_json)
        except json.JSONDecodeError:
            return
        for data in (report, advanced):
            if (not isinstance(data, dict) or data.get("id", record.public_id) != record.public_id
                    or data.get("map", record.map_name) != record.map_name):
                return
        evidence = advanced.get("evidence")
        if not isinstance(evidence, dict):
            return
        for number, row in evidence.items():
            if not isinstance(row, dict) or str(row.get("round")) != number:
                continue
            entry = row.get("entry")
            if isinstance(entry, dict) and entry.get("reason") in ("carrier", "group", "plant"):
                self.rows[number].append(entry)

    def cache(self):
        return {"_v9": self.saved} if self.saved else {}


def _gate(obs, entry):
    """入口 ID 须属于本图该包点。有逐人入口时，同一批触发者须能交叉印证。"""
    site, route = entry["site"], entry.get("route")
    if not obs.radar or not any(g.site == site and g.name == route for g in obs.radar.gates):
        return None
    approaches = entry.get("approaches")
    if not approaches:
        return route
    if not isinstance(approaches, list):
        return None
    votes = {}
    for sample in approaches:
        if not isinstance(sample, dict):
            return None
        sid = sample.get("id")
        if sid not in entry["people"] or sid in votes:
            return None
        votes[sid] = sample.get("route")
        seconds = sample.get("seconds")
        if seconds is not None and (type(seconds) not in (int, float) or not 0 <= seconds < entry["seconds"]):
            return None
        xyz, area = sample.get("xyz"), sample.get("area")
        if xyz is not None:
            if not isinstance(xyz, list) or len(xyz) != 3 or any(type(v) not in (int, float) for v in xyz):
                return None
            uv = obs.radar.project(*xyz)
            if not uv or obs.radar.entrance(site, area, *uv) != votes[sid]:
                return None
        elif area and not any(g.site == site and g.name == votes[sid] and area in g.areas.split()
                              for g in obs.radar.gates):
            return None
    return route if sum(r == route for r in votes.values()) * 2 > len(entry["people"]) else None


def _verified(obs, entry):
    if not isinstance(entry, dict) or entry.get("reason") not in ("carrier", "group", "plant"):
        return None
    site, seconds, people = entry.get("site"), entry.get("seconds"), entry.get("people")
    if site not in ("A", "B") or type(seconds) not in (int, float) or not 0 <= seconds <= obs.seconds(obs.end):
        return None
    ticks = seconds * obs.rate
    if not isfinite(ticks) or ticks != int(ticks):
        return None
    tick = obs.start + int(ticks)
    if (not isinstance(people, list) or any(sid not in obs.members["T"] or obs.died(sid, tick) for sid in people)
            or len(set(people)) != len(people)):
        return None
    plant = plant_info(obs.round)
    # 先携包进 A、再转 B 下包并不矛盾。更早的触发或同刻相反的目标才否定本笔。
    if plant.tick is not None and (plant.tick < tick or (plant.tick == tick and plant.site and plant.site != site)):
        return None
    reason = entry["reason"]
    snapshot = entry.get("snapshot")
    if isinstance(snapshot, dict) and snapshot.get("target", seconds) != seconds:
        return None
    if reason != "plant" and isinstance(snapshot, dict) and snapshot.get("sampled") == seconds:
        alive = snapshot.get("alive")
        for point in alive if isinstance(alive, list) else ():
            if isinstance(point, dict) and point.get("id") in people:
                if point.get("area") and point["area"] != "Bombsite" + site:
                    return None
    if reason == "plant":
        planter = obs.round.get("planter_steam_id")
        if plant.tick != tick or (planter and people != [planter]):
            return None
    elif len(people) < (rules.ENTRY_MIN_T_IN_SITE if reason == "group" else 1):
        return None
    return {"reason": reason, "site": site, "people": people, "seconds": seconds,
            "estimated": reason == "plant" and plant.estimated and entry.get("estimated") is not False,
            "route": _gate(obs, entry)}


def restore_entry(obs, current, sources, sides):
    """该局进攻帧全部不可用时才允许恢复。明细补回后始终走本版解析。"""
    rn = obs.round["round_num"]
    key = str(rn)
    candidates = sources.rows.get(key)
    if obs.name != sources.map or not candidates or current["reason"] not in ("plant", "missing") or current["route"]:
        return current
    attackers = set(obs.members["T"])
    if any(not attackers.isdisjoint(frame) for frame in obs.frames.values()):
        return current
    sources.saved[key] = None
    if [s["team"] for s in sides if s["side"] == "T"] != [sources.attacks.get(rn)]:
        return current
    facts = [_verified(obs, e) for e in candidates]
    if not all(facts):
        return current
    priority = ("carrier", "plant", "group")
    entry = min(facts, key=lambda e: priority.index(e["reason"]))
    for other in facts:
        if entry["seconds"] != other["seconds"] or entry["site"] != other["site"]:
            return current
        if entry["reason"] != other["reason"]:
            entry["estimated"] = False
            continue
        if set(entry["people"]) != set(other["people"]):
            return current
        if entry["route"] != other["route"]:
            entry["route"] = None
    sources.saved[key] = entry
    if entry["reason"] == "group" and current["seconds"] == entry["seconds"]:
        # 同刻下包优先于人数，人数只能证明该时刻，不把多人入口转给下包人。
        return {**current, "estimated": False}
    # 仅恢复时刻和入口。快照、节奏和路径均由当前证据重新生成。
    tick = obs.start + round(entry["seconds"] * obs.rate)
    restored = obs.entered(tick, entry["reason"], entry["site"], entry["people"], estimated=entry["estimated"])
    if route := entry["route"]:
        restored.update(route=route, path={"group": "via:" + route, "steps": ["via:" + route]})
    return restored
