"""报告数据：5 种经济情境、每种买法、半场和加时分段、回合详情。用手写的小比赛，不需要 demo。"""

from __future__ import annotations

import polars as pl
import pytest
from match_factory import A_PLAYERS, B_PLAYERS, TICK_RATE, RoundSpec, make_match

from analysis.report import build_overview, build_report, economy_situations, round_detail
from analysis.weapons import weapon_name

# 买完以后的全队装备价值和剩余金钱 → 购买类型
BUYS = {"full": (25_000, 0), "half": (10_000, 10_000), "force": (10_000, 0), "eco": (1_000, 0)}


def side_of_a(rn: int) -> str:
    """A 先打 CT；加时 1 先打 T，以后每 3 回合换边（加时之间不换）。"""
    if rn <= 24:
        return "CT" if rn <= 12 else "T"
    return "CT" if ((rn - 25) // 3) % 4 in (1, 2) else "T"


def play(directory, winners: str, buys_a: dict[int, str] | None = None, buys_b: dict[int, str] | None = None):
    """winners 每个字母是一回合的胜方；没写买法的回合都是全起。"""
    specs = []
    for rn, winner in enumerate(winners, 1):
        a, b = BUYS[(buys_a or {}).get(rn, "full")], BUYS[(buys_b or {}).get(rn, "full")]
        specs.append(
            RoundSpec(winner=winner, a_side=side_of_a(rn), a_value=a[0], a_money=a[1], b_value=b[0], b_money=b[1])
        )
    return build_overview(make_match(directory, specs))


def situation(report, key):
    return next(s for s in report["situations"] if s["key"] == key)


def test_half_and_overtime_sections(tmp_path):
    overview = play(tmp_path / "m", "AB" * 15 + "A" * 2)  # 32 回合，打到第二个加时
    assert [(s["overtime"], s["half"], s["sides"]["A"], s["rounds"][0], s["rounds"][-1]) for s in overview["sections"]] == [
        (0, 1, "CT", 1, 12),
        (0, 2, "T", 13, 24),
        (1, 1, "T", 25, 27),
        (1, 2, "CT", 28, 30),
        (2, 1, "CT", 31, 32),
    ]


def test_half_scores_put_all_overtime_in_one_cell(tmp_path):
    overview = play(tmp_path / "m", "A" * 9 + "B" * 3 + "B" * 9 + "A" * 3 + "AAAB")
    cells = [(c["half"], c["side"], c["wins"], c["losses"]) for c in build_report(overview, "A")["halves"]]
    assert cells == [(1, "CT", 9, 3), (2, "T", 3, 9), (None, None, 3, 1)]
    cells = [(c["half"], c["side"], c["wins"], c["losses"]) for c in build_report(overview, "B")["halves"]]
    assert cells == [(1, "T", 3, 9), (2, "CT", 9, 3), (None, None, 1, 3)]


def test_only_rounds_1_and_13_are_pistols(tmp_path):
    overview = play(tmp_path / "m", "AB" * 15)
    assert [r["round"] for r in overview["rounds"] if r["pistol"]] == [1, 13]
    assert build_report(overview, "A")["pistols"] == [{"round": 1, "winner": "A"}, {"round": 13, "winner": "A"}]


def test_after_pistol(tmp_path):
    # A 赢第 1 回合、输第 13 回合
    overview = play(tmp_path / "m", "A" * 12 + "B" * 4)
    a, b = (economy_situations(overview["rounds"], team) for team in "AB")
    assert (a["after_pistol_loss"], a["third_after_pistol_win"]) == ([14], [3])
    assert (b["after_pistol_loss"], b["third_after_pistol_win"]) == ([2], [15])


def test_match_ending_right_after_a_pistol(tmp_path):
    overview = play(tmp_path / "m", "A" * 13)
    situations = economy_situations(overview["rounds"], "B")
    assert situations["after_pistol_loss"] == [2]  # 没有第 14 回合


@pytest.mark.parametrize(
    "winners, expected",
    [
        ("BBA", [3]),  # 手枪局输了也算进连败
        ("BABA", []),  # 没有连输两回合
        ("BBBBA", [3, 4, 5]),  # 连输 2 回合以上
        ("A" * 10 + "BB" + "BBA", [15]),  # 换边后重新计算：13 是手枪局，14 前面只输了 1 回合
        ("A" * 10 + "BB" + "A", []),
        ("AB" * 11 + "BB" + "BBB" + "A", [24, 27]),  # 第 23、24 回合的连败不带进加时
        ("AB" * 12 + "BBB" + "BBA", [27, 30]),  # 加时每 3 回合换边，重新计算
        ("AB" * 12 + "ABB" + "BAB" + "ABB" + "A", []),
    ],
)
def test_losing_streak_is_counted_within_a_half(tmp_path, winners, expected):
    overview = play(tmp_path / "m", winners)
    assert economy_situations(overview["rounds"], "A")["after_losing_streak"] == expected


def test_opponent_buys(tmp_path):
    overview = play(tmp_path / "m", "ABABABABAB", buys_b={4: "eco", 6: "force", 8: "half", 10: "eco"}, buys_a={3: "eco"})
    a, b = (economy_situations(overview["rounds"], team) for team in "AB")
    assert (a["opponent_eco"], a["opponent_force_or_half"]) == ([4, 10], [6, 8])
    assert (b["opponent_eco"], b["opponent_force_or_half"]) == ([3], [])


def test_situation_lists_buys_and_results(tmp_path):
    overview = play(
        tmp_path / "m", "BBBAAAAA", buys_a={3: "force", 4: "eco", 8: "half"}, buys_b={5: "eco", 6: "eco", 8: "eco"}
    )
    report = build_report(overview, "A")
    assert situation(report, "opponent_eco") == {
        "key": "opponent_eco", "rounds": [5, 6, 8], "wins": 3, "losses": 0,
        "buys": [{"buy": "full", "count": 2}, {"buy": "half", "count": 1}],
    }  # fmt: skip
    assert situation(report, "after_losing_streak") == {
        "key": "after_losing_streak", "rounds": [3, 4], "wins": 1, "losses": 1,
        "buys": [{"buy": "force", "count": 1}, {"buy": "eco", "count": 1}],
    }  # fmt: skip
    assert situation(report, "opponent_force_or_half") == {
        "key": "opponent_force_or_half", "rounds": [], "buys": [], "wins": 0, "losses": 0,
    }  # fmt: skip


def test_buy_counts_add_up(tmp_path):
    overview = play(tmp_path / "m", "ABABABABABABAA", buys_a={2: "eco", 3: "eco", 5: "half", 14: "eco"})
    buys = {b["buy"]: (b["rounds"], b["wins"], b["losses"]) for b in build_report(overview, "A")["buys"]}
    # 赢下手枪局后的第 2、14 回合一律算全起，不看金额
    assert buys == {"full": (10, 4, 6), "half": (1, 1, 0), "force": (0, 0, 0), "eco": (1, 1, 0), "pistol": (2, 2, 0)}


def test_draw_round_is_neither_won_nor_lost(tmp_path):
    overview = play(tmp_path / "m", "ABAA")
    overview["rounds"][3]["winner"] = None
    [full] = [b for b in build_report(overview, "A")["buys"] if b["buy"] == "full"]
    assert (full["rounds"], full["wins"], full["losses"]) == (3, 1, 1)


def test_average_uses_players_present(tmp_path):
    directory = make_match(tmp_path / "m", [RoundSpec(a_value=3_410, a_money=402, a_players=4, b_players=0)])
    overview = build_overview(directory)
    assert overview["rounds"][0]["teams"]["A"]["equipment"] == 852  # 852.5，和核对表的取整方式一致
    assert overview["rounds"][0]["teams"]["B"]["equipment"] is None
    assert round_detail(directory, 1)["teams"]["A"] == {
        "side": "CT", "buy": "pistol", "equipment_total": 3_410, "equipment": 852, "money": 100,
    }  # fmt: skip


def write_kills(directory, rows):
    """rows：(第几秒, 击杀者, 被击杀者, 武器, 爆头)，都在第 1 回合。"""
    fe = pl.read_parquet(directory / "rounds.parquet")["freeze_end_tick"][0]
    pl.DataFrame(
        [(fe + int(s * TICK_RATE), 1, killer, victim, weapon, head) for s, killer, victim, weapon, head in rows],
        schema={
            "tick": pl.Int32, "round_num": pl.Int32, "attacker_steam_id": pl.String, "victim_steam_id": pl.String,
            "weapon": pl.String, "headshot": pl.Boolean,
        },
        orient="row",
    ).write_parquet(directory / "kills.parquet")  # fmt: skip


def test_round_detail(tmp_path):
    directory = make_match(
        tmp_path / "m", [RoundSpec(winner="B", win_reason="target_bombed", plant_seconds=59.5, bomb_site="B")]
    )
    a, b = [sid for sid, _ in A_PLAYERS], [sid for sid, _ in B_PLAYERS]
    write_kills(directory, [(24.5, b[0], a[0], "ak47_txz02", True), (61.0, a[1], b[0], "deagle", False)])
    detail = round_detail(directory, 1)
    assert detail["kills"] == [
        {"seconds": 24.5, "cause": "kill", "attacker": {"name": "B1", "side": "T"}, "victim": {"name": "A1", "side": "CT"},
         "weapon": "AK-47", "headshot": True},
        {"seconds": 61.0, "cause": "kill", "attacker": {"name": "A2", "side": "CT"}, "victim": {"name": "B1", "side": "T"},
         "weapon": "Desert Eagle", "headshot": False},
    ]  # fmt: skip
    assert (detail["winner"], detail["win_reason"], detail["end_seconds"]) == ("B", "target_bombed", 100.0)
    assert (detail["bomb_site"], detail["plant_seconds"]) == ("B", 59.5)


def test_round_without_plant_and_unknown_round(tmp_path):
    directory = make_match(tmp_path / "m", [RoundSpec()])
    detail = round_detail(directory, 1)
    assert (detail["bomb_site"], detail["plant_seconds"]) == (None, None)
    assert round_detail(directory, 2) is None


def test_leaving_the_server_is_not_a_kill(tmp_path):
    directory = make_match(tmp_path / "m", [RoundSpec()])  # 回合在第 100 秒结束
    a, b = [sid for sid, _ in A_PLAYERS], [sid for sid, _ in B_PLAYERS]
    write_kills(
        directory,
        [
            (-30.0, a[0], a[0], "world", False),  # 冻结时间里离开服务器
            (20.0, a[1], a[1], "world", False),  # 回合中摔死
            (50.0, None, a[2], "planted_c4", False),  # 被 C4 炸死
            (55.0, b[2], b[2], "hegrenade", False),  # 炸死自己
            (60.0, a[3], a[4], "m4a1", False),  # 误杀队友
            (102.0, b[0], a[3], "awp", False),  # 回合结束后的击杀
            (104.0, b[1], b[1], "world", False),  # 回合结束后离开服务器
        ],
    )
    kills = round_detail(directory, 1)["kills"]
    shown = [(k["seconds"], k["cause"], k["attacker"] and k["attacker"]["name"], k["victim"]["name"], k["weapon"]) for k in kills]
    assert shown == [
        (20.0, "suicide", None, "A2", None),
        (50.0, "c4", None, "A3", None),
        (55.0, "suicide", None, "B3", None),
        (60.0, "kill", "A4", "A5", "M4A4"),
        (102.0, "kill", "B1", "A4", "AWP"),
    ]


@pytest.mark.parametrize(
    "raw, name",
    [
        ("ak47", "AK-47"),
        ("weapon_ak47", "AK-47"),
        ("ak47_txz02", "AK-47"),
        ("m4a1_silencer", "M4A1-S"),
        ("m4a1_silencer_vip", "M4A1-S"),
        ("m4a1_txz19", "M4A4"),
        ("knife_t", "Knife"),
        ("knife_karambit", "Knife"),
        ("something_new", "something_new"),
    ],
)
def test_weapon_names(raw, name):
    assert weapon_name(raw) == name
