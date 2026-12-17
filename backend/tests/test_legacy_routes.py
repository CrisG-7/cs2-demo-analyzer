"""v9 首次打开、换队及重新读取时只恢复可核实的单局入口。"""

import json

import polars as pl
import pytest

from analysis.report import REPORT_VERSION
from test_flow import DEMO, FakeDemo, start, work
from test_positions import APTS, CT, SITE_B, T, report
from worker import tasks


@pytest.fixture
def old_match(db, client, monkeypatch):
    demo = FakeDemo()

    def parse(job, stop, mode, *args):
        result = demo(job, stop, mode, *args)
        if mode == "parse":
            report(args[1], {(9.875, T[0]): APTS, (10, T[0]): (*SITE_B, True)}, plant=17)
        return result

    monkeypatch.setattr(tasks, "read_demo", parse)
    key = client.post("/api/matches", content=DEMO, headers={"X-Filename": "old.dem"}).json()["id"]
    work()
    start(client, key, "A")
    work()
    path = db.path.parent / "matches" / key / "positions.parquet"
    saved = path.read_bytes()
    path.unlink()

    def load(team):
        r = client.get(f"/api/matches/{key}/analyses/{team}/report").json()
        assert r["version"] == REPORT_VERSION and "_v9" not in r and "_details" not in r
        assert r["advanced"]["labels"]["via:Catwalk"] == {"zh": "B小", "en": "Cat"}
        return r["advanced"]["evidence"]["1"]["entry"]

    def seed(*, version=9, number=1, change=None, summary=False, team="A", retained=False, **fields):
        old = {"reason": "carrier", "site": "B", "seconds": 10, "people": [T[0]], "route": "Catwalk",
               "path": {"group": "old"}, "pace": "slow", **(change or {})}
        base = {"version": version}
        if retained is None:
            base["_v9"] = {str(number): None}
        elif retained:
            base["_v9"] = {str(number): {k: old[k] for k in ("reason", "site", "seconds", "people", "route")}}
        row = {"round": number, "entry": old}
        evidence = {} if summary else {"1": row}
        previous = {"evidence": evidence, "radar": {"routes": [{"id": "Catwalk", "site": "B"}]},
                    "labels": {"via:Catwalk": {"zh": "旧名", "en": "old"}}, **fields}
        db.run("""UPDATE analyses SET report_json=:base,advanced_json=:advanced
                  WHERE focus_team_id=(SELECT id FROM match_teams WHERE team_key=:team)""",
               base=json.dumps(base), advanced=json.dumps(previous), team=team)

    def switch():
        start(client, key, "B")
        work()
        assert demo.calls == ["roster", "parse"]

    return seed, load, switch, path, saved


@pytest.mark.parametrize("switch_first", [False, True])
def test_only_one_old_side_then_reopen_restore_and_switch(old_match, switch_first):
    seed, load, switch, path, saved = old_match
    seed()
    if switch_first:
        switch()
    entry = load("A")
    assert entry["route"] == "Catwalk" and entry["path"] == {"group": "via:Catwalk", "steps": ["via:Catwalk"]}
    assert entry["seconds"] == 10 and entry["pace"] == "fast" and entry["approaches"] == []
    assert entry["snapshot"]["status"] == "missing" and entry["snapshot"]["target"] == 10
    if not switch_first:
        switch()
    assert load("B") == load("A") == entry
    # 两份旧缓存均已更新。另一个明细变更不能抹掉已核实入口。
    path.with_name("grenades.parquet").touch()
    assert load("B") == load("A") == entry
    path.write_bytes(saved)
    restored = load("A")
    assert restored["path"] == {"group": "via:Apartments", "steps": ["via:Apartments"]}
    assert restored["snapshot"]["status"] == "ok"
    assert load("B") == load("A") == restored
    # 不得在新计算之后复用已失效的入口。
    path.unlink()
    assert load("A")["route"] is None


@pytest.mark.parametrize("params", [
    {"summary": True}, {"version": 8}, {"id": "other"}, {"map": "de_nuke"}, {"number": 2},
    {"change": {"snapshot": {"target": 11}}},
    {"change": {"people": [CT[0]]}}, {"change": {"seconds": 18}}, {"change": {"seconds": 17, "site": "A"}},
    {"change": {"snapshot": {"sampled": 10, "alive": [{"id": T[0], "area": "BombsiteA"}]}}},
])
def test_unverifiable_record_keeps_only_independent_plant(old_match, params):
    seed, load, switch, *_ = old_match
    seed(**params)
    first = load("A")
    assert first["reason"] == "plant" and first["seconds"] == 17 and first["site"] == "B"
    assert first["route"] is None and first["path"] is None
    switch()
    assert load("B") == load("A") == first


