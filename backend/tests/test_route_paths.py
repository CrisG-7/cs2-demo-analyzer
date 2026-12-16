"""只构造匿名位置帧。口径检验与每场的真实统计分开。"""

import pytest

from analysis.observations import Observation
from analysis.places import labels
from analysis.radar import MAPS
from analysis.route_paths import Sample, majority, route_labels, trace


def sample(area, u, v, z=0, name="de_nuke"):
    radar = MAPS[name]
    return {
        "area": area, "x": radar.origin[0] + u * radar.scale, "y": radar.origin[1] - v * radar.scale,
        "z": z, "is_alive": True, "has_bomb": False,
    }


OUT = sample("Outside", 669, 756, -416)
TOP = sample("Secret", 673, 756, -416)
EDGE = sample("Secret", 695, 760, -495)
DOWN = sample("Secret", 698, 760, -501)
FOOT = sample("Secret", 711, 701, -640)
HALL = sample("Tunnels", 711, 697, -640)
K1 = [OUT, TOP, EDGE, DOWN, FOOT, HALL]
DOOR = sample("Decon", 520, 611, -767)
WINDOW = sample("Observation", 680, 501, -768)
RAMP = sample("Ramp", 600, 395, -570)
SITE = sample("BombsiteB", 582, 573, -768)
VENT = sample("Vents", 517, 611, -760)


def entry(*tracks, plant=False):
    end = max(map(len, tracks)) * 8
    roster = [{"team": "A", "steam_id": str(i)} for i in range(len(tracks))]
    rows = []
    for i, track in enumerate(tracks):
        for j, p in enumerate([*track, SITE]):
            if p:
                rows.append({**p, "steam_id": str(i), "tick": j * 8,
                             "has_bomb": len(tracks) == 1 and j == len(track) and not plant})
    observation = Observation(
        {"map": "de_nuke", "players": roster, "tick_rate": 64, "sample_rate_hz": 8}, MAPS["de_nuke"],
        {"freeze_end_tick": 0, "end_tick": end, "plant_tick": end if plant else None,
         "bomb_site": "B" if plant else None, "planter_steam_id": "0" if plant else None},
        [{"side": "T", "team": "A", "player_count": len(tracks)}], rows, [], [], [],
    )
    return observation.attack()


@pytest.mark.parametrize("exit,gate", [(DOOR, "Decon"), (WINDOW, "Observation")])
def test_crossing_with_return_and_two_distinct_exits(exit, gate):
    e = entry([*K1, FOOT, DOWN, EDGE, TOP, EDGE, DOWN, FOOT, HALL, exit])
    assert e["route"] == gate and e["reason"] == "carrier"
    assert e["path"] == {"group": "via:Secret", "steps": ["via:Outside", "via:Secret", "via:" + gate]}
    planted = entry([*K1, exit, SITE, SITE], plant=True)
    assert planted["reason"] == "plant" and planted["path"] == e["path"]


@pytest.mark.parametrize("track,gate", [
    ([VENT, DOOR], "Decon"),
    ([OUT, RAMP], "Ramp"),
    ([*K1, RAMP], "Ramp"),
    ([*K1, VENT, DOOR], "Decon"),
    ([*K1, FOOT, DOWN, EDGE, TOP, OUT, HALL, DOOR], "Decon"),
    ([*K1, FOOT, DOWN, EDGE, TOP, HALL, DOOR], "Decon"),
    ([HALL, FOOT, DOWN, EDGE, TOP, HALL, DOOR], "Decon"),
    ([FOOT, HALL, DOOR], "Decon"),
    ([OUT, TOP, DOWN, HALL, DOOR], "Decon"),
    ([OUT, EDGE, {**DOWN, "z": -495}, HALL, DOOR], "Decon"),
    ([OUT, TOP, sample("Secret", 614, 760, -495), DOWN, HALL, DOOR], "Decon"),
    ([*K1, None, DOOR], "Decon"),
    ([*K1, DOOR, SITE, VENT, WINDOW], "Observation"),
    ([*K1, DOOR, SITE, VENT], None),
    ([*K1, WINDOW, sample("Tunnels", 680, 501, -760)], None),
    ([*K1, sample("Control", 680, 501, -420)], None),
    ([*K1, {**WINDOW, "z": -400}], None),
    ([*K1, DOOR, None], None),
])
def test_retain_only_confirmed_gate_or_unidentified(track, gate):
    e = entry(track)
    assert (e["site"], e["seconds"], e["route"]) == ("B", len(track) / 8, gate)
    assert e["path"] == ({"group": "via:" + gate, "steps": ["via:" + gate]} if gate else None)


