"""购买类型、手枪局和 T 方节奏的判断标准（SPEC-002 补充细节第 3 至 5 条）。

阈值只写在这个文件里。负责人抽查核对表后要调整标准，只改这里，
再重新运行批量测量生成核对表。
"""

from __future__ import annotations

# 手枪局：常规时间上下半场的第一回合。加时开局有固定的钱，不算手枪局。
PISTOL_ROUNDS: frozenset[int] = frozenset({1, 13})

# 购买类型：冻结时间结束时全队的装备价值合计（美元）。
FORCE_MIN_VALUE = 10_000  # 低于它是 eco
FULL_MIN_VALUE = 20_000  # 达到它是全起

# T 方节奏：第一名 T 进入包点区域或开始下包的用时（秒，从冻结时间结束算起）。
FAST_MAX_SECONDS = 30.0  # 不超过它是快攻
NORMAL_MAX_SECONDS = 70.0  # 不超过它是常规，超过是慢打

# 包点区域：demo 自带的地点名。
BOMBSITE_PLACES: frozenset[str] = frozenset({"BombsiteA", "BombsiteB"})

# 购买类型的取值
PISTOL = "pistol"
ECO = "eco"
FORCE = "force"
FULL = "full"

# T 方节奏的取值
FAST = "fast"
NORMAL = "normal"
SLOW = "slow"
NO_ENTRY = "no_entry"


def is_pistol_round(round_num: int) -> bool:
    return round_num in PISTOL_ROUNDS


def classify_buy(round_num: int, equipment_value: int) -> str:
    """一支队伍在一个回合的购买类型：pistol、eco、force 或 full。"""
    if is_pistol_round(round_num):
        return PISTOL
    if equipment_value < FORCE_MIN_VALUE:
        return ECO
    if equipment_value < FULL_MIN_VALUE:
        return FORCE
    return FULL


def classify_tempo(entry_seconds: float | None) -> str:
    """T 方节奏：fast、normal、slow；没人进包点也没下包时是 no_entry。"""
    if entry_seconds is None:
        return NO_ENTRY
    if entry_seconds <= FAST_MAX_SECONDS:
        return FAST
    if entry_seconds <= NORMAL_MAX_SECONDS:
        return NORMAL
    return SLOW
