"""SPEC-004 D02/D08、005 P07。顺序证据、首杀归属与列表展示相互独立。"""

import json

import polars as pl
import pytest

from analysis.death_events import death_events
from analysis.demo_parser import first_kill_flags
from analysis.report import round_detail
from test_advanced_players import A1, A2, A3, A4, B1, B2, B3, B4, read, sample


def unverified_rows(path):
    meta = path / "meta.json"
    data = json.loads(meta.read_text())
    data["kill_fields"] = {"row_ordered": False}
    meta.write_text(json.dumps(data))


def victims(detail):
    return [k["victim"]["name"] for k in detail["kills"]]


def warnings(detail):
    return [i for i, k in enumerate(detail["kills"]) if k.get("order_unknown")]


@pytest.mark.parametrize("seq", [[None, 1], [0, None], [None, None], None])
@pytest.mark.parametrize("marked", [False, True])
def test_original_rows_survive_missing_numbers_and_restore(tmp_path, seq, marked):
    sample(tmp_path, 1, kills=[(1, 9, A1, B1), (1, 9, A2, B2)])
    file = tmp_path / "kills.parquet"
    rows = pl.read_parquet(file).with_row_index("seq")
    if not marked:
        rows = rows.drop("is_first_kill")
    rows.write_parquet(file)
    baseline = [read(tmp_path, team) for team in "AB"]
    changed = rows.drop("seq") if seq is None else rows.with_columns(pl.Series("seq", seq, dtype=pl.UInt32))
    changed.write_parquet(file)
    detail = round_detail(tmp_path, 1)
    assert victims(detail) == ["B1", "B2"]
    assert not warnings(detail) and not detail["kills_incomplete"]
    assert len({k["seq"] for k in detail["kills"]}) == 2
    assert [read(tmp_path, team) for team in "AB"] == baseline
    rows.write_parquet(file)
    assert [read(tmp_path, team) for team in "AB"] == baseline


@pytest.mark.parametrize("seq", [[None, None], [None, 10]])
def test_flag_resolves_two_enemy_events_even_if_current_rows_conflict(tmp_path, seq):
    sample(tmp_path, 1, kills=[(1, 9, A1, B1), (1, 9, A2, B2)])
    file = tmp_path / "kills.parquet"
    pl.read_parquet(file).reverse().with_columns(pl.Series("seq", seq)).write_parquet(file)
    detail = round_detail(tmp_path, 1)
    assert victims(detail) == ["B1", "B2"] and not warnings(detail)
    assert read(tmp_path)[1]["evidence"][1]["opening"] == {"killer": A1, "victim": B1}


@pytest.mark.parametrize("marked,shared,earlier", [
    (True, False, False), (False, False, False), (False, True, False), (False, False, True),
])
def test_partial_order_only_affects_possible_openers(tmp_path, marked, shared, earlier):
    # 存储 ②①③，能证明①在②前，③相对位置未知。第二局已有的首杀与首死一直保留。
    extra = [(1, 4, A4, B4)] if earlier else []
    sample(tmp_path, 2, kills=extra + [
        (1, 9, A1, B1), (1, 9, A2, B2), (1, 9, A1 if shared else A3, B3), (2, 9, A1, B1),
    ])
    file = tmp_path / "kills.parquet"
    rows = pl.read_parquet(file)
    offset = len(extra)
    trio = rows.slice(offset, 3)[[1, 0, 2]].with_columns(
        pl.Series("seq", [14, 10, None], dtype=pl.UInt32),
        pl.Series("is_first_kill", [False, marked, False]),
        pl.Series("assister_steam_id", [A4] * 3),
        pl.Series("headshot", [True, False, True]),
    )
    pl.concat([rows.head(offset), trio, rows.tail(1)], how="diagonal").write_parquet(file)
    detail = round_detail(tmp_path, 1)
    assert warnings(detail) == [offset] and len(detail["kills"]) == offset + 3
    assert victims(detail).index("B1") < victims(detail).index("B2")
    assert sorted(k["headshot"] for k in detail["kills"][offset:]) == [False, True, True]
    a, left = read(tmp_path)
    b, right = read(tmp_path, "B")
    assert left["evidence"] == right["evidence"]
    assert a[A4]["a"] == 3 and a[A2]["kills"] == b[B2]["deaths"] == 0
    assert a[A1]["k"] == 2 + int(shared) and b[B1]["d"] == 2
    if earlier:
        assert left["evidence"][1]["opening"] == {"killer": A4, "victim": B4}
        assert a[A1]["kills"] == b[B1]["deaths"] == 1
    elif marked:
        assert left["evidence"][1]["opening"] == {"killer": A1, "victim": B1}
        assert a[A1]["kills"] == b[B1]["deaths"] == 2
    else:
        assert left["evidence"][1]["opening"] == ({"killer": A1, "victim": None} if shared else None)
        assert b[B1]["deaths"] is b[B3]["deaths"] is None
        assert right["habits"][B1]["deaths"] == [2] and not right["habits"][B3]["deaths"]
        assert left["habits"][A1]["kills"] == ([1, 2] if shared else [2])
        assert a[A1]["kills"] == (2 if shared else None)


