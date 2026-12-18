"""用真实 demo 测命令 1 和命令 2（SPEC-002 A1 至 A7、B1 至 B6、C1、C2）。

用环境变量 CS2_DEMO_DIR 指定 demo 文件夹，没有指定时整个文件跳过：
    CS2_DEMO_DIR=<项目根目录>/demo uv run pytest tests/test_demo_parsing.py
demo 只读；所有输出写在 pytest 的临时目录里。
"""

from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
from pathlib import Path

import polars as pl
import pytest

DEMO_DIR = os.environ.get("CS2_DEMO_DIR")
pytestmark = pytest.mark.skipif(not DEMO_DIR, reason="没有设置 CS2_DEMO_DIR，跳过需要真实 demo 的测试")

BACKEND = Path(__file__).resolve().parents[1]

SCHEMA = {
    "rounds": {
        "round_num": pl.Int32, "start_tick": pl.Int32, "freeze_end_tick": pl.Int32, "end_tick": pl.Int32,
        "winner": pl.String, "win_reason": pl.String, "bomb_site": pl.String, "plant_tick": pl.Int32,
        "planter_steam_id": pl.String, "plant_estimated": pl.Boolean, "score_a": pl.Int32, "score_b": pl.Int32,
    },
    "team_rounds": {
        "round_num": pl.Int32, "team": pl.String, "side": pl.String, "player_count": pl.Int32,
        "equipment_value": pl.Int32, "money": pl.Int32, "cash_before": pl.Int32, "buy_type": pl.String,
    },
    "kills": {
        "tick": pl.Int32, "round_num": pl.Int32, "attacker_steam_id": pl.String, "victim_steam_id": pl.String,
        "weapon": pl.String, "seq": pl.UInt32, "source_order": pl.UInt32,
        "assister_steam_id": pl.String, "assist_recorded": pl.Boolean,
        "headshot": pl.Boolean, "thrusmoke": pl.Boolean, "airborne": pl.Boolean, "attackerblind": pl.Boolean,
        "noscope": pl.Boolean, "penetrated": pl.Boolean, "attacker_area": pl.String, "victim_area": pl.String,
        "attacker_x": pl.Float32, "attacker_y": pl.Float32, "attacker_z": pl.Float32,
        "victim_x": pl.Float32, "victim_y": pl.Float32, "victim_z": pl.Float32, "is_first_kill": pl.Boolean,
    },
    "equipment": {
        "round_num": pl.Int32, "steam_id": pl.String, "tick": pl.Int32, "status": pl.String,
        "primary_weapon": pl.String, "sniper": pl.Boolean,
    },
    "utility": {
        "round_num": pl.Int32, "steam_id": pl.String, "type": pl.String,
        "ticks": pl.List(pl.Int32), "complete": pl.Boolean,
    },
    "grenades": {
        "round_num": pl.Int32, "thrower_steam_id": pl.String, "type": pl.String, "throw_tick": pl.Int32,
        "throw_x": pl.Float32, "throw_y": pl.Float32, "throw_z": pl.Float32, "land_tick": pl.Int32,
        "land_x": pl.Float32, "land_y": pl.Float32, "land_z": pl.Float32, "land_area": pl.String,
    },
    "positions": {
        "tick": pl.Int32, "round_num": pl.Int32, "seconds": pl.Float32, "steam_id": pl.String,
        "x": pl.Float32, "y": pl.Float32, "z": pl.Float32, "area": pl.String, "is_alive": pl.Boolean,
        "has_bomb": pl.Boolean, "bomb_zone": pl.String,
    },
}


def _stat(paths):
    return {p.name: (p.stat().st_size, p.stat().st_mtime_ns) for p in paths}


@pytest.fixture(scope="module")
def demos() -> list[Path]:
    files = sorted(p for p in Path(DEMO_DIR).iterdir() if p.is_file() and p.suffix.lower() == ".dem")
    assert files, f"{DEMO_DIR} 里没有 .dem 文件"
    return files


