"""将 player_death 的原始状态与 awpy 已解析的身份对应。"""

from __future__ import annotations

from collections import Counter, defaultdict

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
    for i, k in enumerate(kills.iter_rows(named=True)):
        matches = by_victim.get((k["tick"], k.get("victim_entity_id"), k["weapon"]))
        seq, e = matches[0] if matches and len(matches) == 1 else (None, {})
        assister = k.get("assister_steamid")
        # 无助攻的原始事件使用无效 userid。无法解析实际助攻者时，不能填入零。
        recorded = fields["assists"] and (bool(assister) or e.get("assister") in ("65535", "-1"))
        rows.append({
            "seq": seq,
            # Demo.kills 直接保留事件流顺序。在筛选和关联前独立记录，未匹配的原序号留空。
            "source_order": i,
            "assister_steam_id": str(assister) if assister else None,
            "assist_recorded": recorded,
            **{key: _flag(e.get(name), key) for key, name in FLAGS.items()},
        })

    status = pl.DataFrame(rows, schema={
        "seq": pl.UInt32, "source_order": pl.UInt32,
        "assister_steam_id": pl.String, "assist_recorded": pl.Boolean,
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


def _distinct_events(table):
    """重复的原记录只认一次。同号的不同记录均保留，冲突的序号不参与排序。"""
    rows = []
    seen = defaultdict(list)
    for event in table.iter_rows(named=True):
        seq = _integer(event.get("seq"))
        source = _integer(event.get("source_order"))
        if seq is not None or source is not None:
            if event in seen[seq, source]:
                continue
            seen[seq, source].append(event)
        rows.append((event, seq, source))

    counts = Counter(seq for _, seq, _ in rows if seq is not None)
    next_id = max(counts, default=-1) + 1
    for index, (event, seq, source) in enumerate(rows):
        original = seq if counts[seq] == 1 else None
        event["original_seq"] = original
        event["source_order"] = source
        # 现有接口和阵亡证据用 seq 作为唯一键。替代键只供引用，与先后证据分开。
        event["seq"] = original if original is not None else next_id + index
        yield event


def group_deaths(table, rounds, players):
    """按原始回合区间恢复缺失局号。没有足够依据的行只标记缺失，不分配给某一局。"""
    grouped = defaultdict(list)
    if table is None:
        return grouped
    by_number = {r["round_num"]: r for r in rounds}
    starts = defaultdict(list)
    for row in rounds:
        starts[row.get("start_tick")].append(row["round_num"])
    for event in _distinct_events(table):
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
        if rn is None:
            for number in by_number:
                grouped[number].append(event)
        else:
            grouped[rn].append(event)
    return grouped


def precedes(earlier, later):
    """只比较有依据的先后。时间残缺时，仍可使用双方都有的原始序号。"""
    if earlier["tick"] is None or later["tick"] is None:
        comparisons = [earlier[k] < later[k] for k in ("original_seq", "source_order")
                       if earlier[k] is not None and later[k] is not None]
        return bool(comparisons) and all(comparisons)
    if earlier["tick"] != later["tick"]:
        return earlier["tick"] < later["tick"]
    return earlier["seq"] in later["predecessors"]


def _same_tick(group, row_ordered):
    """保留可证实的先后关系。显示行号只用来标识事件，不能作为首杀依据。"""
    if len(group) == 1:
        return group
    # 原始序号可能只剩部分。独立保留的解析行序可在文件重排后复原同刻次序。
    for field in ("original_seq", "source_order"):
        known = [e for e in group if e[field] is not None]
        if len({e[field] for e in known}) != len(known):
            row_ordered = False
            continue
        ordered = sorted(known, key=lambda e: e[field])
        if known != ordered:
            row_ordered = False
        for i, e in enumerate(ordered):
            e["predecessors"].update(other["seq"] for other in ordered[:i])

    # 唯一首杀标志只给对敌事件排序，不能推断自杀、误杀等相对位置。
    first = next((e for e in group if e.get("is_first_kill")), None)
    enemies = [e for e in group if e["enemy"]]
    if first is not None:
        if any(precedes(e, first) for e in enemies):
            first["is_first_kill"] = False
        else:
            if any(e["enemy"] for e in group[:group.index(first)]):
                row_ordered = False
            for e in enemies:
                if e is not first:
                    e["predecessors"].add(first["seq"])

    if row_ordered:
        for i, e in enumerate(group):
            e["predecessors"].update(other["seq"] for other in group[:i])
        return group

    return _display_order(group)


def _display_order(group):
    """只使用可证实的先后关系。多个可选行沿用输入顺序显示，不据此给首杀。"""
    # 例如①早于②、②早于③，即使①③没有共同序号，也能排除③为首笔。
    before = {e["seq"]: e["predecessors"] for e in group}
    for mid, earlier in before.items():
        for ids in before.values():
            if mid in ids:
                ids.update(earlier)
    # 两份证据互相矛盾时，只撤销有冲突的先后，保留共同支持的更早或更晚事件。
    conflicts = {i: {j for j in ids if i in before[j]} for i, ids in before.items()}
    for i, ids in conflicts.items():
        before[i].difference_update(ids)

    pending = {e["seq"]: e for e in group}
    ordered = []
    ambiguous = False
    while pending:
        ready = [i for i in pending if pending.keys().isdisjoint(before[i])]
        ambiguous |= len(ready) > 1
        ordered.append(pending.pop(ready[0]))
    if ambiguous:
        ordered[0]["order_unknown"] = True
    return ordered


def round_events(row, deaths, meta):
    """选手、详情与站位共用相同的有效事件，按原始 tick 分组核实先后。"""
    teams = {p["steam_id"]: p["team"] for p in meta["players"]}
    groups = defaultdict(list)
    for event in deaths:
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
        assigned = event["round_num"] is not None
        enemy = (assigned and cause == "kill" and attacker is not None and victim is not None
                 and teams[attacker] != teams[victim])
        groups[tick].append({**event, "cause": cause, "enemy": enemy, "predecessors": set()})

    events = [e for group in groups.values() for e in group]
    flags = [e for e in events if e.get("is_first_kill")]
    for first in flags:
        if (len(flags) != 1 or first["round_num"] is None or first["cause"] != "kill"
                or (first["attacker_steam_id"] and first["victim_steam_id"] and not first["enemy"])
                or any(e["enemy"] and precedes(e, first) for e in events)):
            first["is_first_kill"] = False

    # 项目原明细（含旧表）保序；来自未保序查询或重排的副本可显式声明来源。
    row_ordered = meta.get("kill_fields", {}).get("row_ordered", True)
    for tick in sorted(groups, key=lambda t: (t is None, t)):
        group = groups[tick]
        yield from group if tick is None else _same_tick(group, row_ordered)
