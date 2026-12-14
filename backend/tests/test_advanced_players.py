"""SPEC-004 D01–D04、D06、D08 和选手卡并列。仅读取公开报告结果。"""

import json

import polars as pl
import pytest
from match_factory import A_PLAYERS, B_PLAYERS, RoundSpec, TICK_RATE, make_match

from analysis.advanced import build_advanced

A1, A2, A3, A4, A5 = (sid for sid, _ in A_PLAYERS)
B1, B2, B3, B4, B5 = (sid for sid, _ in B_PLAYERS)
SUB = "76561198000000031"
SITE = {"A": (-550, -2100, -160), "B": (-2090, 277, -160)}
SPAWN = {"A": (-1720, -1897, -250), "B": (1215, -162, -165)}


def sample(
    path, n, *, legacy=False, duplicate=False, substitute=False, ends=None,
    snipers=(), unrecorded=(), kills=(), throws=(), setups=None,
):
    """用旧版基础明细的字段类型生成可逐人、逐回合核实的比赛。"""
    ends, setups = ends or {}, setups or {}
    make_match(path, [RoundSpec() for _ in range(n)], map_name="de_mirage")
    meta = json.loads((path / "meta.json").read_text())
    if not legacy:
        meta["map_version"] = {"build_num": 10955}
    if duplicate:
        meta["players"][1]["name"] = meta["players"][0]["name"]
    if substitute:
        meta["players"].append({"steam_id": SUB, "name": "A6", "team": "A"})
    (path / "meta.json").write_text(json.dumps(meta))
    team = {p["steam_id"]: p["team"] for p in meta["players"]}

    def table(name):
        return pl.read_parquet(path / f"{name}.parquet")

    def write(name, values, extra=None):
        pl.DataFrame(values, schema={**table(name).schema, **(extra or {})}).write_parquet(path / f"{name}.parquet")

    rounds = table("rounds").to_dicts()
    starts = {r["round_num"]: r["freeze_end_tick"] for r in rounds}

    def tick(rn, sec):
        return starts[rn] + round(sec * TICK_RATE)

    for r in rounds:
        rn = r["round_num"]
        r["end_tick"] = tick(rn, ends.get(rn, 100))
    write("rounds", rounds)
    openings = set()
    deaths = {}
    events = []
    for rn, sec, attacker, victim in kills:
        enemy = team[attacker] != team[victim]
        events.append({
            "round_num": rn, "tick": tick(rn, sec), "attacker_steam_id": attacker, "victim_steam_id": victim,
            "is_first_kill": enemy and rn not in openings, "victim_area": "Middle", "weapon": "ak47",
            "headshot": False, "victim_x": -710, "victim_y": -930, "victim_z": -177,
        })
        if enemy:
            openings.add(rn)
        deaths[rn, victim] = sec
    write("kills", events, None if legacy else {f"victim_{k}": pl.Float32 for k in "xyz"})
    write("grenades", [
        {"round_num": rn, "throw_tick": tick(rn, sec), "thrower_steam_id": sid, "type": kind}
        for rn, sec, sid, kind in throws
    ])

    gear, pos = [], []
    for rn in starts:
        for sid in team:
            if substitute and ((rn == 1 and sid == SUB) or (rn > 1 and sid == A5)):
                continue
            death = deaths.get((rn, sid), 101)
            end = ends.get(rn, 100)
            status = "recorded"
            if death <= 10:
                status = "dead"
            elif end < 10:
                status = "ended"
            elif (rn, sid) in unrecorded:
                status = "missing"
            holds = (rn, sid) in snipers
            gear.append({
                "round_num": rn, "tick": tick(rn, 10), "steam_id": sid, "status": status,
                "primary_weapon": "awp" if holds else None,
                "sniper": holds if status == "recorded" else None,
            })
            for sec in (0, 20):
                if sec > end:
                    continue
                site = setups.get((rn, sid), "A")
                x, y, z = SPAWN[team[sid]] if sec == 0 else SITE[site]
                area = "CTSpawn" if team[sid] == "A" else "TSpawn"
                if sec == 20:
                    area = "Bombsite" + site if team[sid] == "A" else "TSpawn"
                pos.append({
                    "tick": tick(rn, sec), "round_num": rn, "seconds": sec, "steam_id": sid,
                    "x": x, "y": y, "z": z, "area": area,
                    "is_alive": death > sec, "has_bomb": False,
                })
    write("positions", pos)
    if not legacy:
        pl.DataFrame(gear).write_parquet(path / "equipment.parquet")
    return path


def read(path, team="A"):
    cards, analysis = build_advanced(path, team)
    return {p["id"]: p for p in cards}, analysis