@pytest.fixture(scope="module")
def before(demos):
    return _stat(demos)


@pytest.fixture(scope="module")
def measured(tmp_path_factory, demos, before):
    from analysis.measure import measure_folder

    out = tmp_path_factory.mktemp("results")
    results, report = measure_folder(DEMO_DIR, out, progress=lambda s: None)
    return out, results, report


@pytest.fixture(scope="module")
def matches(measured):
    out, results, _ = measured
    loaded = {}
    for r in results:
        d = out / "matches" / Path(r.file).stem
        loaded[r.file] = {name: pl.read_parquet(d / f"{name}.parquet") for name in SCHEMA}
        loaded[r.file]["meta"] = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    return loaded


# ---- B1、A1 ----


def test_every_demo_has_a_result(measured, demos):
    out, results, report = measured
    assert [r.file for r in results] == [d.name for d in demos]
    assert all(r.ok for r in results), [(r.file, r.error) for r in results if not r.ok]
    for r in results:
        d = out / "matches" / Path(r.file).stem
        assert sorted(p.name for p in d.iterdir()) == sorted([f"{n}.parquet" for n in [*SCHEMA, "replay_frames", "replay_events", "throws", "flights"]] + ["meta.json"])
        assert (out / "核对表" / f"{Path(r.file).stem}.md").is_file()


def test_files_follow_the_schema(matches):
    for name, tables in matches.items():
        for table, schema in SCHEMA.items():
            assert dict(tables[table].schema) == schema, (name, table)
        meta = tables["meta"]
        # A8：meta.json 只写数据库文档列出的内容
        assert set(meta) == {"map", "map_version", "parser", "kill_fields", "sample_rate_hz", "tick_rate", "teams", "players", "replay"}, name
        assert "build_num" in meta["map_version"], name
        assert meta["map"].startswith("de_") and meta["parser"].startswith("awpy ") and meta["sample_rate_hz"] == 8
        assert meta["tick_rate"] > 0
        assert [t["team"] for t in meta["teams"]] == ["A", "B"]
        assert all(set(t) == {"team", "name", "final_score"} for t in meta["teams"])
        assert all(t["name"] is None or (t["name"] and t["name"] == t["name"].strip()) for t in meta["teams"])
        assert all(set(p) == {"steam_id", "name", "team"} for p in meta["players"])
        assert all(p["name"] == p["name"].strip() and p["team"] in ("A", "B") for p in meta["players"])


def test_values_follow_the_schema(matches):
    for name, t in matches.items():
        r = t["rounds"]
        assert set(r["winner"].drop_nulls().unique()) <= {"A", "B"}, name
        assert set(r["bomb_site"].drop_nulls().unique()) <= {"A", "B"}, name
        assert (r["plant_tick"].is_null() == r["bomb_site"].is_null()).all(), name
        tr = t["team_rounds"]
        assert set(tr["team"].unique()) == {"A", "B"} and set(tr["side"].unique()) == {"CT", "T"}, name
        assert set(tr["buy_type"].unique()) <= {"pistol", "eco", "half", "force", "full"}, name
        # C7：在场人数、剩余金钱和购买类型一致
        assert tr["player_count"].min() >= 1 and tr["player_count"].max() <= 5, name
        assert tr["money"].min() >= 0 and tr["equipment_value"].min() >= 0, name
        from analysis import rules

        winner_of = dict(r.select("round_num", "winner").iter_rows())
        for row in tr.iter_rows(named=True):
            won = rules.won_previous_pistol(row["round_num"], row["team"], winner_of)
            expect = rules.classify_buy(row["round_num"], row["equipment_value"], row["money"], row["player_count"], won)
            assert row["buy_type"] == expect, (name, row)
        pos = t["positions"]
        assert set(pos["bomb_zone"].drop_nulls().unique()) == {"A", "B"}, name
        # 同一时刻最多一人带着 C4，而且是 T
        carriers = pos.filter("has_bomb")
        assert carriers.group_by("tick").len()["len"].max() == 1, name
        team = {p["steam_id"]: p["team"] for p in t["meta"]["players"]}
        t_team = dict(tr.filter(pl.col("side") == "T").select("round_num", "team").iter_rows())
        assert all(team[sid] == t_team[rn] for rn, sid in carriers.select("round_num", "steam_id").unique().iter_rows()), name
        # A8：道具落点区域全部留空
        assert t["grenades"].height > 0 and t["grenades"]["land_area"].null_count() == t["grenades"].height, name


