"""判断规则：购买类型、手枪局、T 方节奏（SPEC-002 C2 至 C4）。不需要 demo。"""

import pytest

from analysis import rules
from analysis.demo_parser import expected_a_side, match_end_problem


# 全队合计按 5 人折算：人均装备价值 $1,000、$3,500 和人均剩余金钱 $1,500 两侧
@pytest.mark.parametrize(
    ("equipment_pp", "money_pp", "expected"),
    [
        (0, 0, "eco"),
        (999, 5_000, "eco"),  # 装备不到 $1,000，钱再多也是 eco
        (1_000, 1_499, "force"),
        (1_000, 1_500, "half"),
        (3_499, 1_499, "force"),
        (3_499, 1_500, "half"),
        (3_500, 0, "full"),  # 装备达到 $3,500，不看钱
        (3_500, 9_000, "full"),
        (6_000, 200, "full"),
    ],
)
def test_buy_type_thresholds(equipment_pp, money_pp, expected):
    assert rules.classify_buy(2, equipment_pp * 5, money_pp * 5, 5) == expected


def test_buy_type_uses_per_player_values_when_someone_is_missing():
    # 4 人在场：合计 $14,000 → 人均 $3,500，是全起；按 5 人算就会是 $2,800
    assert rules.classify_buy(5, 14_000, 0, 4) == "full"
    assert rules.classify_buy(5, 14_000, 0, 5) == "force"
    # 人均剩余金钱也按在场人数算：4 人合计 $6,000 → 人均 $1,500
    assert rules.classify_buy(5, 8_000, 6_000, 4) == "half"
    assert rules.classify_buy(5, 0, 0, 0) == "eco"


@pytest.mark.parametrize("round_num", [1, 13])
@pytest.mark.parametrize(("value", "money"), [(3_000, 0), (15_000, 10_000), (25_000, 0)])
def test_pistol_rounds_ignore_equipment_and_money(round_num, value, money):
    assert rules.classify_buy(round_num, value, money, 5) == "pistol"
    assert rules.is_pistol_round(round_num)


@pytest.mark.parametrize("round_num", [2, 12, 14, 24, 25, 28, 31])
def test_other_rounds_including_overtime_are_not_pistol(round_num):
    assert not rules.is_pistol_round(round_num)
    # 加时开局的钱是固定的，按人均值正常分类
    assert rules.classify_buy(round_num, 4_995, 25_000, 5) == "eco"
    assert rules.classify_buy(round_num, 10_000, 10_000, 5) == "half"
    assert rules.classify_buy(round_num, 10_000, 5_000, 5) == "force"
    assert rules.classify_buy(round_num, 17_500, 0, 5) == "full"


# ---- 手枪局后一回合（第 2、14 回合）----


@pytest.mark.parametrize("round_num", [2, 14])
def test_pistol_winner_is_full_in_the_next_round_whatever_the_money(round_num):
    winner_of = {round_num - 1: "A"}
    assert rules.won_previous_pistol(round_num, "A", winner_of)
    assert not rules.won_previous_pistol(round_num, "B", winner_of)
    # 赢家：人均 $3,470、剩 $660（12.7_cache 第 14 回合 A 队），甚至人均只有 $500，都记全起
    assert rules.classify_buy(round_num, 17_350, 3_300, 5, won_pistol=True) == "full"
    assert rules.classify_buy(round_num, 2_500, 0, 5, won_pistol=True) == "full"
    # 输家照常判断
    assert rules.classify_buy(round_num, 17_350, 3_300, 5, won_pistol=False) == "force"
    assert rules.classify_buy(round_num, 2_500, 0, 5, won_pistol=False) == "eco"


@pytest.mark.parametrize("round_num", [3, 13, 15, 25, 26, 29])
def test_other_rounds_ignore_the_pistol_winner_rule(round_num):
    # 加时没有手枪局：第 25 回合赢了，第 26 回合也照常判断
    winner_of = {round_num - 1: "A"}
    assert not rules.won_previous_pistol(round_num, "A", winner_of)
    expected = "pistol" if round_num == 13 else "force"
    assert rules.classify_buy(round_num, 17_350, 3_300, 5, won_pistol=True) == expected


def test_no_winner_in_the_pistol_round_means_no_bonus():
    assert not rules.won_previous_pistol(2, "A", {1: None})
    assert not rules.won_previous_pistol(2, "A", {})


@pytest.mark.parametrize(
    ("weapon", "expected"),
    [("ak47", True), ("m4a1", True), ("m4a1_silencer", True), ("weapon_awp", True), ("ssg08", True), ("galilar", True),
     ("mp9", False), ("mac10", False), ("mag7", False), ("negev", False), ("deagle", False), (None, False), ("", False)],
)
def test_long_guns_are_rifles_and_snipers(weapon, expected):
    assert rules.is_long_gun(weapon) is expected


@pytest.mark.parametrize(
    ("seconds", "expected"),
    [
        (0.0, "fast"),
        (29.875, "fast"),
        (30.0, "fast"),
        (30.125, "normal"),
        (70.0, "normal"),
        (70.125, "slow"),
        (110.0, "slow"),
        (None, "no_entry"),
    ],
)
def test_tempo_thresholds(seconds, expected):
    assert rules.classify_tempo(seconds) == expected


