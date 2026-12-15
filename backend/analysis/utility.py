"""主动投出和轨迹分开保留。记录完整时只数主动事件，旧明细按类别恢复。"""

from collections import Counter, defaultdict

import polars as pl

UTILITY = ("smoke", "flash", "fire", "he")
TYPES = {"smoke": "smoke", "smokegrenade": "smoke", "flash": "flash", "flashbang": "flash",
         "molotov": "fire", "incgrenade": "fire", "incendiary": "fire", "incendiarygrenade": "fire",
         "he": "he", "hegrenade": "he"}


def category(name):
    return TYPES.get((name or "").lower().removeprefix("weapon_"))


def active_throws(rounds, roster, shots, events):
    """awpy.shots 为 weapon_fire 解析出稳定身份。按回合、类别校对原始事件是否齐全。"""
    windows = {rn: (start, end) for rn, start, end in
               rounds.select("round_num", "freeze_end_tick", "end_tick").iter_rows()}
    players = set(roster.select("round_num", "steam_id").iter_rows())
    resolved = defaultdict(set)
    raw, known = defaultdict(Counter), defaultdict(Counter)
    if events is not None:
        for rn, tick, item in events.select("round_num", "tick", "weapon").iter_rows():
            start, end = windows[rn]
            kind = category(item)
            if kind and start <= tick <= end:
                raw[rn, kind][tick] += 1
    for rn, tick, sid, item in shots.select("round_num", "tick", "steamid", "weapon").iter_rows():
        start, end = windows[rn]
        kind = category(item)
        if kind and start <= tick <= end and (rn, str(sid)) in players:
            resolved[rn, str(sid), kind].add(tick)
            known[rn, kind][tick] += 1

    # 空列表配合 complete 区分“确认没有投出”和“缺少依据”。不同位置帧不参与计数。
    rows = [
        (rn, sid, kind, sorted(resolved[rn, sid, kind]),
         events is not None and raw[rn, kind] == known[rn, kind])
        for rn, sid in sorted(players) for kind in UTILITY
    ]
    return pl.DataFrame(rows, orient="row", schema={
        "round_num": pl.Int32, "steam_id": pl.String, "type": pl.String,
        "ticks": pl.List(pl.Int32), "complete": pl.Boolean,
    })


def round_utility(members, start, end, deaths, grenades, throws, *, last_alive=None, uncertain_deaths=None):
    """有阵亡表时按阵亡时刻核对，缺表时传入本人最后确认存活的时刻（可为空字典）。"""
    actions = {(r["steam_id"], r["type"]): r for r in throws}
    tracks = defaultdict(list)
    for g in grenades or ():
        kind = category(g["type"])
        if kind and start <= g["throw_tick"] <= end:
            tracks[g["thrower_steam_id"], kind].append(g["throw_tick"])

    result = {}
    for sid in members:
        death = deaths[sid]["tick"] if sid in deaths else end + 1
        # 轨迹首帧必须严格早于独立依据。本人稍后明确投出的其他道具也能证明存活。
        confirmed_before = death
        if last_alive is not None and (uncertain_deaths is None or sid in uncertain_deaths):
            later_actions = (t for kind in UTILITY for t in actions.get((sid, kind), {}).get("ticks", ())
                             if start <= t <= end)
            confirmed_before = min(death, max(last_alive.get(sid, start), max(later_actions, default=start)))
        counts, at_least = {}, []
        for kind in UTILITY:
            row = actions.get((sid, kind))
            ticks = sorted(t for t in row["ticks"] if start <= t <= min(end, death)) if row else []
            # 主动投出事件本身就是依据，轨迹延迟、重复或缺失均不改变它的次数。
            if row and row["complete"]:
                counts[kind] = len(ticks)
                continue

            # 不完整记录只用主动事件尚未解释的轨迹补充。按先后顺序一对一消费，
            # 避免早先的一次主动投出被再次用于证明阵亡同刻的轨迹。
            count, matched = len(ticks), 0
            uncertain = grenades is None
            for tick in sorted(tracks[sid, kind]):
                if matched < len(ticks) and ticks[matched] <= tick:
                    matched += 1
                elif tick < confirmed_before:
                    count += 1
                else:
                    uncertain = True
            if uncertain and count:
                at_least.append(kind)
            counts[kind] = None if uncertain and not count else count
        result[sid] = {"utility": counts, "utility_at_least": at_least}
    return result
