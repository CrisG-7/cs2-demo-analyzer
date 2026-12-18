"""主动投掷与单颗飞行。三种入口使用同一索引，列表不读取飞行表。"""

from collections import Counter, defaultdict
from math import dist, hypot, isfinite
from pathlib import Path

import polars as pl

from analysis.advanced import matches_spawns
from analysis.death_events import group_deaths, read_deaths, round_events
from analysis.observations import Observation
from analysis.places import locate
from analysis.radar import MAPS
from analysis.report import read_meta
from analysis.throws_capture import capture_throws
from analysis.utility import category

__all__ = ["capture_throws", "throws_data", "throw_data", "throw_details", "throws_for_replay"]


def _read(directory, table):
    path = directory / (table + ".parquet")
    return pl.read_parquet(path) if path.is_file() else pl.DataFrame()


def _rounds(df):
    if "round_num" not in df.columns:
        return {}
    return {n: rows for (n,), rows in df.partition_by("round_num", as_dict=True).items()}


def _legacy(meta, rounds, tables, sides, positions, directory):
    """与选手数据逐局共用同一存活和主动证据。首帧是观测时间，不补写出手时间。"""
    utilities = _rounds(_read(directory, "utility"))
    grenades = _rounds(_read(directory, "grenades"))
    equipment = _rounds(_read(directory, "equipment"))
    empty = [] if (directory / "grenades.parquet").is_file() else None
    deaths = read_deaths(directory)
    kills = group_deaths(deaths, rounds, {p["steam_id"] for p in meta["players"]})
    missing = []
    for row in rounds:
        rn, start, end = row["round_num"], row["freeze_end_tick"], row["end_tick"]
        if rn not in sides:
            continue
        events = list(round_events(row, kills[rn], meta)) if deaths is not None else None
        records = grenades[rn].to_dicts() if rn in grenades else empty
        if records:
            records = [r for r in records if r.get("throw_tick") is not None and r.get("type") and r.get("thrower_steam_id")]
        active = utilities[rn].to_dicts() if rn in utilities else []
        for item in active:
            if item.get("ticks") is None:
                item.update(ticks=[], complete=False)
            item.setdefault("complete", False)
            item["ticks"] = sorted({t for t in item["ticks"] if t is not None})
        obs = Observation(meta, None, row, sides[rn].to_dicts(),
                          positions[rn].iter_rows(named=True) if rn in positions else (), events, records,
                          equipment[rn].to_dicts() if rn in equipment else (), active)
        times = {(r["steam_id"], r["type"]): r["ticks"] for r in active}
        tracks = defaultdict(list)
        for g in records or ():
            if start <= g["throw_tick"] <= end:
                tracks[g["thrower_steam_id"], category(g["type"])].append(g)
        for sid, evidence in obs.utility.items():
            for kind, count in evidence["utility"].items():
                if count is None:
                    missing.append((rn, sid, kind))
                if not count:
                    continue
                ticks = [t for t in times.get((sid, kind), ()) if start <= t <= end][:count]
                available = sorted(tracks[sid, kind], key=lambda g: g["throw_tick"])
                # 一条主动投出只消费一个对应实体。多条旧轨迹都可能对应时不强配。
                matched = {}
                remaining = list(available)
                for tick in ticks:
                    options = [g for g in available if 0 <= g["throw_tick"] - tick <= obs.rate / 4]
                    if len(options) == 1 and sum(0 <= options[0]["throw_tick"] - t <= obs.rate / 4 for t in ticks) == 1:
                        matched[tick] = options[0]
                        remaining.remove(options[0])
                for seq in range(count):
                    tick = ticks[seq] if seq < len(ticks) else None
                    if tick is not None:
                        g = matched.get(tick)
                    else:
                        # 未确认的阵亡掉落只能发生在已确认轨迹之后。
                        i = seq - len(ticks)
                        g = remaining[i] if i < len(remaining) and len(matched) == len(ticks) else None
                    shot = dict(steam_id=sid, tick=tick, round_num=rn, type=kind,
                                minimum=kind in evidence["utility_at_least"])
                    if g:
                        for field, prefix in (("throw", "first"), ("land", "last")):
                            for k in ("tick", "x", "y", "z"):
                                shot[prefix + "_" + k] = g.get(field + "_" + k)
                    tables.append(shot)
    # 旧版只有按类合计的明细，无法核实同刻先后时只使用稳定的展示次序。
    for i, r in enumerate(tables):
        r.update(id=f"r{r['round_num']}l{i}", seq=i)
    return missing


