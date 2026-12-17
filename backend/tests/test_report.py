"""报告数据：每种买法、关键经济局和原因、半场和加时分段、回合详情。用手写的小比赛，不需要 demo。"""

from __future__ import annotations

import polars as pl
import pytest
from match_factory import A_PLAYERS, B_PLAYERS, TICK_RATE, RoundSpec, make_match

from analysis.report import build_overview, build_report, round_detail, up_to_date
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


def key_rounds(overview, focus="A") -> dict[int, list[str]]:
    """回合号 → 原因。带参数的原因写成 upset_by:force、losing_streak:3。"""
    return {
        k["round"]: [":".join(str(v) for v in reason.values()) for reason in k["reasons"]]
        for k in build_report(overview, focus)["key_rounds"]
    }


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


def test_only_low_buys_and_upset_full_buys_are_key_rounds(tmp_path):
    overview = play(
        tmp_path / "m",
        "ABAB" + "ABABAB",
        buys_a={4: "eco", 5: "half", 6: "force"},
        buys_b={7: "eco", 8: "force"},
    )
    # 7：全起打赢对方 eco，不算；8：全起输给对方强起，算；3、9、10：双方都全起，不算
    assert list(key_rounds(overview)) == [4, 5, 6, 8]
    # B 的视角：7 是自己 eco，8 是自己强起
    assert list(key_rounds(overview, "B")) == [5, 7, 8]


def test_upset_win_and_upset_loss(tmp_path):
    overview = play(
        tmp_path / "m",
        "AAAAA" + "BBB",
        buys_a={3: "eco", 4: "half", 5: "force"},
        buys_b={5: "force", 6: "eco", 7: "half", 8: "force"},
    )
    assert key_rounds(overview) == {
        3: ["upset_win"],
        4: ["upset_win"],
        5: [],  # 对方也是强起，不算翻盘，也没有别的原因
        6: ["upset_by:eco"],
        7: ["upset_by:half"],  # 上回合也被翻盘、连输，都不写
        8: ["upset_by:force"],
    }


def test_after_losing_the_pistol(tmp_path):
    # A 输掉两个手枪局
    overview = play(tmp_path / "m", "BB" + "A" * 10 + "BB", buys_a={2: "eco", 14: "force"})
    assert key_rounds(overview) == {2: ["lost_pistol"], 14: ["lost_pistol"]}
    # 赢了手枪局的一方没有
    assert key_rounds(play(tmp_path / "n", "AB", buys_a={2: "eco"})) == {}  # 赢下手枪局后一律算全起


def test_after_a_lost_full_buy(tmp_path):
    overview = play(
        tmp_path / "m", "AAB" + "BAB" + "BAA" + "B", buys_a={4: "eco", 7: "half", 8: "force"}, buys_b={6: "force"}
    )
    assert key_rounds(overview) == {
        4: ["full_lost_before"],  # 第 3 回合双方全起，输了
        6: ["upset_by:force"],
        7: ["full_upset_before"],  # 第 6 回合全起被强起翻盘
        8: ["upset_win", "losing_streak:2"],  # 第 7 回合自己是半起，不算全起打输
    }


@pytest.mark.parametrize(
    "winners, expected",
    [
        ("BBB", {3: 2}),  # 手枪局输了也算进连输
        ("BABB", {}),  # 第 4 回合前只输了 1 回合
        ("BBBBB", {3: 2, 4: 3, 5: 4}),
        ("A" * 10 + "BB" + "BBB", {15: 2}),  # 换边后重新计算：14 前面只输了第 13 回合
        ("AB" * 11 + "BB" + "BBB" + "B", {24: 2, 27: 2}),  # 第 23、24 回合不带进加时；28 换边，重新计算
    ],
)
def test_losing_streak_is_counted_within_a_half(tmp_path, winners, expected):
    overview = play(tmp_path / "m", winners, buys_a={rn: "eco" for rn in range(1, 40)})
    found = {
        k["round"]: reason["count"]
        for k in build_report(overview, "A")["key_rounds"]
        for reason in k["reasons"]
        if reason["key"] == "losing_streak"
    }
    assert found == expected


def rounds_with(overview, reason: str, focus="A") -> list[int]:
    return [rn for rn, reasons in key_rounds(overview, focus).items() if reason in reasons]


