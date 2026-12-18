"""SPEC-022。局内停留与到访、身份、交火位置分别使用独立的手工明细。"""

import json

import polars as pl
import pytest
from match_factory import A_PLAYERS, B_PLAYERS, RoundSpec, make_match

from analysis.advanced import build_advanced
from analysis.heat import heat_for_player

A1, A2, A3, _, A5 = [sid for sid, _ in A_PLAYERS]
B1, B2, B3, _, _ = [sid for sid, _ in B_PLAYERS]
MIDDLE = "mirage-1746511929172"
TOP = "mirage-1746511863630"


def game(path, n=1, *, length=384, build=10955, substitute=None, name="de_mirage"):
    make_match(path, [RoundSpec(a_side="CT" if i % 2 == 0 else "T") for i in range(n)], map_name=name)
    meta = json.loads((path / "meta.json").read_text())
    meta["map_version"] = {"build_num": build}
    if substitute:
        meta["players"].append({"steam_id": substitute, "name": "A1", "team": "A"})
    (path / "meta.json").write_text(json.dumps(meta))
    rounds = pl.read_parquet(path / "rounds.parquet")
    rounds.with_columns(end_tick=pl.col("freeze_end_tick") + length).write_parquet(path / "rounds.parquet")
    pl.read_parquet(path / "kills.parquet").clear().write_parquet(path / "kills.parquet")


def sample(tick, area="Middle", rn=1, sid=A1, **overrides):
    x, y, z = {"Middle": (-355, -757, -160), "TopofMid": (485, -787, -160),
               "CTSpawn": (-1720, -1897, -250)}[area]
    return dict(round_num=rn, steam_id=sid, tick=rn * 10_000 + tick, x=x, y=y, z=z,
                is_alive=True, area=area) | overrides


def death(seq, tick, attacker, victim, **overrides):
    return dict(round_num=1, seq=seq, tick=tick + 10_000 if tick is not None else None,
                attacker_steam_id=attacker, victim_steam_id=victim, weapon="ak47",
                attacker_x=485, attacker_y=-787, attacker_z=-160, attacker_area="TopofMid",
                victim_x=-355, victim_y=-757, victim_z=-160, victim_area="Middle") | overrides


def read(path, sid=A1):
    return heat_for_player(path, sid)["rounds"]


def test_revisiting_uses_first_arrival_but_weights_each_sample_once(tmp_path):
    game(tmp_path)
    samples = [sample(t, "CTSpawn" if 128 <= t < 192 else "Middle") for t in range(0, 384, 8)]
    pl.DataFrame(samples[::-1] + samples[:3]).write_parquet(tmp_path / "positions.parquet")
    row, = read(tmp_path)
    assert row["complete"] and row["coverage"] == [[0, 6]]
    visit, = row["visits"]
    assert visit["place"] == MIDDLE and visit["seconds"] == 0 and not visit["partial"]
    assert sum(s[2] for s in visit["samples"]) == 5


def test_died_between_samples_and_short_round(tmp_path):
    game(tmp_path, 2, length=16)
    rows = [sample(0), sample(8), sample(16), sample(0, rn=2), sample(4, rn=2), sample(8, rn=2)]
    pl.DataFrame(rows).write_parquet(tmp_path / "positions.parquet")
    pl.DataFrame([death(1, 11, B1, A1)]).write_parquet(tmp_path / "kills.parquet")
    first, second = read(tmp_path)
    assert first["complete"] and second["complete"]
    assert [p[2] * 64 for p in first["visits"][0]["samples"]] == [8, 3]
    assert [p[2] * 64 for p in second["visits"][0]["samples"]] == [4, 4, 8]