def _index(directory):
    meta = read_meta(directory)
    rate = meta.get("tick_rate")
    rounds = _read(directory, "rounds").to_dicts()
    windows = {r["round_num"]: r for r in rounds}
    sides = _rounds(_read(directory, "team_rounds"))
    side = {(n, team): s for n, df in sides.items() for team, s in df.select("team", "side").iter_rows()}
    teams = {p["steam_id"]: p["team"] for p in meta["players"]}
    build = (meta.get("map_version") or {}).get("build_num")
    radar = MAPS.get(meta["map"]) if build in (10955, None) else None

    records = [r for r in _read(directory, "throws").to_dicts()
               if r.get("round_num") in windows and r.get("steam_id") in teams and r.get("id") and r.get("type")]
    # 旧表及主动投出不完整的场次走原版逐人核对，保留各自的已知下限。
    active = _read(directory, "utility")
    def owner(r):
        return r["round_num"], r["steam_id"], r["type"]

    covered = Counter(map(owner, records))
    incomplete = not records or any(
        not r.get("complete") or len(r.get("ticks") or ()) > covered[owner(r)]
        for r in active.iter_rows(named=True)
    )
    positions = _rounds(_read(directory, "positions")) if incomplete or build is None else {}
    if radar and build is None and not matches_spawns(radar, meta, sides, positions, rounds):
        radar = None
    unavailable = []
    if incomplete:
        old = []
        unavailable = _legacy(meta, rounds, old, sides, positions, directory)
        if records:
            # 单颗索引缺行时按同局、同人、同类补回主动证据。缺出手时刻的旧值
            # 占用已确认的颗数，不能把未核实的时刻移植给它或重复增加另一颗。
            needed = Counter(map(owner, old)) - covered
            known = {(owner(r), r.get("tick")): r for r in records}
            for row in old:
                key = owner(row)
                present = known.get((key, row["tick"]))
                if present:
                    present["minimum"] = row["minimum"]
                elif needed[key] > 0:
                    records.append(row)
                    needed[key] -= 1
        else:
            records = old

    def project(r, prefix, seconds):
        if not radar or (seconds is None and prefix):
            return None
        uv = radar.project(*(r.get(prefix + k) for k in "xyz"))
        if uv:
            return dict(x=round(uv[0], 3), y=round(uv[1], 3), seconds=seconds, floor=uv[2])
        return None

    public = []
    lookup = {}
    missing = [dict(round=rn, player=sid, side=side.get((rn, teams.get(sid))), kind=kind)
               for rn, sid, kind in unavailable]
    for r in records:
        rn, sid, kind = r["round_num"], r["steam_id"], r["type"]
        if rn not in windows or sid not in teams or not r.get("id") or r["id"] in lookup:
            continue
        origin, end = windows[rn]["freeze_end_tick"], windows[rn]["end_tick"]

        def seconds(field):
            t = r.get(field)
            return (t - origin) / rate if t is not None and rate and origin is not None else None

        released = seconds("tick")
        start = project(r, "", released)
        first = not start
        if first:
            start = project(r, "first_", seconds("first_tick"))
        area = r.get("area")
        place = None
        if start and area and not first:
            place = locate(meta["map"], (start["x"], start["y"], start["floor"]), r["z"], area)
        effect = seconds("effect_tick")
        final = project(r, "effect_", effect)
        confirmed = effect is not None and all(
            r.get("effect_" + k) is not None and isfinite(r["effect_" + k]) for k in "xyz"
        )
        if not confirmed:
            final = project(r, "last_", seconds("last_tick"))
        weapon = r.get("weapon") or {"he": "hegrenade", "flash": "flashbang", "smoke": "smokegrenade"}.get(kind)
        summary = dict(id=r["id"], round=rn, player=sid, side=side.get((rn, teams[sid])), kind=kind,
                       weapon=weapon, seconds=released, start=start, first=first and bool(start),
                       area=area, place=place, end=final, confirmed=confirmed,
                       endSeconds=effect if effect is not None else seconds("last_tick"),
                       expires=seconds("expires") if confirmed else None,
                       late=effect is not None and end is not None and r["effect_tick"] > end,
                       minimum=bool(r.get("minimum")))
        public.append(summary)
        lookup[r["id"]] = (r, origin)
    public.sort(key=lambda t: (t["round"], t["seconds"] is None, t["seconds"], lookup[t["id"]][0].get("seq") or 0))
    return dict(throws=public, missing=missing), lookup, rate, project


