"""按局读取回放。事件和采样都相对同一次冻结结束，不按显示时间合并。"""

from collections import defaultdict
from math import isfinite
from pathlib import Path

import polars as pl

from analysis.advanced import matches_spawns, record_events
from analysis.death_events import FLAGS, group_deaths, read_deaths, round_events
from analysis.radar import MAPS
from analysis.replay_capture import capture_replay
from analysis.report import read_meta
from analysis.weapons import weapon_key

__all__ = ["capture_replay", "replay_data"]


def _number(value):
    return value if type(value) in (int, float) and isfinite(value) else None


def _point(radar, row, prefix=""):
    uv = radar.project(*(_number(row.get(prefix + k)) for k in "xyz"))
    return (round(uv[0], 2), round(uv[1], 2), uv[2]) if uv else None


def _equipment(name):
    # awpy 的快照与 weapon_fire 对同一燃烧弹使用不同名称。
    key = weapon_key(name)
    return "incgrenade" if key == "incendiary" else key


def _items(frame):
    items = []
    for column, key in (("he_grenades", "hegrenade"), ("smoke_grenades", "smokegrenade"),
                        ("flashbangs", "flashbang"), ("decoy_grenades", "decoy"),
                        ("fire_grenades", "fire")):
        count = frame.get(column)
        if count is None:
            return None
        if key == "fire" and count:
            inventory = (frame.get("inventory") or "").split(",")
            variants = [_equipment(v) for v in inventory if _equipment(v) in ("molotov", "incgrenade")]
            if len(variants) == count:
                items.extend(variants)
                continue
        items.extend([key] * count)
    return items


def _samples(radar, row, hz, tracks, state, roster, period):
    zero, end = row["freeze_end_tick"], row["end_tick"]
    positions = {(r["tick"], r["steam_id"]): r for r in tracks
                 if r.get("tick") is not None and zero <= r["tick"] <= end and r.get("steam_id") in roster}
    gear = {}
    frames = defaultdict(list)
    for p in state:
        tick, sid = p.get("tick"), p.get("steam_id")
        if tick is None or sid not in roster:
            continue
        gear[tick, sid] = p
        if (row.get("start_tick") or 0) <= tick < zero:
            positions[tick, sid] = p

    seen, kit = {}, []
    available = False
    start = zero
    gaps = set()
    for (tick, sid), pos in sorted(positions.items()):
        detail = gear.get((tick, sid), {})
        health = detail.get("health")
        live = pos.get("is_alive") if tick >= zero else None
        if live is None and health is not None:
            live = health > 0
        when = (tick - zero) / hz
        if frames[sid] and frames[sid][-1][-1] is not False and when - frames[sid][-1][0] > period + 1e-7:
            gaps.add("position")
        if live is False:
            # 无阵亡事件时仍可表示已不再存活，不以首个死亡采样伪造死亡时刻或地点。
            if not frames[sid] or frames[sid][-1][-1] is not False:
                frames[sid].append([when, None, None, None, None, None, False])
            continue
        uv = _point(radar, pos)
        if not uv:
            gaps.add("position")
        elif tick >= zero:
            available = True
        if uv and tick < start:
            start = tick
        items = _items(detail)
        entry = (_equipment(detail.get("active_weapon")) or None, detail.get("armor"),
                 detail.get("has_helmet"), detail.get("has_defuser"), None if items is None else tuple(items))
        if entry not in seen:
            seen[entry] = len(kit)
            kit.append(dict(zip(("gun", "armor", "helmet", "defuser", "items"), entry)))
        yaw = _number(detail.get("yaw"))
        if health is None or yaw is None or any(v is None for v in entry):
            gaps.add("status")
        frames[sid].append([when, uv, round(yaw, 2) if yaw is not None else None, health,
                            pos.get("has_bomb"), seen[entry], live])
    if start == zero:
        gaps.add("freeze")
    length = (end - zero) / hz
    for samples in frames.values():
        if samples[0][0] > 0 or (samples[-1][-1] is not False and length - samples[-1][0] > period):
            gaps.add("position")
    return frames, kit, (start - zero) / hz, available, gaps


