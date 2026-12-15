"""选手卡与逐回合依据。仅把可核对的时刻与回合索引交给前端，不传整场轨迹。"""

import json
from collections import defaultdict
from pathlib import Path

import polars as pl

from analysis.death_events import group_deaths, read_deaths, round_events
from analysis.observations import Observation
from analysis.places import labels
from analysis.radar import MAPS
from analysis.report import player_names, read_meta
from analysis.rules import SNIPER_WEAPONS
from analysis.utility import UTILITY
from analysis.weapons import weapon_key


def habit_for(sid, rounds, ct, zones):
    habit = {k: [] for k in ("rounds", "ct", "alive", "dead", "missing", "unlocated", "sniper",
                             "equipment_missing", "equipment_dead", "equipment_ended",
                             "kills", "deaths", "ended")}
    habit["zones"] = {z: [] for z in zones}
    habit["utility"] = {kind: [] for kind in UTILITY}
    habit["utility_missing"] = {kind: [] for kind in UTILITY}
    for rn, row in rounds.items():
        player = row["players"].get(sid)
        if not player:
            continue
        habit["rounds"].append(rn)
        equipment = player["equipment"]
        if equipment != "other":
            habit["sniper" if equipment == "sniper" else "equipment_" + equipment].append(rn)
        if row["opening"]:
            for key, role in (("kills", "killer"), ("deaths", "victim")):
                if row["opening"][role] == sid:
                    habit[key].append(rn)
        for kind, count in player["utility"].items():
            if count is None:
                habit["utility_missing"][kind].append(rn)
            elif count:
                habit["utility"][kind].append(rn)
        if rn in ct:
            habit["ct"].append(rn)
            snapshot = row["setup"]["CT"]
            pos = next((p for p in snapshot["alive"] if p["id"] == sid), None)
            if pos:
                habit["alive"].append(rn)
                if pos.get("zone") in habit["zones"]:
                    habit["zones"][pos["zone"]].append(rn)
                else:
                    habit["unlocated"].append(rn)
            elif any(p["id"] == sid for p in snapshot["dead"]):
                habit["dead"].append(rn)
            elif snapshot["status"] == "ended":
                habit["ended"].append(rn)
            else:
                habit["missing"].append(rn)
    return habit


def leaders(index):
    top = max(map(len, index.values()), default=0)
    return [k for k, rounds in index.items() if top and len(rounds) == top], top


def frequent_places(sid, habit, evidence):
    index = {"CT": {}, "T": {}}
    for rn in habit["rounds"]:
        side = index["CT" if rn in habit["ct"] else "T"]
        visits = evidence[rn]["players"][sid].get("visits", ())
        for place in dict.fromkeys(visits):
            side.setdefault(place, []).append(rn)
    return {
        side: [{"place": key, "rounds": places[key]} for key in leaders(places)[0]]
        for side, places in index.items()
    }


def opening_pair(enemies, uncertain, missing):
    """先确定第一笔对敌事件，再单独核对双方。不可排序的记录不能让下一笔递补。"""
    if not uncertain and all(e["tick"] is not None for e in enemies):
        if not enemies:
            return None
        return {"killer": enemies[0]["attacker_steam_id"], "victim": enemies[0]["victim_steam_id"]}

    known = [(e, {e["attacker_steam_id"]}, {e["victim_steam_id"]}) for e in enemies]
    flagged = [item for item in known + uncertain if item[0].get("is_first_kill") and item[0]["round_num"] is not None]
    if len(flagged) == 1:
        event, attackers, victims = flagged[0]
        killer, victim = event["attacker_steam_id"], event["victim_steam_id"]
        if killer is None:
            missing["kills"].update(attackers)
        if victim is None:
            missing["deaths"].update(victims)
        return {"killer": killer, "victim": victim}

    # 有可靠原始序号时可比较缺时间的事件；否则只有已知时刻能排除晚于首笔的记录。
    events = [e for e, _, _ in known + uncertain]
    use_seq = any(e["tick"] is None for e in events) and all(e["original_seq"] for e in events)

    def order(event):
        if use_seq:
            return (event["seq"],)
        if event["tick"] is not None:
            return event["tick"], event["seq"]
        return None

    ordered = [order(e) for e in enemies if order(e) is not None]
    first = min(ordered, default=None)
    candidates = [(e, a, v) for e, a, v in known + uncertain
                  if first is None or order(e) is None or order(e) <= first]
    if len(candidates) == 1 and candidates[0][0] in enemies:
        event = candidates[0][0]
        return {"killer": event["attacker_steam_id"], "victim": event["victim_steam_id"]}
    for _, attackers, victims in candidates:
        missing["kills"].update(attackers)
        missing["deaths"].update(victims)
    return None


