"""从原始 tick 到报告公开结果。稀有边界均使用构造的 Mirage 位置，和真实比赛分开。"""

import json
from itertools import combinations
from pathlib import Path

import polars as pl
import pytest

from analysis.advanced import build_advanced
from analysis.radar import MAPS
from match_factory import A_PLAYERS, B_PLAYERS, RoundSpec, make_match

CT = [p[0] for p in A_PLAYERS]
T = [p[0] for p in B_PLAYERS]
RATE = 64
START = 10_000
MID = (510, 470, "Middle")
APTS = (330, 192, "Apartments")
RAMP = (710, 650, "TRamp")
CON = (510, 545, "Connector")
SITE_A = (550, 741, "BombsiteA")
SITE_B = (230, 271, "BombsiteB")


def report(tmp_path, changes, *, deaths=(), end=21, plant=None, skip=(), build=10955):
    """每 8 tick 一帧，changes 的键为冻结后秒数和人员。坐标使用雷达像素。"""
    make_match(tmp_path, [RoundSpec()], map_name="de_mirage")
    meta = tmp_path / "meta.json"
    meta.write_text(json.dumps({**json.loads(meta.read_text()), "map_version": {"build_num": build}}))
    file = tmp_path / "rounds.parquet"
    data = pl.read_parquet(file).with_columns(
        end_tick=pl.lit(START + int(end * RATE)), plant_tick=pl.lit(START + round(plant * RATE) if plant else None),
        bomb_site=pl.lit("B" if plant else None), planter_steam_id=pl.lit(T[1] if plant else None),
    )
    data.write_parquet(file)

    pos = []
    for dt in range(0, int(end * RATE) + 1, 8):
        second = dt / RATE
        if second in skip:
            continue
        for sid in CT + T:
            default = (302, 722, "CTSpawn") if sid in CT else (889, 375, "TSpawn")
            u, v, area, *bomb = changes.get((second, sid), default)
            pos.append(dict(tick=START + dt, round_num=1, seconds=second, steam_id=sid, area=area,
                            x=u * 5 - 3230, y=1713 - v * 5, z=-48 if area == "Apartments" else -167, is_alive=True, has_bomb=bomb[0] if bomb else False))
    pl.DataFrame(pos).write_parquet(tmp_path / "positions.parquet")
    kills = [dict(tick=START + round(seconds * RATE), round_num=1, victim_steam_id=sid,
                  victim_area="Middle", victim_x=x, victim_y=-639, victim_z=-167,
                  attacker_steam_id=None, is_first_kill=False) for seconds, sid, x in deaths]
    if kills:
        pl.DataFrame(kills).write_parquet(tmp_path / "kills.parquet")
    else:
        pl.read_parquet(tmp_path / "kills.parquet").clear().write_parquet(tmp_path / "kills.parquet")
    return build_advanced(tmp_path, "A")[1]["evidence"][1]


@pytest.mark.parametrize("changes,reason", [
    ({}, "none"),
    ({(12, CT[0]): MID, (13, CT[0]): MID}, "solo"),
    ({(12, CT[0]): MID, (12.125, CT[1]): MID}, "solo"),
    ({(12, CT[0]): MID, (12, CT[1]): APTS}, "solo"),
    ({(12, CT[0]): MID, (13, CT[1]): APTS}, "solo"),
    ({(20.125, CT[0]): MID, (20.125, CT[1]): MID}, "none"),
])
def test_no_joint_push(tmp_path, changes, reason):
    assert report(tmp_path, changes)["push"]["reason"] == reason


def test_first_push_can_have_multiple_regions_and_survives_a_later_death(tmp_path):
    changes = {(13.375, CT[0]): MID, (20, CT[0]): MID, (20, CT[1]): MID}
    changes.update({(13.5, sid): MID if sid in CT[:3] else APTS for sid in CT})
    r = report(tmp_path, changes, deaths=[(17, CT[2], -704)])
    assert r["push"] == {"reason": "team", "events": [
        {"kind": "team", "seconds": 13.5, "zone": "Middle", "people": CT[:3]},
        {"kind": "team", "seconds": 13.5, "zone": "Apartments", "people": CT[3:]},
    ]}
    ct = r["setup"]["CT"]
    assert len(ct["alive"]) == 4 and ct["dead"][0]["seconds"] == 17
    assert ct["dead"][0]["xyz"] == [-704, -639, -167]


