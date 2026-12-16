"""多边形不跨图、楼层或通道合并。"""

import re

import pytest

from analysis.compile_callouts import point_names
from analysis.places import CHANNELS, NAMES, POINTS, SPAWNS, labels, locate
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
    assert find(449, 322, -172, "Catwalk")["en"] == "B Connector"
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


def test_twelve_map_catalog_and_raw_area_coverage():
    # 中文原图 + 版本化英文原图。旧版和同名异点照计，校准只使用原有的六图。
    expected = {
        "de_dust2": 116, "de_mirage": 96, "de_inferno": 105, "de_nuke": 139,
        "de_ancient": 76, "de_train": 150, "de_cache": 134, "de_anubis": 71,
        "de_overpass": 108, "de_vertigo": 96, "de_cbble": 33, "de_tuscan": 41,
    }
    assert NAMES["maps"].keys() == expected.keys()
    areas = {}
    for name, count in expected.items():
        table = labels(name)
        raw = NAMES["maps"][name]["areas"].keys() | NAMES["commonAreas"].keys()
        assert len(table.keys() - raw - {"upper", "lower"}) == count
        for pair in table.values():
            assert pair["zh"] and pair["en"] and not re.search("[一-龥]", pair["en"])
        if name in MAPS:
            areas[name] = len(raw)
            for channel in CHANNELS[name].values():
                assert set(channel["areas"]) <= raw
        else:
            assert locate(name, (400, 500, "upper"), 0, "Middle") is None
    assert areas == {"de_anubis": 28, "de_cache": 47, "de_dust2": 23,
                     "de_inferno": 23, "de_mirage": 23, "de_nuke": 29}


def test_single_language_maps_and_versions_use_their_own_ids():
    assert labels("de_cbble")["cbble-tower"] == {"zh": "塔楼", "en": "Tower"}
    assert labels("de_tuscan")["tuscan-002"] == {"zh": "斜坡", "en": "Ramp"}
    nuke = labels("de_nuke")
    assert nuke["nuke-2025-006"] == nuke["nuke-1746773136231"] == {"zh": "单开门", "en": "Decon"}
    assert nuke["nuke-legacy-008"] == {"zh": "消毒间", "en": "De Con"}
    assert "nuke-legacy-008" not in labels("de_mirage")
    assert "nuke-unknown" not in nuke
    ancient = labels("de_ancient")
    assert ancient["ancient-1746776447901"] == ancient["ancient-013"] == {"zh": "甜甜圈", "en": "Donut/Cube"}
    assert ancient["ancient-012"] == {"zh": "甜甜圈", "en": "Tomb"}


def test_overrides_and_distinct_points_with_the_same_original_name():
    mirage = labels("de_mirage")
    assert mirage["mirage-1746512454872"] == mirage["mirage-028"] == {"zh": "丛林", "en": "Jungle"}
    assert mirage["mirage-011"] == {"zh": "窗户", "en": "Market Window"}
    assert mirage["mirage-018"] == {"zh": "VIP", "en": "Mid Window"}
    assert mirage["mirage-032"] == {"zh": "A1", "en": "T Ramp"}
    anubis = labels("de_anubis")
    assert anubis["anubis-1746895881697"] == {"zh": "B连接", "en": "B Connector"}
    assert anubis["anubis-1746896359457"] == {"zh": "B连接", "en": "Palace"}


def test_raw_area_does_not_infer_exact_point_or_entrance():
    nuke = labels("de_nuke")
    assert nuke["nuke-1753072907748"] == {"zh": "死管", "en": "Dead Vent"}
    assert nuke["Rafters"] == {"zh": "屋檐", "en": "Rafters"}
    assert nuke["BombsiteA"] == {"zh": "A点", "en": "A site"}
    assert nuke["Control"] == {"zh": "连接", "en": "Control"}
    assert nuke["Observation"] == {"zh": "观测室", "en": "Window"}
    assert nuke["Secret"] == {"zh": "K1", "en": "Secret"}
    assert nuke["Tunnels"] == {"zh": "地下通道", "en": "Tunnels"}
    assert nuke["nuke-1746773009379"] == {"zh": "K1", "en": "Tunnels"}
    assert labels("de_dust2")["Catwalk"] == {"zh": "A小", "en": "Short A"}
    assert labels("de_mirage")["Catwalk"] == {"zh": "B小", "en": "Cat"}
    assert labels("de_anubis")["Canal"] == {"zh": "水下", "en": "Canal"}


def test_renaming_does_not_change_spawn_exclusion(monkeypatch):
    name = "de_anubis"
    spawn = SPAWNS[name]["CT"]
    p = next(p for p in POINTS[name] if p["id"] == spawn)
    monkeypatch.setitem(p, "en", "new label")
    monkeypatch.setitem(p, "zh", "新译名")
    args = name, (420, 224, "upper"), 0, "CTSideUpper"
    assert locate(*args) == locate(*args, "T") == spawn
    assert locate(*args, "CT") is None


@pytest.mark.parametrize("relation", ["related", "broader", "narrower"])
def test_compiler_never_translates_by_approximate_link_or_other_version(relation):
    m = {
        "id": "test", "zh": {"points": [{"id": "zh", "name": "甲"}]},
        "en": [{"priority": 1, "points": [{"id": "en", "name": "B"}]},
               {"priority": 2, "points": [{"id": "old", "name": "C"}]}],
        "links": [{"zhId": "zh", "enIds": ["en"], "relation": relation},
                  {"zhId": "zh", "enIds": ["old"], "relation": "same"}],
    }
    display = {"toEn": {"zh": "A"}, "toZh": {"en": "乙", "old": "丙"}}
    assert point_names(m, display) == {
        "zh": {"zh": "甲", "en": "A"}, "en": {"zh": "乙", "en": "B"}, "old": {"zh": "丙", "en": "C"},
    }
    with pytest.raises(ValueError, match="缺少双语名称"):
        point_names(m, {**display, "toEn": {}})


def test_tied_visits_keep_observed_context_without_changing_rounds():
    from analysis.advanced import qualify_visits

    # 同一选手、同一阵营的同名点位独立保留。跨多个大区的点位不任选一个补名。
    visits = [{"place": p, "rounds": [2, 3]} for p in ("high", "low", "other")]
    evidence = {
        rn: {"players": {"p": {"visits": {"high": {("upper", "One")}, "low": {("lower", area)},
                                          "other": {("upper", "One")}}}}}
        for rn, area in [(2, "One"), (3, "Two")]
    }
    names = {"high": {"zh": "甲", "en": "Vent"}, "low": {"zh": "乙", "en": "Vent"},
             "other": {"zh": "丙", "en": "Hall"}, **labels("de_nuke"), "One": {}, "Two": {}}
    qualify_visits({"id": "p", "visits": {"CT": visits, "T": []}}, evidence, names)
    assert visits == [
        {"place": "high", "rounds": [2, 3], "floor": "upper", "area": "One"},
        {"place": "low", "rounds": [2, 3], "floor": "lower"},
        {"place": "other", "rounds": [2, 3]},
    ]