def _untimed_stats(events, samples, teams, assists):
    """无时刻的记录只返回战绩贡献与证据边界，不生成用于定位的事件。"""
    changes = []
    for e in events:
        if e["tick"] is not None or e["round_num"] is None:
            continue
        victim = e["victim_steam_id"]
        frames = samples.get(victim, ())
        alive = max((p[0] for p in frames if p[-1] is True), default=None)
        dead = next((p[0] for p in frames if p[-1] is False), None)
        if dead is not None and alive is not None and dead <= alive:
            # 存活与阵亡采样冲突，不能凭任一采样判定这笔事件发生与否。
            alive = dead = None
        if not victim or sum(r["victim_steam_id"] == victim for r in events) != 1:
            # 多条阵亡记录不能共用一个状态变化给不同的人加分。
            dead = None

        # 单独核对这一笔，不能把缺时刻的贡献混入下一条有时刻事件的累计快照。
        totals = {sid: dict(k=0, d=0, a=0, sniper_kills=0) for sid in teams}
        missing = defaultdict(set)
        possible = {e["seq"]: set(teams)} if not victim else {}
        record_events([e], teams, teams, totals, possible, missing)
        for sid, values in totals.items():
            for field, key in enumerate(("k", "d", "a")):
                if key == "a" and not assists:
                    continue
                delta = None if sid in missing[key] else values[key]
                if delta != 0:
                    changes.append({"player": sid, "field": field, "after": alive, "by": dead, "delta": delta})
    return changes


def _deaths(directory, rounds, meta, row, radar, teams, samples):
    """复用选手数据 K/D/A 口径。存局前值与本局每条事件导致的变化，回拖可逆。"""
    table = read_deaths(directory)
    if table is None:
        return dict.fromkeys(teams, [None] * 3), [], True, []
    fields = meta.get("kill_fields", {})
    assists = "assister_steam_id" in table.columns and fields.get("assists", True)
    totals = {sid: dict(k=0, d=0, a=0 if assists else None, sniper_kills=0) for sid in teams}
    grouped = group_deaths(table, rounds, teams)
    missing = defaultdict(set)

    def stats(sid):
        return [None if sid in missing[k] else totals[sid][k] for k in ("k", "d", "a")]

    def account(event):
        possible = {event["seq"]: set(teams)} if not event["victim_steam_id"] else {}
        record_events([event], teams, teams, totals, possible, missing)

    for previous in rounds:
        if previous["round_num"] >= row["round_num"]:
            break
        for event in round_events(previous, grouped[previous["round_num"]], meta):
            account(event)
    kills, partial = [], False
    at_start = {sid: stats(sid) for sid in teams}
    last = at_start.copy()
    events = list(round_events(row, grouped[row["round_num"]], meta))
    for e in events:
        tick = e["tick"]
        if tick is None or e["round_num"] is None:
            partial = True
            continue
        if not row["start_tick"] <= tick <= row["end_tick"]:
            continue
        killer = e["attacker_steam_id"] if e["cause"] == "kill" else None
        victim = e["victim_steam_id"]
        if not victim or (not killer and e["cause"] == "kill"):
            partial = True
        account(e)
        changes = {sid: stats(sid) for sid in teams if stats(sid) != last[sid]}
        last.update(changes)
        kills.append({
            "seconds": (tick - row["freeze_end_tick"]) / meta["tick_rate"],
            "killer": killer, "victim": victim, "cause": e["cause"], "stats": changes,
            "weapon": weapon_key(e.get("weapon")) if killer or e["cause"] == "kill" else None,
            "point": _point(radar, e, "victim_") if victim else None,
            "orderUnknown": bool(e.get("order_unknown")),
            "flags": [k for k in FLAGS if e.get(k) and fields.get(k, True)],
        })
    return at_start, kills, partial, _untimed_stats(events, samples, teams, assists)


def _events(radar, row, events, hz):
    for e in events:
        tick = e.get("tick")
        if tick is None or not row["start_tick"] <= tick <= row["end_tick"]:
            continue
        event = {
            "event": e.get("event"), "seconds": (tick - row["freeze_end_tick"]) / hz,
            "player": e.get("player"), "point": _point(radar, e),
        }
        if event["event"] == "blind":
            event.update(target=e.get("target"), duration=_number(e.get("duration")))
        elif event["event"] == "shot":
            event.update(yaw=_number(e.get("yaw")))
        elif event["event"] == "finish_plant":
            event.update(site=e.get("site"))
        elif event["event"] in ("pickup", "drop") and type(e.get("seq")) is int and e["seq"] >= 0:
            event.update(seq=e["seq"])
        yield event