def test_inclusive_twenty_and_death_precedence(tmp_path):
    changes = {(20, sid): MID for sid in CT[:2]}
    assert report(tmp_path, changes)["push"]["events"][0]["seconds"] == 20
    row = report(tmp_path, changes, deaths=[(20, CT[0], None), (20.015625, CT[1], -703),
                                           (20, T[0], -602), (20.015625, T[1], -591)])
    assert row["push"]["reason"] == "solo"
    for side, members in (("CT", CT), ("T", T)):
        frame = row["setup"][side]
        assert [d["id"] for d in frame["dead"]] == members[:1]
        assert [p["id"] for p in frame["alive"]] == members[1:]
    assert row["setup"]["CT"]["dead"][0]["point"] is None


def test_short_round_and_unknown_data(tmp_path):
    r = report(tmp_path, {}, end=18, deaths=[(17, CT[0], -705), (19, CT[1], -720)])
    frame = r["setup"]["CT"]
    assert frame["status"] == "ended" and not frame["alive"]
    assert [d["id"] for d in frame["dead"]] == CT[:1]
    assert r["push"]["reason"] == "none"
    assert r["entry"]["reason"] == "no_entry"
    r = report(tmp_path, {}, skip=[9, 19.875, 20])
    assert r["push"]["reason"] == r["entry"]["reason"] == "missing"
    assert r["setup"]["CT"]["status"] == "missing"
    assert report(tmp_path, {}, build=-1)["push"]["reason"] == "missing"


@pytest.mark.parametrize("sec,pace", [(19, "fast"), (20, "fast"), (30, "fast"), (30.375, "normal"),
                                      (42, "normal"), (70, "normal"), (70.125, "slow")])
def test_attack_retains_original_time_and_site(tmp_path, sec, pace):
    changes = {(sec - .125, T[0]): RAMP, (sec, T[0]): (*SITE_A, True), (sec+1, T[0]): (*SITE_B, True)}
    r = report(tmp_path, changes, end=90, plant=80)
    entry = r["entry"]
    assert (entry["reason"], entry["site"], entry["route"]) == ("carrier", "A", "TRamp")
    assert (entry["seconds"], entry["pace"]) == (sec, pace)
    assert entry["snapshot"]["sampled"] == sec
    if sec == 20:
        assert entry["snapshot"] == r["setup"]["T"]


def test_plant_uses_one_frame_not_newer_individual_positions(tmp_path):
    r = report(tmp_path, {(32, T[1]): APTS}, plant=32.0625, end=40)
    e = r["entry"]
    assert (e["reason"], e["people"], e["route"], e["seconds"]) == ("plant", [T[1]], "Apartments", 32.0625)
    assert e["snapshot"]["sampled"] == 32
    e = report(tmp_path, {}, plant=32.0625, end=40, skip=[32])["entry"]
    assert e["seconds"] == 32.0625 and e["snapshot"]["status"] == "missing"
    assert e["route"] is None


def test_group_requires_same_site_and_strict_majority(tmp_path):
    changes = {(12, T[0]): SITE_B, (12, T[1]): SITE_A, (12, T[2]): SITE_B}
    assert report(tmp_path, changes)["entry"]["reason"] == "no_entry"
    changes.update({(18, sid): SITE_A for sid in T[:3]})
    changes.update({(17, T[0]): CON, (17, T[1]): RAMP})
    assert report(tmp_path, changes)["entry"]["route"] is None
    changes[17, T[2]] = RAMP
    entry = report(tmp_path, changes)["entry"]
    assert (entry["reason"], entry["route"], entry["people"]) == ("group", "TRamp", T[:3])
    assert report(tmp_path, changes, plant=18)["entry"]["reason"] == "plant"
    changes[18, T[0]] = (*SITE_A, True)
    assert report(tmp_path, changes, plant=18)["entry"]["route"] == "Connector"


def test_missing_carrier_area_cannot_turn_entry_into_no_entry(tmp_path):
    # Mirage R03 的最小对照。连续五帧只改地点，保留原坐标、存活和携包。
    changes = {(34.75 + i / 8, T[0]): (*SITE_A, True) for i in range(5)}
    original = report(tmp_path, changes, end=36)["entry"]
    assert (original["reason"], original["seconds"], original["site"]) == ("carrier", 34.75, "A")
    masked = {key: (*SITE_A[:2], None, True) for key in changes}
    unknown = report(tmp_path, masked, end=36)["entry"]
    assert unknown["reason"] == unknown["pace"] == "missing"
    assert unknown["seconds"] is unknown["site"] is unknown["route"] is None
    # 仍有独立的下包事件时，保留该次触发及其用时。
    confirmed = report(tmp_path, masked, end=36, plant=35.5)["entry"]
    assert (confirmed["reason"], confirmed["seconds"]) == ("plant", 35.5)


