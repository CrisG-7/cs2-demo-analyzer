"""D03。主动事件和轨迹分属两个来源，按同人、同局、同类及时序交叉核对。"""

import polars as pl
import pytest

from analysis.utility import active_throws, round_utility


def test_throws_are_bound_to_player_round_category_and_live_window():
    rounds = pl.DataFrame({"round_num": [1, 2], "freeze_end_tick": [10, 110], "end_tick": [90, 190]})
    roster = pl.DataFrame({"round_num": [1, 1, 2], "steam_id": ["11", "12", "11"]})
    shots = pl.DataFrame([
        (1, 9, 11, "weapon_flashbang"), (1, 10, 11, "weapon_flashbang"),
        (1, 10, 12, "weapon_flashbang"), (1, 10, 11, "weapon_flashbang"),
        (1, 58, 11, "weapon_molotov"), (1, 90, 11, "weapon_incgrenade"),
        (1, 91, 11, "weapon_smokegrenade"), (2, 114, 11, "weapon_hegrenade"),
        (2, 135, 0, "weapon_smokegrenade"),
    ], schema=["round_num", "tick", "steamid", "weapon"], orient="row")
    actions = active_throws(rounds, roster, shots, shots.drop("steamid"))
    records = {(r, sid, k): (ticks, complete) for r, sid, k, ticks, complete in actions.iter_rows()}
    assert records[1, "11", "flash"] == records[1, "12", "flash"] == ([10], True)
    assert records[1, "11", "fire"] == ([58, 90], True)
    assert records[1, "11", "smoke"] == ([], True)
    assert records[2, "11", "flash"] == ([], True)
    assert records[2, "11", "smoke"] == ([], False)
    assert records[2, "11", "he"] == ([114], True)


@pytest.mark.parametrize("events,tracks,complete,n,minimum", [
    ([], [50], True, 0, False),
    ([50], [50], True, 1, False),
    ([49], [56], True, 1, False),
    ([20], [27, 50], True, 1, False),
    ([20, 49], [27, 56], True, 2, False),
    ([20, 49], [], True, 2, False),
    ([51], [51], True, 0, False),
    ([], [50], False, None, False),
    ([20], [27, 50], False, 1, True),
    ([50], [15, 50], False, 2, False),
    ([49], [56], False, 1, False),
])
def test_each_action_is_used_only_once(events, tracks, complete, n, minimum):
    throws = [{"steam_id": "11", "type": "flash", "ticks": events, "complete": complete}]
    trajectories = [{"thrower_steam_id": "11", "type": "flashbang", "throw_tick": t} for t in tracks]
    result = round_utility(["11"], 10, 90, {"11": {"tick": 50}}, trajectories, throws)["11"]
    assert result["utility"]["flash"] == n
    assert result["utility_at_least"] == (["flash"] if minimum else [])


@pytest.mark.parametrize("last_alive,events,complete,tracks,count,minimum", [
    ({}, [], False, [50], None, False),
    ({"11": 49, "12": 80}, [], False, [50], None, False),
    ({"11": 50}, [], False, [50], None, False),
    ({"11": 51}, [], False, [50], 1, False),
    ({"11": 50}, [], False, [20, 50], 1, True),
    ({}, [20], False, [21, 50], 1, True),
    ({}, [50], False, [20, 50], 2, False),
    ({}, [], True, [50], 0, False),
    ({}, [50], True, [50], 1, False),
    ({}, [20, 49], True, [21, 51], 2, False),
])
def test_missing_deaths_require_independent_later_evidence(last_alive, events, complete, tracks, count, minimum):
    throws = [{"steam_id": "11", "type": "flash", "ticks": events, "complete": complete}]
    trajectories = [{"thrower_steam_id": "11", "type": "flash", "throw_tick": t, "land_tick": 80} for t in tracks]
    result = round_utility(["11", "12"], 10, 90, {}, trajectories, throws, last_alive=last_alive)
    assert result["11"]["utility"]["flash"] == count
    assert result["11"]["utility_at_least"] == (["flash"] if minimum else [])
    assert result["11"]["utility"]["smoke"] == result["12"]["utility"]["flash"] == 0


def test_missing_death_table_uses_only_same_round_living_samples(tmp_path):
    from match_factory import B_PLAYERS, RoundSpec, TAt, make_match

    from analysis.advanced import build_advanced

    # 轨迹首帧在第 100 tick。同刻、后来已死、队友和次局的存活都无法单独证明。
    specs = [
        RoundSpec(t_states=[TAt(100 / 64, 0, None), TAt(2, 0, None, alive=False), TAt(2, 1, None)]),
        RoundSpec(t_states=[TAt(101 / 64, 0, None)]),
        RoundSpec(),
    ]
    make_match(tmp_path, specs)
    (tmp_path / "kills.parquet").unlink()
    sid = B_PLAYERS[0][0]
    pl.DataFrame([{"round_num": 3, "tick": 30640, "steam_id": sid, "status": "recorded",
                   "sniper": False}]).write_parquet(tmp_path / "equipment.parquet")
    cards, advanced = build_advanced(tmp_path, "B")
    habits = advanced["habits"][sid]
    assert habits["utility"]["smoke"] == [2, 3]
    assert habits["utility_missing"]["smoke"] == [1]
    assert cards[0]["recorded"] == {"smoke": 2, "flash": 3, "fire": 3, "he": 3}
    assert all(p["k"] is None for p in cards)