@pytest.mark.parametrize("change", [
    {"route": "B小"}, {"route": "TRamp"}, {"route": None, "label": "Catwalk"},
    {"approaches": [{"id": T[0], "route": "Apartments"}]},
    {"approaches": [{"id": T[0], "route": "Catwalk", "area": "Apartments"}]},
    {"approaches": [{"id": T[0], "route": "Catwalk", "seconds": 10.125}]},
])
def test_unsupported_gate_does_not_erase_verified_carrier(old_match, change):
    seed, load, switch, *_ = old_match
    seed(change=change)
    first = load("A")
    assert first["reason"] == "carrier" and first["site"] == "B" and first["seconds"] == 10
    assert first["route"] is None and first["path"] is None
    switch()
    assert load("B") == load("A") == first


def test_two_old_sides_disagree_about_gate(old_match):
    seed, load, switch, *_ = old_match
    switch()
    seed()
    seed(team="B", change={"route": "Apartments"})
    first = load("B")
    assert first["seconds"] == 10 and first["site"] == "B" and first["path"] is None
    assert load("A") == load("B") == first


def test_later_plant_at_other_site_does_not_cancel_first_entry(old_match):
    seed, load, *_ = old_match
    seed(change={"route": "TRamp", "site": "A"})
    first = load("A")
    assert first["seconds"] == 10 and first["site"] == "A" and first["route"] == "TRamp"


def test_missing_t_round_only_or_recovered_earlier_entry(old_match):
    seed, load, switch, path, saved = old_match
    seed()
    path.write_bytes(saved)
    pl.read_parquet(path).filter(pl.col("steam_id").is_in(CT)).write_parquet(path)
    assert load("A")["route"] == "Catwalk"
    path.write_bytes(saved)
    pl.read_parquet(path).with_columns(tick=pl.col("tick") - 64).write_parquet(path)
    assert load("A")["seconds"] == 9 and load("A")["route"] == "Apartments"


@pytest.mark.parametrize("reason,expected,gate", [("carrier", "carrier", "Catwalk"), ("group", "plant", None)])
def test_same_tick_conditions_follow_carrier_then_plant_then_group(old_match, reason, expected, gate):
    seed, load, switch, *_ = old_match
    people = [T[1]] if reason == "carrier" else T[:3]
    seed(change={"reason": reason, "people": people, "seconds": 17})
    entry = load("A")
    assert entry["reason"] == expected and entry["route"] == gate and entry["seconds"] == 17
    switch()
    assert load("B") == load("A") == entry


@pytest.mark.parametrize("a,b,first", [
    (9, 9, "A"), (9, None, "B"), (None, 9, "A"), (10, 9, "A"),
    (10, "retained", "A"), ("retained", "retained", "B"),
])
def test_sparse_reopen_then_recalculate_on_restored_frames(old_match, a, b, first):
    seed, load, switch, path, saved = old_match
    switch()
    for team, source in zip("AB", [a, b]):
        seed(team=team, version=9 if source == 9 else 10, retained=source == "retained",
             summary=source is None)
    frames = pl.read_parquet(saved)
    t, who = pl.col("seconds"), pl.col("steam_id")

    def check(data, status, gate="Catwalk"):
        data.write_parquet(path)
        entry = load(first)
        assert (entry["reason"], entry["seconds"], entry["site"], entry["pace"]) == ("carrier", 10, "B", "fast")
        assert entry["route"] == gate and entry["path"] == {"group": "via:" + gate, "steps": ["via:" + gate]}
        assert entry["snapshot"]["target"] == 10 and entry["snapshot"]["status"] == status
        assert load("B" if first == "A" else "A") == load(first) == entry

    check(frames.filter(t == 0), "missing")
    check(frames.filter((t == 0.125) & (who == T[0])), "missing")
    check(frames.filter(who.is_in(CT)), "missing")
    path.unlink()
    assert load("A") == load("B") and load(first)["route"] == "Catwalk"
    check(frames.filter(t == 10), "ok")
    check(frames.filter((t != 9.875) | (who != T[0])), "ok")
    # 同一触发者的实际入口恢复后，不能继续套用旧记录中的 B 小。
    check(frames, "ok", "Apartments")