@pytest.mark.parametrize("areas, expected", [
    (["BombsiteA", "BombsiteA", None], "missing"),
    (["BombsiteB", None, ""], "missing"),
    ([None, None, None], "missing"),
    (["BombsiteA", "BombsiteB", None], "no_entry"),
    (["TSpawn", "Street", None], "no_entry"),
    (["BombsiteA", "BombsiteA", "BombsiteA", None], "group"),
])
def test_missing_non_carrier_areas_only_matter_if_one_site_can_reach_three(tmp_path, areas, expected):
    changes = {(10, T[i]): (510, 470, area) for i, area in enumerate(areas)}
    assert report(tmp_path, changes)["entry"]["reason"] == expected


def test_missing_places_do_not_combine_across_frames_sides_or_deaths(tmp_path):
    unknown = (510, 470, None)
    changes = {
        (10, T[0]): SITE_A, (10, T[1]): unknown, (10.125, T[2]): unknown,
        (10, CT[0]): unknown, (10, T[3]): (*unknown, True),
    }
    result = report(tmp_path, changes, deaths=[(10, T[3], -610)])
    assert result["entry"]["reason"] == "no_entry"


def test_radar_refs_floors_and_edges():
    root = Path(__file__).parents[2] / "frontend/public"
    for name, radar in MAPS.items():
        for floor in radar.public(name)["floors"]:
            assert (root / floor["image"].lstrip("/")).is_file()
        for (l, t, r, b), (x, y, u, v) in combinations(radar.pushes.values(), 2):
            assert max(l, x) >= min(r, u) or max(t, y) >= min(b, v)
        for zone, (l, t, r, b) in radar.pushes.items():
            assert radar.push_at(l, t, "upper") == zone
            assert radar.push_at(r, b, "upper") != zone
    nuke = MAPS["de_nuke"]
    assert nuke.project(0, 0, -495)[-1] == "upper"
    assert nuke.project(0, 0, -496)[-1] == "lower"
    assert nuke.zone_at(587, 521, "lower") != nuke.zone_at(587, 521, "upper")
    assert nuke.push_at(484, 590, "lower") is None


def test_only_first_per_person_until_team_and_independent_second_zone(tmp_path):
    changes = {(5, CT[0]): MID, (6, CT[1]): MID, (7, CT[0]): MID, (10, CT[0]): RAMP}
    first = report(tmp_path, changes)["push"]
    assert first["reason"] == "solo"
    assert [e["seconds"] for e in first["events"]] == [5, 6, 10]
    changes.update({(11, CT[2]): MID, (11, CT[1]): MID, (15, CT[0]): MID, (15, CT[1]): MID})
    both = report(tmp_path, changes, skip=[12])["push"]
    assert both == {"reason": "team", "events": [
        {"zone": "TRamp", "people": CT[:1], "seconds": 10, "kind": "solo"},
        {"zone": "Middle", "people": CT[1:3], "seconds": 11, "kind": "team"},
    ]}


def test_indeterminate_passage_keeps_known_evidence(tmp_path):
    changes = {(4, CT[0]): MID, (4, CT[1]): (510, 470, None)}
    result = report(tmp_path, changes)["push"]
    assert result["reason"] == "missing"
    assert [e["people"] for e in result["events"]] == [CT[:1]]


def test_multilevel_passages_and_wrong_channel():
    from analysis.passages import PASSAGES, verdict

    for name, radar in MAPS.items():
        assert PASSAGES[name].keys() == radar.pushes.keys()
    assert verdict("de_mirage", "Underpass", "Underpass", -368)
    assert verdict("de_mirage", "Underpass", "Catwalk", -172) is False
    assert verdict("de_mirage", "Underpass", "Catwalk", -368) is None
    assert verdict("de_mirage", "Underpass", "Underpass", -205) is None
    assert verdict("de_nuke", "Lobby", "BombsiteA", -416) is False
    assert verdict("de_anubis", "Bridge", "Canal", -138) is False
    assert verdict("de_anubis", "Bridge", "Bridge", 0)