def test_last_round_of_each_half(tmp_path):
    overview = play(tmp_path / "m", "AB" * 16, buys_a={rn: "force" for rn in range(1, 33)})
    assert rounds_with(overview, "last_round_of_half") == [12, 24, 27, 30]  # 提前结束的第 32 回合不算


def test_previous_round_does_not_carry_over_to_the_next_half(tmp_path):
    # 第 12、24、27 回合全起打输，下一回合已经换边
    overview = play(tmp_path / "m", "AB" * 12 + "ABB" + "A", buys_a={13: "eco", 25: "eco", 28: "eco"})
    assert key_rounds(overview) == {25: ["upset_win"], 28: ["upset_win"]}


def test_opponent_close_to_winning(tmp_path):
    low = {rn: "force" for rn in range(1, 40)}
    # 第 12、13 回合前对方 11 分，第 14 至 16 回合前 12 分；13 是手枪局，不列
    overview = play(tmp_path / "m", "B" * 11 + "AB" + "AAB", buys_a=low)
    assert rounds_with(overview, "opponent_on_11") == [12]
    assert rounds_with(overview, "opponent_match_point") == [14, 15, 16]
    # 加时 1 从 12:12 开始，对方 15 分是赛点；加时里没有“对方 11 分”
    overview = play(tmp_path / "n", "AB" * 12 + "BBB" + "AAA" + "BBBB", buys_a=low)
    assert rounds_with(overview, "opponent_on_11") == [23, 24]
    assert rounds_with(overview, "opponent_match_point") == [28, 29, 30, 34]  # 加时 2 从 15:15 开始，18 分是赛点
    # 被翻盘的回合也写这几条
    overview = play(tmp_path / "o", "B" * 12 + "AB", buys_b={14: "eco"})
    assert key_rounds(overview)[14] == ["upset_by:eco", "opponent_match_point"]


def test_reasons_are_in_a_fixed_order(tmp_path):
    overview = play(tmp_path / "m", "B" * 11 + "A", buys_a={12: "force"})
    assert key_rounds(overview) == {
        12: ["upset_win", "full_lost_before", "losing_streak:11", "last_round_of_half", "opponent_on_11"]
    }


def test_no_key_rounds(tmp_path):
    overview = play(tmp_path / "m", "AB" * 5)
    assert build_report(overview, "A")["key_rounds"] == []


def test_draw_is_not_a_loss(tmp_path):
    overview = play(tmp_path / "m", "ABBBB", buys_a={4: "eco", 5: "eco"})
    overview["rounds"][2]["winner"] = None
    assert key_rounds(overview) == {4: [], 5: []}  # 第 3 回合平局，不算全起打输，也打断连输


def test_old_report_is_calculated_again(tmp_path):
    overview = play(tmp_path / "m", "BB", buys_a={2: "eco"})
    report = build_report(overview, "A")
    assert up_to_date({"buys": [], "situations": []}, overview, "A") == report
    assert up_to_date(report, overview, "A") is report


def test_buy_counts_add_up(tmp_path):
    overview = play(tmp_path / "m", "ABABABABABABAA", buys_a={2: "eco", 3: "eco", 5: "half", 14: "eco"})
    buys = [(b["buy"], b["rounds"], b["wins"], b["losses"]) for b in build_report(overview, "A")["buys"]]
    # 赢下手枪局后的第 2、14 回合一律算全起，不看金额；没出现的买法也列出来
    assert buys == [
        ("full", [2, 4, 6, 7, 8, 9, 10, 11, 12, 14], 4, 6),
        ("half", [5], 1, 0),
        ("force", [], 0, 0),
        ("eco", [3], 1, 0),
        ("pistol", [1, 13], 2, 0),
    ]