def test_both_teams_have_exact_ten_second_equipment(matches):
    for name, t in matches.items():
        gear = t["equipment"]
        rounds = t["rounds"]
        lineup = t["positions"].filter(pl.col("seconds") == 0).select("round_num", "steam_id")
        assert gear.height == lineup.height == t["team_rounds"]["player_count"].sum(), name
        assert gear.select("round_num", "steam_id").sort("round_num", "steam_id").equals(lineup.sort("round_num", "steam_id")), name
        assert gear.unique(["round_num", "steam_id"]).height == gear.height
        observed = gear.join(rounds, on="round_num")
        assert (observed["tick"] - observed["freeze_end_tick"] == round(t["meta"]["tick_rate"] * 10)).all()
        assert set(gear["status"]) <= {"dead", "recorded", "ended", "missing"}
        assert (gear["sniper"].is_not_null() == (gear["status"] == "recorded")).all()
        assert observed.filter(pl.col("status") == "recorded", pl.col("tick") > pl.col("end_tick")).is_empty()
        assert rounds.filter(pl.col("plant_tick").is_null(), pl.col("planter_steam_id").is_not_null()).is_empty()
        assert t["kills"].select("victim_x", "victim_y", "victim_z").drop_nulls().height > 0


# ---- A2、A3 ----


def test_round_count_equals_final_score(matches):
    for name, t in matches.items():
        rounds, meta = t["rounds"], t["meta"]
        final = {x["team"]: x["final_score"] for x in meta["teams"]}
        assert rounds["round_num"].to_list() == list(range(1, rounds.height + 1)), name
        last = rounds.row(-1, named=True)
        assert (last["score_a"], last["score_b"]) == (final["A"], final["B"]), name
        if rounds["winner"].null_count() == 0:
            assert rounds.height == final["A"] + final["B"], name
        else:
            assert any("没有胜方" in w for w in meta["warnings"]), name


def test_team_a_starts_on_ct_and_keeps_its_label(matches):
    for name, t in matches.items():
        a = t["team_rounds"].filter(pl.col("team") == "A").sort("round_num")
        sides = a["side"].to_list()
        assert sides[0] == "CT", name
        if len(sides) >= 13:
            assert set(sides[:12]) == {"CT"} and sides[12] == "T", name
        assert t["team_rounds"].height == 2 * t["rounds"].height
        players = t["meta"]["players"]
        assert len({p["steam_id"] for p in players}) == len(players)
        assert {p["team"] for p in players} == {"A", "B"}


# ---- A4 ----


def test_positions_sample_every_eighth_of_a_second_from_freeze_end(matches):
    for name, t in matches.items():
        pos, rounds, meta = t["positions"], t["rounds"], t["meta"]
        roster = {p["steam_id"] for p in meta["players"]}
        assert set(pos["steam_id"].unique().to_list()) <= roster, name
        per_tick = pos.group_by("tick").len()["len"]
        assert per_tick.max() <= 10 and per_tick.median() == 10, name
        step = round(meta["tick_rate"] / 8)
        firsts = pos.group_by("round_num").agg(pl.col("tick").min(), pl.col("seconds").min()).join(rounds, on="round_num")
        assert (firsts["tick"] == firsts["freeze_end_tick"]).all(), name
        assert (firsts["seconds"] == 0).all(), name
        gaps = pos.select("round_num", "tick").unique().sort("tick").with_columns(pl.col("tick").diff().over("round_num").alias("gap"))
        assert set(gaps["gap"].drop_nulls().unique().to_list()) == {step}, name
        assert pos.filter(~pl.col("is_alive")).height > 0, name  # 死亡的选手也在，只是标为不存活