def mark_incomplete(event, members, teams, victims, missing):
    """只降级这笔事件可能改变的个人总数。受害者与时刻可靠时，D 独立保留。"""
    if event["victim_steam_id"] is None or event["round_num"] is None or (
        event["tick"] is None and event.get("weapon") == "world"
    ):
        missing["d"].update(victims)
    if event["cause"] != "kill":
        return set(), set()
    attacker = event["attacker_steam_id"]
    candidates = [attacker] if attacker in members else members
    attackers = {sid for sid in candidates if any(teams[sid] != teams[v] for v in victims)}
    victims = {v for v in victims if any(teams[sid] != teams[v] for sid in attackers)}
    if event.get("is_first_kill") and event["round_num"] is not None and attacker in members:
        # 原始首杀标志可证明对敌关系，不能用它反推受害者身份。
        return {attacker}, victims
    missing["k"].update(attackers)
    key = weapon_key(event.get("weapon"))
    if not key or key in SNIPER_WEAPONS:
        missing["sniper_kills"].update(attackers)
    assister = event.get("assister_steam_id")
    for sid in members:
        if (sid == assister or not event.get("assist_recorded", True)) and any(
            sid != a and teams[sid] == teams[a] for a in attackers
        ):
            missing["a"].add(sid)
    return attackers, victims


def record_events(events, members, teams, totals, possible_victims, missing):
    """同一条事件分别核对阵亡、对敌击杀、助攻和首杀首死。"""
    enemies, uncertain = [], []
    for event in events:
        attacker, victim = event["attacker_steam_id"], event["victim_steam_id"]
        assigned = event["round_num"] is not None
        unknown_world = event.get("weapon") == "world" and event["tick"] is None
        if assigned and victim in members and not unknown_world:
            totals[victim]["d"] += 1
        if not assigned or victim is None or unknown_world or (event["cause"] == "kill" and attacker is None):
            victims = possible_victims.get(event["seq"], {victim} if victim in members else set())
            attackers, victims = mark_incomplete(event, members, teams, victims, missing)
            if attackers:
                uncertain.append((event, attackers, victims))
            if not (assigned and event["cause"] == "kill" and event.get("is_first_kill") and attacker in members):
                continue
        else:
            if (event["cause"] != "kill" or attacker not in members or victim not in members
                    or teams[attacker] == teams[victim]):
                continue
            enemies.append(event)
        total = totals[attacker]
        total["k"] += 1
        key = weapon_key(event.get("weapon"))
        if not key:
            total["sniper_kills"] = None
        elif key in SNIPER_WEAPONS and total["sniper_kills"] is not None:
            total["sniper_kills"] += 1

        assister = event.get("assister_steam_id")
        if not event.get("assist_recorded", True):
            for sid in members:
                if sid != attacker and teams[sid] == teams[attacker]:
                    totals[sid]["a"] = None
        elif (assister in members and assister != attacker and teams[assister] == teams[attacker]
              and totals[assister]["a"] is not None):
            totals[assister]["a"] += 1
    return opening_pair(enemies, uncertain, missing)


def player_cards(habits, names, legacy, totals, evidence):
    cards = []
    for sid, h in habits.items():
        observed = len(h["rounds"]) - sum(len(h["equipment_" + k]) for k in ("missing", "dead", "ended"))
        used, count = leaders(h["utility"])
        held, times = leaders(h["zones"])
        cards.append({
            "id": sid, "name": names[sid], **totals[sid],
            "visits": frequent_places(sid, h, evidence),
            "kills": len(h["kills"]) if totals[sid]["k"] is not None else None,
            "deaths": len(h["deaths"]) if totals[sid]["d"] is not None else None,
            "openers": len(set(h["kills"]) | set(h["deaths"])),
            "sniper": None if legacy or (not observed and h["equipment_missing"]) else len(h["sniper"]),
            "observed": observed, "utility": used, "used": count,
            "recorded": {k: len(h["rounds"]) - len(v) for k, v in h["utility_missing"].items()},
            "zones": held, "held": times, "located": len(h["alive"]) - len(h["unlocated"]),
        })
    return cards


# 旧明细缺文件、列或可读内容时，保留已有的概览与经济。可重试的失败不写入缓存。
DETAIL_ERRORS = (OSError, json.JSONDecodeError, pl.exceptions.PolarsError, KeyError)


