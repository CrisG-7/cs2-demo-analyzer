"""逐回合核对表和 T 方进点用时（SPEC-002 C1 至 C5、C7）。用手写的小比赛，不需要 demo。"""

import pytest

from analysis.checklist import load_match, render_checklist, round_table
from analysis.demo_parser import NO_BOMB_ZONE_NOTE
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


# ---- 进点条件（C4）----


def test_bomb_carrier_with_two_more_ts_in_the_same_site_is_an_entry(tmp_path):
    secs, tempo = entry(tmp_path, *entry_group(18.0))
    assert secs == pytest.approx(18.0) and tempo == "fast"


def test_carrier_in_site_with_fewer_than_three_ts_is_not_an_entry(tmp_path):
    # 带 C4 的 T 和另 1 名 T 在 B 点（共 2 人），第 3 名在 A 点
    secs, tempo = entry(tmp_path, TAt(15.0, 0, "B", has_bomb=True), TAt(15.0, 1, "B"), TAt(15.0, 2, "A"))
    assert secs is None and tempo == "no_entry"


def test_three_ts_in_site_without_the_bomb_is_not_an_entry(tmp_path):
    secs, tempo = entry(tmp_path, TAt(15.0, 1, "B"), TAt(15.0, 2, "B"), TAt(15.0, 3, "B"), TAt(15.0, 0, None, has_bomb=True))
    assert secs is None and tempo == "no_entry"


def test_bomb_on_the_ground_is_not_an_entry(tmp_path):
    # C4 掉在地上：没人带 C4，3 名 T 在包点也不算；捡起后才算
    states = [TAt(20.0, i, "A") for i in range(3)] + [TAt(40.0, 0, "A", has_bomb=True), TAt(40.0, 1, "A"), TAt(40.0, 2, "A")]
    secs, tempo = entry(tmp_path, *states)
    assert secs == pytest.approx(40.0) and tempo == "normal"


def test_dead_ts_do_not_count(tmp_path):
    states = [TAt(12.0, 0, "B", has_bomb=True), TAt(12.0, 1, "B"), TAt(12.0, 2, "B", alive=False)]
    secs, _ = entry(tmp_path, *states)
    assert secs is None


def test_ts_must_be_in_the_same_site(tmp_path):
    states = [TAt(25.0, 0, "A", has_bomb=True), TAt(25.0, 1, "B"), TAt(25.0, 2, "B"), TAt(25.0, 3, "B")]
    secs, _ = entry(tmp_path, *states)
    assert secs is None


def test_cts_in_site_do_not_count(tmp_path):
    # 工厂在每回合 0.125 秒放了 3 名 CT 在 B 点；这里 T 方只有带 C4 的一个人在 B 点
    secs, _ = entry(tmp_path, TAt(0.125, 0, "B", has_bomb=True))
    assert secs is None


@pytest.mark.parametrize(
    ("group_at", "plant_at", "expected"),
    [(45.0, 30.0, 30.0), (20.0, 50.0, 20.0), (None, 71.0, 71.0)],
)
def test_entry_is_the_earlier_of_group_and_plant(tmp_path, group_at, plant_at, expected):
    states = entry_group(group_at) if group_at is not None else []
    secs, _ = entry(tmp_path, *states, plant=plant_at)
    assert secs == pytest.approx(expected)


@pytest.mark.parametrize(("seconds", "tempo"), [(30.0, "fast"), (30.125, "normal"), (70.0, "normal"), (70.125, "slow")])
def test_tempo_boundaries_through_the_whole_path(tmp_path, seconds, tempo):
    assert entry(tmp_path, *entry_group(seconds))[1] == tempo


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
    for phrase in ["$3,500 及以上为全起", "低于 $1,000 为 eco", "$1,500 及以上为半起", "至少有 3 名存活的 T", "30 秒以内为快攻", "超过 70 秒为慢打", "长枪是步枪和狙击枪"]:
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


def test_parse_notes_are_listed(match):
    text = render_checklist(match, ["没有一方达到获胜分（A 12 : 10 B）：比赛提前结束或 demo 不完整"])
    assert "注意：" in text and "比赛提前结束或 demo 不完整" in text


def test_demo_without_bomb_zone_info_uses_plant_only_and_says_so(tmp_path):
    specs = [RoundSpec(entry_seconds=10.0, plant_seconds=50.0, bomb_site="A"), RoundSpec(entry_seconds=10.0)]
    match = load_match(make_match(tmp_path / "m", specs, bomb_zones=False))
    rows = rows_of(match)
    assert rows[1]["t_entry_seconds"] == pytest.approx(50.0)
    assert rows[2]["t_tempo"] == "no_entry"
    assert NO_BOMB_ZONE_NOTE in render_checklist(match)
