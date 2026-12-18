"""在原始比赛清理前，保留主动出手、飞行实体与独立生效事件的对应关系。"""

from collections import defaultdict

import polars as pl

from analysis.utility import category


def _xyz(prefix):
    return {prefix + c: pl.Float32 for c in "xyz"}


_SHOT = {
    "id": pl.String, "round_num": pl.Int32, "seq": pl.Int32, "steam_id": pl.String,
    "type": pl.String, "weapon": pl.String, "tick": pl.Int32, **_xyz(""), "area": pl.String,
    "entity_id": pl.Int32, "entity_serial": pl.UInt32, "first_tick": pl.Int32, **_xyz("first_"),
    "last_tick": pl.Int32, **_xyz("last_"), "effect_tick": pl.Int32, **_xyz("effect_"),
    "expires": pl.Int32,
}
_FLIGHT = {
    "round_num": pl.Int32, "id": pl.String, "entity_id": pl.Int32, "entity_serial": pl.UInt32,
    "tick": pl.Int32, **_xyz(""),
}


def _point(source, prefix="", tick="tick"):
    return {prefix + "tick": source[tick], **{prefix + k: source.get(k) for k in "xyz"}}


def _effects(demo):
    # 烟雾保留同一抛射物的实体序号。火焰是新实体，必须以同一人、
    # 同一投掷物消失后紧接的起火 tick 对照，不能按起火点与落点的距离匹配。
    smoke, fire, burst = defaultdict(list), defaultdict(list), defaultdict(list)
    for item in demo.smokes.iter_rows(named=True):
        smoke[item["entity_id"], item["entity_serial"]].append(item)
    for item in demo.fires.iter_rows(named=True):
        fire[str(item["thrower_steamid"]), item["start_tick"]].append(item)
    events = demo.events
    for kind, name in (("flash", "flashbang_detonate"), ("he", "hegrenade_detonate")):
        if name not in events.names:
            continue
        for item in events[name].iter_rows(named=True):
            if item.get("entityid") and str(item["entityid"]).isdigit():
                burst[kind, int(item["entityid"])].append(item)

    def find(track):
        first, last = track[0], track[-1]
        kind = category(first["type"])
        entity = first["entity_id"]
        if kind == "smoke":
            matches = smoke[entity, first["entity_serial"]]
        elif kind == "fire":
            matches = fire[str(last["thrower_steamid"]), (last["end_tick"] or last["tick"]) + 1]
        else:
            # 闪光和高爆的落点事件不带实体序号。只接受实体生存区间内唯一的一笔。
            matches = [r for r in burst[kind, entity]
                       if first["tick"] <= r["tick"] <= (last["end_tick"] or last["tick"]) + 1]
        if len(matches) != 1:
            return None
        item = matches[0]
        tick = "start_tick" if kind in ("smoke", "fire") else "tick"
        if item[tick] is None or item[tick] < first["tick"]:
            return None
        return item, tick

    return find


def capture_throws(demo, tables, meta, places=None):
    active = {(sid, kind, tick): rn for rn, sid, kind, ticks in tables["utility"].select(
        "round_num", "steam_id", "type", "ticks"
    ).iter_rows() for tick in ticks}
    if not active:
        return {"throws": pl.DataFrame(schema=_SHOT), "flights": pl.DataFrame(schema=_FLIGHT)}
    area = {}
    if places is not None:
        area = {(sid, tick): name for sid, tick, name in places.select("steam_id", "tick", "area").iter_rows()}

    entities = defaultdict(list)
    for point in demo.grenades.sort("tick").iter_rows(named=True):
        if category(point["type"]):
            entities[point["entity_id"], point["entity_serial"]].append(point)

    # 使用原始人、类别和抛射物创建顺序。发射和首帧相隔数个 tick，不能按显示时间合并。
    # 同一实体或同一事件有多个候选时，保留出手，暂不提供对应轨迹。
    shots = {}
    by_owner = defaultdict(list)
    for seq, item in enumerate(demo.shots.iter_rows(named=True)):
        sid, tick, kind = str(item["steamid"]), item["tick"], category(item["weapon"])
        key = sid, kind, tick
        if key not in active or key in shots:
            continue
        rn = active[key]
        shots[key] = dict(id=f"r{rn}e{seq}", round_num=rn, seq=seq, steam_id=sid, type=kind,
                          weapon=item["weapon"].removeprefix("weapon_"), area=area.get((sid, tick)),
                          **_point(item))
        by_owner[sid, kind].append(key)

    matches, effects = defaultdict(list), defaultdict(list)
    find = _effects(demo)
    for entity, track in entities.items():
        identities = {str(p["thrower_steamid"]) for p in track if p["thrower_steamid"]}
        if len(identities) != 1:
            continue
        sid = identities.pop()
        first = track[0]
        tick = first["start_tick"] if first["start_tick"] is not None else first["tick"]
        # 精确归属同一次出手与随即生成的投掷物，排除之后的阵亡掉落。
        candidates = [key for key in by_owner[sid, category(first["type"])]
                      if 0 <= tick - key[2] <= meta["tick_rate"] / 4]
        if len(candidates) == 1:
            matches[candidates[0]].append(entity)
        effect = find(track)
        if effect:
            item, time_key = effect
            key = (category(first["type"]), item.get("entity_id", item.get("entityid")), item[time_key])
            effects[key].append((entity, item, time_key))

    confirmed = {entity: (item, time_key) for rows in effects.values() if len(rows) == 1
                 for entity, item, time_key in rows}
    flights = []
    for key, candidates in matches.items():
        if len(candidates) != 1:
            continue
        entity = candidates[0]
        shot, track = shots[key], entities[entity]
        shot.update(entity_id=entity[0], entity_serial=entity[1], **_point(track[0], "first_"),
                    **_point(track[-1], "last_"))
        if entity in confirmed:
            effect, field = confirmed[entity]
            shot.update(_point(effect, "effect_", field))
            shot["expires"] = effect.get("end_tick")
        flights.extend((shot["round_num"], shot["id"], *entity, p["tick"], p["x"], p["y"], p["z"])
                       for p in track)
    return {"throws": pl.DataFrame(list(shots.values()), schema=_SHOT, strict=False),
            "flights": pl.DataFrame(flights, orient="row", schema=_FLIGHT)}
