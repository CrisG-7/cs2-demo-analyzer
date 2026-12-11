"""逐回合核对表和 T 方进点用时（SPEC-002 C1 至 C5、C7）。用手写的小比赛，不需要 demo。"""

import pytest

from analysis.checklist import load_match, render_checklist, round_table
from analysis.demo_parser import NO_BOMBSITE_NOTE
from tests.match_factory import RoundSpec, TAt, entry_group, make_match

COLUMNS = (
    "| 回合号 | 胜方 | 获胜方式 | A 的阵营 | A 的人均装备价值 | A 的人均剩余金钱 | A 的长枪数 / 护甲数 | A 的购买类型 "
    "| B 的人均装备价值 | B 的人均剩余金钱 | B 的长枪数 / 护甲数 | B 的购买类型 | T 方进点用时（秒） | T 方节奏 | 下包点 |"
)


def rows_of(match):
    return {r["round_num"]: r for r in round_table(match).iter_rows(named=True)}


def entry(tmp_path, *states, plant=None, specs_before=0, a_side="CT"):
    """只有一个关心的回合（放在 specs_before 个普通回合之后），返回它的进点用时和节奏。"""
    specs = [RoundSpec() for _ in range(specs_before)]
    specs.append(RoundSpec(a_side=a_side, t_states=list(states), plant_seconds=plant, bomb_site="B" if plant else None))
    row = rows_of(load_match(make_match(tmp_path / "m", specs)))[specs_before + 1]
    return row["t_entry_seconds"], row["t_tempo"]


# ---- 进点条件（C4）：三种情况取最早的一刻 ----


def test_bomb_carrier_alone_entering_a_site_is_an_entry(tmp_path):
    secs, tempo = entry(tmp_path, TAt(18.0, 0, "B", has_bomb=True))
    assert secs == pytest.approx(18.0) and tempo == "fast"


def test_three_ts_without_the_bomb_in_one_site_is_an_entry(tmp_path):
    states = [TAt(40.0, 1, "A"), TAt(40.0, 2, "A"), TAt(40.0, 3, "A"), TAt(40.0, 0, None, has_bomb=True)]
    secs, tempo = entry(tmp_path, *states)
    assert secs == pytest.approx(40.0) and tempo == "normal"


def test_two_ts_without_the_bomb_in_a_site_is_not_an_entry(tmp_path):
    states = [TAt(15.0, 1, "B"), TAt(15.0, 2, "B"), TAt(15.0, 0, None, has_bomb=True)]
    secs, tempo = entry(tmp_path, *states)
    assert secs is None and tempo == "no_entry"


def test_three_ts_split_over_two_sites_is_not_an_entry(tmp_path):
    states = [TAt(25.0, 1, "A"), TAt(25.0, 2, "A"), TAt(25.0, 3, "B"), TAt(25.0, 0, None, has_bomb=True)]
    secs, _ = entry(tmp_path, *states)
    assert secs is None


def test_bomb_on_the_ground_only_counts_three_ts(tmp_path):
    # C4 掉在地上没人带：2 名 T 在 A 点不算，3 名 T 在 A 点才算
    states = [TAt(20.0, 1, "A"), TAt(20.0, 2, "A"), TAt(50.0, 1, "A"), TAt(50.0, 2, "A"), TAt(50.0, 3, "A")]
    secs, tempo = entry(tmp_path, *states)
    assert secs == pytest.approx(50.0) and tempo == "normal"


def test_dead_ts_do_not_count(tmp_path):
    # 阵亡的带 C4 的 T 在包点区域不算；2 名存活 + 1 名阵亡也不够 3 人
    states = [TAt(12.0, 0, "B", has_bomb=True, alive=False), TAt(12.0, 1, "B"), TAt(12.0, 2, "B"), TAt(12.0, 3, "B", alive=False)]
    secs, _ = entry(tmp_path, *states)
    assert secs is None


