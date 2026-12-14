"""购买类型、手枪局和 T 方节奏的判断标准（SPEC-002 补充细节第 3 至 5 条，2026-12-11 修改后的版本）。

阈值只写在这个文件里。负责人抽查核对表后要调整标准，只改这里，
再重新运行批量测量生成核对表。
"""

from __future__ import annotations

# 手枪局：常规时间上下半场的第一回合。加时开局有固定的钱，不算手枪局。
PISTOL_ROUNDS: frozenset[int] = frozenset({1, 13})

# 手枪局后一回合：赢下上一回合手枪局的一方一律记为全起，不看金额；输掉的一方照常判断。
PISTOL_FOLLOWUP_ROUNDS: frozenset[int] = frozenset(r + 1 for r in PISTOL_ROUNDS)

# 半场的划分：常规时间每半场 12 回合；加时每 6 回合一节，每 3 回合换边。
HALF_ROUNDS = 12
REGULATION_ROUNDS = HALF_ROUNDS * 2
OVERTIME_HALF_ROUNDS = 3

# 关键经济局的原因（SPEC-003 补充细节第 5 条）。
LOSING_STREAK_ROUNDS = 2  # 连输：同一半场里，前面至少连输这么多回合
NEAR_MATCH_POINT_SCORE = 11  # 常规时间里，对方到这个分数就提醒

# 购买类型：买完以后的人均值（全队合计 ÷ 冻结时间结束时的在场人数，美元）。取法见 demo_parser.after_buy。
FULL_MIN_EQUIPMENT = 3_500  # 人均装备价值达到它是全起
ECO_MAX_EQUIPMENT = 1_000  # 人均装备价值低于它是 eco
HALF_MIN_MONEY = 1_500  # 介于两者之间时，人均剩余金钱达到它是半起，否则是强起

# T 方进点：下面三种情况最早出现的一刻——带 C4 的 T 进入包点区域；至少这么多名存活的 T
# 同时在同一个包点区域里（带不带 C4 都算）；开始下包。
ENTRY_MIN_T_IN_SITE = 3

# 包点区域：demo 自带的地点名（地图上的包点区域，不是游戏里能下包的那一小块范围）。
BOMBSITE_PLACES: frozenset[str] = frozenset({"BombsiteA", "BombsiteB"})

# T 方节奏：进点用时（秒，从冻结时间结束算起）。
FAST_MAX_SECONDS = 30.0  # 不超过它是快攻
NORMAL_MAX_SECONDS = 70.0  # 不超过它是常规，超过是慢打

# 第 10 秒持狙与 M1 的狙击击杀统计共用游戏物品集合。
SNIPER_WEAPONS = frozenset({"awp", "ssg08", "g3sg1", "scar20"})

# 长枪：步枪和狙击枪（demo 里的武器名）。只用于核对表，不参与判断。
LONG_GUNS: frozenset[str] = frozenset(
    {
        "ak47", "m4a1", "m4a1_silencer", "galilar", "famas", "aug", "sg556",  # 步枪
        *SNIPER_WEAPONS,
    }
)

# 购买类型的取值
PISTOL = "pistol"
ECO = "eco"
HALF = "half"
FORCE = "force"
FULL = "full"

# T 方节奏的取值
FAST = "fast"
NORMAL = "normal"
SLOW = "slow"
NO_ENTRY = "no_entry"


def is_pistol_round(round_num: int) -> bool:
    return round_num in PISTOL_ROUNDS


def half_of(round_num: int) -> tuple[int, int]:
    """这一回合在哪个半场：(第几个加时，前半段还是后半段)。

    常规时间的第一个数是 0，加时从 1 起；第二个数是 1 或 2。
    """
    if round_num <= REGULATION_ROUNDS:
        return 0, (round_num - 1) // HALF_ROUNDS + 1
    overtime, half = divmod((round_num - REGULATION_ROUNDS - 1) // OVERTIME_HALF_ROUNDS, 2)
    return overtime + 1, half + 1


def is_last_round_of_half(round_num: int) -> bool:
    """半场的最后一回合，加时是每 3 回合一段。下一回合换边或进加时，钱会重置。"""
    return half_of(round_num) != half_of(round_num + 1)


def match_point_score(round_num: int) -> int:
    """这一回合开始前有多少分，再赢一回合就赢下整场：常规时间 12，加时 1 是 15，加时 2 是 18。"""
    overtime, _ = half_of(round_num)
    return HALF_ROUNDS + OVERTIME_HALF_ROUNDS * overtime


def won_previous_pistol(round_num: int, team: str, winner_of: dict[int, str | None]) -> bool:
    """这一回合是不是手枪局后一回合，而且 team 赢下了上一回合的手枪局。winner_of：回合号 → 胜方。"""
    return round_num in PISTOL_FOLLOWUP_ROUNDS and winner_of.get(round_num - 1) == team


def classify_buy(round_num: int, equipment_value: int, money: int, player_count: int, won_pistol: bool = False) -> str:
    """一支队伍在一个回合的购买类型：pistol、eco、half、force 或 full。

    equipment_value 和 money 是全队合计，按 player_count 折算成人均再判断。
    won_pistol：这一队赢下了上一回合的手枪局（见 won_previous_pistol），手枪局后一回合直接记全起。
    """
    if is_pistol_round(round_num):
        return PISTOL
    if won_pistol and round_num in PISTOL_FOLLOWUP_ROUNDS:
        return FULL
    if player_count <= 0:
        return ECO  # 没有人在场，也就没有装备
    equipment = equipment_value / player_count
    if equipment >= FULL_MIN_EQUIPMENT:
        return FULL
    if equipment < ECO_MAX_EQUIPMENT:
        return ECO
    if money / player_count >= HALF_MIN_MONEY:
        return HALF
    return FORCE


def classify_tempo(entry_seconds: float | None) -> str:
    """T 方节奏：fast、normal、slow；没有满足进点条件也没下包时是 no_entry。"""
    if entry_seconds is None:
        return NO_ENTRY
    if entry_seconds <= FAST_MAX_SECONDS:
        return FAST
    if entry_seconds <= NORMAL_MAX_SECONDS:
        return NORMAL
    return SLOW


def is_long_gun(weapon: str | None) -> bool:
    return bool(weapon) and weapon.removeprefix("weapon_") in LONG_GUNS