def test_version_ten_display_without_original_source_is_not_evidence(old_match):
    seed, load, switch, path, saved = old_match
    switch()
    for team in "AB":
        seed(team=team, version=10)
    frames = pl.read_parquet(saved)
    frames.filter(pl.col("seconds") == 0).write_parquet(path)
    assert load("B") == load("A") and load("B")["reason"] == "plant"
    frames.filter(pl.col("seconds") == 10).write_parquet(path)
    entry = load("A")
    assert entry["reason"] == "carrier" and entry["seconds"] == 10 and entry["snapshot"]["status"] == "ok"
    assert entry["route"] is None and entry["path"] is None
    assert load("B") == load("A") == entry


@pytest.mark.parametrize("field,value,expected", [
    ("area", "TSpawn", "plant"), ("area", None, "carrier"),
    ("has_bomb", False, "plant"), ("has_bomb", None, "carrier"),
    ("is_alive", False, "plant"), ("is_alive", None, "carrier"),
])
def test_same_tick_contradiction_or_missing_field(old_match, field, value, expected):
    seed, load, switch, path, saved = old_match
    seed()
    frame = pl.read_parquet(saved).filter((pl.col("seconds") == 10) & (pl.col("steam_id") == T[0]))
    frame.with_columns(pl.lit(value, dtype=frame.schema[field]).alias(field)).write_parquet(path)
    entry = load("A")
    assert entry["reason"] == expected
    assert entry["route"] == ("Catwalk" if expected == "carrier" else None)
    switch()
    assert load("B") == load("A") == entry


@pytest.mark.parametrize("second,reason", [(9.875, "carrier"), (10, "plant"), (10.125, "carrier")])
def test_only_same_tick_other_holder_disproves_carrier(old_match, second, reason):
    seed, load, switch, path, saved = old_match
    seed()
    frame = pl.read_parquet(saved).filter((pl.col("seconds") == second) & (pl.col("steam_id") == T[1]))
    frame.with_columns(has_bomb=pl.lit(True)).write_parquet(path)
    first = load("A")
    assert first["reason"] == reason and first["route"] == ("Catwalk" if reason == "carrier" else None)
    switch()
    assert load("B") == load("A") == first


@pytest.mark.parametrize("reason", ["carrier", "group"])
def test_original_snapshot_sample_mismatch_without_target_rejects_old_trigger(old_match, reason):
    seed, load, switch, path, saved = old_match
    seed(change={"reason": reason, "people": T[:3] if reason == "group" else [T[0]],
                 "snapshot": {"sampled": 9.875}})
    pl.read_parquet(saved).filter(pl.col("seconds") == 0).write_parquet(path)
    first = load("A")
    assert first["reason"] == "plant" and first["seconds"] == 17 and first["route"] is None
    switch()
    assert load("B") == load("A") == first
    pl.read_parquet(saved).filter(pl.col("seconds") == 10).write_parquet(path)
    assert load("B")["reason"] == "carrier" and load("A")["route"] is None


def test_new_earlier_trigger_without_entrance_does_not_inherit_gate(old_match):
    seed, load, switch, path, saved = old_match
    seed()
    frame = pl.read_parquet(saved).filter(pl.col("seconds") == 10)
    frame.with_columns(tick=pl.col("tick") - 8, seconds=pl.lit(9.875)).write_parquet(path)
    current = load("A")
    assert current["seconds"] == 9.875 and current["route"] is None and current["path"] is None
    switch()
    assert load("B") == load("A") == current


@pytest.mark.parametrize("retained,other,gate", [(False, False, "Catwalk"), (True, False, "Catwalk"),
                                                  (False, True, None)])
def test_trigger_frame_alone_requires_the_same_actor(old_match, retained, other, gate):
    seed, load, switch, path, saved = old_match
    seed(version=10 if retained else 9, retained=retained)
    frame = pl.read_parquet(saved).filter(pl.col("seconds") == 10)
    if other:
        frame = frame.filter(pl.col("steam_id") == T[0]).with_columns(steam_id=pl.lit(T[1]))
    frame.write_parquet(path)
    switch()
    first = load("B")
    assert first["seconds"] == 10 and first["people"] == [T[1] if other else T[0]]
    assert first["snapshot"]["sampled"] == 10 and first["snapshot"]["alive"]
    assert first["route"] == gate
    assert load("A") == load("B") == first