@pytest.mark.parametrize("n", [4, 6, 7])
def test_both_sides_keep_observed_rounds_separate_from_dead_ended_and_missing(tmp_path, n):
    """D01、D08。两名队员并列，只有真实缺失暂停持狙排名。"""
    game = sample(
        tmp_path, n, ends={6: 9}, kills=[(5, 8, B3, A1)] if n >= 5 else [],
        snipers={(1, A1), (2, A1), (1, A2), (4, A2), (3, B1), (4, B1)}, unrecorded={(7, A1)},
    )
    cards, report = read(game)
    h = report["habits"][A1]
    assert (cards[A1]["sniper"], cards[A1]["observed"]) == (2, 4)
    assert h["sniper"] == [1, 2]
    assert h["equipment_dead"] == ([5] if n >= 5 else [])
    assert h["equipment_ended"] == ([6] if n >= 6 else [])
    assert h["equipment_missing"] == ([7] if n == 7 else [])
    assert {sid for sid, p in cards.items() if p["role"] == "sniper"} == (set() if n == 7 else {A1, A2})
    assert [report["evidence"][rn]["players"][A1]["equipment"] for rn in range(1, n + 1)] == [
        "sniper", "sniper", "other", "other", "dead", "ended", "missing",
    ][:n]
    b, other = read(game, "B")
    assert b[B1]["role"] == "sniper"
    assert other["habits"][B1]["sniper"] == [3, 4]
    assert b[B1]["observed"] == n - (n >= 6)


def test_only_first_enemy_pair_counts_and_duplicate_names_remain_distinct(tmp_path):
    """D02。无对敌击杀不记双方首战，持狙和首战同时第一时优先持狙。"""
    game = sample(tmp_path, 3, duplicate=True, snipers={(1, A1)}, kills=[
        (1, 11, A3, A3), (1, 12, A4, A5), (1, 13, A1, B1), (1, 14, B2, A2),
        (2, 11, A2, A2), (2, 12, B2, B3), (3, 13, B1, A2),
    ])
    cards, report = read(game)
    assert len(cards) == 5
    assert cards[A1]["name"] != cards[A2]["name"]
    assert cards[A1]["role"] == "sniper" and cards[A2]["role"] == "opener"
    assert report["habits"][A1]["kills"] == [1] and report["habits"][A2]["deaths"] == [3]
    assert sum(c["openers"] for c in cards.values()) == 2
    assert report["evidence"][1]["opening"] == {"killer": A1, "victim": B1}
    assert report["evidence"][2]["opening"] is None
    opponents, _ = read(game, "B")
    assert (opponents[B1]["openers"], opponents[B1]["deaths"], opponents[B1]["kills"]) == (2, 1, 1)


def test_utility_deduplicates_rounds_but_preserves_throw_counts_and_ties(tmp_path):
    """D03。第 20 秒后仍可投掷，回合开始前及结束后不计。"""
    cards, report = read(sample(tmp_path, 3, throws=[
        (1, 10, A1, "flashbang"), (1, 40, A1, "flashbang"), (1, 48, A1, "smoke"),
        (2, 65, A1, "smoke"), (3, 34, A1, "flashbang"), (3, 44, A1, "molotov"),
        (3, -1, A1, "he"), (3, 101, A1, "he"),
    ]))
    assert report["habits"][A1]["utility"] == {"smoke": [1, 2], "flash": [1, 3], "he": [], "fire": [3]}
    assert cards[A1]["utility"] == ["smoke", "flash"]
    assert (cards[A1]["used"], cards[A1]["recorded"]) == (2, dict.fromkeys(("smoke", "flash", "fire", "he"), 3))
    assert report["evidence"][1]["players"][A1]["utility"]["flash"] == 2
    assert cards[A2]["utility"] == [] and cards[A2]["used"] == 0
    assert all(c["role"] == "other" and c["sniper"] == c["openers"] == 0 for c in cards.values())


def test_defensive_samples_and_setup_share_the_same_death(tmp_path):
    """D04。提前结束与阵亡分开，常守分母只计可判定存活回合。"""
    cards, report = read(sample(
        tmp_path, 6, ends={6: 18}, kills=[(5, 17, B1, A1)],
        setups={(4, A1): "B"},
    ))
    h = report["habits"][A1]
    assert h["ct"] == [1, 2, 3, 4, 5, 6] and h["alive"] == [1, 2, 3, 4]
    assert h["dead"] == [5] and h["ended"] == [6] and not h["missing"]
    assert cards[A1]["zones"] == ["BombsiteA"]
    assert (cards[A1]["held"], cards[A1]["located"]) == (3, 4)
    snap = report["evidence"][5]["setup"]["CT"]
    assert snap["dead"][0]["xyz"] == [-710, -930, -177]
    assert A1 not in {p["id"] for p in snap["alive"]}
    assert report["evidence"][6]["setup"]["CT"]["status"] == "ended"