# ---- A5 ----


def test_first_kill_is_the_earliest_kill_of_an_opponent(matches):
    for name, t in matches.items():
        team = {p["steam_id"]: p["team"] for p in t["meta"]["players"]}
        kills = t["kills"].with_columns(
            pl.col("attacker_steam_id").replace_strict(team, default=None).alias("att_team"),
            pl.col("victim_steam_id").replace_strict(team, default=None).alias("vic_team"),
        ).with_columns(
            (pl.col("att_team").is_not_null() & pl.col("vic_team").is_not_null() & (pl.col("att_team") != pl.col("vic_team"))).alias("enemy")
        )
        per_round = kills.group_by("round_num").agg(
            pl.col("is_first_kill").sum().alias("firsts"),
            pl.col("enemy").any().alias("has_enemy"),
            pl.col("tick").filter(pl.col("enemy")).min().alias("first_enemy_tick"),
            pl.col("tick").filter(pl.col("is_first_kill")).first().alias("first_tick"),
        )
        # A5：有击杀对手的回合恰好一次首杀，而且是最早的那次；没有的回合没有首杀
        assert (per_round["firsts"] == per_round["has_enemy"].cast(pl.UInt32)).all(), name
        with_enemy = per_round.filter("has_enemy")
        assert (with_enemy["first_tick"] == with_enemy["first_enemy_tick"]).all(), name
        assert kills.filter(pl.col("is_first_kill") & ~pl.col("enemy")).height == 0, name


# ---- B2、B3、B4、B6、E1 ----


def test_report_has_everything_the_spec_lists(measured):
    _, results, report = measured
    text = report.read_text(encoding="utf-8")
    for item in ["运行日期", "本机型号", "CPU", "内存", "线程数", "awpy 版本", "## 每场结果", "## 汇总", "## 建议", "单文件上限", "抽样频率"]:
        assert item in text, item
    header = "| 文件名 | 文件大小 | 地图 | tick 频率 | 比赛时长 | 回合数 | 比分 | 只读名单耗时 | 完整解析耗时 | 内存峰值 | 明细文件大小 | 是否达标 | 成功或失败原因 |"
    assert header in text
    for r in results:
        assert f"| {r.file} |" in text
    assert "AWPY_TICK_SEGMENTS=2" in text and "POLARS_MAX_THREADS=2" in text


def test_parsing_uses_at_most_two_threads(measured):
    _, results, _ = measured
    for r in results:
        p = r.parse.payload
        assert p["cpu_seconds"] / p["seconds"] <= 2.0, (r.file, p["cpu_seconds"], p["seconds"])


def test_each_demo_runs_in_its_own_process(measured):
    _, results, _ = measured
    pids = [r.parse.payload["pid"] for r in results]
    assert len(set(pids)) == len(pids) and os.getpid() not in pids
    assert all(r.memory_mb and r.memory_mb > 0 for r in results)


def test_pass_mark_follows_the_limits(measured):
    from analysis.measure import MAX_MEMORY_MB, MAX_PARSE_SECONDS

    _, results, _ = measured
    for r in results:
        assert r.passed == (r.memory_mb <= MAX_MEMORY_MB and r.parse_seconds <= MAX_PARSE_SECONDS)


# ---- C1、C2 ----