def test_cts_in_site_do_not_count(tmp_path):
    # 工厂在每回合 0.125 秒放了 3 名 CT 在 B 点区域；T 方没人进包点
    secs, tempo = entry(tmp_path)
    assert secs is None and tempo == "no_entry"


@pytest.mark.parametrize(
    ("carrier_at", "group_at", "plant_at", "expected"),
    [
        (50.0, 40.0, 30.0, 30.0),  # 下包最早
        (50.0, 40.0, None, 40.0),  # 3 人最早
        (35.0, 40.0, 60.0, 35.0),  # 带 C4 的 T 最早
        (None, None, 71.0, 71.0),  # 只有下包
    ],
)
def test_entry_is_the_earliest_of_the_three(tmp_path, carrier_at, group_at, plant_at, expected):
    states = []
    if carrier_at is not None:
        states.append(TAt(carrier_at, 0, "A", has_bomb=True))
    if group_at is not None:
        states += [TAt(group_at, i, "B") for i in (1, 2, 3)]
    secs, _ = entry(tmp_path, *states, plant=plant_at)
    assert secs == pytest.approx(expected)


@pytest.mark.parametrize(("seconds", "tempo"), [(30.0, "fast"), (30.125, "normal"), (70.0, "normal"), (70.125, "slow")])
def test_tempo_boundaries_through_the_whole_path(tmp_path, seconds, tempo):
    assert entry(tmp_path, TAt(seconds, 0, "B", has_bomb=True))[1] == tempo


def test_overtime_round_uses_the_same_rule(tmp_path):
    # 第 25 回合（加时第一回合），A 打 T
    secs, tempo = entry(tmp_path, *entry_group(26.0, "A"), specs_before=24, a_side="T")
    assert secs == pytest.approx(26.0) and tempo == "fast"


# ---- 核对表（C1、C2、C7）----


@pytest.fixture
def match(tmp_path):
    specs = [
        RoundSpec(a_value=4_250, a_money=750, b_value=4_250, b_money=1_400, entry_seconds=24.9, plant_seconds=26.0, bomb_site="A"),  # 1 手枪局
        RoundSpec(a_value=19_800, a_money=2_500, b_value=7_400, b_money=8_250),  # 2 全起 / 半起
        RoundSpec(a_value=7_150, a_money=4_700, b_value=26_700, b_money=9_650),  # 3 强起 / 全起
        RoundSpec(a_value=4_800, a_money=7_800, b_value=20_000, b_money=0, a_players=4),  # 4 半起（4 人在场，按 4 人折算）/ 全起
    ] + [RoundSpec() for _ in range(8)] + [
        RoundSpec(a_side="T", winner="B", a_value=3_600, b_value=3_600, entry_seconds=70.0),  # 13 手枪局
    ]
    return load_match(make_match(tmp_path / "m", specs))


GEAR = [{"round_num": 2, "team": "A", "long_guns": 4, "armor": 5}, {"round_num": 2, "team": "B", "long_guns": 1, "armor": 2}]


def table_cells(text):
    lines = [line for line in text.splitlines() if line.startswith("| ") and line[2].isdigit()]
    return {int(line.split("|")[1]): [c.strip() for c in line.split("|")[1:-1]] for line in lines}


def test_checklist_columns_header_and_standards(match):
    text = render_checklist(match, gear=GEAR)
    assert COLUMNS in text
    assert "- 地图：de_test" in text and "- 比分：A 12 : 1 B" in text
    assert "A = 第一回合打 CT 的一方" in text
    assert "队伍 A：Alpha" in text and "队伍 B：队伍 B" in text
    # 表头写上当前的标准
    for phrase in ["$3,500 及以上为全起", "低于 $1,000 为 eco", "$1,500 及以上为半起", "带 C4 的 T 进入包点区域", "至少 3 名存活的 T 同时在同一个包点区域里", "BombsiteA、BombsiteB", "30 秒以内为快攻", "超过 70 秒为慢打", "长枪是步枪和狙击枪"]:
        assert phrase in text, phrase
    assert "注意：" not in text
    # 表里的数按买完以后算，表头也要这样写（负责人会照着表头进游戏核对）
    standards = text.split("判断标准")[1].split("| 回合号")[0]
    assert "买完以后" in standards
    assert "看冻结时间结束时的人均" not in standards and "冻结时间结束时的人数" not in standards