def test_only_the_point_in_question_needs_complete_absence(tmp_path):
    game(tmp_path, 3, length=32)
    rows = [sample(0, "CTSpawn"), sample(16), sample(24), sample(0, rn=3)]
    rows += [sample(t, "TopofMid", rn=2) for t in range(0, 32, 8)]
    pl.DataFrame(rows).write_parquet(tmp_path / "positions.parquet")
    first, second, third = read(tmp_path)
    assert first["coverage"] == [[0, .125], [.25, .5]] and not first["complete"]
    assert first["visits"][0]["partial"] and first["visits"][0]["seconds"] == .25
    assert second["complete"] and second["visits"][0]["place"] == TOP
    assert not third["complete"] and not third["visits"][0]["partial"]
    assert sum(p[2] for p in third["visits"][0]["samples"]) == .125
    rows.pop(3)
    pl.DataFrame(rows).write_parquet(tmp_path / "positions.parquet")
    observed = read(tmp_path)
    assert [bool(x["visits"]) for x in observed] == [True, True, False]
    assert [x["complete"] for x in observed] == [False, True, False]


def test_substitution_uses_identity_side_and_real_rounds(tmp_path):
    game(tmp_path, 2, substitute="reserve")
    rows = [sample(0, sid=sid) for sid, _ in A_PLAYERS]
    rows += [sample(0, sid=sid, rn=2) for sid, _ in A_PLAYERS[:-1]] + [sample(0, sid="reserve", rn=2)]
    pl.DataFrame(rows).write_parquet(tmp_path / "positions.parquet")
    assert [r["round"] for r in read(tmp_path, A5)] == [1]
    assert [r["round"] for r in read(tmp_path, "reserve")] == [2]
    assert [r["side"] for r in read(tmp_path)] == ["CT", "T"]
    assert heat_for_player(tmp_path, "not-in-this-match") is None


def test_shooter_and_victim_use_distinct_event_coordinates(tmp_path):
    game(tmp_path, length=1800)
    pl.DataFrame([death(0, 1450, A1, B1)]).write_parquet(tmp_path / "kills.parquet")
    shooter, = read(tmp_path)[0]["events"]
    target, = read(tmp_path, B1)[0]["events"]
    assert shooter["mode"] == "kills" and shooter["other"] == B1
    assert target["mode"] == "deaths" and target["other"] == A1
    assert shooter["point"] == (743, 500) and shooter["place"] == TOP
    assert target["point"] == (575, 494) and target["place"] == MIDDLE
    assert shooter["seconds"] == target["seconds"] == 1450 / 64


def test_same_tick_duplicates_friendly_fire_and_post_round(tmp_path):
    game(tmp_path)
    events = [death(1, 60, A1, B1), death(2, 60, A1, B2), death(3, 61, A1, A2),
              death(4, 65, A3, A3), death(5, 400, A1, B3), death(6, 405, None, A1, weapon="world")]
    pl.DataFrame(events[::-1] + events[:1]).write_parquet(tmp_path / "kills.parquet")
    actual = read(tmp_path)[0]["events"]
    assert [e["seq"] for e in actual] == [1, 2, 5]
    assert [e["outside"] for e in actual] == [False, False, True]
    assert read(tmp_path, A2)[0]["events"][0]["mode"] == "deaths"
    assert read(tmp_path, A3)[0]["events"][0]["cause"] == "suicide"
    for team in "AB":
        for p in build_advanced(tmp_path, team)[0]:
            modes = [e["mode"] for e in read(tmp_path, p["id"])[0]["events"]]
            assert (modes.count("kills"), modes.count("deaths")) == (p["k"], p["d"])


def test_old_missing_coordinates_stay_missing_until_restored(tmp_path):
    game(tmp_path)
    full = [death(0, 8, A1, B1), death(1, 32, A1, B2), death(2, 48, A1, B3)]
    positions = tmp_path / "positions.parquet"
    pl.DataFrame([sample(8), sample(32), sample(48)]).write_parquet(positions)
    path = tmp_path / "kills.parquet"
    pl.DataFrame([full[0], full[1] | {"attacker_x": None}, full[2]]).write_parquet(path)
    row = read(tmp_path)[0]
    assert [e["unlocated"] for e in row["events"]] == [False, True, False]
    assert row["events"][1]["point"] is None and row["events"][1]["seconds"] == .5
    pl.DataFrame(full).drop("attacker_z").write_parquet(path)
    assert all(e["point"] is None for e in read(tmp_path)[0]["events"])
    pl.DataFrame(full).write_parquet(path)
    assert all(e["point"] for e in read(tmp_path)[0]["events"])
    positions.unlink()
    assert not read(tmp_path)[0]["replay"]
    path.unlink()
    assert read(tmp_path)[0]["unknown"] == ["kills", "deaths"]


