"""在清理 demo 前留存逐帧状态、冻结期位置和离散回放事件。"""
from bisect import bisect_right
from collections import defaultdict

import polars as pl

from analysis.weapons import weapon_key

GEAR = {
    "yaw": pl.Float32, "health": pl.Int32, "armor": pl.Int32, "has_helmet": pl.Boolean,
    "has_defuser": pl.Boolean, "active_weapon": pl.String, "inventory": pl.String,
    "flashbangs": pl.Int32, "fire_grenades": pl.Int32, "he_grenades": pl.Int32,
    "smoke_grenades": pl.Int32, "decoy_grenades": pl.Int32,
}
FRAME = {
    "round_num": pl.Int32, "tick": pl.Int32, "steam_id": pl.String, "has_bomb": pl.Boolean,
    "x": pl.Float32, "y": pl.Float32, "z": pl.Float32, **GEAR,
}
EVENT = {
    "round_num": pl.Int32, "tick": pl.Int32, "event": pl.String, "player": pl.String,
    "target": pl.String, "x": pl.Float32, "y": pl.Float32, "z": pl.Float32,
    "yaw": pl.Float32, "duration": pl.Float64, "site": pl.String,
}


def _frames(snapshots, rounds, demo, period, roster):
    # 复用实战期 positions，不另存一份坐标。冻结段按冻结结束反排，保留起点。
    origins = {}
    for n, start, zero in rounds.select("round_num", "start_tick", "freeze_end_tick").iter_rows():
        if start is not None and zero is not None and start < zero:
            origins[start] = n
            origins.update(dict.fromkeys(range(zero - period, start, -period), n))
    frames = []
    if snapshots is not None:
        frames.append(snapshots.select("round_num", "tick", "steam_id",
                                       *(key for key in GEAR if key in snapshots.columns)))
    if origins:
        freeze = demo.snapshots(ticks=sorted(origins))
        if {"steamid", "tick"} <= set(freeze.columns):
            frames.append(freeze.with_columns(
                pl.col("steamid").cast(pl.String).alias("steam_id"),
                pl.col("tick").replace_strict(origins, default=None).alias("round_num"),
            ).filter(pl.col("steam_id").is_in(roster), pl.col("round_num").is_not_null()))
    return pl.concat([frame.select(
        (pl.col(key).cast(dtype, strict=False) if key in frame.columns else pl.lit(None, dtype=dtype)).alias(key)
        for key, dtype in FRAME.items()
    ) for frame in frames]).sort("round_num", "tick") if frames else pl.DataFrame(schema=FRAME)


def _flashes(demo, periods):
    """awpy.blinds 会省掉持续时间有重叠的受闪。按原事件和当局实体关系逐人补齐。"""
    if "player_blind" not in demo.events.names:
        yield from demo.blinds.iter_rows(named=True)
        return

    # userid 是本场事件编号，不能按玩家数组下标或昵称推断。只用当局同 tick 的实体对应。
    starts = [p[1] for p in periods]
    ids = defaultdict(set)
    for event, table, prefix in (("weapon_fire", demo.shots, ""), ("player_death", demo.kills, "victim_")):
        if event not in demo.events.names:
            continue
        entities = defaultdict(set)
        for tick, pawn, sid in table.select("tick", prefix + "entity_id", prefix + "steamid").iter_rows():
            if sid:
                entities[tick, pawn].add(sid)
        for tick, uid, pawn in demo.events[event].select("tick", "userid", "userid_pawn").iter_rows():
            if pawn and pawn != "-1":
                ids[bisect_right(starts, tick), uid].update(entities[tick, int(pawn) & 0x3FFF])

    raw = demo.events["player_blind"]
    observed = defaultdict(list)
    for row in demo.blinds.iter_rows(named=True):
        observed[row["tick"]].append(row)
    missing = []
    for row in raw.iter_rows(named=True):
        tick = row["tick"]
        index = bisect_right(starts, tick)
        victims = ids[index, row["userid"]]
        attackers = ids[index, row["attacker"]]
        duration = float(row["blind_duration"]) if row["blind_duration"] else None
        candidates = [b for b in observed[tick] if (
            (not victims or b["victim_steamid"] in victims) and
            (not attackers or b["attacker_steamid"] in attackers) and
            duration is not None and b["duration"] is not None and abs(b["duration"] - duration) < 1e-6
        )]
        if len(candidates) == 1:
            yield candidates[0]
        elif len(victims) == 1:
            missing.append({"tick": tick, "victim_steamid": next(iter(victims)),
                            "attacker_steamid": next(iter(attackers)) if len(attackers) == 1 else None,
                            "duration": duration})
    if missing:
        snaps = demo.snapshots(ticks=sorted({m["tick"] for m in missing}))
        pos = {(r["tick"], r["steamid"]): r for r in snaps.iter_rows(named=True)}
        for e in missing:
            p = pos.get((e["tick"], e["victim_steamid"]), {})
            yield {**e, **{"victim_" + k: p.get(k) for k in "xyz"}}


