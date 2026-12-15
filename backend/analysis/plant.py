"""同一份下包记录供进点统计与经济详情使用，时间缺失不抹去下包事实。"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Plant:
    tick: int | None
    site: str | None
    planted: bool
    recorded: bool
    estimated: bool


def plant_info(row) -> Plant:
    raw = row.get("plant_tick")
    start, end = row.get("freeze_end_tick"), row.get("end_tick")
    # 兼容旧明细的整数值浮点列。时间按原始 tick 校验，不舍入、不截断。
    whole = type(raw) is int or (isinstance(raw, float) and raw.is_integer())
    tick = int(raw) if whole and start is not None and end is not None and start <= raw <= end else None
    site = row.get("bomb_site")
    if site not in ("A", "B"):
        site = None
    planted = (
        raw is not None or site is not None or bool(row.get("planter_steam_id"))
        or row.get("plant_estimated") is True or row.get("win_reason") in ("bomb_defused", "target_bombed")
    )
    # 完整记录要么能给出包点与时间，要么能确认本局未下包。
    recorded = (site is not None and tick is not None) if planted else (
        "plant_tick" in row and "bomb_site" in row and row["bomb_site"] is None
    )
    return Plant(tick, site, planted, recorded, tick is not None and row.get("plant_estimated") is True)
