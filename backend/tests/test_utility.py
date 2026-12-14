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
