"""SPEC-021 单局时钟、状态、事件及旧明细部分可用的对照。"""

import json
from types import SimpleNamespace

import polars as pl
import pytest
from match_factory import A_PLAYERS, B_PLAYERS, RoundSpec, make_match

from analysis.replay import replay_data
from analysis.replay_capture import EVENT, FRAME, _events, _flashes

A1, A2, A3 = [r[0] for r in A_PLAYERS[:3]]
B1, B2 = [r[0] for r in B_PLAYERS[:2]]


class Events(dict):
    @property
    def names(self):
        return set(self)


@pytest.fixture
def game(tmp_path):
    make_match(tmp_path, [RoundSpec(), RoundSpec(a_side="T")], map_name="de_mirage")
    file = tmp_path / "meta.json"
    meta = json.loads(file.read_text())
    meta["map_version"] = {"build_num": 10955}
    file.write_text(json.dumps(meta))
    return tmp_path


def test_old_positions_do_not_invent_hp_equipment_or_freeze(game):
    result = replay_data(game, 1)
    assert result["start"] == 0 and result["end"] == 100
    assert {"events", "status", "freeze", "position"} <= set(result["gaps"])
    assert result["roundTime"] is result["c4Time"] is None
    assert all(gear["armor"] is gear["gun"] is gear["items"] is None for gear in result["gear"])
    assert all(player["stats"] == [0, 0, None] for player in result["roster"])
    assert [k["seconds"] for k in result["kills"]] == [500 / 64, 900 / 64]
    assert all(k["point"] is None for k in result["kills"])
    assert replay_data(game, 3) == {"unavailable": "round"}


def test_assists_use_event_tick_not_end_of_round(game):
    row = dict(tick=10017, round_num=1, attacker_steam_id=A1, victim_steam_id=B1,
               assister_steam_id=A3, assist_recorded=True, weapon="ak47", victim_x=-355, victim_y=-757, victim_z=-160)
    pl.DataFrame([row, row | dict(tick=10023, victim_steam_id=B2, assister_steam_id=None)]).write_parquet(game / "kills.parquet")
    result = replay_data(game, 1)
    assert all(player["stats"] == [0, 0, 0] for player in result["roster"])
    first, second = result["kills"]
    assert first["seconds"] == 17 / 64 and first["point"] == (575, 494, "upper")
    assert first["stats"] == {A1: [1, 0, 0], B1: [0, 1, 0], A3: [0, 0, 1]}
    assert second["stats"] == {A1: [2, 0, 0], B2: [0, 1, 0]}
    later = replay_data(game, 2)
    helper = next(p for p in later["roster"] if p["id"] == A3)
    assert helper["side"] == "T" and helper["stats"] == [0, 0, 1]
    pl.DataFrame([row | dict(assister_steam_id=None, assist_recorded=False)]).write_parquet(game / "kills.parquet")
    first, = replay_data(game, 1)["kills"]
    assert first["stats"][A3] == [0, 0, None]
    assert first["stats"][A1] == [1, 0, 0]


def test_freeze_armor_inventory_and_unrecorded_helmet(game):
    frame = dict(round_num=1, tick=9000, steam_id=A1, x=-355, y=-757, z=-160, yaw=0, health=85,
                 armor=62, has_helmet=True, has_defuser=False, active_weapon="incendiary",
                 fire_grenades=1, smoke_grenades=0, he_grenades=1, flashbangs=2, decoy_grenades=0,
                 inventory="incendiary,flashbang,hegrenade")
    pl.DataFrame([frame, frame | dict(tick=10000, has_helmet=None)], schema=FRAME).write_parquet(game / "replay_frames.parquet")
    result = replay_data(game, 1)
    p = next(p for p in result["roster"] if p["id"] == A1)
    first, current = p["samples"][:2]
    assert first[0] == result["start"] == -1000 / 64
    assert first[3] == 85 and current[0] == 0
    gear = result["gear"][first[5]]
    assert gear["armor"] == 62 and gear["helmet"] and gear["gun"] == "incgrenade"
    assert list(gear["items"]) == ["hegrenade", "flashbang", "flashbang", "incgrenade"]
    assert result["gear"][current[5]]["helmet"] is None


def test_only_real_events_supply_blind_duration_and_missing_positions_stay_missing(game):
    row = dict(round_num=1, event="blind", tick=10017, player=A1, target=B1, duration=1.7)
    pl.DataFrame([row, row | dict(tick=10020, duration=1.5), row | dict(tick=16401)], schema=EVENT).write_parquet(game / "replay_events.parquet")
    assert [e["seconds"] for e in replay_data(game, 1)["events"]] == [17 / 64, 20 / 64]
    path = game / "positions.parquet"
    full = pl.read_parquet(path)
    full.filter(pl.col("round_num") != 1).write_parquet(path)
    assert replay_data(game, 1) == {"unavailable": "position"}
    full.write_parquet(path)
    assert replay_data(game, 1)["roster"]
    path = game / "meta.json"
    meta = json.loads(path.read_text())
    path.write_text(json.dumps(meta | {"map_version": {"build_num": 99}}))
    assert replay_data(game, 1) == {"unavailable": "map"}
    path.write_text(json.dumps(meta | {"tick_rate": 0}))
    assert replay_data(game, 1) == {"unavailable": "clock"}