@pytest.mark.parametrize("has_bomb,expected", [(True, "carrier"), (False, "no_entry"), (None, "missing")])
def test_site_possession_for_five_frames(tmp_path, has_bomb, expected):
    # Mirage R03 简化构造。只改变五帧携包状态，保持位置和存活完全相同。
    changes = {(34.75 + i / 8, T[0]): (*SITE_A, has_bomb) for i in range(5)}
    entry = report(tmp_path, changes, end=36)["entry"]
    assert entry["reason"] == expected
    if has_bomb:
        assert (entry["seconds"], entry["site"], entry["pace"]) == (34.75, "A", "normal")
    else:
        assert entry["site"] is entry["seconds"] is entry["route"] is None
        assert entry["pace"] == expected


@pytest.mark.parametrize("changes,reason", [
    ({(11, T[0]): (*MID, None)}, "no_entry"),
    ({(11, T[0]): (*SITE_A[:2], None, None)}, "missing"),
    ({(11, T[0]): (*SITE_A, None), (11, T[1]): (*MID, True)}, "no_entry"),
    ({(11, T[0]): (*SITE_A, None), (11.125, T[1]): (*MID, True)}, "missing"),
    ({(11, T[0]): (*SITE_A, None), (11, CT[0]): (*MID, True)}, "missing"),
    ({(11, T[0]): (*SITE_A, None), (11, T[1]): SITE_A, (11, T[2]): SITE_A}, "group"),
    ({(11, T[0]): (*SITE_A, None), (11, T[1]): (*SITE_B, True)}, "carrier"),
])
def test_possible_carrier_only_depends_on_live_teammates_in_same_frame(tmp_path, changes, reason):
    assert report(tmp_path, changes)["entry"]["reason"] == reason


def test_confirmed_death_takes_precedence_over_unknown_possession(tmp_path):
    result = report(tmp_path, {(11, T[0]): (*SITE_A, None)}, deaths=[(11, T[0], -610)])
    assert result["entry"]["reason"] == "no_entry"


@pytest.mark.parametrize("changes,reason", [
    ({}, "no_entry"),
    ({(10, T[0]): SITE_B}, "missing"),
    ({(10, sid): SITE_A for sid in T[:3]}, "group"),
])
def test_absent_possession_column_only_affects_possible_carrier_entry(tmp_path, changes, reason):
    report(tmp_path, changes)
    path = tmp_path / "positions.parquet"
    pl.read_parquet(path).drop("has_bomb").write_parquet(path)
    entry = build_advanced(tmp_path, "B")[1]["evidence"][1]["entry"]
    assert entry["reason"] == reason


@pytest.mark.parametrize("boundary,pace", [(30, "normal"), (70, "slow")])
def test_later_confirmed_carrier_uses_actual_tick_after_uncertainty(tmp_path, boundary, pace):
    changes = {(boundary, T[0]): (*SITE_A, None), (boundary + .125, T[1]): (*SITE_B, True)}
    entry = report(tmp_path, changes, end=72)["entry"]
    assert (entry["reason"], entry["site"], entry["seconds"], entry["pace"]) == ("carrier", "B", boundary + .125, pace)


def test_independent_plant_after_unknown_possession_stays_valid(tmp_path):
    entry = report(tmp_path, {(11, T[0]): (*SITE_A, None)}, plant=17)["entry"]
    assert (entry["reason"], entry["site"], entry["seconds"]) == ("plant", "B", 17)


@pytest.mark.parametrize("reason,site", [
    ("bomb_defused", "B"), ("bomb_defused", None), ("target_bombed", None), ("terrorists_win", "A"),
])
def test_missing_plant_time_cannot_cancel_known_plant(tmp_path, reason, site):
    report(tmp_path, {})
    path = tmp_path / "rounds.parquet"
    pl.read_parquet(path).with_columns(win_reason=pl.lit(reason), bomb_site=pl.lit(site)).write_parquet(path)
    entry = build_advanced(tmp_path, "B")[1]["evidence"][1]["entry"]
    assert entry["reason"] == entry["pace"] == "missing"
    assert entry["site"] is entry["seconds"] is entry["route"] is None


def test_missing_plant_time_preserves_other_entry_and_final_site(tmp_path):
    from analysis.report import round_detail

    report(tmp_path, {(10, T[0]): (*SITE_A, True)}, plant=18)
    path = tmp_path / "rounds.parquet"
    pl.read_parquet(path).with_columns(plant_tick=pl.lit(None), win_reason=pl.lit("bomb_defused")).write_parquet(path)
    entry = build_advanced(tmp_path, "B")[1]["evidence"][1]["entry"]
    assert (entry["reason"], entry["site"], entry["seconds"]) == ("carrier", "A", 10)
    detail = round_detail(tmp_path, 1)
    assert (detail["bomb_site"], detail["plant_seconds"], detail["win_reason"]) == ("B", None, "bomb_defused")


