"""从一个回合的原始 tick 取整帧站位、逐区前压、常去点和首次进点。"""

from collections import defaultdict
from math import isfinite

from analysis import rules
from analysis.places import locate
from analysis.passages import verdict
from analysis.plant import plant_info
from analysis.radar import Radar
from analysis.route_paths import Sample, majority, trace
from analysis.utility import round_utility


def coords(row, prefix=""):
    xyz = [row.get(prefix + k) for k in "xyz"]
    return xyz if all(v is not None and isfinite(v) for v in xyz) else None


class Observation:
    def __init__(self, meta, radar: Radar | None, round_row, sides, positions, kills, grenades, equipment, throws=()):
        self.round = round_row
        self.start, self.end = round_row["freeze_end_tick"], round_row["end_tick"]
        self.rate = meta["tick_rate"]
        self.period = max(1, round(self.rate / meta["sample_rate_hz"]))
        self.twenty = self.start + round(20 * self.rate)
        self.radar = radar
        self.name = meta.get("map")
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
        members = [sid for team in self.members.values() for sid in team]
        self.deaths = {}
        # 只有受害者、回合和时刻都可靠的记录才可用于阵亡标记。
        incomplete = []
        for event in kills or ():
            sid, tick = event["victim_steam_id"], event["tick"]
            if sid is None or tick is None or event["round_num"] is None:
                incomplete.append(event)
            elif self.start <= tick <= self.end:
                self.deaths.setdefault(sid, event)

        self.possible_victims = {}
        uncertain = set(members) if kills is None else set()
        latest = self.last_alive() if incomplete or kills is None else None
        if incomplete:
            team_of = {p["steam_id"]: p["team"] for p in meta["players"]}
            for event in incomplete:
                tick, victim = event["tick"], event["victim_steam_id"]
                # 不用缺失身份猜测落点。其他已确认阵亡者和事后仍存活者不受影响。
                possible = {sid for sid in members if sid == victim or (
                    victim is None and sid not in self.deaths and (tick is None or latest.get(sid, -1) <= tick)
                )}
                # 可核实为对敌首杀时，击杀者的队友不可能是这笔记录的受害者。
                attacker = event["attacker_steam_id"]
                if victim is None and event.get("is_first_kill") and attacker in team_of:
                    possible = {sid for sid in possible if team_of[sid] != team_of[attacker]}
                self.possible_victims[event["seq"]] = possible
                if tick is None or self.start <= tick <= self.end:
                    uncertain.update(possible)
        self.utility = round_utility(
            members, self.start, self.end, self.deaths, grenades, throws,
            last_alive=latest, uncertain_deaths=uncertain,
        )

    def last_alive(self):
        """阵亡记录不完整时，只用本人独立的存活记录核对轨迹。"""
        latest = {}
        for tick in self.ticks:
            for sid, pos in self.frames[tick].items():
                if pos["is_alive"]:
                    latest[sid] = tick
        for sid, item in self.equipment.items():
            tick = item["tick"]
            if item["status"] == "recorded" and self.start <= tick <= self.end:
                latest[sid] = max(latest.get(sid, self.start), tick)
        planter, plant = self.round.get("planter_steam_id"), plant_info(self.round)
        if planter and plant.tick is not None and not plant.estimated:
            latest[planter] = max(latest.get(planter, self.start), plant.tick)
        return latest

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
                "place": locate(self.name, uv, xyz[2], row.get(prefix + "area")) if uv else None,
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

    def visits(self):
        places = defaultdict(lambda: defaultdict(set))
        if self.radar:
            for side in self.members:
                for _, frame in self.frames_until(side, self.end):
                    for sid, p in frame.items():
                        uv = self.radar.project(p["x"], p["y"], p["z"])
                        if place := locate(self.name, uv, p["z"], p["area"], side):
                            floor = uv[2] if self.radar.split is not None else None
                            places[sid][place].add((floor, p["area"]))
        return places

    def defense(self):
        end = min(self.twenty, self.end)
        if not self.radar:
            return {"reason": "missing", "events": []}
        complete = self.covered("CT", end)
        teams, solos, upper = {}, {}, {}
        for tick, frame in self.frames_until("CT", end):
            groups = defaultdict(list)
            catwalk = []
            for sid, p in frame.items():
                uv = self.radar.project(p["x"], p["y"], p["z"])
                if not uv:
                    complete = False
                    continue
                zone = self.radar.push_at(*uv)
                if not zone:
                    continue
                valid = verdict(self.name, zone, p["area"], p["z"])
                if valid is None:
                    complete = False
                elif valid:
                    groups[zone].append(sid)
                elif zone == "Underpass" and p["area"] == "Catwalk":
                    catwalk.append(sid)
            if "Underpass" in groups:
                upper.update(dict.fromkeys(catwalk))
            for zone, people in groups.items():
                if zone in teams:
                    continue
                event = {"zone": zone, "people": people, "seconds": self.seconds(tick)}
                if len(people) >= 2:
                    teams[zone] = {**event, "kind": "team"}
                else:
                    solos.setdefault((zone, people[0]), {**event, "kind": "solo"})

        events = list(teams.values()) + [e for (zone, _), e in solos.items() if zone not in teams]
        order = list(self.radar.pushes)
        events.sort(key=lambda e: (e["seconds"], order.index(e["zone"])))
        reason = "team" if teams else "missing" if not complete else "solo" if solos else "none"
        result = {"reason": reason, "events": events}
        if upper:
            result.update(separated=True, upper=list(upper))
        return result

    def approach(self, sid, site, tick):
        """跳过本次连续的点内停留，再倒查本人最后入口。前一次进点或缺帧即截止。"""
        if not self.radar or not site:
            return None
        recent, history, gate = tick, [], None
        outside = False
        for t in reversed(self.ticks):
            if t >= tick:
                continue
            p = self.frames[t].get(sid)
            if t < recent - self.period or not p or not p["is_alive"] or self.died(sid, t):
                break
            recent = t
            area = (p.get("area") or "").strip()
            if area in rules.BOMBSITE_PLACES:
                if outside or area[-1] != site:
                    break
                continue
            uv = self.radar.project(p["x"], p["y"], p["z"])
            if not area or not uv:
                break
            outside = True
            if gate is None:
                if not (route := self.radar.entrance(site, area, *uv)):
                    # 地下通道或控制室紧接入 B 时，不能回捞曾探过的观测室。
                    if self.name == "de_nuke" and site == "B":
                        break
                    continue
                gate = {"id": sid, "route": route, "area": area, "seconds": self.seconds(t), "xyz": coords(p)}
            history.append(Sample(area, *uv, p["z"]))
        if gate:
            gate["steps"] = trace(self.name, gate["route"], reversed(history))
        return gate

    def entered(self, tick, reason, site, people, *, estimated=False):
        approaches = [a for sid in people if (a := self.approach(sid, site, tick))]
        route, path = majority(approaches, len(people))
        seconds = self.seconds(tick)
        return {"reason": reason, "site": site, "people": people, "approaches": approaches, "route": route, "path": path,
                "seconds": seconds, "estimated": estimated, "pace": rules.classify_tempo(seconds),
                "snapshot": self.snapshot("T", tick)}

    def attack(self):
        plant = plant_info(self.round)

        def planted(*, observed=False):
            sid = self.round.get("planter_steam_id")
            return self.entered(plant.tick, "plant", plant.site, [sid] if sid in self.members["T"] else [],
                                estimated=plant.estimated and not observed)

        possible_entry = False
        for tick, frame in self.frames_until("T", self.end):
            if plant.tick is not None and plant.tick < tick:
                return planted()
            sites = defaultdict(list)
            carriers = {}
            unknown = 0
            unknown_carrier = False
            for sid, p in frame.items():
                area = (p.get("area") or "").strip()
                if area and area not in rules.BOMBSITE_PLACES:
                    continue
                has_bomb = p.get("has_bomb")
                if has_bomb is None:
                    unknown_carrier = True
                if not area:
                    unknown += 1
                    if has_bomb:
                        possible_entry = True
                else:
                    site = area[-1]
                    sites[site].append(sid)
                    if has_bomb:
                        carriers[sid] = site
            if carriers:
                targets = set(carriers.values())
                return self.entered(tick, "carrier", targets.pop() if len(targets) == 1 else None, list(carriers))
            targets = [s for s in sites if len(sites[s]) >= rules.ENTRY_MIN_T_IN_SITE]
            if plant.tick == tick:
                # 同刻下包优先于人数触发。实测三人同点能独立证实时刻，不改变该局下包时间的来源。
                return planted(observed=bool(targets))
            if targets:
                return self.entered(tick, "group", targets[0] if len(targets) == 1 else None,
                                    [sid for s in targets for sid in sites[s]])
            # 仅包点内或地点未知的存活 T 可能触发。若同帧已有明确持包者，其他人不可能携包。
            if unknown_carrier and not any(p.get("has_bomb") for p in frame.values()):
                possible_entry = True
            # 地点缺失只影响否定结论。仅当同帧未知人员可能补足同一包点的人数时才存疑。
            if unknown and unknown + max(map(len, sites.values()), default=0) >= rules.ENTRY_MIN_T_IN_SITE:
                possible_entry = True
        if plant.tick is not None:
            return planted()
        no_plant = plant.recorded and not plant.planted
        reason = rules.NO_ENTRY if no_plant and not possible_entry and self.covered("T", self.end) else "missing"
        return {"reason": reason, "site": None, "people": [], "approaches": [], "route": None, "path": None,
                "seconds": None, "estimated": False, "pace": reason, "snapshot": None}

    def evidence(self):
        visits = self.visits()
        return {
            "round": self.round["round_num"], "end": self.seconds(self.end), "opening": None,
            "players": {sid: {"equipment": self.gear(sid), "visits": dict(sorted(visits[sid].items())), **usage}
                        for sid, usage in self.utility.items()},
            "setup": {side: self.snapshot(side, self.twenty) for side in self.members},
            "push": self.defense(), "entry": self.attack(),
        }