def test_checklists_mark_pistol_rounds(measured, matches):
    out, results, _ = measured
    for r in results:
        text = (out / "核对表" / f"{Path(r.file).stem}.md").read_text(encoding="utf-8")
        assert "A = 第一回合打 CT 的一方" in text
        rows = [line for line in text.splitlines() if line.startswith("| ") and line[2].isdigit()]
        assert len(rows) == matches[r.file]["rounds"].height
        for line in rows:
            cells = [c.strip() for c in line.split("|")[1:-1]]
            assert len(cells) == 15, line
            pistol = int(cells[0]) in (1, 13)
            assert (cells[7] == "手枪局") == pistol and (cells[11] == "手枪局") == pistol, line
            assert cells[6] != "—" and cells[10] != "—", line  # 长枪数 / 护甲数都有


def test_mirage_round_9_rush_b_is_fast(measured, matches):
    """负责人确认：12.5_mirage 第 9 回合的 rush B 是标准的快攻（SPEC-002 补充细节第 5 条）。"""
    from analysis.checklist import load_match, round_table

    out, _, _ = measured
    if "12.5_mirage.dem" not in matches:
        pytest.skip("demo 文件夹里没有 12.5_mirage.dem")
    row = round_table(load_match(out / "matches" / "12.5_mirage")).filter(pl.col("round_num") == 9).row(0, named=True)
    # 开始下包在 20.8 秒；带 C4 的 T 进入 B 点区域更早
    assert row["t_tempo"] == "fast" and row["t_entry_seconds"] <= 20.9
    assert row["bomb_site"] == "B"


def test_pistol_winners_are_full_in_the_next_round(matches):
    """C4：第 2、14 回合赢下手枪局的一方判为全起，例如 12.7_cache 第 14 回合的 A 队（人均 $3,470）。"""
    for name, t in matches.items():
        winner_of = dict(t["rounds"].select("round_num", "winner").iter_rows())
        for rn in (2, 14):
            if winner_of.get(rn - 1) and rn in winner_of:
                row = t["team_rounds"].filter((pl.col("round_num") == rn) & (pl.col("team") == winner_of[rn - 1])).row(0, named=True)
                assert row["buy_type"] == "full", (name, rn)
    if "12.7_cache.dem" in matches:
        tr = matches["12.7_cache.dem"]["team_rounds"]
        a14 = tr.filter((pl.col("round_num") == 14) & (pl.col("team") == "A")).row(0, named=True)
        assert matches["12.7_cache.dem"]["rounds"].filter(pl.col("round_num") == 13)["winner"][0] == "A"
        assert a14["buy_type"] == "full" and a14["equipment_value"] / a14["player_count"] < 3_500


def test_after_buy_values_are_at_least_freeze_end_values(matches):
    """C7：装备价值按买完以后计，不会低于冻结时间结束时 awpy 算的装备价值；长枪数、护甲数不进明细。"""
    from awpy import Demo

    if "12.5_mirage.dem" not in matches:
        pytest.skip("demo 文件夹里没有 12.5_mirage.dem")
    t = matches["12.5_mirage.dem"]
    economy = Demo(Path(DEMO_DIR) / "12.5_mirage.dem").round_economy.select(
        "round_num", pl.col("side").replace_strict({"counter-terrorist": "CT", "terrorist": "T"}).alias("side"),
        pl.col("equipment_value").alias("freeze_end_value"),
    )
    joined = t["team_rounds"].join(economy, on=["round_num", "side"])
    assert joined.height == t["team_rounds"].height
    assert (joined["equipment_value"] >= joined["freeze_end_value"]).all()
    assert (joined["equipment_value"] > joined["freeze_end_value"]).any()  # 有人在冻结结束后还买了东西
    for table in ("team_rounds", "positions"):
        assert not {"long_guns", "armor", "rifle_count", "armor_count"} & set(t[table].columns)


# ---- B5 ----


