"""旧 v9 单局入口的补算。只读取本场逐局事实，不导入旧展示、轨迹图或汇总。"""

import json
from collections import defaultdict
from itertools import pairwise
from math import dist, isfinite

from analysis import rules
from analysis.plant import plant_info
from analysis.radar import inside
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
        if report.get("id", record.public_id) != record.public_id or report.get("map", record.map_name) != record.map_name:
            return
        if report.get("version") in (10, 11, 12, REPORT_VERSION):
            # 旧缓存中的空值只说明该侧没有来源。明确的冲突标记则必须参与双方核对。
            retained = report.get("_v9")
            if isinstance(retained, dict):
                for number, entry in retained.items():
                    if entry is not None:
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
        if seconds is not None and (type(seconds) not in (int, float) or not 0 <= seconds < entry["seconds"]
                                    or not float(seconds * obs.rate).is_integer()):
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
    if isinstance(snapshot, dict) and snapshot.get("target") not in (None, seconds):
        return None
    if reason != "plant" and isinstance(snapshot, dict):
        # 这里只审原 v9 事件附带的实帧。Q2 重建的近似站位不作为触发证据。
        if snapshot.get("sampled") not in (None, seconds):
            return None
        alive = snapshot.get("alive") if snapshot.get("sampled") == seconds else None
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
    elif not _trigger_possible(obs, reason, site, tick, people):
        return None
    route = _gate(obs, entry)
    fact = {"reason": reason, "site": site, "people": people, "seconds": seconds,
            "estimated": reason == "plant" and plant.estimated and entry.get("estimated") is not False,
            "route": route}
    if entry.get("conflict") or (entry.get("route") and not route):
        fact.update(route=None, conflict=True)
    elif route and entry.get("approaches"):
        # 重开后若补回的是相反入口帧，仍能对照本人和原时刻。只存最小校验字段。
        fact["approaches"] = [{k: a.get(k) for k in ("id", "route", "seconds")} for a in entry["approaches"]]
    return fact


def _trigger_possible(obs, reason, site, tick, people):
    """反证必须来自触发时刻本人，或同刻明示的其他携包人。"""
    frame = obs.frames.get(tick, {})
    for sid in people:
        pos = frame.get(sid)
        if pos is None:
            continue
        area = (pos.get("area") or "").strip()
        if pos["is_alive"] is False or (area and area != "Bombsite" + site):
            return False
        if reason == "carrier" and pos.get("has_bomb") is False:
            return False
    if reason == "carrier":
        for sid in obs.members["T"]:
            other = frame.get(sid)
            if (sid not in people and other and other.get("has_bomb") and
                    other["is_alive"] is not False and not obs.died(sid, tick)):
                return False
    return True


def _near_gate(point, rect, reach):
    left, top, right, bottom = rect
    u, v = point
    closest = (min(max(u, left), right), min(max(v, top), bottom))
    return dist(point, closest) <= reach


def _reentry_gate(obs, sid, gate, departure, tick):
    """用离点后的实帧核实旧末段。只判断能否归属，不构造缺失采样和上游路径。"""
    radar = obs.radar
    # 从触发帧倒查最后一次点内停留及紧接它的入口段。队友、旧行程不能参与。
    stay, approach = [], []
    for t in reversed(obs.ticks):
        if t > tick:
            continue
        if t < departure:
            break
        p = obs.frames[t].get(sid)
        if not p:
            continue
        area = (p["area"] or "").strip()
        uv = radar.project(p["x"], p["y"], p["z"])
        if not p["is_alive"] or not uv or uv[2] != radar.floor(gate.site):
            break
        if not approach and area == "Bombsite" + gate.site:
            stay.append((t, uv[:2]))
        elif radar.entrance(gate.site, area, *uv) == gate.name:
            if approach and approach[-1][0] - t != obs.period:
                break
            approach.append((t, uv[:2]))
        else:
            break
    if not stay or stay[0][0] != tick or len(approach) < 2:
        return False
    # 通道内的最后一步及进入点内的位移应同向，且确实向目标靠近。
    before, last, first = approach[1][1], approach[0][1], stay[-1][1]
    center = radar.sites[0 if gate.site == "A" else 1]
    direction = sum((b - a) * (c - b) for a, b, c in zip(before, last, first))
    if direction <= 0 or dist(first, center) >= dist(last, center):
        return False
    # 只对一个采样缺口查证。以本人该段连续实帧的最大单步位移核对缺口两端及其他入口。
    span = 0
    gap = None
    for (t, point), (prev, prior) in pairwise(stay + approach):
        if t - prev == obs.period:
            span = max(span, dist(point, prior))
        elif t - prev == 2 * obs.period and gap is None:
            gap = prior, point
        else:
            return False
    if not gap or dist(*gap) > 2 * span:
        return False
    return not any(_near_gate(p, other.rect, span) for other in radar.gates
                   if other.site == gate.site and other.name != gate.name for p in gap)