def test_tied_defensive_zones_and_substitute_only_count_present_rounds(tmp_path):
    cards, report = read(sample(tmp_path, 4, substitute=True, setups={(3, A1): "B", (4, A1): "B"}))
    assert cards[A1]["zones"] == ["BombsiteA", "BombsiteB"]
    assert (cards[A1]["held"], cards[A1]["located"]) == (2, 4)
    assert report["habits"][A5]["rounds"] == [1]
    assert report["habits"][SUB]["rounds"] == [2, 3, 4]
    assert [cards[sid]["observed"] for sid in [A5, SUB]] == [1, 3]
    assert not report["habits"][SUB]["equipment_missing"]


def test_legacy_without_equipment_keeps_all_recoverable_evidence(tmp_path):
    """D06。旧明细缺失装备与精确坐标，不影响可恢复项。"""
    game = sample(tmp_path, 2, legacy=True, kills=[(1, 17, A1, B1)], throws=[(1, 50, A1, "he")])
    cards, report = read(game)
    assert report["legacy"] and all(c["role"] != "sniper" and c["sniper"] is None for c in cards.values())
    assert report["habits"][A1]["equipment_missing"] == [1, 2]
    assert report["habits"][A1]["utility"]["he"] == [1] and cards[A1]["kills"] == 1
    assert cards[A1]["located"] == 2
    first = report["evidence"][1]
    assert first["players"][A1]["equipment"] == "missing"
    assert first["setup"]["T"]["dead"][0]["xyz"] is None
    assert read(game) == (cards, report)


def test_tied_openers_and_no_observable_equipment(tmp_path):
    cards, report = read(sample(tmp_path, 2, ends={1: 9, 2: 9}, kills=[(1, 5, A1, B1), (2, 6, B2, A2)]))
    assert [p["id"] for p in cards.values() if p["role"] == "opener"] == [A1, A2]
    assert all(p["observed"] == 0 and p["located"] == 0 for p in cards.values())
    assert report["habits"][A2]["equipment_ended"] == [1]
    assert report["habits"][A2]["equipment_dead"] == [2]


def test_legacy_uncertainty_stays_local_and_a_second_track_only_changes_the_lower_bound(tmp_path):
    sample(tmp_path, 3, legacy=True, kills=[(1, 33, B1, A1), (2, 33, B1, A1)], throws=[
        (1, 33, A1, "flashbang"), (1, 20, A1, "he"), (1, 33, A2, "flashbang"),
        (2, 10, A1, "flashbang"), (2, 33, A1, "flashbang"),
    ])
    cards, data = read(tmp_path)
    first = data["evidence"][1]["players"]
    assert first[A1]["utility"] == {"flash": None, "smoke": 0, "fire": 0, "he": 1}
    assert first[A2]["utility"]["flash"] == 1 and not first[A1]["utility_at_least"]
    second = data["evidence"][2]["players"][A1]
    assert second["utility"]["flash"] == 1 and second["utility_at_least"] == ["flash"]
    assert cards[A1]["recorded"] == {"flash": 2, "smoke": 3, "fire": 3, "he": 3}
    assert cards[A1]["utility"] == ["flash", "he"]
    assert data["habits"][A1]["utility"]["flash"] == [2]
    assert data["habits"][A1]["utility_missing"]["flash"] == [1]
    assert read(tmp_path, "B")[1]["evidence"] == data["evidence"]
    assert read(tmp_path) == (cards, data)


def test_ended_and_missing_are_separate_for_each_substitute(tmp_path):
    sample(tmp_path, 2, substitute=True, ends={1: 9}, kills=[(1, 6, B1, A2)])
    path = tmp_path / "positions.parquet"
    pl.read_parquet(path).filter(pl.col("seconds") == 0).write_parquet(path)
    cards, data = read(tmp_path)
    h = data["habits"]
    assert h[A1]["ended"] == [1] and h[A1]["missing"] == [2]
    assert h[A2]["dead"] == [1] and not h[A2]["ended"]
    assert h[A5]["ended"] == [1] and not h[A5]["missing"]
    assert h[SUB]["missing"] == [2] and not h[SUB]["ended"]
    assert all(not c["located"] for c in cards.values())


def test_unique_names_survive_existing_suffixes_across_views(tmp_path):
    from analysis.report import round_detail

    sample(tmp_path, 3, duplicate=True, kills=[(2, 19, B1, A1), (3, 25, A3, B1)])
    path = tmp_path / "meta.json"
    meta = json.loads(path.read_text())
    meta["players"][2]["name"] = "A1 · #1"
    meta["players"][3]["name"] = "a1 · #2"
    path.write_text(json.dumps(meta))
    cards, data = read(tmp_path)
    names = data["names"]
    assert len({n.casefold() for n in names.values()}) == len(names)
    assert names[A3] == "A1 · #1" and names[A4] == "a1 · #2"
    assert all(card["name"] == names[sid] for sid, card in cards.items())
    assert read(tmp_path, "B")[1]["names"] == names
    assert round_detail(tmp_path, 2)["kills"][0]["victim"]["name"] == names[A1]
    assert round_detail(tmp_path, 3)["kills"][0]["attacker"]["name"] == names[A3]