def test_broken_file_does_not_stop_the_batch(tmp_path, demos):
    from analysis.measure import measure_folder

    folder = tmp_path / "mixed"
    folder.mkdir()
    smallest = min(demos, key=lambda p: p.stat().st_size)
    (folder / smallest.name).symlink_to(smallest)
    (folder / "aaa_broken.dem").write_bytes(b"PBDEMS2\x00" + b"\x00garbage" * 100)
    results, report = measure_folder(folder, tmp_path / "out", progress=lambda s: None)
    by_name = {r.file: r for r in results}
    assert not by_name["aaa_broken.dem"].ok and "文件损坏" in by_name["aaa_broken.dem"].error
    assert by_name[smallest.name].ok
    assert "失败：文件损坏" in report.read_text(encoding="utf-8")


# ---- 命令 1、不联网 ----


def test_command_one_prints_summary(tmp_path, demos):
    smallest = min(demos, key=lambda p: p.stat().st_size)
    out = tmp_path / "matches" / smallest.stem
    proc = subprocess.run([sys.executable, "-m", "analysis.parse", str(smallest), str(out)], cwd=BACKEND, capture_output=True, text=True, timeout=600)
    assert proc.returncode == 0, proc.stderr
    for label in ("地图：", "回合数：", "比分：", "耗时：", "输出位置："):
        assert label in proc.stdout
    assert (out / "meta.json").is_file()


def test_parsing_does_not_touch_the_network(tmp_path, demos, monkeypatch):
    from analysis.demo_parser import parse_demo

    def blocked(*args, **kwargs):
        raise AssertionError("解析时不应访问网络")

    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    smallest = min(demos, key=lambda p: p.stat().st_size)
    result = parse_demo(smallest, tmp_path / "m")
    assert result.rounds > 0


# ---- A7：放在最后，检查前面所有测试都没改动 demo ----


def test_zz_demos_are_untouched(before, demos, measured):
    assert _stat(demos) == before
    now = sorted(p.name for p in Path(DEMO_DIR).iterdir() if p.is_file() and p.suffix.lower() == ".dem")
    assert now == sorted(before)


# D03 / D06。按原始事件时刻定位匿名样本，在同一轮批量解析中对照新旧表。
@pytest.mark.parametrize("match,team,rn,kind,track,actions,count,used,total", [
    ("12.5_inferno", "A", 6, "flash", 20284, [], 0, 2, 17),
    ("11.28_anubis", "B", 7, "smoke", 56211, [], 0, 14, 22),
    ("11.28_cache", "B", 23, "flash", 187616, [], 0, 11, 30),
    ("12.10_dust2", "B", 12, "flash", 70139, [70015], 1, 14, 22),
    ("12.5_mirage", "B", 6, "he", 24467, [24467], 1, 7, 21),
])
def test_real_throws_and_ambiguous_legacy_tracks(
    measured, tmp_path, match, team, rn, kind, track, actions, count, used, total,
):
    import shutil

    from analysis.advanced import build_advanced

    source = measured[0] / "matches" / match
    if not source.exists():
        pytest.skip("当前样本集未提供这场比赛")
    who = pl.read_parquet(source / "kills.parquet").filter(
        pl.col("round_num") == rn, pl.col("tick") == track,
    )["victim_steam_id"].item()
    tracks = pl.read_parquet(source / "grenades.parquet")
    assert tracks.filter(pl.col("thrower_steam_id") == who, pl.col("throw_tick") == track).height == 1
    record = pl.read_parquet(source / "utility.parquet").filter(
        pl.col("round_num") == rn, pl.col("steam_id") == who, pl.col("type") == kind,
    ).row(0, named=True)
    assert record["complete"] and record["ticks"] == actions

    legacy = tmp_path / "old"
    shutil.copytree(source, legacy, ignore=shutil.ignore_patterns("utility.parquet", "equipment.parquet"))
    for directory in (source, legacy):
        old = directory == legacy
        cards, report = build_advanced(directory, team)
        card = next(p for p in cards if p["id"] == who)
        habit = report["habits"][who]
        player = report["evidence"][rn]["players"][who]
        # 只有 Dust2 的另一条轨迹在阵亡前已出现，旧表仍能确认用过一次。
        missing = old and match != "12.10_dust2"
        assert player["utility"][kind] == (None if missing else count)
        assert player["utility_at_least"] == ([kind] if old and not missing else [])
        assert habit["utility_missing"][kind] == ([rn] if missing else [])
        assert len(habit["utility"][kind]) == used - int(missing and count > 0)
        assert (rn in habit["utility"][kind]) == (not missing and count > 0)
        assert card["recorded"][kind] == total - int(missing)
        assert all(n == total for k, n in card["recorded"].items() if k != kind)
        if match == "12.5_mirage":
            _, other = build_advanced(directory, "A")
            for number, ticks in [(5, [18449, 20500]), (7, [27626, 28976])]:
                person = pl.read_parquet(source / "utility.parquet").filter(
                    pl.col("round_num") == number, pl.col("type") == "flash",
                    pl.col("ticks").list.contains(ticks[0]),
                ).row(0, named=True)
                assert person["ticks"] == ticks
                sid = person["steam_id"]
                assert other["evidence"][number]["players"][sid]["utility"]["flash"] == 2
                assert len(other["habits"][sid]["utility"]["flash"]) == 14


