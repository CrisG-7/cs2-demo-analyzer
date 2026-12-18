"""个人热力图的逐局事实。位置只取本人，击杀双方各自使用事件坐标。"""

from collections import defaultdict
from pathlib import Path

import polars as pl

from analysis.advanced import matches_spawns, record_events
from analysis.death_events import group_deaths, read_deaths, round_events
from analysis.observations import Observation
from analysis.places import CHANNELS, GRIDS, locate
from analysis.polygons import candidates
from analysis.radar import MAPS
from analysis.report import read_meta


def _by_round(directory, name):
    path = directory / f"{name}.parquet"
    if not path.is_file():
        return {}
    table = pl.read_parquet(path)
    if "round_num" not in table.columns:
        return {}
    return {rn: part for (rn,), part in table.partition_by("round_num", as_dict=True).items()}


def _possible_places(name, uv, z, side):
    """文字缺失时逐一试用该位置的候选通道，仍按原规则排除出生区、楼层和高度。"""
    areas = {area for p in candidates(GRIDS[name], *uv) for area in CHANNELS[name][p["id"]]["areas"]}
    return {place for area in areas if (place := locate(name, uv, z, area, side))}


def _trajectory(obs, sid, side):
    """返回可核实区间，缺失时间不算停留。只在点内确有样本时认定到访。"""
    visits, ranges = {}, []
    possible = set()
    gap, covered = False, obs.start
    death = obs.deaths.get(sid)
    end = death["tick"] if death else obs.end
    samples = [(t, obs.frames[t][sid]) for t in obs.ticks if sid in obs.frames[t] and t <= end]
    for i, (tick, sample) in enumerate(samples):
        if sample["is_alive"] is False:
            end = tick
            break
        if not sample["is_alive"] or death and tick == end:
            continue
        uv = obs.radar.project(sample.get("x"), sample.get("y"), sample.get("z")) if obs.radar else None
        area = sample.get("area")
        if not uv:
            continue
        stop = min(end, tick + obs.period, samples[i + 1][0] if i + 1 < len(samples) else end)
        # 区分整帧缺失与仅有部分候选点不确定。后者不应抹掉其他点的否定证据。
        gap |= tick > covered
        covered = stop
        if not area and (uncertain := _possible_places(obs.name, uv, sample["z"], side)):
            possible.update(uncertain)
            continue
        if ranges and ranges[-1][1] == tick:
            ranges[-1][1] = stop
        else:
            ranges.append([tick, stop])
        place = locate(obs.name, uv, sample["z"], area, side)
        if not place:
            continue
        x, y, floor = uv
        key = (place, floor)
        if key not in visits:
            visits[key] = {
                "place": place, "area": area, "floor": floor, "seconds": obs.seconds(tick),
                "partial": gap or place in possible, "samples": [],
            }
        visit = visits[key]
        if visit["area"] != area:  # 大区需始终一致才用于同名消歧。
            visit["area"] = None
        visit["samples"].append([round(x, 2), round(y, 2), (stop - tick) / obs.rate])

    gap |= covered < end
    return {
        "visits": list(visits.values()),
        "complete": not gap and not possible,
        **({"possible": sorted(possible)} if possible and not gap else {}),
        "coverage": [[obs.seconds(a), obs.seconds(b)] for a, b in ranges],
    }


def _combat(obs, sid, teams, events):
    """逐笔复用选手卡的 K、D 判定。事件的时间、本人坐标和另一方身份分别核实。"""
    members = {p for roster in obs.members.values() for p in roster}
    missing = defaultdict(set)
    totals = {p: dict.fromkeys(("k", "d", "a", "sniper_kills"), 0) for p in members}
    result = []
    for e in events:
        before = totals[sid].copy()
        record_events([e], members, teams, totals, obs.possible_victims, missing)
        kill = totals[sid]["k"] > before["k"]
        if not kill and totals[sid]["d"] == before["d"]:
            continue
        role, other = ("attacker", "victim") if kill else ("victim", "attacker")
        location = obs.location(sid, e, role + "_")
        tick = e["tick"]
        result.append({
            "seq": e["seq"], "mode": "kills" if kill else "deaths", "cause": e["cause"],
            "other": e[other + "_steam_id"], "seconds": obs.seconds(tick) if tick is not None else None,
            "outside": tick is not None and not obs.start <= tick <= obs.end,
            "unlocated": location["xyz"] is None,
            **{key: location[key] for key in ("point", "area", "place", "floor")},
        })
    return {
        "events": result,
        "unknown": [mode for mode, field in (("kills", "k"), ("deaths", "d")) if sid in missing[field]],
    }


def heat_for_player(directory: Path, sid: str) -> dict | None:
    """读取本人出场的所有回合。阵营和购买筛选在前端与报告共用同一场逐局表。"""
    directory = Path(directory)
    meta = read_meta(directory)
    teams = {p["steam_id"]: p["team"] for p in meta["players"]}
    if sid not in teams:
        return None
    rounds = pl.read_parquet(directory / "rounds.parquet").sort("round_num").to_dicts()
    sides = _by_round(directory, "team_rounds")
    equipment = _by_round(directory, "equipment")
    positions = _by_round(directory, "positions")
    table = read_deaths(directory)
    deaths = group_deaths(table, rounds, teams)
    build = (meta.get("map_version") or {}).get("build_num")
    radar = MAPS.get(meta["map"]) if build in (10955, None) else None
    if radar and build is None and not matches_spawns(radar, meta, sides, positions, rounds):
        radar = None

    data = []
    for r in rounds:
        rn = r["round_num"]
        if rn not in sides:
            continue
        events = list(round_events(r, deaths[rn], meta))
        rows = positions[rn].iter_rows(named=True) if rn in positions else ()
        obs = Observation(
            meta, radar, r, sides[rn].to_dicts(),
            (p for p in rows if p.get("tick") is not None), events, (),
            equipment[rn].to_dicts() if rn in equipment else (),
        )
        side = next((s for s, members in obs.members.items() if sid in members), None)
        if not side:
            continue
        combat = _combat(obs, sid, teams, events) if table is not None else {
            "events": [], "unknown": ["kills", "deaths"],
        }
        data.append({
            "round": rn, "side": side, "replay": bool(radar and obs.ticks),
            **_trajectory(obs, sid, side), **combat,
        })
    return {"id": sid, "team": teams[sid], "rounds": data, "radar": bool(radar)}