def test_different_holder_outside_site_does_not_disprove_group(old_match):
    seed, load, switch, path, saved = old_match
    seed(change={"reason": "group", "people": T[:3]})
    frame = pl.read_parquet(saved).filter((pl.col("seconds") == 10) & (pl.col("steam_id") == T[3]))
    frame.with_columns(has_bomb=pl.lit(True)).write_parquet(path)
    entry = load("A")
    assert entry["reason"] == "group" and entry["people"] == T[:3] and entry["route"] == "Catwalk"
    switch()
    assert load("B") == load("A") == entry


def test_prior_sample_for_display_does_not_become_a_conflicting_v9_snapshot(old_match):
    seed, load, switch, path, saved = old_match
    seed()
    frames = pl.read_parquet(saved)
    frames.filter((pl.col("seconds") == 9.875) & (pl.col("steam_id") == T[1])).write_parquet(path)
    entry = load("A")
    assert entry["seconds"] == 10 and entry["snapshot"]["sampled"] == 9.875
    assert entry["route"] == "Catwalk"
    switch()
    path.with_name("grenades.parquet").touch()
    assert load("B") == load("A") == entry


def test_gate_contradiction_only_rejects_gate_after_reopening(old_match):
    seed, load, switch, path, saved = old_match
    seed(change={"approaches": [{"id": T[0], "route": "Catwalk", "seconds": 9.875}]})
    switch()
    # 当前入口可独立确认，否定旧入口，但载入的携包事实与原证据相同。
    path.write_bytes(saved)
    assert load("A")["route"] == load("B")["route"] == "Apartments"
    pl.read_parquet(saved).filter(pl.col("seconds") == 0).write_parquet(path)
    again = load("B")
    assert again == load("A")
    assert again["seconds"] == 10 and again["reason"] == "carrier" and again["route"] is None


def test_exact_contradictory_gate_frame_without_trigger_does_not_erase_carrier(old_match):
    seed, load, switch, path, saved = old_match
    seed(change={"approaches": [{"id": T[0], "route": "Catwalk", "seconds": 9.875}]})
    switch()
    original = pl.read_parquet(saved)
    original.filter(pl.col("seconds") == 9.875).with_columns(area=pl.lit("TSpawn")).write_parquet(path)
    again = load("A")
    assert again["seconds"] == 10 and again["reason"] == "carrier" and again["path"] is None
    assert load("B") == again


def _move_plant(path, site, estimated, delta=0):
    # T[0] 是原携包人。与旧进点相差一 tick 的对照要用原始时刻比较。
    rounds = path.with_name("rounds.parquet")
    pl.read_parquet(rounds).with_columns(
        plant_tick=pl.col("freeze_end_tick") + 10 * 64 + delta,
        planter_steam_id=pl.lit(T[0]), bomb_site=pl.lit(site, dtype=pl.String),
        plant_estimated=pl.lit(estimated),
    ).write_parquet(rounds)


def _check_economy(client, path, site, estimated, seconds=10):
    detail = client.get(f"/api/matches/{path.parent.name}/rounds/1").json()
    assert detail["planted"] and detail["plant_seconds"] == seconds
    assert detail["bomb_site"] == site and detail["plant_estimated"] is estimated


