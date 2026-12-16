"""D10 仅在本次连续进点内恢复旧入口。使用合成位置、原始时刻和双方留存记录。"""

import json
from types import SimpleNamespace

import polars as pl
import pytest

from analysis.advanced import build_advanced
from analysis.legacy_routes import LegacyRoutes
from analysis.report import build_overview
from test_positions import APTS, MID, SITE_B, T, report


def recover(folder, people, entries):
    sources = LegacyRoutes(build_overview(folder))
    for version, sample_time in entries:
        entry = {"reason": "group" if len(people) > 1 else "carrier", "people": people,
                 "seconds": 10, "site": "B", "route": "Apartments"}
        if sample_time is not None:
            sample = {"id": people[0], "route": "Apartments"}
            if sample_time != "untimed":
                sample["seconds"] = sample_time
            entry["approaches"] = [sample]
        base = {"version": version}
        if version == 9:
            advanced = {"evidence": {"1": {"round": 1, "entry": entry}}}
        else:
            advanced = {}
            base["_v9"] = {"1": entry}
        sources.add(SimpleNamespace(public_id="example", map_name="de_mirage",
                                    report_json=json.dumps(base), advanced_json=json.dumps(advanced)))
    return build_advanced(folder, "A", sources)[1]["evidence"][1]["entry"]


@pytest.mark.parametrize("entries,expected", [
    ([(9, None)], None), ([(10, None), (10, None)], None), ([(11, None)], None),
    ([(9, 6.875)], None), ([(9, 9.875)], "Apartments"),
    ([(10, None), (9, 9.875)], "Apartments"), ([(9, 9.875), (10, None)], "Apartments"),
    ([(9, "untimed"), (9, 9.875)], "Apartments"), ([(9, 9.875), (9, "untimed")], "Apartments"),
])
def test_departure_before_gap_requires_gate_on_new_visit(tmp_path, entries, expected):
    changes = {(6.875, T[0]): APTS, (7, T[0]): SITE_B, (7.125, T[0]): MID,
               (10, T[0]): (*SITE_B, True)}
    report(tmp_path, changes, skip=[9.875])
    result = recover(tmp_path, T[:1], entries)
    assert (result["reason"], result["seconds"], result["site"]) == ("carrier", 10, "B")
    assert result["route"] == expected
    assert result["path"] == ({"group": "via:Apartments", "steps": ["via:Apartments"]} if expected else None)


@pytest.mark.parametrize("exit_seen", [True, False])
def test_gap_inside_second_stay_does_not_hide_known_exit(tmp_path, exit_seen):
    changes = {(9.375, T[0]): APTS, (9.5, T[0]): SITE_B, (9.75, T[0]): SITE_B,
               (10, T[0]): (*SITE_B, True)}
    if exit_seen:
        changes[9.625, T[0]] = MID
    report(tmp_path, changes, skip=[9.875] if exit_seen else [9.625, 9.875])
    result = recover(tmp_path, T[:1], [(10, None)])
    assert result["route"] == (None if exit_seen else "Apartments")


@pytest.mark.parametrize("second_gate,expected", [(None, None), (APTS, "Apartments")])
def test_unattributed_gate_cannot_break_a_split_vote(tmp_path, second_gate, expected):
    changes = {(7, T[0]): SITE_B, (7.125, T[0]): MID, (9.875, T[1]): APTS,
               (9.875, T[2]): (443, 296, "Catwalk"), **{(10, sid): SITE_B for sid in T[:3]}}
    if second_gate:
        changes[9.875, T[0]] = second_gate
    report(tmp_path, changes)
    if not second_gate:
        path = tmp_path / "positions.parquet"
        pl.read_parquet(path).filter((pl.col("steam_id") != T[0]) | (pl.col("seconds") != 9.875)).write_parquet(path)
    result = recover(tmp_path, T[:3], [(10, None)])
    assert result["reason"] == "group" and set(result["people"]) == set(T[:3])
    assert {a["route"] for a in result["approaches"]} == {"Apartments", "Catwalk"}
    assert result["route"] == expected


