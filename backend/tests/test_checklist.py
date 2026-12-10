"""逐回合核对表和 T 方进点用时（SPEC-002 C1、C2、C5）。用手写的小比赛，不需要 demo。"""

import pytest

from analysis.checklist import load_match, render_checklist, round_table
from analysis.demo_parser import NO_BOMBSITE_NOTE
from tests.match_factory import RoundSpec, make_match

COLUMNS = "| 回合号 | 胜方 | 获胜方式 | A 的阵营 | A 的装备价值 | A 的购买类型 | B 的装备价值 | B 的购买类型 | T 方进点用时（秒） | T 方节奏 | 下包点 |"


@pytest.fixture
def match(tmp_path):
    specs = [
        RoundSpec(a_value=4_200, b_value=3_900, entry_seconds=12.0),  # 1 手枪局，快攻
        RoundSpec(a_value=9_999, b_value=10_000, entry_seconds=45.0, plant_seconds=30.0, bomb_site="A"),  # 2 下包更早
        RoundSpec(a_value=19_999, b_value=20_000, entry_seconds=None),  # 3 未进点
        RoundSpec(entry_seconds=80.0, plant_seconds=None),  # 4 慢打
    ] + [RoundSpec() for _ in range(8)] + [
        RoundSpec(a_side="T", winner="B", win_reason="ct_win", a_value=4_000, b_value=4_500, entry_seconds=70.0),  # 13 手枪局
        RoundSpec(a_side="T", entry_seconds=None, plant_seconds=71.0, bomb_site="B", win_reason="target_bombed"),  # 14 只有下包
    ]
    return load_match(make_match(tmp_path / "m", specs))


def test_t_entry_takes_earliest_of_entry_and_plant(match):
    rows = {r["round_num"]: r for r in round_table(match).iter_rows(named=True)}
    assert rows[1]["t_entry_seconds"] == pytest.approx(12.0) and rows[1]["t_tempo"] == "fast"
    assert rows[2]["t_entry_seconds"] == pytest.approx(30.0) and rows[2]["t_tempo"] == "fast"
    assert rows[3]["t_entry_seconds"] is None and rows[3]["t_tempo"] == "no_entry"
    assert rows[4]["t_tempo"] == "slow"
    assert rows[13]["t_entry_seconds"] == pytest.approx(70.0) and rows[13]["t_tempo"] == "normal"
    assert rows[14]["t_entry_seconds"] == pytest.approx(71.0) and rows[14]["t_tempo"] == "slow"


def test_dead_t_and_ct_in_bombsite_do_not_count(match):
    # 每回合都放了一名 0.125 秒就在包点的 CT 和一名 0.25 秒在包点但已阵亡的 T
    rows = {r["round_num"]: r for r in round_table(match).iter_rows(named=True)}
    assert rows[3]["t_tempo"] == "no_entry"


def test_checklist_columns_and_header(match):
    text = render_checklist(match)
    assert COLUMNS in text
    assert "- 地图：de_test" in text
    assert "- 比分：A 13 : 1 B" in text
    assert "A = 第一回合打 CT 的一方" in text
    assert "队伍 A：Alpha" in text and "队伍 B：队伍 B" in text
    lines = [line for line in text.splitlines() if line.startswith("| ") and line[2].isdigit()]
    assert len(lines) == 14
    cells = {int(line.split("|")[1]): [c.strip() for c in line.split("|")[1:-1]] for line in lines}
    assert cells[1][5] == "手枪局" and cells[1][7] == "手枪局"
    assert cells[13][5] == "手枪局" and cells[13][7] == "手枪局"
    assert cells[2][5] == "eco" and cells[2][7] == "force"
    assert cells[3][5] == "force" and cells[3][7] == "全起"
    assert cells[3][9] == "未进点" and cells[3][8] == "—"
    assert cells[14][3] == "T" and cells[14][10] == "B" and cells[14][2] == "炸弹爆炸"
    assert NO_BOMBSITE_NOTE not in text
    assert "注意：" not in text


def test_parse_notes_are_listed(match):
    text = render_checklist(match, ["没有一方达到获胜分（A 12 : 10 B）：比赛提前结束或 demo 不完整"])
    assert "注意：" in text and "比赛提前结束或 demo 不完整" in text


def test_map_without_bombsite_places_uses_plant_only_and_says_so(tmp_path):
    specs = [RoundSpec(entry_seconds=10.0, plant_seconds=50.0, bomb_site="A"), RoundSpec(entry_seconds=10.0)]
    match = load_match(make_match(tmp_path / "m", specs, bombsite_places=False))
    rows = {r["round_num"]: r for r in round_table(match).iter_rows(named=True)}
    assert rows[1]["t_entry_seconds"] == pytest.approx(50.0)
    assert rows[2]["t_tempo"] == "no_entry"
    assert NO_BOMBSITE_NOTE in render_checklist(match)