@pytest.mark.parametrize("version", [9, 10])
@pytest.mark.parametrize("site", [None, "B"])
@pytest.mark.parametrize("reason", ["carrier", "group"])
def test_observed_entry_tied_with_estimated_plant(old_match, client, version, site, reason):
    seed, load, switch, path, saved = old_match
    switch()
    people = [T[0]] if reason == "carrier" else T[:3]
    for team in "AB":
        seed(team=team, version=version, retained=version == 10, change={"reason": reason, "people": people})
    _move_plant(path, site, estimated=True)

    def check(order, sampled):
        entry = load(order[0])
        assert load(order[1]) == load(order[0]) == entry
        assert entry["seconds"] == 10 and not entry["estimated"] and entry["pace"] == "fast"
        assert entry["snapshot"]["sampled"] == sampled
        assert entry["snapshot"]["status"] == ("missing" if sampled is None else "ok")
        if reason == "carrier":
            assert entry["reason"] == "carrier" and entry["site"] == "B"
            assert entry["route"] == "Catwalk" and entry["path"] == {"group": "via:Catwalk", "steps": ["via:Catwalk"]}
        else:
            # 人数仅印证原始时刻，触发人、包点及入口仍按下包事件本身核对。
            assert entry["reason"] == "plant" and entry["site"] == site
            assert entry["route"] is None and entry["path"] is None
        assert entry["people"] == [T[0]]
        _check_economy(client, path, site, True)

    check("AB", None)
    path.with_name("grenades.parquet").touch()
    check("BA", None)
    frame = pl.read_parquet(saved).filter(pl.col("seconds") == 10)
    if reason == "group":
        # 同刻三名 T 在 B 点，不给任何人额外添加独立的携包触发。
        carrier = frame.filter(pl.col("steam_id") == T[0])
        frame = pl.concat([frame.filter(~pl.col("steam_id").is_in(people)), *[
            carrier.with_columns(steam_id=pl.lit(sid), has_bomb=pl.lit(None, dtype=pl.Boolean)) for sid in people
        ]])
    frame.write_parquet(path)
    check("BA", 10)


@pytest.mark.parametrize("version,site,estimated,delta,winner,economic_time", [
    (9, None, False, 0, "carrier", 10),       # 同刻实测下包，包点空
    (9, "A", False, 0, "plant", 10),         # 明确异点
    (9, None, True, -1, "plant", 9.98),      # 下包早一 tick
    (9, None, True, 1, "carrier", 10.02),    # 下包晚一 tick
    (10, None, True, 0, "plant", 10),        # 无可追溯的 v9 记录
])
def test_plant_site_and_time_controls(old_match, client, version, site, estimated, delta, winner, economic_time):
    seed, load, switch, path, _ = old_match
    seed(version=version)
    _move_plant(path, site, estimated, delta)
    switch()
    entry = load("B")
    assert load("A") == load("B") == entry
    assert entry["reason"] == winner
    if winner == "carrier":
        assert entry["site"] == "B" and entry["seconds"] == 10 and not entry["estimated"]
        assert entry["route"] == "Catwalk"
    else:
        assert entry["site"] == site and entry["seconds"] == 10 + delta / 64 and entry["estimated"] is estimated
        assert entry["route"] is None and entry["path"] is None
    _check_economy(client, path, site, estimated, economic_time)


def _reopen(load, order):
    entries = [load(team) for team in order]
    assert all(entry == entries[0] for entry in entries[1:])
    return entries[0]


def _seed_v11_null(seed, team):
    # v11 页面仅展示估算下包，本局没有可核实的原记录。
    seed(team=team, version=11, retained=None,
         change={"reason": "plant", "site": None, "route": None, "estimated": True})


@pytest.mark.parametrize("empty,version", [("A", 9), ("B", 9), ("A", 10), ("B", 10), ("A", 12)])
@pytest.mark.parametrize("order", ["ABAB", "BABA"])
@pytest.mark.parametrize("reason", ["carrier", "group"])
def test_mixed_v11_null_keeps_other_side_until_positions_return(old_match, client, empty, version, order, reason):
    seed, load, switch, path, saved = old_match
    switch()
    _seed_v11_null(seed, empty)
    people = [T[0]] if reason == "carrier" else T[:3]
    seed(team="B" if empty == "A" else "A", version=version, retained=version >= 10,
         change={"reason": reason, "people": people})
    rounds = path.with_name("rounds.parquet")
    original = rounds.read_bytes()
    _move_plant(path, site=None, estimated=True)

    def check_sparse(sequence, sampled):
        entry = _reopen(load, sequence)
        assert entry["seconds"] == 10 and entry["estimated"] is False
        assert entry["snapshot"]["sampled"] == sampled
        assert entry["snapshot"]["status"] == ("missing" if sampled is None else "ok")
        if reason == "carrier":
            assert entry["reason"] == "carrier" and entry["site"] == "B"
            assert entry["route"] == "Catwalk" and entry["path"]["steps"] == ["via:Catwalk"]
        else:
            assert entry["reason"] == "plant" and entry["site"] is None
            assert entry["route"] is None and entry["path"] is None
        _check_economy(client, path, None, True)

    check_sparse(order, None)
    path.with_name("grenades.parquet").touch()
    check_sparse(order[::-1], None)
    # 完整帧里实际入口为 Apartments，缺进点前轨迹时只能依据旧记录。
    frames = pl.read_parquet(saved)
    if reason == "group":
        ticks = pl.col("seconds").is_in([9.875, 10.0])
        samples = frames.filter(ticks & (pl.col("steam_id") == T[0]))
        remaining = frames.filter(~(ticks & pl.col("steam_id").is_in(people)))
        frames = pl.concat([remaining, *[
            samples.with_columns(steam_id=pl.lit(sid), has_bomb=pl.lit(None, dtype=pl.Boolean)) for sid in people
        ]]).sort("tick")
    frames.filter(pl.col("seconds") == 10).write_parquet(path)
    check_sparse(order, 10)
    rounds.write_bytes(original)
    frames.write_parquet(path)
    actual = _reopen(load, order[::-1])
    assert (actual["reason"], actual["seconds"], actual["site"]) == (reason, 10, "B")
    assert actual["route"] == "Apartments" and actual["path"]["steps"] == ["via:Apartments"]
    _check_economy(client, path, "B", False, 17)