def test_checklist_values(match):
    cells = table_cells(render_checklist(match, gear=GEAR))
    assert len(cells) == 13
    # 列：0 回合 1 胜方 2 方式 3 A 阵营 4 A 人均装备 5 A 人均钱 6 A 长枪/护甲 7 A 购买 8 B 人均装备 9 B 人均钱 10 B 长枪/护甲 11 B 购买 12 进点 13 节奏 14 下包点
    assert cells[1][7] == "手枪局" and cells[1][11] == "手枪局" and cells[13][7] == "手枪局" and cells[13][11] == "手枪局"
    assert cells[2][4:8] == ["$3,960", "$500", "4 / 5", "全起"]
    assert cells[2][8:12] == ["$1,480", "$1,650", "1 / 2", "半起"]
    assert cells[3][7] == "强起" and cells[3][11] == "全起"
    assert cells[4][4] == "$1,200" and cells[4][5] == "$1,950" and cells[4][7] == "半起"  # 4 人：合计 ÷ 4
    assert cells[3][6] == "—"  # 没有传长枪数 / 护甲数的回合
    assert cells[1][12] == "24.9" and cells[1][13] == "快攻" and cells[1][14] == "A"
    assert cells[2][12] == "—" and cells[2][13] == "未进点"
    assert cells[13][3] == "T" and cells[13][13] == "常规"


def test_pistol_winner_is_full_in_rounds_2_and_14(tmp_path):
    # B 赢下第 1 回合手枪局，A 赢下第 13 回合手枪局；后一回合两队都只有很少的钱
    specs = [RoundSpec(winner="B", win_reason="terrorists_win")]
    specs += [RoundSpec(a_value=8_000, a_money=2_000, b_value=8_000, b_money=2_000)]  # 2
    specs += [RoundSpec() for _ in range(10)]  # 3–12
    specs += [RoundSpec(a_side="T", winner="A", win_reason="terrorists_win")]  # 13
    specs += [RoundSpec(a_side="T", a_value=17_350, a_money=3_300, b_value=17_350, b_money=3_300)]  # 14
    specs += [RoundSpec(a_side="T", a_value=17_350, a_money=3_300, b_value=17_350, b_money=3_300)]  # 15
    text = render_checklist(load_match(make_match(tmp_path / "m", specs)))
    cells = table_cells(text)
    assert cells[2][7] == "强起" and cells[2][11] == "全起"  # A 输了手枪局照常判断；B 赢了记全起
    assert cells[14][7] == "全起" and cells[14][11] == "强起"
    assert cells[15][7] == "强起" and cells[15][11] == "强起"  # 第 15 回合不受影响
    assert "手枪局后一回合（第 2、14 回合）：赢下手枪局的一方一律记为全起" in text


def test_parse_notes_are_listed(match):
    text = render_checklist(match, ["没有一方达到获胜分（A 12 : 10 B）：比赛提前结束或 demo 不完整"])
    assert "注意：" in text and "比赛提前结束或 demo 不完整" in text


def test_map_without_bombsite_places_uses_plant_only_and_says_so(tmp_path):
    specs = [RoundSpec(entry_seconds=10.0, plant_seconds=50.0, bomb_site="A"), RoundSpec(entry_seconds=10.0)]
    match = load_match(make_match(tmp_path / "m", specs, bombsite_places=False))
    rows = rows_of(match)
    assert rows[1]["t_entry_seconds"] == pytest.approx(50.0)
    assert rows[2]["t_tempo"] == "no_entry"
    assert NO_BOMBSITE_NOTE in render_checklist(match)