def throws_data(directory):
    return _index(Path(directory))[0]


def _bounces(segment, rate):
    """同一楼层内用连续 5 帧检测三维方向及速度突变，相邻候选只保留最明显的一次。"""
    peaks = []
    for i in range(2, len(segment) - 2):
        a, b, c = (segment[j][1] for j in (i - 2, i, i + 2))
        before = [(v - u) * rate / 2 for u, v in zip(a, b)]
        after = [(v - u) * rate / 2 for u, v in zip(b, c)]
        speed, left, delta = hypot(*before), hypot(*after), dist(before, after)
        if speed < 80 or left < 8 or left >= speed * .85 or delta < 80:
            continue
        if sum(v * w for v, w in zip(before, after)) > .85 * speed * left:
            continue
        if peaks and i - peaks[-1][0] <= 4:
            if peaks[-1][1] >= delta:
                continue
            peaks.pop()
        peaks.append((i, delta))
    return [segment[i][2] for i, _ in peaks]


def _detail(item, source, origin, rows, rate, project):
    pieces, part, previous, gaps = [], [], None, False
    for row in rows:
        tick = row.get("tick")
        if (not rate or tick is None or origin is None or tick == previous or
                row.get("entity_id") != source.get("entity_id") or
                row.get("entity_serial") != source.get("entity_serial")):
            continue
        point = project(row, "", (tick - origin) / rate)
        if not point:
            continue
        if previous is not None:
            skipped = tick != previous + 1
            if skipped or point["floor"] != part[-1][2]["floor"]:
                pieces.append(part)
                gaps |= skipped
                part = []
        part.append((tick, [row[k] for k in "xyz"], point))
        previous = tick
    if part:
        pieces.append(part)
    if pieces:
        gaps |= pieces[0][0][0] != source.get("first_tick") or previous != source.get("last_tick")
    return {**item, "segments": [[p for _, _, p in piece] for piece in pieces if len(piece) >= 2],
            "gaps": gaps, "bounces": [p for piece in pieces for p in _bounces(piece, rate)]}


def throw_details(directory, *, round_num=None, throw_id=None):
    directory = Path(directory)
    index, source, rate, project = _index(directory)
    if throw_id is not None and throw_id not in source:
        return
    path = directory / "flights.parquet"
    flights = defaultdict(list)
    required = {"id", "round_num", "entity_id", "entity_serial", "tick", "x", "y", "z"}
    if path.is_file() and required <= set(pl.read_parquet_schema(path)):
        query = pl.scan_parquet(path)
        if throw_id is not None:
            query = query.filter(pl.col("id") == throw_id)
        if round_num is not None:
            query = query.filter(pl.col("round_num") == round_num)
        for row in query.sort("tick").collect().iter_rows(named=True):
            flights[row["id"]].append(row)
    for item in index["throws"]:
        key = item["id"]
        if (throw_id is None or key == throw_id) and (round_num is None or item["round"] == round_num):
            yield _detail(item, *source[key], flights[key], rate, project)


def throw_data(directory, throw_id):
    return next(throw_details(directory, throw_id=throw_id), None)


def throws_for_replay(directory, round_num):
    return list(throw_details(directory, round_num=round_num))
