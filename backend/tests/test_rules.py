"""判断规则：购买类型、手枪局、T 方节奏（SPEC-002 C2 至 C4）。不需要 demo。"""

import pytest

from analysis import rules
from analysis.demo_parser import expected_a_side, match_end_problem


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        (0, "eco"),
        (9_999, "eco"),
        (10_000, "force"),
        (19_999, "force"),
        (20_000, "full"),
        (35_000, "full"),
    ],
)
def test_buy_type_thresholds(value, expected):
    assert rules.classify_buy(2, value) == expected


@pytest.mark.parametrize("round_num", [1, 13])
@pytest.mark.parametrize("value", [3_000, 15_000, 25_000])
def test_pistol_rounds_ignore_equipment_value(round_num, value):
    assert rules.classify_buy(round_num, value) == "pistol"
    assert rules.is_pistol_round(round_num)


@pytest.mark.parametrize("round_num", [2, 12, 14, 24, 25, 28, 31])
def test_other_rounds_including_overtime_are_not_pistol(round_num):
    assert not rules.is_pistol_round(round_num)
    # 加时开局的钱是固定的，按装备价值正常分类
    assert rules.classify_buy(round_num, 9_999) == "eco"
    assert rules.classify_buy(round_num, 20_000) == "full"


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
    assert (rules.FORCE_MIN_VALUE, rules.FULL_MIN_VALUE) == (10_000, 20_000)
    assert (rules.FAST_MAX_SECONDS, rules.NORMAL_MAX_SECONDS) == (30.0, 70.0)
    assert rules.BOMBSITE_PLACES == {"BombsiteA", "BombsiteB"}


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