def _heading_before_gap(obs, sid, site, tick):
    """核对过门帧缺失时的个人来向，不把另一路的触发者计入团队入口。"""
    if sid in obs.frames.get(tick - obs.period, {}):
        return None
    channel = None
    points = []
    for step in (3, 2, 0):
        p = obs.frames.get(tick - step * obs.period, {}).get(sid)
        if not p or not p["is_alive"]:
            return None
        point = obs.radar.project(p["x"], p["y"], p["z"])
        if not point or point[2] != obs.radar.floor(site):
            return None
        area = (p["area"] or "").strip()
        if step:
            gate = obs.radar.entrance(site, area, *point)
            if not gate or (channel and gate != channel):
                return None
            channel = gate
        elif area != "Bombsite" + site:
            return None
        points.append(point[:2])
    before, last, first = points
    center = obs.radar.sites[0 if site == "A" else 1]
    direction = sum((b - a) * (c - b) for a, b, c in zip(before, last, first))
    if direction > 0 and dist(first, center) < dist(last, center):
        return channel
    return None


def _last_stay(obs, sid, site, tick, hit=None):
    """返回本段最早的点内实帧和上次离点时刻。缺采样本身不能证明离点。"""
    entered_at = departure = None
    for t in obs.ticks:
        if t >= tick:
            break
        if hit is not None and t <= hit:
            continue
        p = obs.frames[t].get(sid)
        if not p or not p["is_alive"]:
            continue
        area = (p["area"] or "").strip()
        if area == "Bombsite" + site:
            if entered_at is None:
                entered_at = t
        elif area:
            if hit is not None and (entered_at is not None or area in rules.BOMBSITE_PLACES):
                return entered_at, t
            if entered_at is not None:
                departure = t
                entered_at = None
    return entered_at, departure


def _consistent_gate(obs, sid, site, gate, tick, seconds):
    """True 为个人佐证，False 表示相反或已失效，None 表示没有个人入口依据。"""
    hit = obs.start + round(seconds * obs.rate) if seconds is not None else None
    # 有入口时刻只查它之后的轨迹。无时刻时，若已进点又离开，须另证本次入口。
    entered_at, departure = _last_stay(obs, sid, site, tick, hit)
    if departure is not None:
        return hit is None and _reentry_gate(obs, sid, gate, departure, tick)
    if entered_at is not None:
        # 点内停留期间的缺帧不会抹掉本人进入这一段时的实测通道。
        # 仅用它核对末段，不能给分路者套用全队旧入口。
        observed = obs.approach(sid, site, entered_at)
        if observed:
            if observed["route"] != gate.name:
                return False
            if hit is None:
                return True
    elif hit is None:
        channel = _heading_before_gap(obs, sid, site, tick)
        if channel:
            return channel == gate.name
    # 既有入口样本也可能不含时刻。核对这次连续停留前一帧，不跨缺口猜测入口。
    t = tick
    for prev in reversed(obs.ticks):
        if prev >= tick:
            continue
        if t - prev > obs.period:
            break
        p = obs.frames[prev].get(sid)
        if not p or not p["area"]:
            break
        if p["area"] != "Bombsite" + site:
            if hit is None:
                hit = prev
            if obs.name == "de_nuke" and site == "B" and p["area"] not in gate.areas.split():
                return False
            break
        t = prev
    if hit is None:
        return None
    if not (p := obs.frames.get(hit, {}).get(sid)):
        return True
    if p["is_alive"] is False or (p["area"] and p["area"] not in gate.areas.split()):
        return False
    uv = obs.radar.project(p["x"], p["y"], p["z"])
    if uv and (uv[2] != obs.radar.floor(site) or not inside(gate.rect, *uv[:2])):
        return False
    if seconds is None and not (p["area"] and uv):
        return None
    return True


