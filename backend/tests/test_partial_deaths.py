"""SPEC-004 D02/D03/D06/D08。每次只清空一条记录，核对两队统计、详情与原位恢复。"""

import polars as pl
import pytest

from analysis.report import round_detail
from test_advanced_players import A1, A2, A3, B1, B2, B3, read, sample


def game(path):
    sample(path, 2, kills=[(1, 6, B1, A1), (1, 9, A2, B3), (1, 19, B2, A3), (2, 12, B1, A3)],
           throws=[(1, 19, A3, "flashbang"), (1, 18, A2, "flashbang"), (2, 5, A3, "flashbang")])
    return path / "kills.parquet"


def blank(file, field, index):
    rows = pl.read_parquet(file)
    rows.with_columns(pl.when(pl.int_range(pl.len()) == index).then(None).otherwise(pl.col(field))
                      .alias(field)).write_parquet(file)


@pytest.mark.parametrize("field", ["tick", "victim_steam_id", "round_num", "attacker_steam_id"])
def test_one_missing_key_does_not_break_other_events_or_confirm_a_drop(tmp_path, field):
    file = game(tmp_path)
    original = file.read_bytes()
    baseline = read(tmp_path)
    blank(file, field, 2)
    cards, data = read(tmp_path)
    other, b = read(tmp_path, "B")
    assert b["evidence"] == data["evidence"]
    assert cards[A3]["d"] == (None if field == "victim_steam_id" else 2)
    assert cards[A1]["d"] == 1 and cards[A2]["d"] == 0
    assert cards[A2]["k"] == 1
    assert other[B2]["k"] == (None if field in {"attacker_steam_id", "victim_steam_id"} else 1)
    assert data["habits"][A3]["utility_missing"]["flash"] == [1]
    assert data["habits"][A3]["utility"]["flash"] == [2]
    assert data["habits"][A2]["utility"]["flash"] == [1]
    assert cards[A3]["recorded"]["flash"] == 1
    assert data["evidence"][1]["opening"] == {"killer": B1, "victim": A1}
    dead = [p["id"] for p in data["evidence"][1]["setup"]["CT"]["dead"]]
    assert (A3 in dead) == (field in {"attacker_steam_id", "round_num"})
    detail = round_detail(tmp_path, 1)
    assert detail["kills_incomplete"] == (field != "round_num")
    assert len(detail["kills"]) == (2 if field == "tick" else 3)
    assert len(detail["kill_targets"]) == len(detail["kills"])
    if field == "tick":
        row, = detail["untimed_kills"]
        assert row["attacker"] and row["victim"] and row["weapon"] == "AK-47"
        assert row["seconds"] is None
    else:
        assert not detail["untimed_kills"]
        assert detail["kill_targets"][2]["seconds"] == 19
    assert not round_detail(tmp_path, 2)["kills_incomplete"]
    if field != "tick":
        row = detail["kills"][2]
        assert (row["cause"], row["weapon"], row["seconds"]) == ("kill", "AK-47", 19)
        assert (row["attacker"] is None) == (field == "attacker_steam_id")
        assert (row["victim"] is None) == (field == "victim_steam_id")
    file.write_bytes(original)
    assert read(tmp_path) == baseline


@pytest.mark.parametrize("field", ["attacker_steam_id", "victim_steam_id", "tick"])
def test_first_enemy_event_keeps_each_known_side_without_promoting_a_later_event(tmp_path, field):
    file = game(tmp_path)
    blank(file, field, 0)
    a, report = read(tmp_path)
    b, other = read(tmp_path, "B")
    assert report["evidence"][1]["opening"] == {
        "killer": None if field == "attacker_steam_id" else B1,
        "victim": None if field == "victim_steam_id" else A1,
    }
    assert a[A2]["kills"] == 0 and b[B3]["deaths"] == 0
    assert b[B1]["d"] == b[B2]["d"] == 0
    assert b[B1]["k"] == (None if field == "attacker_steam_id" else 2)
    assert a[A1]["d"] == (None if field == "victim_steam_id" else 1)
    assert report["habits"][A1]["deaths"] == ([] if field == "victim_steam_id" else [1])
    assert other["habits"][B1]["kills"] == ([2] if field == "attacker_steam_id" else [1, 2])
    assert b[B1]["kills"] == (None if field == "attacker_steam_id" else 2)


def test_no_flag_or_reliable_order_does_not_invent_an_opener(tmp_path):
    file = game(tmp_path)
    blank(file, "tick", 0)
    table = pl.read_parquet(file).drop("is_first_kill")
    table.write_parquet(file)
    a, report = read(tmp_path)
    assert report["evidence"][1]["opening"] is None
    assert a[A2]["kills"] is None and a[A1]["deaths"] is None
    assert a[A2]["k"] == a[A1]["d"] == 1
    table.with_row_index("seq").write_parquet(file)
    assert read(tmp_path)[1]["evidence"][1]["opening"] == {"killer": B1, "victim": A1}


def test_missing_round_uses_original_boundaries_including_late_kills(tmp_path):
    sample(tmp_path, 2, kills=[(1, 102, B1, A1), (1, 103, A2, A2), (2, 0, A3, B2)])
    file = tmp_path / "kills.parquet"
    pl.read_parquet(file).drop("round_num").with_columns(
        pl.Series("weapon", ["ak47", "world", "ak47"]), pl.Series("tick", [16528, 16592, 19000]),
    ).write_parquet(file)
    assert [k["seconds"] for k in round_detail(tmp_path, 1)["kills"]] == [102]
    assert [k["seq"] for k in round_detail(tmp_path, 2)["kills"]] == [2]
    assert read(tmp_path)[0][A2]["d"] == 0


def test_unassigned_record_never_appears_in_a_round_or_as_a_definite_death(tmp_path):
    file = game(tmp_path)
    blank(file, "round_num", 2)
    blank(file, "tick", 2)
    cards, report = read(tmp_path)
    assert cards[A3]["d"] is None
    assert report["habits"][A3]["utility_missing"]["flash"] == [1]
    for rn, count in [(1, 2), (2, 1)]:
        detail = round_detail(tmp_path, rn)
        assert detail["kills_incomplete"] and len(detail["kills"]) == count
        assert all(k["seconds"] is not None for k in detail["kills"])


def test_missing_attacker_column_preserves_victims_and_weapon(tmp_path):
    file = game(tmp_path)
    pl.read_parquet(file).drop("attacker_steam_id").write_parquet(file)
    cards, data = read(tmp_path)
    assert cards[A1]["d"] == 1 and cards[A3]["d"] == 2
    assert data["evidence"][1]["opening"] == {"killer": None, "victim": A1}
    assert all(k["cause"] == "kill" and k["weapon"] == "AK-47" and k["attacker"] is None
               for k in round_detail(tmp_path, 1)["kills"])