def test_thresholds_live_in_one_place():
    assert rules.PISTOL_ROUNDS == {1, 13}
    assert rules.PISTOL_FOLLOWUP_ROUNDS == {2, 14}
    assert (rules.ECO_MAX_EQUIPMENT, rules.FULL_MIN_EQUIPMENT, rules.HALF_MIN_MONEY) == (1_000, 3_500, 1_500)
    assert rules.ENTRY_MIN_T_IN_SITE == 3
    assert rules.BOMBSITE_PLACES == {"BombsiteA", "BombsiteB"}
    assert (rules.FAST_MAX_SECONDS, rules.NORMAL_MAX_SECONDS) == (30.0, 70.0)


@pytest.mark.parametrize(
    ("a", "b"),
    [(13, 0), (13, 11), (9, 13), (16, 14), (12, 16), (16, 12), (19, 17), (15, 19)],
)
def test_finished_matches(a, b):
    assert match_end_problem(a, b, 24, 6) is None


@pytest.mark.parametrize(("a", "b"), [(12, 10), (13, 12), (5, 3), (15, 14), (16, 15), (17, 15)])
def test_unfinished_matches_are_flagged(a, b):
    assert match_end_problem(a, b, 24, 6).endswith("比赛提前结束或 demo 不完整")


def test_expected_sides_with_overtime():
    sides = "".join(expected_a_side(rn, 24, 6)[0] for rn in range(1, 37))
    # 常规时间上半场 CT、下半场 T；每段加时前一半沿用上一段的阵营，后一半换边
    assert sides == "C" * 12 + "T" * 12 + "TTTCCC" + "CCCTTT"


def test_first_kill_only_counts_kills_of_opponents():
    import polars as pl

    from analysis.demo_parser import first_kill_flags

    kills = pl.DataFrame(
        {
            "round_num": [1, 1, 1, 2, 2, 3, 3],
            "seq": [0, 1, 2, 3, 4, 5, 6],
            # 回合 1：先误杀队友、再自杀，然后才击杀对手；回合 2：只有摔死和误杀；回合 3：直接击杀对手
            "attacker_side": ["T", "CT", "CT", None, "T", "CT", "T"],
            "victim_side": ["T", "CT", "T", "CT", "T", "T", "CT"],
        }
    )
    assert first_kill_flags(kills).to_list() == [False, False, True, False, False, True, False]


# ---- “买完以后”的取法（SPEC-002 补充细节第 4 条）----


def _after_buy_inputs():
    import polars as pl

    freeze = pl.DataFrame(
        {
            "round_num": [2, 2, 2],
            "steam_id": ["p1", "p2", "p3"],
            "equipment_value": [1_000, 3_700, 200],
            "money": [3_000, 500, 100],
            "primary_weapon": [None, "ak47", None],
            "armor": [0, 100, 0],
        }
    )
    # p1：冻结结束后买甲 $650、买 AK $2,700，中间拿到击杀奖励 $300（不算）
    # p2：什么也没买，但被打掉护甲
    # p3：钱只有 $100，拿到奖励 $300 后买了 $300 的道具（剩余金钱最少为 0）；死后护甲读数不算
    window = pl.DataFrame(
        {
            "round_num": [2] * 9,
            "tick": [100, 110, 120, 130, 100, 130, 100, 110, 120],
            "steam_id": ["p1", "p1", "p1", "p1", "p2", "p2", "p3", "p3", "p3"],
            "money": [3_000, 2_350, 2_650, 0, 500, 500, 100, 400, 100],
            "armor": [0, 100, 100, 100, 100, 0, 0, 0, 100],
            "health": [100, 100, 100, 100, 100, 100, 100, 100, 0],
        }
    )
    purchases = pl.DataFrame({"round_num": [2], "steam_id": ["p1"]}, schema={"round_num": pl.Int64, "steam_id": pl.String})
    return freeze, window, purchases


def test_after_buy_counts_purchases_but_not_kill_rewards():
    from analysis.demo_parser import after_buy

    freeze, window, purchases = _after_buy_inputs()
    rows = {r["steam_id"]: r for r in after_buy(freeze, window, purchases).iter_rows(named=True)}
    # p1：钱 3000 → 2350（-650）→ 2650（+300 奖励）→ 0（-2650）：花费 3300
    assert rows["p1"]["equipment_value"] == 1_000 + 3_300
    assert rows["p1"]["money"] == 0  # 3000 - 3300，最少为 0
    assert rows["p1"]["armored"] and rows["p1"]["long_guns"] == 1
    assert rows["p2"]["equipment_value"] == 3_700 and rows["p2"]["money"] == 500
    assert rows["p2"]["armored"] and rows["p2"]["long_guns"] == 1  # 冻结结束时有甲、有长枪
    assert rows["p3"]["equipment_value"] == 500 and rows["p3"]["money"] == 0
    assert not rows["p3"]["armored"]


def test_buy_end_uses_the_event_or_the_buy_time():
    import polars as pl

    from analysis.demo_parser import buy_end_ticks

    rounds = pl.DataFrame({"round_num": [1, 2, 3], "freeze_end_tick": [1_000, 10_000, 20_000], "end_tick": [9_000, 10_500, 29_000]})
    # 第 1 回合有事件；第 2 回合没有事件，按 20 秒推算但不超过回合结束；第 3 回合的事件在回合外，也按推算
    out = buy_end_ticks(rounds, [2_281, 40_000], 64.0, 20)
    assert out == {1: 2_281, 2: 10_500, 3: 21_280}