@pytest.mark.parametrize("site", ["B", None])
def test_valid_estimated_plant_start_is_independent_of_site_and_possession(tmp_path, site):
    from analysis.report import round_detail

    report(tmp_path, {(11, T[0]): (*SITE_A, None)}, plant=17)
    path = tmp_path / "rounds.parquet"
    pl.read_parquet(path).with_columns(plant_estimated=pl.lit(True), bomb_site=pl.lit(site)).write_parquet(path)
    entry = build_advanced(tmp_path, "B")[1]["evidence"][1]["entry"]
    assert (entry["reason"], entry["site"], entry["seconds"], entry["pace"]) == ("plant", site, 17, "fast")
    detail = round_detail(tmp_path, 1)
    assert detail["plant_estimated"] and detail["plant_seconds"] == 17


@pytest.mark.parametrize("changes,reason,seconds,estimated", [
    ({}, "plant", 36, True),
    ({(35.875, T[0]): (*SITE_A, True)}, "carrier", 35.875, False),
    ({(36, T[0]): (*SITE_A, True)}, "carrier", 36, False),
    ({(36.125, T[0]): (*SITE_A, True)}, "plant", 36, True),
    ({(35.875, sid): SITE_B for sid in T[:3]}, "group", 35.875, False),
    ({(36, sid): SITE_B for sid in T[:3]}, "plant", 36, False),
    ({(36, sid): SITE_B for sid in T[:2]}, "plant", 36, True),
])
def test_entry_estimate_depends_on_its_own_first_trigger(tmp_path, changes, reason, seconds, estimated):
    from analysis.report import round_detail

    report(tmp_path, changes, end=41, plant=36)
    path = tmp_path / "rounds.parquet"
    pl.read_parquet(path).with_columns(plant_estimated=pl.lit(True)).write_parquet(path)
    entry = build_advanced(tmp_path, "B")[1]["evidence"][1]["entry"]
    assert (entry["reason"], entry["seconds"], entry["estimated"]) == (reason, seconds, estimated)
    if reason == "plant":
        assert entry["people"] == [T[1]]  # 同刻人数佐证时间，仍保留下包触发的入口归属
    detail = round_detail(tmp_path, 1)
    assert detail["planted"] and detail["plant_estimated"] and detail["plant_seconds"] == 36


@pytest.mark.parametrize("sec,pace", [(30, "fast"), (30.0625, "normal"), (70, "normal"), (70.0625, "slow")])
def test_estimated_time_and_approximate_location_are_independent(tmp_path, sec, pace):
    report(tmp_path, {}, end=73, plant=sec)
    path = tmp_path / "rounds.parquet"
    for estimated in (False, True):
        pl.read_parquet(path).with_columns(plant_estimated=pl.lit(estimated)).write_parquet(path)
        entry = build_advanced(tmp_path, "A")[1]["evidence"][1]["entry"]
        assert entry["estimated"] is estimated
        assert (entry["seconds"], entry["pace"], entry["snapshot"]["sampled"]) == (sec, pace, int(sec))


@pytest.mark.parametrize("tick", [START - 1, START + 45 * RATE])
@pytest.mark.parametrize("observed", [False, True])
def test_out_of_round_plant_does_not_supply_first_entry(tmp_path, tick, observed):
    from analysis.report import round_detail

    changes = {(30, T[1]): (*SITE_B, True)} if observed else {}
    report(tmp_path, changes, end=40.921875)
    path = tmp_path / "rounds.parquet"
    pl.read_parquet(path).with_columns(
        plant_tick=pl.lit(tick), plant_estimated=pl.lit(True), bomb_site=pl.lit("A"),
    ).write_parquet(path)
    evidence = build_advanced(tmp_path, "B")[1]["evidence"][1]
    entry = evidence["entry"]
    assert not entry["estimated"] and evidence["setup"]["T"]["sampled"] == 20
    if observed:
        assert (entry["reason"], entry["site"], entry["seconds"]) == ("carrier", "B", 30)
    else:
        assert entry["reason"] == entry["pace"] == "missing"
        assert entry["seconds"] is entry["site"] is entry["route"] is entry["snapshot"] is None
    detail = round_detail(tmp_path, 1)
    assert detail["end_seconds"] == 40.92 and detail["planted"] and detail["bomb_site"] == "A"
    assert detail["plant_seconds"] is None and not detail["plant_estimated"]