def test_draw_round_is_neither_won_nor_lost(tmp_path):
    overview = play(tmp_path / "m", "ABAA")
    overview["rounds"][3]["winner"] = None
    [full] = [b for b in build_report(overview, "A")["buys"] if b["buy"] == "full"]
    assert (full["rounds"], full["wins"], full["losses"]) == ([2, 3, 4], 1, 1)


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
    assert detail["score"] == {"A": 0, "B": 1} and detail["kills_recorded"]
    missing = dict.fromkeys(("thrusmoke", "airborne", "attackerblind", "noscope", "penetrated"))
    assert detail["kills"] == [
        {"seconds": 24.5, "cause": "kill", "attacker": {"name": "B1", "side": "T"}, "victim": {"name": "A1", "side": "CT"},
         "weapon": "AK-47", "weapon_key": "ak47", "headshot": True, "seq": 0, **missing},
        {"seconds": 61.0, "cause": "kill", "attacker": {"name": "A2", "side": "CT"}, "victim": {"name": "B1", "side": "T"},
         "weapon": "Desert Eagle", "weapon_key": "deagle", "headshot": False, "seq": 1, **missing},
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


def test_zero_missing_and_unverified_death_flags_and_rounding(tmp_path):
    directory = make_match(tmp_path, [RoundSpec()])
    a, b = A_PLAYERS[0][0], B_PLAYERS[0][0]
    write_kills(directory, [(1.125, a, b, "knife_t", True), (2.375, b, a, None, False)])
    path = directory / "kills.parquet"
    table = pl.read_parquet(path).with_columns(
        pl.Series("airborne", [True, None]), pl.Series("thrusmoke", [False, None]),
        pl.Series("penetrated", [True, None]), pl.Series("noscope", [True, None]),
    )
    table.write_parquet(path)
    first, second = round_detail(directory, 1)["kills"]
    assert first["weapon_key"] == "knife_t" and first["seconds"] == 1.13
    assert first["headshot"] and first["airborne"] and first["penetrated"] and first["noscope"]
    assert first["thrusmoke"] is False
    assert second["seconds"] == 2.38 and second["weapon"] is second["weapon_key"] is None
    assert second["airborne"] is second["thrusmoke"] is second["penetrated"] is None
    table.clear().write_parquet(path)
    known = round_detail(directory, 1)
    path.unlink()
    unknown = round_detail(directory, 1)
    assert known["kills"] == unknown["kills"] == []
    assert known["kills_recorded"] and not unknown["kills_recorded"]


def test_draw_unknown_and_estimated_plant_do_not_change_score(tmp_path):
    directory = make_match(tmp_path, [RoundSpec() for _ in range(4)])
    path = directory / "rounds.parquet"
    pl.read_parquet(path).with_columns(
        pl.Series("winner", ["B", None, None, "A"]),
        pl.Series("win_reason", ["target_bombed", "round_draw", "unknown", "bomb_defused"]),
        pl.Series("bomb_site", ["A", None, None, None]),
        pl.Series("plant_tick", [10000 + 40 * TICK_RATE, None, None, None]),
        pl.Series("plant_estimated", [True, False, None, None]),
    ).write_parquet(path)
    rows = [round_detail(directory, i) for i in range(1, 5)]
    assert [r["score"] for r in rows] == [{"A": 0, "B": 1}] * 3 + [{"A": 1, "B": 1}]
    assert rows[0]["plant_recorded"] and rows[0]["plant_estimated"] and rows[0]["plant_seconds"] == 40
    assert rows[1]["win_reason"] == "round_draw" and rows[2]["win_reason"] == "unknown"
    assert not rows[3]["plant_recorded"]


@pytest.mark.parametrize("delta,seconds", [
    (0, 0.0), (100 * TICK_RATE, 100.0), (-1, None), (100 * TICK_RATE + 1, None),
    (None, None), (8.5, None), (float("nan"), None), (float("inf"), None),
])
def test_plant_time_must_be_a_tick_within_the_closed_round(tmp_path, delta, seconds):
    directory = make_match(tmp_path / "m", [RoundSpec(win_reason="bomb_defused", bomb_site="A")])
    path = directory / "rounds.parquet"
    table = pl.read_parquet(path)
    start = table["freeze_end_tick"][0]
    table.with_columns(
        plant_tick=pl.lit(start + delta if delta is not None else None),
        plant_estimated=pl.lit(True),
    ).write_parquet(path)
    detail = round_detail(directory, 1)
    assert detail["planted"] and detail["bomb_site"] == "A" and detail["win_reason"] == "bomb_defused"
    assert detail["plant_seconds"] == seconds
    assert detail["plant_estimated"] is detail["plant_recorded"] is (seconds is not None)


@pytest.mark.parametrize("reason,planted", [("target_saved", False), ("target_bombed", True), ("bomb_defused", True)])
def test_plant_fact_without_site_or_start(tmp_path, reason, planted):
    directory = make_match(tmp_path / "m", [RoundSpec(win_reason=reason)])
    detail = round_detail(directory, 1)
    assert detail["planted"] is planted
    assert detail["plant_recorded"] is not planted
    assert detail["plant_estimated"] is False
    assert detail["plant_seconds"] is detail["bomb_site"] is None
