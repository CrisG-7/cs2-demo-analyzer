import json
from types import SimpleNamespace

import polars as pl
import pytest

from analysis.throws import capture_throws, throw_data, throw_details, throws_data, throws_for_replay


@pytest.fixture()
def match(tmp_path):
    meta = {"map": "de_nuke", "map_version": {"build_num": 10955}, "tick_rate": 64, "sample_rate_hz": 8,
            "players": [{"steam_id": "one", "team": "A"}, {"steam_id": "two", "team": "B"}]}
    (tmp_path / "meta.json").write_text(json.dumps(meta))
    save(tmp_path, "rounds", [dict(round_num=9, start_tick=1, freeze_end_tick=10, end_tick=90)])
    save(tmp_path, "team_rounds", [dict(round_num=9, team=t, side=s, player_count=1)
                                  for t, s in [("A", "CT"), ("B", "T")]])
    return tmp_path


def save(directory, name, rows):
    pl.DataFrame(rows).write_parquet(directory / (name + ".parquet"))


def record(**changes):
    return dict(dict(id="r9e4", round_num=9, steam_id="one", seq=4, type="flash", weapon="flashbang",
                     tick=15, x=-100., y=-200., z=-300., entity_id=3, entity_serial=1,
                     first_tick=19, first_x=-101., first_y=-202., first_z=-300.,
                     last_tick=28, last_x=-108., last_y=-215., last_z=-300.,
                     effect_tick=29, effect_x=-107., effect_y=-215., effect_z=-300.), **changes)


def point(t, z=-300):
    return dict(id="r9e4", round_num=9, tick=t, entity_id=3, entity_serial=1, x=-100 + t, y=-200., z=z)


def test_summary_detail_and_replay_consume_one_event(match):
    save(match, "throws", [record(), record(id="r9e8", tick=60, seq=8, effect_tick=91)])
    save(match, "flights", [point(i) for i in range(19, 29)])
    first, second = throws_data(match)["throws"]
    assert first["seconds"] == 5 / 64 and not first["late"]
    assert second["seconds"] == 50 / 64 and second["late"]
    assert first["confirmed"] and "segments" not in first
    assert list(throw_details(match)) == throws_for_replay(match, 9)
    assert throw_data(match, "r9e4") == throws_for_replay(match, 9)[0]
    assert throw_data(match, "r9e8")["segments"] == []
    assert throw_data(match, "other") is None
    assert throws_for_replay(match, 8) == []


def test_missing_middle_never_joined_and_layers_separate(match):
    save(match, "throws", [record(last_z=-550., effect_z=-550.)])
    save(match, "flights", [point(i, -300 if i < 25 else -550) for i in range(19, 29) if i != 21])
    item = throw_data(match, "r9e4")
    assert item["start"]["floor"] == "upper" and item["end"]["floor"] == "lower"
    assert [len(s) for s in item["segments"]] == [2, 3, 4]
    assert item["gaps"] and item["bounces"] == []
    for segment in item["segments"]:
        assert len({p["floor"] for p in segment}) == 1
    save(match, "flights", [point(i) for i in (19, 28)])
    assert not throw_data(match, "r9e4")["segments"]


def test_bounce_requires_a_three_dimensional_impact(match):
    save(match, "throws", [record()])
    rows = [dict(point(t + 19), x=-100 + 10 * t, z=-160 - 10 * t) for t in range(10)]
    save(match, "flights", rows)
    assert not throw_data(match, "r9e4")["bounces"]
    for i in range(5, 10):
        rows[i].update(z=-200 + (i - 4) * 4, x=-60 + (i - 4) * 3)
    save(match, "flights", rows)
    assert [p["seconds"] for p in throw_data(match, "r9e4")["bounces"]] == [(23 - 10) / 64]
    save(match, "flights", rows[:4] + rows[5:])
    assert not throw_data(match, "r9e4")["bounces"]


def test_missing_start_effect_and_map_are_independent(match):
    save(match, "throws", [record(tick=None, x=None, effect_x=None)])
    item = throw_data(match, "r9e4")
    assert item["seconds"] is None and item["first"] and item["start"]["seconds"] == 9 / 64
    assert not item["confirmed"] and item["end"]["seconds"] == 18 / 64
    assert not item["segments"]
    save(match, "throws", [record(tick=None)])
    item = throw_data(match, "r9e4")
    assert not item["first"] and item["start"]["seconds"] is None
    save(match, "throws", [record(effect_x=None, last_tick=None)])
    assert throw_data(match, "r9e4")["end"] is None
    path = match / "meta.json"
    meta = json.loads(path.read_text())
    meta["map_version"]["build_num"] += 1
    path.write_text(json.dumps(meta))
    save(match, "throws", [record()])
    item = throw_data(match, "r9e4")
    assert item["start"] is None and item["end"] is None
    assert item["seconds"] == 5 / 64 and item["endSeconds"] == 19 / 64


