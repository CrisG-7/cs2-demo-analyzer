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

    def seed(*, version=9, number=1, change=None, summary=False, team="A", **fields):
        old = {"reason": "carrier", "site": "B", "seconds": 10, "people": [T[0]], "route": "Catwalk",
               "path": {"group": "old"}, "pace": "slow", **(change or {})}
        row = {"round": number, "entry": old}
        evidence = {} if summary else {"1": row}
        previous = {"evidence": evidence, "radar": {"routes": [{"id": "Catwalk", "site": "B"}]},
                    "labels": {"via:Catwalk": {"zh": "旧名", "en": "old"}}, **fields}
        db.run("""UPDATE analyses SET report_json=:base,advanced_json=:advanced
                  WHERE focus_team_id=(SELECT id FROM match_teams WHERE team_key=:team)""",
               base=json.dumps({"version": version}), advanced=json.dumps(previous), team=team)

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
