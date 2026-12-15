"""将 player_death 的原始状态与 awpy 已解析的身份对应。"""

from __future__ import annotations

from collections import defaultdict

import polars as pl

FLAGS = {
    "headshot": "headshot",
    "thrusmoke": "thrusmoke",
    "airborne": "attackerinair",
    "attackerblind": "attackerblind",
    "noscope": "noscope",
    "penetrated": "penetrated",
}


def _flag(value: str | None, field: str) -> bool | None:
    if field == "penetrated":
        return int(value) > 0 if value and value.isdecimal() else None
    return {"true": True, "false": False, "1": True, "0": False}.get(value)


def death_events(kills: pl.DataFrame, raw: pl.DataFrame | None) -> tuple[pl.DataFrame, dict]:
    """按原始事件顺序补齐状态，同 tick 不靠姓名或武器猜测归属。"""
    columns = set(raw.columns) if raw is not None else set()
    fields = {key: name in columns for key, name in FLAGS.items()}
    fields["assists"] = "assister" in columns and "assister_steamid" in kills.columns

    # CS2 的实体句柄低 14 位为实体索引。按同帧受害者对应，跳过无法唯一匹配的事件。
    by_victim = defaultdict(list)
    if {"tick", "userid_pawn", "weapon"} <= columns:
        for seq, e in enumerate(raw.iter_rows(named=True)):
            pawn = e["userid_pawn"]
            if pawn and pawn != "-1":
                by_victim[e["tick"], int(pawn) & 0x3FFF, e["weapon"]].append((seq, e))

    rows = []
    offset = raw.height if raw is not None else 0
    for i, k in enumerate(kills.iter_rows(named=True)):
        matches = by_victim.get((k["tick"], k.get("victim_entity_id"), k["weapon"]))
        seq, e = matches[0] if matches and len(matches) == 1 else (offset + i, {})
        assister = k.get("assister_steamid")
        # 无助攻的原始事件使用无效 userid。无法解析实际助攻者时，不能填入零。
        recorded = fields["assists"] and (bool(assister) or e.get("assister") in ("65535", "-1"))
        rows.append({
            "seq": seq,
            "assister_steam_id": str(assister) if assister else None,
            "assist_recorded": recorded,
            **{key: _flag(e.get(name), key) for key, name in FLAGS.items()},
        })

    status = pl.DataFrame(rows, schema={
        "seq": pl.UInt32, "assister_steam_id": pl.String, "assist_recorded": pl.Boolean,
        **{key: pl.Boolean for key in FLAGS},
    })
    return kills.with_columns(status), fields


def read_deaths(directory):
    """保留残缺记录。缺整表与明确零击杀分开，旧表按原始行序区分同刻事件。"""
    path = directory / "kills.parquet"
    if not path.is_file():
        return None
    return pl.read_parquet(path)


def _integer(value):
    if (type(value) is int or (isinstance(value, float) and value.is_integer())) and value >= 0:
        return int(value)
    return None


def group_deaths(table, rounds, players):
    """按原始回合区间恢复缺失局号。没有足够依据的行只标记缺失，不分配给某一局。"""
    grouped = defaultdict(list)
    if table is None:
        return grouped
    by_number = {r["round_num"]: r for r in rounds}
    starts = defaultdict(list)
    for row in rounds:
        starts[row.get("start_tick")].append(row["round_num"])
    has_seq = "seq" in table.columns
    for index, event in enumerate(table.iter_rows(named=True)):
        tick = event["tick"] = _integer(event.get("tick"))
        rn = _integer(event.get("round_num"))
        if rn not in by_number:
            rn = None
            if tick is not None:
                # 与解析时的 with_round 同口径，正常局后击杀仍属于上一局。
                if None not in starts:
                    start = max((t for t in starts if t <= tick), default=None)
                    owners = starts.get(start, [])
                else:
                    owners = [n for n, r in by_number.items() if r["freeze_end_tick"] <= tick <= r["end_tick"]]
                if len(owners) == 1:
                    rn = owners[0]
        event["round_num"] = rn
        for field in ("attacker_steam_id", "victim_steam_id"):
            if event.get(field) not in players:
                event[field] = None
        seq = _integer(event.get("seq"))
        event["original_seq"] = seq is not None
        event["seq"] = seq if seq is not None else (-index - 1 if has_seq else index)
        if rn is None:
            for number in by_number:
                grouped[number].append(event)
        else:
            grouped[rn].append(event)
    return grouped


def round_events(row, deaths):
    """同一份事件用于详情、选手和站位。时间未知的记录不进入时间线。"""
    seen = set()
    for event in sorted(deaths, key=lambda e: (e["tick"] is None, e["tick"], e["seq"])):
        seq = event["seq"]
        if seq in seen:
            continue
        seen.add(seq)
        weapon = event.get("weapon")
        attacker, victim = event["attacker_steam_id"], event["victim_steam_id"]
        tick = event["tick"]
        if weapon == "world" and tick is not None and not row["freeze_end_tick"] <= tick <= row["end_tick"]:
            continue
        if weapon == "planted_c4":
            cause = "c4"
        elif weapon == "world" or (attacker is not None and attacker == victim):
            cause = "suicide"
        else:
            # 普通击杀缺少攻击者时仍保留受害者和时刻，不能按自杀处理。
            cause = "kill"
        yield {**event, "cause": cause}