@pytest.mark.parametrize("before,last,first,expected", [
    ((315, 200), (310, 200), (301, 200), "Apartments"),
    ((305, 200), (310, 200), (301, 200), None),  # 折返
    ((315, 200), (310, 200), (285, 200), None),  # 位移不连续
    ((515, 200), (510, 200), (501, 200), None),  # 地名一致，坐标不符
    ((393, 228), (388, 228), (380, 228), None),  # 缺口内无法排除另一入口
])
def test_gap_just_before_reentry_checks_personal_direction_and_geometry(tmp_path, before, last, first, expected):
    changes = {(7, T[0]): SITE_B, (7.125, T[0]): MID, (9.625, T[0]): (*before, "Apartments"),
               (9.75, T[0]): (*last, "Apartments"), (10, T[0]): (*first, "BombsiteB", True)}
    report(tmp_path, changes, skip=[9.875])
    entry = recover(tmp_path, T[:1], [(10, None)])
    assert entry["seconds"] == 10 and entry["route"] == expected
    assert entry["approaches"] == []  # 未观测到过门时刻，不写入逐人入口样本。
    if expected:
        assert entry["path"] == {"group": "via:Apartments", "steps": ["via:Apartments"]}


@pytest.mark.parametrize("leave_again", [False, True])
def test_gap_inside_site_requires_gate_since_last_exit(tmp_path, leave_again):
    changes = {(7, T[0]): SITE_B, (7.125, T[0]): MID,
               (9.375, T[0]): (315, 200, "Apartments"), (9.5, T[0]): (310, 200, "Apartments"),
               (9.625, T[0]): (305, 200, "BombsiteB"), (9.75, T[0]): MID if leave_again else (300, 200, "BombsiteB"),
               (10, T[0]): (292, 200, "BombsiteB", True)}
    report(tmp_path, changes, skip=[9.875])
    entry = recover(tmp_path, T[:1], [(10, None)])
    assert entry["seconds"] == 10
    assert entry["route"] == (None if leave_again else "Apartments")


@pytest.mark.parametrize("missing,confirmed", [
    ([], "Catwalk"), ([9.875], "Catwalk"), ([9.75], "Catwalk"), ([9.875], "Apartments"),
])
def test_gap_during_stay_does_not_assign_team_gate_to_another_player(tmp_path, missing, confirmed):
    # 第一人离点后无可归属入口，第二人走 B 二楼，第三人入点后少一帧。
    changes = {(7, T[0]): SITE_B, (7.125, T[0]): MID, (9.875, T[1]): APTS,
               (9.5, T[2]): (443, 296, "Catwalk") if confirmed == "Catwalk" else APTS,
               **{(s, T[2]): SITE_B for s in (9.625, 9.75, 9.875)}, **{(10, sid): SITE_B for sid in T[:3]}}
    report(tmp_path, changes)
    path = tmp_path / "positions.parquet"
    frames = pl.read_parquet(path)
    if missing:
        frames.filter((pl.col("steam_id") != T[2]) | ~pl.col("seconds").is_in(missing)).write_parquet(path)
    result = recover(tmp_path, T[:3], [(10, None), (10, None)])
    assert result["seconds"] == 10 and result["site"] == "B" and set(result["people"]) == set(T[:3])
    assert result["route"] == ("Apartments" if confirmed == "Apartments" else None)
    assert bool(result["path"]) == (confirmed == "Apartments")


def test_last_gate_before_gap_cannot_vote_for_other_channel(tmp_path):
    # 前两人分走 B 二楼和 B 小。第三人也朝 B 小前进，仅过门帧缺失。
    changes = {(9.875, T[0]): APTS, (9.875, T[1]): (443, 296, "Catwalk"),
               (9.625, T[2]): (412, 296, "Catwalk"), (9.75, T[2]): (406, 296, "Catwalk"),
               **{(10, sid): SITE_B for sid in T[:2]}, (10, T[2]): (395, 296, "BombsiteB")}
    report(tmp_path, changes)
    path = tmp_path / "positions.parquet"
    pl.read_parquet(path).filter((pl.col("steam_id") != T[2]) | (pl.col("seconds") != 9.875)).write_parquet(path)
    entry = recover(tmp_path, T[:3], [(10, None)])
    assert entry["route"] != "Apartments" and set(entry["people"]) == set(T[:3])


def test_unverified_reentry_requires_personal_majority_even_if_others_are_missing(tmp_path):
    changes = {(7, T[0]): SITE_B, (7.125, T[0]): MID, **{(10, sid): SITE_B for sid in T[:3]}}
    report(tmp_path, changes, skip=[9.875])
    entry = recover(tmp_path, T[:3], [(10, None)])
    assert entry["route"] is None and not entry["approaches"] and len(entry["people"]) == 3
    # 没有离点反证、没有个人入口时，可以整体保留同一次触发的可靠团队末段。
    path = tmp_path / "positions.parquet"
    pl.read_parquet(path).filter(pl.col("seconds") == 10).write_parquet(path)
    entry = recover(tmp_path, T[:3], [(10, None)])
    assert entry["route"] == "Apartments" and not entry["approaches"]