def _events(demo, rounds, rate, roster):
    periods = sorted(rounds.select("round_num", "start_tick", "freeze_end_tick", "end_tick").iter_rows())
    events = []
    timer = defaultdict(dict)

    def record(row, kind, player=None, target=None, prefix=""):
        tick = row.get("tick")
        if tick is None:
            return
        rn = next((n for n, start, fe, end in periods if (start if start is not None else fe) <= tick <= end), None)
        if rn is None:
            return
        who = str(player) if str(player) in roster else None
        whom = str(target) if str(target) in roster else None
        if (kind == "shot" and not who) or (kind == "blind" and not whom):
            return
        if kind in ("finish_plant", "explode"):
            timer[rn][kind] = tick
        events.append({
            "round_num": rn, "tick": tick, "event": kind, "player": who, "target": whom,
            **{field: row.get(prefix + field) for field in "xyz"},
            "yaw": row.get("yaw"), "duration": row.get("duration"), "site": row.get("bombsite"),
        })

    for e in demo.bomb.iter_rows(named=True):
        if e["event"] in ("pickup", "drop", "finish_plant", "defuse"):
            record(e, e["event"], e.get("steamid"))
    if "bomb_exploded" in demo.events.names:
        for e in demo.events["bomb_exploded"].iter_rows(named=True):
            record(e, "explode")
    for shot in demo.shots.iter_rows(named=True):
        gun = weapon_key(shot.get("weapon"))
        if gun and not gun.startswith(("knife", "bayonet")) and gun not in (
            "flashbang", "smokegrenade", "hegrenade", "incgrenade", "molotov", "decoy", "c4",
        ):
            record(shot, "shot", shot.get("steamid"))
    try:
        flashes = list(_flashes(demo, periods))
    except (AttributeError, KeyError, TypeError, ValueError, RuntimeError, pl.exceptions.PolarsError):
        # 单独缺失受闪依据时保留其他事件，不能让枪声和下包一起消失。
        flashes = []
        blind_missing = True
    else:
        blind_missing = False
    for e in flashes:
        record(e, "blind", e.get("attacker_steamid"), e.get("victim_steamid"), "victim_")

    config = demo.convars or {}

    def positive(key):
        try:
            value = float(config.get(key, 0))
        except (ValueError, TypeError):
            return None
        return value if 0 < value < 3600 else None

    duration = positive("mp_roundtime_defuse") or positive("mp_roundtime")
    explosion = positive("mp_c4timer")
    calculated = explosion is None
    if not explosion:
        # 只允许同场、完整下包到实际爆炸的唯一间隔。不把下包开始当作完成。
        spans = {(p["explode"] - p["finish_plant"]) / rate for p in timer.values()
                 if "explode" in p and "finish_plant" in p and p["explode"] > p["finish_plant"]}
        if len(spans) == 1:
            explosion = spans.pop()
    return pl.DataFrame(events, schema=EVENT).sort("tick", maintain_order=True), {
        **({"missing_blind": True} if blind_missing else {}),
        "round_time": int(duration * 60) if duration else None,
        "c4_time": explosion, "estimated": calculated and explosion is not None,
    }


def capture_replay(demo, tables, meta, snapshots=None):
    """非必需的事件和逐帧状态独立采集。旧解析器缺项不影响其他分析。"""
    rounds, rate = tables["rounds"], meta["tick_rate"]
    roster = {p["steam_id"] for p in meta["players"]}
    period = max(1, round(rate / meta["sample_rate_hz"]))
    frames = pl.DataFrame(schema=FRAME)
    events = pl.DataFrame(schema=EVENT)
    meta["replay"] = {}
    try:
        frames = _frames(snapshots, rounds, demo, period, roster)
    except (AttributeError, KeyError, TypeError, ValueError, RuntimeError, pl.exceptions.PolarsError):
        meta["replay"]["missing_frames"] = True
    try:
        events, clock = _events(demo, rounds, rate, roster)
        meta["replay"].update(clock)
    except (AttributeError, KeyError, TypeError, ValueError, RuntimeError, pl.exceptions.PolarsError):
        meta["replay"]["missing_events"] = True
    return {"replay_frames": frames, "replay_events": events}
