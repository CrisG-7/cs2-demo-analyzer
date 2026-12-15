"""选手卡与逐回合依据。仅把可核对的时刻与回合索引交给前端，不传整场轨迹。"""

import json
from pathlib import Path

import polars as pl

from analysis.death_events import read_deaths, round_events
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


def record_events(events, members, teams, totals):
    """每个原始事件最多一次。首杀、阵亡与助攻的适用范围独立。"""
    opening = None
    for event in events:
        attacker, victim = event["attacker_steam_id"], event["victim_steam_id"]
        if victim not in members:
            continue
        totals[victim]["d"] += 1
        if event["cause"] != "kill" or attacker not in members or teams[attacker] == teams[victim]:
            continue
        if opening is None:
            opening = {"killer": attacker, "victim": victim}
        total = totals[attacker]
        total["k"] += 1
        key = weapon_key(event.get("weapon"))
        if not key:
            total["sniper_kills"] = None
        elif key in SNIPER_WEAPONS and total["sniper_kills"] is not None:
            total["sniper_kills"] += 1

        assister = event.get("assister_steam_id")
        if not event.get("assist_recorded", True):
            # 只有本局在场且可能参与了这次助攻的队友受影响。
            for sid in members:
                if sid != attacker and teams[sid] == teams[attacker]:
                    totals[sid]["a"] = None
        elif (assister in members and assister != attacker and teams[assister] == teams[attacker]
              and totals[assister]["a"] is not None):
            totals[assister]["a"] += 1
    return opening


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
    kills = {} if deaths is None else {
        rn: group for (rn,), group in deaths.partition_by("round_num", as_dict=True).items()
    }
    team_of = {p["steam_id"]: p["team"] for p in meta["players"]}
    zero = 0 if deaths is not None else None
    totals = {sid: {"k": zero, "d": zero, "a": 0 if assists else None, "sniper_kills": zero} for sid in names}
    rounds = pl.read_parquet(directory / "rounds.parquet").sort("round_num").to_dicts()
    if radar and build is None and not matches_spawns(radar, meta, teams, positions, rounds):
        radar = None
    evidence, ct = {}, set()
    for row in rounds:
        rn = row["round_num"]
        sides = teams[rn].to_dicts()
        if any(t["team"] == focus and t["side"] == "CT" for t in sides):
            ct.add(rn)
        events = list(round_events(row, kills[rn].iter_rows(named=True) if rn in kills else ()))
        observation = Observation(
            meta, radar, row, sides,
            positions[rn].iter_rows(named=True) if rn in positions else (),
            events if deaths is not None else None,
            grenades[rn].to_dicts() if rn in grenades else no_tracks,
            equipment[rn].to_dicts() if rn in equipment else (),
            throws[rn].iter_rows(named=True) if rn in throws else (),
        )
        evidence[rn] = observation.evidence()
        evidence[rn]["opening"] = record_events(events, evidence[rn]["players"], team_of, totals)
    public = radar.public(name) if radar else None
    zones = public.get("zones", []) if public else []
    habits = {p["steam_id"]: habit_for(p["steam_id"], evidence, ct, zones)
              for p in meta["players"] if p["team"] == focus}
    cards = player_cards(habits, names, legacy, totals, evidence)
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
