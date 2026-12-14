"""选手卡与逐回合依据。仅把可核对的时刻与回合索引交给前端，不传整场轨迹。"""

from pathlib import Path

import polars as pl

from analysis.observations import Observation
from analysis.places import labels
from analysis.radar import MAPS
from analysis.report import player_names, read_meta
from analysis.utility import UTILITY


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
                if pos["zone"]:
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


def player_cards(habits, names, legacy):
    cards = []
    for sid, h in habits.items():
        observed = len(h["rounds"]) - sum(len(h["equipment_" + k]) for k in ("missing", "dead", "ended"))
        used, count = leaders(h["utility"])
        held, times = leaders(h["zones"])
        cards.append({
            "id": sid, "name": names[sid], "kills": len(h["kills"]), "deaths": len(h["deaths"]),
            "openers": len(set(h["kills"]) | set(h["deaths"])),
            "sniper": None if legacy or (not observed and h["equipment_missing"]) else len(h["sniper"]),
            "observed": observed, "utility": used, "used": count,
            "recorded": {k: len(h["rounds"]) - len(v) for k, v in h["utility_missing"].items()},
            "zones": held, "held": times, "located": len(h["alive"]) - len(h["unlocated"]),
        })
    comparable = not legacy and not any(h["equipment_missing"] for h in habits.values())
    first = max((c["openers"] for c in cards), default=0)
    sniper = max((c["sniper"] or 0 for c in cards), default=0)
    for card in cards:
        if comparable and sniper and card["sniper"] == sniper:
            card["role"] = "sniper"
        elif first and card["openers"] == first:
            card["role"] = "opener"
        else:
            card["role"] = "other"
    return cards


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

    teams, positions, kills, equipment, grenades, throws = map(by_round, (
        "team_rounds", "positions", "kills", "equipment", "grenades", "utility",
    ))
    rounds = pl.read_parquet(directory / "rounds.parquet").sort("round_num").to_dicts()
    if radar and build is None and not matches_spawns(radar, meta, teams, positions, rounds):
        radar = None
    evidence, ct = {}, set()
    for row in rounds:
        rn = row["round_num"]
        sides = teams[rn].to_dicts()
        if any(t["team"] == focus and t["side"] == "CT" for t in sides):
            ct.add(rn)
        observation = Observation(
            meta, radar, row, sides,
            positions[rn].iter_rows(named=True) if rn in positions else (),
            kills[rn].to_dicts() if rn in kills else (),
            grenades[rn].to_dicts() if rn in grenades else no_tracks,
            equipment[rn].to_dicts() if rn in equipment else (),
            throws[rn].iter_rows(named=True) if rn in throws else (),
        )
        evidence[rn] = observation.evidence()
    public = radar.public(name) if radar else None
    zones = public["zones"] if public else []
    habits = {p["steam_id"]: habit_for(p["steam_id"], evidence, ct, zones)
              for p in meta["players"] if p["team"] == focus}
    return player_cards(habits, names, legacy), {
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