def test_raw_overlapping_player_blind_survives_filtered_library_blinds():
    demo = SimpleNamespace(
        events=Events(
            weapon_fire=pl.DataFrame({"tick": [100, 102], "userid": ["3", "7"], "userid_pawn": ["24", "18500"]}),
            player_blind=pl.DataFrame({"tick": [120, 128], "userid": ["7"] * 2,
                                      "attacker": ["3"] * 2, "blind_duration": ["2.4", "1.2"]}),
        ),
        shots=pl.DataFrame({"tick": [100, 102], "entity_id": [24, 2116], "steamid": [101, 102]}),
        kills=pl.DataFrame(),
        blinds=pl.DataFrame([dict(tick=120, victim_steamid=102, attacker_steamid=101, duration=2.4)]),
        snapshots=lambda **kwargs: pl.DataFrame(),
    )
    actual = list(_flashes(demo, [(1, 0, 80, 160)]))
    assert [(e["tick"], e["victim_steamid"], e["duration"]) for e in actual] == [(120, 102, 2.4), (128, 102, 1.2)]


@pytest.mark.parametrize("setting,explosions,expected,estimated", [
    ("35", [510, 1510], 35, False),
    (None, [510, 1510], 41, True),
    (None, [510, 1500], None, False),
    (None, [], None, False),
])
def test_c4_config_actual_complete_intervals_or_unknown(setting, explosions, expected, estimated):
    rounds = pl.DataFrame({"round_num": [1, 2], "start_tick": [0, 1000], "freeze_end_tick": [10, 1010],
                           "end_tick": [510, 1510]})
    demo = SimpleNamespace(
        convars={"mp_roundtime": "1.92", "mp_c4timer": setting},
        bomb=pl.DataFrame({"tick": [70, 100, 1100], "event": ["start_plant", "finish_plant", "finish_plant"]}),
        events=Events(bomb_exploded=pl.DataFrame({"tick": explosions})),
        shots=pl.DataFrame(), blinds=pl.DataFrame(),
    )
    events, clock = _events(demo, rounds, 10, set())
    assert "start_plant" not in events["event"]
    assert clock == {"round_time": 115, "c4_time": expected, "estimated": estimated}


def test_untimed_uses_evidence_boundaries_without_creating_events(game):
    row = dict(tick=None, seq=0, round_num=1, attacker_steam_id=A1, victim_steam_id=B1,
               assister_steam_id=A3, assist_recorded=True, weapon="ak47")
    second = row | dict(tick=11000, seq=1, victim_steam_id=B2, assister_steam_id=None)
    kills = game / "kills.parquet"
    pl.DataFrame([row, row, second]).write_parquet(kills)
    path = game / "positions.parquet"
    data = pl.read_parquet(path)
    victim = data.filter((pl.col("steam_id") == B1) & (pl.col("round_num") == 1))
    def frame(tick, alive):
        return victim.with_columns(tick=pl.lit(tick), is_alive=pl.lit(alive))
    pl.concat([data, frame(10856, True), frame(10864, False)]).write_parquet(path)
    result = replay_data(game, 1)
    assert "kills" in result["gaps"]
    assert result["untimed"] == [
        dict(player=sid, field=f, after=13.375, by=13.5, delta=1)
        for sid, f in ((A1, 0), (A3, 2), (B1, 1))
    ]
    timed, = result["kills"]
    assert timed["seconds"] == 1000 / 64 and timed["stats"][A1] == [1, 0, 0]
    next_round = {p["id"]: p["stats"] for p in replay_data(game, 2)["roster"]}
    assert (next_round[A1], next_round[A3], next_round[B1]) == ([2, 0, 0], [0, 0, 1], [0, 1, 0])

    pl.concat([data, frame(10840, True), frame(10864, False)]).write_parquet(path)
    assert all(c["after"] == 13.125 for c in replay_data(game, 1)["untimed"])
    pl.DataFrame([row | dict(assister_steam_id=None, assist_recorded=False), second]).write_parquet(kills)
    unknown = replay_data(game, 1)["untimed"]
    assert [(c["field"], c["delta"]) for c in unknown if c["player"] == A3] == [(2, None)]
    assert all(c["delta"] == 1 for c in unknown if c["player"] in (A1, B1))

    pl.DataFrame([row, row | dict(seq=1, attacker_steam_id=A2)]).write_parquet(kills)
    assert all(c["by"] is None for c in replay_data(game, 1)["untimed"])
    pl.DataFrame([row | dict(tick=10863), second]).write_parquet(kills)
    restored = replay_data(game, 1)
    assert "untimed" not in restored and restored["kills"][0]["seconds"] == 13.484375
    assert restored["kills"][1]["stats"][A1] == [2, 0, 0]


def test_c4_sequence_only_from_recorded_order(game):
    row = dict(round_num=1, event="drop", tick=10017, player=A1)
    path = game / "replay_events.parquet"
    pl.DataFrame([row, row | dict(event="pickup")]).write_parquet(path)
    assert all("seq" not in e for e in replay_data(game, 1)["events"])
    pl.DataFrame([row | dict(seq=0), row | dict(event="pickup", seq=1),
                  row | dict(seq=None), row | dict(seq=-1)]).write_parquet(path)
    assert [e.get("seq") for e in replay_data(game, 1)["events"]] == [0, 1, None, None]
