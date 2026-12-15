"""多边形不跨图、楼层或通道合并。"""

from analysis.places import CHANNELS, POINTS, labels, locate
from analysis.polygons import candidates, index
from analysis.radar import MAPS


def test_calibrated_ids_match_local_reference():
    assert POINTS.keys() == CHANNELS.keys() == MAPS.keys()
    for name, points in POINTS.items():
        assert {p["id"] for p in points} == CHANNELS[name].keys()
        assert len(points) == len(CHANNELS[name])
        for p in points:
            assert labels(name)[p["id"]] == {"zh": p["zh"], "en": p["en"]}


def test_boundary_and_overlap_use_smallest_then_source_order():
    outer = {"polygon": [(0, 0), (0, 64), (64, 64), (64, 0)]}
    inner = {"polygon": [(10, 10), (10, 20), (20, 20), (20, 10)]}
    last = {**inner, "id": 2}
    grid = index([outer, inner, last])
    assert list(candidates(grid, 10, 10, "upper")) == [inner, last, outer]
    assert list(candidates(grid, 20, 10, "upper")) == [outer]
    assert not list(candidates(grid, 0, 64, "upper"))
    assert not list(candidates(grid, 10, 10, "lower"))


def test_own_spawn_and_overlapping_locations():
    name = "de_mirage"

    def find(u, v, z, area, side="CT"):
        key = locate(name, (u, v, "upper"), z, area, side)
        return labels(name).get(key)

    assert find(889, 375, -100, "TSpawn", "T") is None
    assert find(889, 375, -100, "TSpawn")["zh"] == "匪家"
    assert find(443, 430, -368, "Underpass")["zh"] == "下水道"
    assert find(443, 430, -172, "Underpass") is None
    assert find(449, 322, -172, "Catwalk")["en"] == "B连接"
    assert find(475, 355, -172, "Catwalk")["en"] == "Cat"
    assert find(475, 355, -368, "Catwalk") is None
    assert find(406, 459, -160, "SnipersNest")["en"] == "Mid Window"
    assert find(260, 390, -160, "Shop")["en"] == "Market Window"
    assert find(260, 390, -160, None) is None


def test_same_label_different_floor_does_not_merge():
    keys = [locate("de_nuke", (560, 617, floor), z, "Vents")
            for floor, z in [("upper", -415), ("lower", -608)]]
    assert all(keys) and keys[0] != keys[1]
    assert all(labels("de_nuke")[key]["zh"] == "管道" for key in keys)