@pytest.mark.parametrize("order", ["ABAB", "BABA"])
def test_two_v11_nulls_have_no_recoverable_old_entry(old_match, client, order):
    seed, load, switch, path, saved = old_match
    switch()
    for team in "AB":
        _seed_v11_null(seed, team)
    _move_plant(path, site=None, estimated=True)
    first = _reopen(load, order)
    assert first["reason"] == "plant" and first["site"] is None and first["estimated"] is True
    assert first["route"] is None and first["path"] is None
    pl.read_parquet(saved).filter(pl.col("seconds") == 10).write_parquet(path)
    measured = _reopen(load, order[::-1])
    assert measured["reason"] == "carrier" and measured["site"] == "B" and measured["estimated"] is False
    assert measured["route"] is None and measured["path"] is None
    _check_economy(client, path, None, True)
    path.write_bytes(saved)
    assert _reopen(load, order)["route"] == "Apartments"


@pytest.mark.parametrize("order", ["ABAB", "BABA"])
@pytest.mark.parametrize("change", [
    {"seconds": 10.125}, {"site": "A", "route": "TRamp"}, {"route": "Apartments"},
], ids=["time", "target", "gate"])
def test_conflicting_records_stay_disputed_after_first_migration(old_match, order, change):
    seed, load, switch, path, saved = old_match
    switch()
    seed(team="A", version=9)
    seed(team="B", version=10, retained=True, change=change)
    entry = _reopen(load, order)
    if "seconds" in change or "site" in change:
        # 冲突的目标或时刻不能证明首次触发。17 秒下包是另一条独立记录。
        assert (entry["reason"], entry["seconds"], entry["site"]) == ("plant", 17, "B")
    else:
        assert (entry["reason"], entry["seconds"], entry["site"]) == ("carrier", 10, "B")
    assert entry["route"] is None and entry["path"] is None
    path.with_name("grenades.parquet").touch()
    assert _reopen(load, order[::-1]) == entry
    path.write_bytes(saved)
    actual = _reopen(load, order)
    assert (actual["reason"], actual["seconds"], actual["route"]) == ("carrier", 10, "Apartments")


@pytest.mark.parametrize("order", ["ABAB", "BABA"])
def test_opposite_targets_do_not_prove_observed_time(old_match, client, order):
    seed, load, switch, path, saved = old_match
    switch()
    seed(team="A", version=9)
    seed(team="B", version=10, retained=True, change={"site": "A", "route": "TRamp"})
    _move_plant(path, None, True)
    entry = _reopen(load, order)
    assert entry["reason"] == "plant" and entry["estimated"] and entry["seconds"] == 10
    assert entry["site"] is None and entry["route"] is None
    path.with_name("grenades.parquet").touch()
    assert _reopen(load, order[::-1]) == entry
    pl.read_parquet(saved).filter(pl.col("seconds") == 10).write_parquet(path)
    actual = _reopen(load, order)
    assert actual["reason"] == "carrier" and actual["site"] == "B" and not actual["estimated"]
    assert actual["route"] is None
    _check_economy(client, path, None, True)