def detail_revision(directory: Path | None) -> dict | None:
    """缓存按本场实际可用的明细失效。只查文件状态，无需每次重开都读整场轨迹。"""
    if directory is None:
        return None
    revision = {}
    for name in ("meta.json", "rounds.parquet", "team_rounds.parquet", "kills.parquet",
                 "positions.parquet", "equipment.parquet", "grenades.parquet", "utility.parquet"):
        try:
            stat = (directory / name).stat()
        except FileNotFoundError:
            revision[name] = None
        except OSError:
            return None
        else:
            revision[name] = [stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns]
    return revision


def restore_advanced(match_dir, focus):
    if match_dir:
        try:
            return build_advanced(match_dir, focus)
        except DETAIL_ERRORS:
            pass
    return [], {
        "unavailable": True, "legacy": True, "habits": {}, "names": {},
        "labels": {}, "radar": None, "evidence": {},
    }


def build_advanced(match_dir, focus):
    directory = Path(match_dir)
    meta = read_meta(directory)
    name = meta["map"]
    build = (meta.get("map_version") or {}).get("build_num")
    # 仅适用已校准的版本。旧表没有版本列，按当时的六图和出生点校验。
    radar = MAPS.get(name) if build in (10955, None) else None
    legacy = not (directory / "equipment.parquet").is_file()
    names = player_names(meta["players"])
    no_tracks = [] if (directory / "grenades.parquet").is_file() else None

    def by_round(table):
        path = directory / (table + ".parquet")
        if not path.is_file():
            return {}
        return {rn: group for (rn,), group in pl.read_parquet(path).partition_by("round_num", as_dict=True).items()}

    teams, positions, equipment, grenades, throws = map(by_round, (
        "team_rounds", "positions", "equipment", "grenades", "utility",
    ))
    deaths = read_deaths(directory)
    assists = (deaths is not None and "assister_steam_id" in deaths.columns
               and meta.get("kill_fields", {}).get("assists", True))
    team_of = {p["steam_id"]: p["team"] for p in meta["players"]}
    zero = 0 if deaths is not None else None
    totals = {sid: {"k": zero, "d": zero, "a": 0 if assists else None, "sniper_kills": zero} for sid in names}
    rounds = pl.read_parquet(directory / "rounds.parquet").sort("round_num").to_dicts()
    kills = group_deaths(deaths, rounds, names)
    if radar and build is None and not matches_spawns(radar, meta, teams, positions, rounds):
        radar = None
    evidence, ct = {}, set()
    missing = defaultdict(set)
    for row in rounds:
        rn = row["round_num"]
        sides = teams[rn].to_dicts()
        if any(t["team"] == focus and t["side"] == "CT" for t in sides):
            ct.add(rn)
        events = list(round_events(row, kills[rn]))
        observation = Observation(
            meta, radar, row, sides,
            positions[rn].iter_rows(named=True) if rn in positions else (),
            events if deaths is not None else None,
            grenades[rn].to_dicts() if rn in grenades else no_tracks,
            equipment[rn].to_dicts() if rn in equipment else (),
            throws[rn].iter_rows(named=True) if rn in throws else (),
        )
        evidence[rn] = observation.evidence()
        evidence[rn]["opening"] = record_events(
            events, evidence[rn]["players"], team_of, totals, observation.possible_victims, missing,
        )
    public = radar.public(name) if radar else None
    zones = public.get("zones", []) if public else []
    habits = {p["steam_id"]: habit_for(p["steam_id"], evidence, ct, zones)
              for p in meta["players"] if p["team"] == focus}
    cards = player_cards(habits, names, legacy, totals, evidence)
    for card in cards:
        for field, affected in missing.items():
            if card["id"] in affected:
                card[field] = None
        if card["kills"] is None or card["deaths"] is None:
            card["openers"] = None
    for row in evidence.values():
        for player in row["players"].values():
            player.pop("visits", None)
    return cards, {
        "legacy": legacy, "habits": habits, "names": names, "labels": labels(name),
        "radar": public, "evidence": evidence,
    }


def matches_spawns(radar, meta, teams, positions, rounds):
    """旧解析没有 build 号，要求双方冻结结束位置与标定出生区吻合。"""
    team_of = {p["steam_id"]: p["team"] for p in meta["players"]}
    for row in rounds:
        rn = row["round_num"]
        if rn not in positions:
            continue
        side = {t["team"]: t["side"] for t in teams[rn].to_dicts()}
        matched = set()
        for p in positions[rn].filter(pl.col("tick") == row["freeze_end_tick"]).iter_rows(named=True):
            s = side.get(team_of.get(p["steam_id"]))
            uv = radar.project(p["x"], p["y"], p["z"])
            x, y = radar.spawns[1 if s == "T" else 0]
            if uv and s and (x - uv[0]) ** 2 + (y - uv[1]) ** 2 <= 110 ** 2:
                matched.add(s)
        if len(matched) == 2:
            return True
    return False