@pytest.mark.parametrize("tick,attacker", [(None, B1), (300, None)])
def test_partial_event_fields_do_not_discard_death(tmp_path, tick, attacker):
    game(tmp_path)
    pl.DataFrame([death(0, tick, attacker, A1)]).write_parquet(tmp_path / "kills.parquet")
    event, = read(tmp_path)[0]["events"]
    assert event["mode"] == "deaths" and event["other"] == attacker
    assert event["seconds"] == (None if tick is None else tick / 64)


def test_no_map_for_unverified_version(tmp_path):
    game(tmp_path, build=999)
    pl.DataFrame([death(0, 150, A1, B1)]).write_parquet(tmp_path / "kills.parquet")
    result = heat_for_player(tmp_path, A1)
    assert not result["radar"]
    row, = result["rounds"]
    assert row["events"][0]["point"] is None and not row["replay"] and not row["visits"]


def test_nuke_same_xy_separate_floors(tmp_path):
    game(tmp_path, name="de_nuke")
    events = [death(0, 16, A1, B1), death(1, 30, A1, B2, attacker_z=-512)]
    pl.DataFrame(events).write_parquet(tmp_path / "kills.parquet")
    upper, lower = read(tmp_path)[0]["events"]
    assert upper["point"] == lower["point"] and upper["point"]
    assert (upper["floor"], lower["floor"]) == ("upper", "lower")


def test_missing_area_outside_callouts_or_in_own_spawn_is_not_a_gap(tmp_path):
    game(tmp_path, length=24)
    spawn = sample(0, "CTSpawn") | {"area": None}
    outside = sample(8, x=0, y=0) | {"area": ""}
    pl.DataFrame([spawn, outside, sample(16)]).write_parquet(tmp_path / "positions.parquet")
    row, = read(tmp_path)
    assert row["complete"] and row["coverage"] == [[0, .375]]
    visit, = row["visits"]
    assert visit["place"] == MIDDLE and visit["seconds"] == .25 and not visit["partial"]
    assert sum(p[2] for p in visit["samples"]) == .125


def test_missing_area_only_affects_places_compatible_with_coordinates(tmp_path):
    game(tmp_path, length=24)
    # 两个轮廓相叠。TopofMid 通道属沙袋，SideAlley 属中远匪口。中路可排除。
    gap = sample(0, x=200, y=-517) | {"area": None}
    samples = [gap, sample(8, "TopofMid"), sample(16, "CTSpawn")]
    path = tmp_path / "positions.parquet"
    pl.DataFrame(samples).write_parquet(path)
    row, = read(tmp_path)
    assert row["possible"] == [TOP, "mirage-1746511905960"]
    assert not row["complete"] and row["coverage"] == [[.125, .375]]
    visit, = row["visits"]
    assert visit["place"] == TOP and visit["seconds"] == .125 and visit["partial"]
    assert sum(p[2] for p in visit["samples"]) == .125
    # 中路在缺口后出现，但缺口内可排除中路，故仍可确认首次到达。
    pl.DataFrame(samples[:2] + [sample(16)]).write_parquet(path)
    assert not read(tmp_path)[0]["visits"][1]["partial"]
    pl.DataFrame([gap | {"area": "TopofMid"}, *samples[1:]]).write_parquet(path)
    restored, = read(tmp_path)
    assert restored["complete"] and not any(v["partial"] for v in restored["visits"])
    assert [v["place"] for v in restored["visits"]] == ["mirage-1746511905960", TOP]