def _old_gate_matches(obs, entry, actual):
    """逐人核对原入口，只补仍有严格多数支持的末段，不用旧记录补走法。"""
    route = entry["route"]
    gate = next(g for g in obs.radar.gates if g.name == route and g.site == entry["site"])
    known = {a["id"]: a["route"] for a in actual["approaches"]}
    original = {a["id"]: a for a in entry.get("approaches", [])}
    tick = obs.start + round(entry["seconds"] * obs.rate)
    votes = opposed = 0
    total = len(entry["people"])
    retain_team = not original
    for sid in entry["people"]:
        if sid in known:
            supports = known[sid] == route
        else:
            sample = original.get(sid, {})
            if original and sample.get("route") != route:
                continue
            supports = _consistent_gate(obs, sid, gate.site, gate, tick, sample.get("seconds"))
            if supports is None and sample:
                supports = True  # 可追溯到本人且没有被否定的旧入口。
        if supports is False:
            opposed += 1
            # 若已离点，旧团队结论可能包含上一次的入口，必须以本人本次证据重新计票。
            if retain_team and _last_stay(obs, sid, gate.site, tick)[1] is not None:
                retain_team = False
        elif supports:
            votes += 1
    # 仅一人分路未必否定旧的团队多数。可以保留整局结论，但不将缺失者当作支持票。
    return votes * 2 > total or (retain_team and opposed * 2 < total)


_PRIORITY = ("carrier", "plant", "group")


def _combine(facts):
    """两侧缓存是同一事件的副本，不把副本当作多数票。"""
    if not all(facts):
        return None
    entry = min(facts, key=lambda e: _PRIORITY.index(e["reason"]))
    for other in facts:
        if entry["seconds"] != other["seconds"] or entry["site"] != other["site"]:
            return None
        if entry["reason"] != other["reason"]:
            entry["estimated"] = False
            continue
        if set(entry["people"]) != set(other["people"]):
            return None
        if other.get("conflict") or (entry["route"] and other["route"] and entry["route"] != other["route"]):
            entry["route"] = None
            entry["conflict"] = True
        elif other["route"] and not entry.get("conflict"):
            entry["route"] = other["route"]
            if other.get("approaches"):
                # 两侧只缺一方的入口时刻时，换队顺序不能抹掉同人同入口的已知时刻。
                prior = {a["id"]: a for a in entry.get("approaches", [])}
                for sample in other["approaches"]:
                    known = prior.get(sample["id"])
                    if sample["seconds"] is None and known and known["route"] == sample["route"]:
                        sample["seconds"] = known["seconds"]
                entry["approaches"] = other["approaches"]
    return entry


def restore_entry(obs, current, sources, sides):
    """依次核对事件、入口和走法。站位始终由本地实际取样重建。"""
    key = str(obs.round["round_num"])
    candidates = sources.rows.get(key)
    if not candidates or obs.name != sources.map:
        return current
    # 明示本次核对中被否定的事件，避免先更新一侧后另一侧单独采信争议值。
    # 若只否定入口，下方仍存入已核实的进点事实和入口冲突标记。
    sources.saved[key] = {"conflict": True}
    if [s["team"] for s in sides if s["side"] == "T"] != [sources.attacks.get(int(key))]:
        return current
    entry = _combine([_verified(obs, e) for e in candidates])
    if not entry or current["reason"] == rules.NO_ENTRY:
        return current
    seconds = entry["seconds"]
    if current["seconds"] is not None and current["seconds"] < seconds:
        return current
    same_tick = current["seconds"] == seconds
    if same_tick:
        # 缺下包点不否定同刻实测。仍按携包、下包、人数的优先级分别核对时间与入口。
        observed_at_plant = (current["reason"] == "plant" and current["site"] is None
                             and entry["reason"] in ("carrier", "group"))
        if current["site"] != entry["site"] and not observed_at_plant:
            return current
        if _PRIORITY.index(current["reason"]) < _PRIORITY.index(entry["reason"]):
            # 人数能印证同刻下包时间，不能把多人入口转给下包人。
            if current["reason"] == "plant":
                sources.saved[key] = entry
                return {**current, "estimated": False}
            return current
    if same_tick and current["reason"] == entry["reason"]:
        if set(current["people"]) != set(entry["people"]):
            return current
        result = current
    else:
        tick = obs.start + round(seconds * obs.rate)
        result = obs.entered(tick, entry["reason"], entry["site"], entry["people"], estimated=entry["estimated"])

    route = entry["route"]
    if route and result["route"] is None and _old_gate_matches(obs, entry, result):
        result.update(route=route, path={"group": "via:" + route, "steps": ["via:" + route]})
    elif route and result["route"] != route:
        # 矛盾仅在入口时，重开仍可核对同一次触发。不要把新入口写成旧证据。
        entry.pop("approaches", None)
        entry.update(route=None, conflict=True)
    sources.saved[key] = entry
    return result
