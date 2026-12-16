"""几何仅依赖地图标定。无比赛、局号或选手数据。"""

from itertools import pairwise

import pytest

from analysis.radar import LOW, MAPS, UP
from analysis.route_lines import add_lines


def catalog(name):
    # 这里使用 API 转换名字之前的入口 ID。
    radar = MAPS[name]
    routes = [{"id": gate.name, "site": gate.site,
               "segments": [{"floor": radar.floor(gate.site), "line": gate.line}]}
              for gate in radar.gates]
    branches = add_lines(name, routes)
    primary = {route["id"]: route for route in routes}
    details = {" ".join(branch["steps"]): branch for branch in branches}
    assert len(primary) == len(routes)
    assert len(details) == len(branches)
    return primary, details


@pytest.mark.parametrize("name", MAPS)
def test_each_path_connects_to_its_group_in_direction_of_travel(name):
    primary, details = catalog(name)
    assert bool(details) == (name != "de_mirage")
    for branch in details.values():
        group = primary[branch["group"]]
        body, extra = group["segments"], branch["segments"]
        # K1 分出口，其余为多个来路汇合到同一入口。
        if branch["group"] == "Secret":
            assert group["site"] == "B"
            path = body + extra
        else:
            assert branch["steps"][-1] == group["id"]
            path = extra + body
        assert path[0]["floor"] == UP
        assert path[-1]["floor"] == MAPS[name].floor(group["site"])
        for first, second in pairwise(path):
            assert first["line"][-1] == second["line"][0]
        for segment in path:
            line = segment["line"]
            assert len(line) >= 2 and all(a != b for a, b in pairwise(line))
            assert all(0 <= x < 1024 and 0 <= y < 1024 for x, y in line)


def test_nuke_cross_floor_groups_and_separate_lower_exits():
    primary, details = catalog("de_nuke")
    for key in ("Secret", "Ramp"):
        top, bottom = primary[key]["segments"]
        assert (top["floor"], bottom["floor"]) == (UP, LOW)
        assert top["line"][-1] == bottom["line"][0]
    assert "Ramp" not in details
    door, = details["Outside Secret Decon"]["segments"]
    window, = details["Outside Secret Observation"]["segments"]
    assert door["floor"] == window["floor"] == LOW
    assert door["line"][0] == window["line"][0] == primary["Secret"]["segments"][-1]["line"][-1]
    # 单开门在西侧，观测室需先沿东侧台阶北上。独立入口不能补画 K1。
    assert min(x for x, y in door["line"]) < 540
    assert any(x >= 670 and y < 510 for x, y in window["line"])
    for key, exit_line in [("Decon", door), ("Observation", window)]:
        entry, = primary[key]["segments"]
        assert entry["floor"] == LOW
        assert exit_line["line"][-len(entry["line"]):] == entry["line"]


@pytest.mark.parametrize("name,shorter,longer", [
    ("de_anubis", "Canal Connector", "Bridge MidDoors Canal Connector"),
    ("de_anubis", "Canal Connector", "TStairs Canal Connector"),
    ("de_anubis", "Canal Main", "TSideUpper Canal Main"),
    ("de_cache", "BHalls BMain", "OutsideB BHalls BMain"),
    ("de_cache", "BHalls BMain", "Garage BHalls BMain"),
    ("de_dust2", "Middle ExtendedA", "UpperTunnel LowerTunnel Middle ExtendedA"),
])
def test_missing_approach_shares_only_the_verified_section(name, shorter, longer):
    _, details = catalog(name)
    confirmed = details[shorter]["segments"]
    complete = details[longer]["segments"]
    assert 0 < len(confirmed) < len(complete)
    assert complete[-len(confirmed):] == confirmed


def test_anubis_approaches_join_in_two_stages_and_keep_their_own_clickable_sections():
    _, details = catalog("de_anubis")
    bridge, stairs, drop = [details[p + " Canal Connector"]["segments"]
                            for p in ("Bridge MidDoors", "TStairs", "TSideUpper")]
    assert stairs[-2:] == drop[-2:]
    assert bridge[-1] == stairs[-1]
    assert len({tuple(path[0]["line"]) for path in (bridge, stairs, drop)}) == 3


def test_dust2_tunnels_are_traversed_in_opposite_directions():
    _, details = catalog("de_dust2")
    ascending, = details["Middle LowerTunnel TunnelStairs UpperTunnel"]["segments"]
    descending, _ = details["UpperTunnel LowerTunnel Middle ExtendedA"]["segments"]
    assert descending["line"] == ascending["line"][1:][::-1]


def test_inferno_boiler_converges_at_short_and_balcony_stays_separate():
    _, details = catalog("de_inferno")
    mid, = details["Middle TopofMid"]["segments"]
    boiler, = details["BalconyApproach Boiler TopofMid"]["segments"]
    balcony, = details["BalconyApproach Apartments"]["segments"]
    assert mid["line"][-1] == boiler["line"][-1] != balcony["line"][-1]
    assert boiler["line"][0][1] > boiler["line"][-1][1] > mid["line"][0][1]