@pytest.mark.parametrize("order_column", ["seq", "source_order"])
def test_known_original_order_restores_shuffled_rows(tmp_path, order_column):
    sample(tmp_path, 1, kills=[(1, 9, A1, B1), (1, 9, A2, B2), (1, 9, A3, B3)])
    unverified_rows(tmp_path)
    file = tmp_path / "kills.parquet"
    rows = pl.read_parquet(file).drop("is_first_kill").with_row_index(order_column)
    rows[[1, 0, 2]].write_parquet(file)
    detail = round_detail(tmp_path, 1)
    assert victims(detail) == ["B1", "B2", "B3"] and not warnings(detail)
    assert read(tmp_path)[1]["evidence"][1]["opening"] == {"killer": A1, "victim": B1}


@pytest.mark.parametrize("marked", [False, True])
def test_no_order_provenance_and_no_visible_conflict(tmp_path, marked):
    sample(tmp_path, 1, kills=[(1, 9, A1, B1), (1, 9, A2, B2), (1, 9, A3, B3)])
    unverified_rows(tmp_path)
    file = tmp_path / "kills.parquet"
    if not marked:
        pl.read_parquet(file).drop("is_first_kill").write_parquet(file)
    detail = round_detail(tmp_path, 1)
    assert len(detail["kills"]) == 3 and warnings(detail) == [0]
    assert read(tmp_path)[1]["evidence"][1]["opening"] == ({"killer": A1, "victim": B1} if marked else None)


def test_flag_does_not_place_non_enemy_or_override_earlier_enemy(tmp_path):
    sample(tmp_path, 2, kills=[
        (1, 9, A2, A2), (1, 9, A1, B1), (2, 8, A3, B3), (2, 9, A1, B1), (2, 9, A2, B2),
    ])
    unverified_rows(tmp_path)
    file = tmp_path / "kills.parquet"
    pl.read_parquet(file).with_columns(
        pl.Series("is_first_kill", [False, True, False, False, True])
    ).write_parquet(file)
    assert warnings(round_detail(tmp_path, 1)) == [0]
    assert warnings(round_detail(tmp_path, 2)) == [1]
    assert read(tmp_path)[1]["habits"][A1]["kills"] == [1]
    assert read(tmp_path)[1]["habits"][A3]["kills"] == [2]


def test_missing_raw_match_preserves_parser_row_before_joins():
    kills = pl.DataFrame({
        "tick": [400, 400], "victim_entity_id": [1, 2], "weapon": ["ak47", "ak47"],
        "attacker_side": ["T", "T"], "victim_side": ["CT", "CT"], "round_num": [1, 1],
    })
    raw = pl.DataFrame({"tick": [400], "userid_pawn": ["2"], "weapon": ["ak47"]})
    enriched, _ = death_events(kills, raw)
    assert enriched["source_order"].to_list() == [0, 1]
    assert enriched["seq"].to_list() == [None, 0]
    assert first_kill_flags(enriched.reverse()).to_list() == [False, True]


def test_conflict_later_in_same_tick_does_not_remove_proven_opener(tmp_path):
    sample(tmp_path, 1, kills=[(1, 9, A1, B1), (1, 9, A2, B2), (1, 9, A3, B3)])
    file = tmp_path / "kills.parquet"
    pl.read_parquet(file).drop("is_first_kill").with_row_index("seq").with_columns(
        pl.Series("source_order", [0, 2, 1])
    ).write_parquet(file)
    detail = round_detail(tmp_path, 1)
    assert warnings(detail) == [0] and victims(detail)[0] == "B1"
    assert read(tmp_path)[1]["evidence"][1]["opening"] == {"killer": A1, "victim": B1}


def test_repeated_number_does_not_drop_a_distinct_event(tmp_path):
    sample(tmp_path, 1, kills=[(1, 9, A1, B1), (1, 9, A2, B2)])
    file = tmp_path / "kills.parquet"
    rows = pl.read_parquet(file).with_columns(pl.lit(1).alias("seq"))
    pl.concat([rows, rows.tail(1)]).write_parquet(file)
    assert victims(round_detail(tmp_path, 1)) == ["B1", "B2"]
    assert read(tmp_path)[0][A2]["k"] == 1