def test_death_events_include_their_own_verified_status(matches):
    from analysis.death_events import FLAGS

    for name, tables in matches.items():
        kills = tables["kills"]
        assert tables["meta"]["kill_fields"] == dict.fromkeys((*FLAGS, "assists"), True), name
        assert kills["source_order"].equals(kills["seq"]), name
        assert kills["seq"].n_unique() == kills.height and kills["assist_recorded"].all(), name
        assert all(kills[k].null_count() == 0 for k in FLAGS), name
        assert kills.select("tick", "seq").equals(kills.select("tick", "seq").sort("tick", "seq")), name


def test_mirage_player_totals_and_close_events(measured, matches):
    """D01、D05、D08 和 P06–08。以事件对应样本，避免把私人标识写进仓库。"""
    from analysis.advanced import build_advanced
    from analysis.report import round_detail

    if "12.5_mirage.dem" not in matches:
        pytest.skip("demo 文件夹里没有 12.5_mirage.dem")
    directory = measured[0] / "matches" / "12.5_mirage"
    a, _ = build_advanced(directory, "A")
    b, report = build_advanced(directory, "B")
    opening = report["evidence"][14]["opening"]
    player = next(p for p in b if p["id"] == opening["killer"])
    assert (player["k"], player["d"], player["a"]) == (16, 17, 4)
    assert report["habits"][player["id"]]["kills"] == [2, 5, 14]
    assert report["habits"][player["id"]]["deaths"] == [13, 18, 20]
    sniper = next(p for p in a if p["id"] == report["evidence"][1]["opening"]["killer"])
    assert sniper["sniper_kills"] == 4
    details = {rn: round_detail(directory, rn) for rn in range(1, 22)}
    assert sum(len(row["kills"]) for row in details.values()) == 145
    assert len(details[21]["kills"]) == 7
    row = details[14]
    assert row["winner"] == "B" and row["score"] == {"A": 7, "B": 7}
    assert row["plant_recorded"] and row["plant_seconds"] is None
    assert [k["seconds"] for k in row["kills"]] == [10.52, 13.19, 14.73, 19.31, 21.30]
    assert row["end_seconds"] == row["kills"][-1]["seconds"]
    assert [k["headshot"] for k in row["kills"]] == [True, True, True, False, False]
    assert row["teams"]["B"] == {"side": "CT", "buy": "full", "equipment_total": 19600, "equipment": 3920, "money": 360}
    assert row["teams"]["A"] == {"side": "T", "buy": "eco", "equipment_total": 4650, "equipment": 930, "money": 1360}
    assert details[15]["score"] == {"A": 8, "B": 7}
    assert [k["seconds"] for k in details[15]["kills"][3:5]] == [31.34, 31.38]