def legacy(tick):
    return dict(round_num=9, thrower_steam_id="one", type="flashbang", throw_tick=tick,
                throw_x=17., throw_y=41., throw_z=21., land_tick=tick + 10, land_x=4., land_y=74., land_z=90.)


def death(tick):
    return dict(tick=tick, round_num=9, weapon="ak47", attacker_steam_id="two", victim_steam_id="one")


def test_partial_index_retains_release_without_claiming_a_flight(match):
    save(match, "utility", [dict(round_num=9, steam_id="one", type="flash", complete=True, ticks=[15, 70])])
    save(match, "throws", [record()])
    a, b = list(throw_details(match))
    assert a["confirmed"] and b["seconds"] == 60 / 64 and b["end"] is None and not b["segments"]
    save(match, "throws", [record(), record(id="r9e8", tick=None, seq=8)])
    a, b = list(throw_details(match))
    assert b["seconds"] is None and b["id"] == "r9e8"


def test_legacy_drop_is_not_a_release_and_double_flash_is_not_collapsed(match):
    save(match, "kills", [death(70)])
    save(match, "grenades", [legacy(70)])
    index = throws_data(match)
    assert not index["throws"] and index["missing"][0]["kind"] == "flash"
    save(match, "grenades", [legacy(20), legacy(70)])
    [known] = throws_data(match)["throws"]
    assert known["minimum"] and known["first"] and not known["confirmed"]
    assert known["seconds"] is None and known["start"]["seconds"] == 10 / 64
    save(match, "utility", [dict(round_num=9, steam_id="one", type="flash", complete=True, ticks=[15, 70])])
    a, b = list(throw_details(match))
    assert [a["seconds"], b["seconds"]] == [5 / 64, 60 / 64]
    assert not a["minimum"] and not b["minimum"] and not a["segments"]
    assert b["id"] != a["id"] and b["end"] is not None
    save(match, "utility", [dict(round_num=9, steam_id="one", type="flash", complete=True, ticks=[])])
    assert not throws_data(match)["throws"]


def test_unknown_death_requires_strictly_later_life(match):
    save(match, "grenades", [legacy(70)])
    save(match, "positions", [dict(round_num=9, tick=70, steam_id="one", is_alive=True)])
    assert not throws_data(match)["throws"]
    save(match, "positions", [dict(round_num=9, tick=71, steam_id="one", is_alive=True)])
    assert len(throws_data(match)["throws"]) == 1


def test_capture_uses_active_release_and_unique_entity(match):
    class Events(dict):
        names = ["flashbang_detonate"]

    active = pl.DataFrame([dict(round_num=9, steam_id="one", type="flash", ticks=[15, 70])])
    shots = [dict(steamid="one", tick=t, weapon="weapon_flashbang", x=18., y=92., z=-200.) for t in (15, 70)]
    events = Events(flashbang_detonate=pl.DataFrame([dict(tick=t, entityid="7", x="5", y="8", z="-16")
                                                     for t in (26, 91)]))
    tracks = [dict(thrower_steamid="one", tick=t, start_tick=t, end_tick=end, entity_id=7,
                   entity_serial=i, type="flashbang", x=48., y=70., z=-170.)
              for i, (t, end) in enumerate([(20, 25), (72, 90)])]
    demo = SimpleNamespace(shots=pl.DataFrame(shots), grenades=pl.DataFrame(tracks),
                           smokes=pl.DataFrame(), fires=pl.DataFrame(), events=events)
    result = capture_throws(demo, {"utility": active}, {"tick_rate": 64})
    assert result["throws"]["effect_tick"].to_list() == [26, 91]
    assert result["throws"]["entity_serial"].to_list() == [0, 1]
    demo.grenades = pl.DataFrame(tracks + [dict(tracks[0], entity_id=9)])
    result = capture_throws(demo, {"utility": active}, {"tick_rate": 64})
    assert result["throws"]["effect_tick"].to_list() == [None, 91]
    assert result["flights"]["entity_serial"].to_list() == [1]
