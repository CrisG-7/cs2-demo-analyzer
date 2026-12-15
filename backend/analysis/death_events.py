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
    """旧表未记录序号时，沿用该表的原始行序。无明细与明确零击杀分开。"""
    path = directory / "kills.parquet"
    if not path.is_file():
        return None
    table = pl.read_parquet(path)
    if not {"tick", "round_num", "attacker_steam_id", "victim_steam_id"} <= set(table.columns):
        return None
    if "seq" not in table.columns:
        table = table.with_row_index("seq")
    return table.sort("tick", "seq")


def round_events(row, deaths):
    """详情、选手统计和站位共用同一条有序事件流。"""
    seen = set()
    for event in deaths:
        seq = event["seq"]
        if seq in seen:
            continue
        seen.add(seq)
        weapon = event.get("weapon")
        self_inflicted = event["attacker_steam_id"] in (None, event["victim_steam_id"])
        in_play = row["freeze_end_tick"] <= event["tick"] <= row["end_tick"]
        if self_inflicted and weapon == "world" and not in_play:
            # 冻结期和回合结束后的离服。保留对局内环境阵亡和结束后的正常击杀。
            continue
        cause = "c4" if weapon == "planted_c4" else "suicide" if self_inflicted or weapon == "world" else "kill"
        yield {**event, "cause": cause, "is_first_kill": event.get("is_first_kill", False)}
