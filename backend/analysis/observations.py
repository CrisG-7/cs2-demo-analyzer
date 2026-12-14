"""从一个回合的原始 tick 取整帧站位、首次前压和首次进点。"""

from collections import Counter, defaultdict
from math import isfinite

from analysis import rules
from analysis.radar import Radar

UTILITY = ("smoke", "flash", "fire", "he")
TYPES = {"smoke": "smoke", "smokegrenade": "smoke", "flash": "flash", "flashbang": "flash",
         "molotov": "fire", "incgrenade": "fire", "incendiary": "fire", "incendiarygrenade": "fire",
         "he": "he", "hegrenade": "he"}


def coords(row, prefix=""):
    xyz = [row.get(prefix + k) for k in "xyz"]
    return xyz if all(v is not None and isfinite(v) for v in xyz) else None


class Observation:
    def __init__(self, meta, radar: Radar | None, round_row, sides, positions, kills, grenades, equipment):
        self.round = round_row
        self.start, self.end = round_row["freeze_end_tick"], round_row["end_tick"]
        self.rate = meta["tick_rate"]
        self.period = max(1, round(self.rate / meta["sample_rate_hz"]))
        self.twenty = self.start + round(20 * self.rate)
        self.radar = radar
        self.frames = defaultdict(dict)
        for p in positions:
            if self.start <= p["tick"] <= self.end:
                self.frames[p["tick"]][p["steam_id"]] = p
        self.ticks = sorted(self.frames)
        self.equipment = {e["steam_id"]: e for e in equipment}
        self.members = {}
        self.total = {}
        for team in sides:
            side = team["side"]
            roster = [p["steam_id"] for p in meta["players"] if p["team"] == team["team"]]
            present = self.frames.get(self.start, {}).keys() | self.equipment.keys()
            if len(present.intersection(roster)) < team["player_count"]:
                # 旧报告没有装备表。缺首帧时只补本局确实出现过的队员。
                present.update(sid for frame in self.frames.values() for sid in frame)
            self.members[side] = [sid for sid in roster if sid in present or len(roster) == team["player_count"]]
            self.total[side] = team["player_count"]
        self.deaths = {}
        self.opening = None
        for k in sorted(kills, key=lambda k: k["tick"]):
            if not self.start <= k["tick"] <= self.end:
                continue
            victim, killer = k["victim_steam_id"], k["attacker_steam_id"]
            self.deaths.setdefault(victim, k)
            if not self.opening and k["is_first_kill"] and any(
                killer in self.members[a] and victim in self.members[b] for a, b in (("CT", "T"), ("T", "CT"))
            ):
                self.opening = {"killer": killer, "victim": victim}
        self.utility = {}
        for side in self.members.values():
            for sid in side:
                self.utility[sid] = None if grenades is None else dict.fromkeys(UTILITY, 0)
        for g in grenades or ():
            sid = g["thrower_steam_id"]
            kind = TYPES.get((g["type"] or "").lower().removeprefix("weapon_"))
            if sid in self.utility and kind and self.start <= g["throw_tick"] <= self.end:
                self.utility[sid][kind] += 1

    def seconds(self, tick):
        return (tick - self.start) / self.rate

    def died(self, sid, tick):
        return sid in self.deaths and self.deaths[sid]["tick"] <= tick

    def gear(self, sid):
        target = self.start + round(self.rate * 10)
        item = self.equipment.get(sid)
        if self.died(sid, target):
            return "dead"
        if target > self.end:
            return "ended"
        if not item or item["tick"] != target:
            return "missing"
        if item["status"] != "recorded":
            return item["status"]
        if item["sniper"] is None:
            return "missing"
        return "sniper" if item["sniper"] else "other"

    def location(self, sid, row, prefix=""):
        xyz = coords(row, prefix)
        uv = self.radar.project(*xyz) if self.radar and xyz else None
        return {"id": sid, "xyz": xyz, "area": row.get(prefix + "area"),
                "zone": self.radar.zone_at(*uv) if uv else None,
                "floor": uv[2] if uv else None, "point": uv[:2] if uv else None}

    def snapshot(self, side, target):
        # 不逐人回看，整组只允许来自同一帧。死亡事件独立于帧，以目标时刻为准。
        tick = next((t for t in reversed(self.ticks) if target - self.period <= t <= target), None)
        if target > self.end:
            tick = None
        alive, dead = [], []
        for sid in self.members[side]:
            if self.died(sid, target):
                k = self.deaths[sid]
                dead.append({**self.location(sid, k, "victim_"), "seconds": self.seconds(k["tick"])})
                continue
            pos = self.frames.get(tick, {}).get(sid)
            if pos and pos["is_alive"]:
                alive.append(self.location(sid, pos))
        total = self.total[side]
        if target > self.end:
            status = "ended"
        elif total and len(dead) == total:
            status = "all_dead"
        elif tick is None or not alive:
            status = "missing"
        elif len(alive) + len(dead) != total or any(not p["xyz"] for p in alive):
            status = "incomplete"
        elif any(not p["zone"] for p in alive):
            status = "unknown_zone"
        else:
            status = "ok"
        return {"target": self.seconds(target), "sampled": self.seconds(tick) if tick is not None else None,
                "status": status, "total": total, "alive": alive, "dead": dead}

    def frames_until(self, side, end):
        for tick in self.ticks:
            if tick > end:
                break
            frame = self.frames[tick]
            yield tick, {sid: frame[sid] for sid in self.members[side]
                         if sid in frame and frame[sid]["is_alive"] and not self.died(sid, tick)}

    def covered(self, side, end):
        """只在观察完整时给出否定结论。已知阵亡者无需继续提供帧。"""
        members = self.members[side]
        if not members or len(members) != self.total[side]:
            return False
        for tick in range(self.start, end + 1, self.period):
            frame = self.frames.get(tick, {})
            if any(not self.died(sid, tick) and (sid not in frame or frame[sid]["is_alive"] is None) for sid in members):
                return False
        return True

    def defense(self):
        end = min(self.twenty, self.end)
        missing = {"reason": "missing", "events": []}
        if not self.radar:
            return missing
        first = {}
        separate = staggered = None
        complete = True
        for tick, frame in self.frames_until("CT", end):
            groups = defaultdict(list)
            for sid, p in frame.items():
                uv = self.radar.project(p["x"], p["y"], p["z"])
                if not uv:
                    complete = False
                elif zone := self.radar.push_at(*uv):
                    groups[zone].append(sid)
            events = [{"zone": z, "seconds": self.seconds(tick), "people": groups[z]}
                      for z in self.radar.pushes if z in groups]
            triggered = [e for e in events if len(e["people"]) >= 2]
            if triggered:
                return {"reason": "push", "events": triggered}
            if len(events) > 1 and not separate:
                separate = events
            for e in events:
                old = first.setdefault(e["zone"], e)
                if not staggered and old["people"] != e["people"]:
                    staggered = [old, e]
        if not complete or not self.covered("CT", end):
            return missing
        if staggered:
            return {"reason": "staggered", "events": staggered}
        if separate:
            return {"reason": "separate", "events": separate}
        if not first:
            return {"reason": "none", "events": []}
        visitors = {sid for e in first.values() for sid in e["people"]}
        return {"reason": "solo" if len(visitors) == 1 else "different", "events": list(first.values())}

    def approach(self, sid, site, tick):
        """倒查本次进点之前最后的有效入口。不可跨过另一个包点或死亡记录。"""
        if not self.radar or not site:
            return None
        for t in reversed(self.ticks):
            if t >= tick:
                continue
            p = self.frames[t].get(sid)
            if not p or not p["is_alive"] or self.died(sid, t):
                break
            area = p["area"]
            if area in rules.BOMBSITE_PLACES and area[-1] != site:
                break
            uv = self.radar.project(p["x"], p["y"], p["z"])
            if uv and (route := self.radar.entrance(site, area, *uv)):
                return {"id": sid, "route": route, "area": area, "seconds": self.seconds(t), "xyz": coords(p)}
        return None

    def entered(self, tick, reason, site, people):
        approaches = [a for sid in people if (a := self.approach(sid, site, tick))]
        votes = Counter(a["route"] for a in approaches)
        route = next((key for key, count in votes.items() if 2 * count > len(people)), None)
        seconds = self.seconds(tick)
        return {"reason": reason, "site": site, "people": people, "approaches": approaches, "route": route,
                "seconds": seconds, "pace": rules.classify_tempo(seconds), "snapshot": self.snapshot("T", tick)}

    def attack(self):
        plant = self.round["plant_tick"]
        if plant is not None and not self.start <= plant <= self.end:
            plant = None

        def planted():
            sid = self.round.get("planter_steam_id")
            site = self.round["bomb_site"]
            return self.entered(plant, "plant", site if site in ("A", "B") else None,
                                [sid] if sid in self.members["T"] else [])

        seen_area = False
        for tick, frame in self.frames_until("T", self.end):
            if plant is not None and plant < tick:
                return planted()
            sites = defaultdict(list)
            carriers = {}
            for sid, p in frame.items():
                seen_area |= bool(p["area"])
                if p["area"] in rules.BOMBSITE_PLACES:
                    site = p["area"][-1]
                    sites[site].append(sid)
                    if p["has_bomb"]:
                        carriers[sid] = site
            if carriers:
                targets = set(carriers.values())
                return self.entered(tick, "carrier", targets.pop() if len(targets) == 1 else None, list(carriers))
            if plant == tick:
                return planted()
            targets = [s for s in sites if len(sites[s]) >= rules.ENTRY_MIN_T_IN_SITE]
            if targets:
                return self.entered(tick, "group", targets[0] if len(targets) == 1 else None,
                                    [sid for s in targets for sid in sites[s]])
        if plant is not None:
            return planted()
        reason = rules.NO_ENTRY if seen_area and self.covered("T", self.end) else "missing"
        return {"reason": reason, "site": None, "people": [], "approaches": [], "route": None,
                "seconds": None, "pace": reason, "snapshot": None}

    def evidence(self):
        return {
            "round": self.round["round_num"], "end": self.seconds(self.end), "opening": self.opening,
            "players": {sid: {"equipment": self.gear(sid), "utility": counts} for sid, counts in self.utility.items()},
            "setup": {side: self.snapshot(side, self.twenty) for side in self.members},
            "push": self.defense(), "entry": self.attack(),
        }