def replay_data(directory: Path, round_num: int) -> dict:
    """只输出请求的回合。缺少时钟、有效雷达或全部实战位置时，数据弹窗仍可独立使用。"""
    directory = Path(directory)
    meta = read_meta(directory)
    rounds = pl.read_parquet(directory / "rounds.parquet").sort("round_num").to_dicts()
    row = next((r for r in rounds if r.get("round_num") == round_num), None)
    if not row:
        return {"unavailable": "round"}
    hz, sample = _number(meta.get("tick_rate")), _number(meta.get("sample_rate_hz"))
    if (not hz or hz <= 0 or not sample or sample <= 0 or row.get("freeze_end_tick") is None
            or row.get("end_tick") is None or row["end_tick"] < row["freeze_end_tick"]):
        return {"unavailable": "clock"}
    if row.get("start_tick") is None:
        row["start_tick"] = row["freeze_end_tick"]
    version = (meta.get("map_version") or {}).get("build_num")
    radar = MAPS.get(meta["map"]) if version in (10955, None) else None
    if not radar:
        return {"unavailable": "map"}

    def read(name):
        file = directory / (name + ".parquet")
        if not file.exists():
            return []
        scan = pl.scan_parquet(file)
        if "round_num" not in scan.collect_schema():
            return []
        return scan.filter(pl.col("round_num") == round_num).collect().to_dicts()

    tracks = read("positions")
    if not tracks:
        return {"unavailable": "position"}
    if version is None:
        def partition(name):
            table = pl.read_parquet(directory / (name + ".parquet"))
            return {rn: part for (rn,), part in table.partition_by("round_num", as_dict=True).items()}
        if not matches_spawns(radar, meta, partition("team_rounds"), partition("positions"), rounds):
            return {"unavailable": "map"}

    teams = {p["steam_id"]: p["team"] for p in meta["players"]}
    side = {e["team"]: e["side"] for e in read("team_rounds")}
    period = max(1, round(hz / sample)) / hz
    samples, kit, start, available, gaps = _samples(
        radar, row, hz, tracks, read("replay_frames"), teams, period,
    )
    if not available:
        return {"unavailable": "position"}
    scores, kills, partial, untimed = _deaths(directory, rounds, meta, row, radar, teams, samples)
    if partial:
        gaps.add("kills")
    events = list(_events(radar, row, read("replay_events"), hz))
    clock = meta.get("replay") or {}
    if not clock or clock.get("missing_events") or not (directory / "replay_events.parquet").exists():
        gaps.add("events")
    from analysis.throws import throws_for_replay

    if clock.get("missing_blind"):
        gaps.add("blind")
    try:
        throws = throws_for_replay(directory, round_num)
    except (KeyError, TypeError, ValueError, pl.exceptions.PolarsError):
        # 旧报告可能仅剩下部分道具表列，不影响其余能独立核实的内容。
        gaps.add("throws")
        throws = []
    if any(t.get("seconds") is None or not t.get("segments") or t.get("gaps") for t in throws):
        gaps.add("throws")
    players = {p.get("steam_id") for p in read("equipment")} | set(samples)
    for info in read("team_rounds"):
        members = {sid for sid, team in teams.items() if team == info["team"]}
        if len(members) == info.get("player_count"):
            players.update(members)
    if players - samples.keys():
        gaps.add("position")
    if not (directory / "replay_frames.parquet").exists():
        gaps.add("status")
    return {
        "round": round_num, "start": start, "end": (row["end_tick"] - row["freeze_end_tick"]) / hz,
        "period": period, "rate": hz, "roundTime": clock.get("round_time"), "c4Time": clock.get("c4_time"),
        "c4Estimated": bool(clock.get("estimated")), "gear": kit,
        "roster": [{"id": sid, "team": team, "side": side[team],
                    "stats": scores[sid], "samples": samples.get(sid, [])}
                   for sid, team in teams.items() if sid in players],
        **({"untimed": untimed} if untimed else {}),
        "events": events, "kills": kills, "throws": throws, "gaps": sorted(gaps),
    }