@pytest.mark.parametrize("drop_column", [False, True])
def test_parser_preserves_unknown_possession(demos, monkeypatch, drop_column):
    """在内存中遮除持包者记录或整列，文件与其他采集字段不变。"""
    from analysis import demo_parser

    original = demo_parser._call

    def masked(demo, method, **kwargs):
        table = original(demo, method, **kwargs)
        if method != "snapshots":
            return table
        if drop_column:
            return table.drop("has_bomb")
        return table.with_columns(has_bomb=pl.when(pl.col("has_bomb")).then(None).otherwise(False))

    monkeypatch.setattr(demo_parser, "_call", masked)
    tables, _, _ = demo_parser.build_match(min(demos, key=lambda p: p.stat().st_size))
    flags = tables["positions"]["has_bomb"]
    assert flags.dtype == pl.Boolean and flags.null_count() > 0 and not flags.any()
    assert (flags.null_count() == len(flags)) == drop_column


def test_estimate_from_early_finish_and_out_of_round_stored_ticks(demos, tmp_path, monkeypatch):
    """M08。只有从完成事件生成估算时可取冻结结束为下限，读取已有开始时间时不可截断。"""
    from analysis import demo_parser
    from analysis.advanced import build_advanced
    from analysis.report import round_detail

    source = next((p for p in demos if p.name == "12.5_mirage.dem"), None)
    if source is None:
        pytest.skip("demo 文件夹里没有 12.5_mirage.dem")
    original = demo_parser._load

    def early_finish(demo, attr):
        table = original(demo, attr)
        if attr != "bomb":
            return table
        # 使用第一局原有的完成事件和身份。只在内存中移除该局开始事件，把完成改到冻结后 1 tick。
        first = demo_parser._live_rounds(demo).row(0, named=True)
        start = first["freeze_end_tick"]
        in_round = pl.col("tick").is_between(start, first["end_tick"])
        return table.filter(~(in_round & (pl.col("event") == "start_plant"))).with_columns(
            tick=pl.when(in_round & (pl.col("event") == "finish_plant")).then(start + 1).otherwise(pl.col("tick")),
        )

    monkeypatch.setattr(demo_parser, "_load", early_finish)
    directory = tmp_path / "early-finish"
    demo_parser.parse_demo(source, directory)
    path = directory / "rounds.parquet"
    rounds = pl.read_parquet(path)
    row = rounds.filter(pl.col("round_num") == 1).row(0, named=True)
    assert row["plant_tick"] == row["freeze_end_tick"] and row["plant_estimated"]
    entry = build_advanced(directory, "B")[1]["evidence"][1]["entry"]
    assert (entry["reason"], entry["seconds"], entry["estimated"]) == ("plant", 0, True)
    detail = round_detail(directory, 1)
    assert detail["planted"] and detail["plant_seconds"] == 0 and detail["plant_estimated"]

    # 临时副本中屏蔽其他进点触发，分别写入实测与估算的两侧越界时刻。
    positions_path = directory / "positions.parquet"
    first = pl.col("round_num") == 1
    pl.read_parquet(positions_path).with_columns(
        area=pl.when(first).then(pl.lit(None, dtype=pl.String)).otherwise(pl.col("area")),
    ).write_parquet(positions_path)
    for tick in (row["freeze_end_tick"] - 1, row["end_tick"] + 1):
        for estimated in (False, True):
            rounds.with_columns(
                plant_tick=pl.when(first).then(tick).otherwise(pl.col("plant_tick")),
                plant_estimated=pl.when(first).then(estimated).otherwise(pl.col("plant_estimated")),
            ).write_parquet(path)
            entry = build_advanced(directory, "B")[1]["evidence"][1]["entry"]
            assert entry["reason"] == "missing" and entry["seconds"] is None and not entry["estimated"]
            detail = round_detail(directory, 1)
            assert detail["planted"] and detail["bomb_site"] == row["bomb_site"]
            assert detail["plant_seconds"] is None and not detail["plant_estimated"]