@pytest.mark.parametrize("index", range(len(K1)))
@pytest.mark.parametrize("replace", [None, {"area": ""}, {"is_alive": False}, {"z": None}])
def test_no_crossing_through_missing_evidence(index, replace):
    track = K1.copy()
    track[index] = {**track[index], **replace} if replace else None
    assert entry([*track, DOOR])["path"]["group"] == "via:Decon"


def test_all_trigger_people_vote_once_and_only_for_their_actual_path():
    first, second = [*K1, DOOR], [*K1, WINDOW]
    third = [HALL] * len(K1) + [DOOR]
    unknown = [HALL] * len(first)
    assert entry(first, first, unknown)["path"]["group"] == "via:Secret"
    e = entry(first, second, third)
    assert e["reason"] == "group" and e["path"]["steps"] == ["via:Decon"]
    assert entry(first, second, unknown)["path"] is None
    assert entry(first, first, second, unknown)["path"] is None
    assert entry(first, third, unknown)["path"]["steps"] == ["via:Decon"]


def test_different_approaches_to_one_gate_cannot_be_pooled_into_a_variant():
    tracks = [["TStairs", "Canal", "Connector"], ["TSideUpper", "Canal", "Connector"]]
    votes = [{"route": "Connector", "steps": steps} for steps in tracks]
    assert majority(votes, 3) == ("Connector", {"group": "via:Connector", "steps": ["via:Connector"]})
    assert majority(votes, 4) == (None, None)


def path(name, gate, rows):
    return trace(name, gate, [Sample(a, u, v, "upper", z) for a, u, v, z in rows])


def test_anubis_last_water_run_and_drop_height():
    upper = ("TSideUpper", 776, 540, -25)
    canal = [("Canal", 775, 539, -36), ("Canal", 750, 510, -150)]
    gate = ("Connector", 418, 610, -90)
    route = lambda *prefix: path("de_anubis", "Connector", [*prefix, *canal, gate])
    assert route(upper) == ["TSideUpper", "Canal", "Connector"]
    assert route((*upper[:3], -130)) == ["Canal", "Connector"]
    assert route(upper, *canal, ("Main", 805, 472, -150)) == ["Canal", "Connector"]


def test_dust_stair_direction_and_upper_probe():
    gate = ("UpperTunnel", 270, 484, 32)
    low, high = ("TunnelStairs", 317, 448, -96), ("TunnelStairs", 274, 488, 32)
    mid, lower = ("Middle", 452, 408, -125), ("LowerTunnel", 320, 441, -116)
    route = lambda *rows: path("de_dust2", "UpperTunnel", [*rows, gate])
    assert route(mid, lower, low, high) == ["Middle", "LowerTunnel", "TunnelStairs", "UpperTunnel"]
    assert route(mid, lower, high, low) == ["UpperTunnel"]
    assert route(("OutsideTunnel", 187, 576, 32), gate, high) == ["OutsideTunnel", "UpperTunnel"]


def test_cache_vents_require_height_and_direction():
    left, right = ("Vents", 434, 641, 1748), ("Vents", 463, 625, 1748)
    def via(*vents):
        return path("de_cache", "Checkers", [("Mid", 464, 582, 1610), *vents, ("Checkers", 411, 643, 1610)])
    assert via(right, left) == ["Mid", "Vents", "Checkers"]
    assert via(left, right) == via(right, (*left[:3], 1610)) == ["Checkers"]


def test_inferno_going_down_vs_probing_from_middle():
    gate = ("TopofMid", 704, 730, 130)
    low, high = ("Apartments", 693, 728, 130), ("Apartments", 675, 837, 260)
    route = lambda *rows: path("de_inferno", "TopofMid", [*rows, gate])
    assert route(high, low) == ["BalconyApproach", "Boiler", "TopofMid"]
    assert route(low, high) == ["TopofMid"]
    assert route(("Middle", 623, 680, 122), gate, low) == ["Middle", "TopofMid"]


@pytest.mark.parametrize("name", MAPS)
def test_all_route_keys_are_localised_independently_of_original_areas(name):
    radar = MAPS[name].public(name)
    names = route_labels(name, labels(name), radar)
    for key in {r["id"] for r in radar["routes"]} | {k for b in radar["branches"] for k in b["steps"]}:
        assert key.startswith("via:") and names[key]["zh"] and names[key]["en"]
    if name == "de_dust2":
        assert names["via:UpperTunnel"] == {"zh": "B2", "en": "Upper B (Tunnels)"}
        assert names["UpperTunnel"]["zh"] == "B通/B2"
    if name == "de_anubis":
        assert names["via:TSideUpper"] == {"zh": "匪二楼跳台", "en": "T Side Upper Drop"}
        assert names["TSideUpper"]["en"] == "T Side Upper"
