"""解析一场 CS2 demo，写出比赛明细（SPEC-002 命令 1）。

输出按 docs/facts/database-schema.md 的“比赛明细：Parquet 文件”：
rounds、team_rounds、kills、grenades、positions 五个 Parquet 文件和 meta.json。

约定：
- 队伍用 A / B：第一回合打 CT 的一方是 A，整场不变。
- 回合从冻结时间结束算起。
- 原始 demo 只读；不访问网络。
"""

from __future__ import annotations

import json
import shutil
import time
from collections import Counter
from dataclasses import dataclass, field
from importlib.metadata import version
from pathlib import Path
from typing import Any

import polars as pl

from analysis import rules

DEMO_MAGIC = b"PBDEMS2\x00"
SAMPLE_RATE_HZ = 8
# 没有“开始下包”事件时，用下包完成时间减去下包所需的时间。
PLANT_SECONDS = 3.0
# 道具落点区域取最近的站位抽样点；超过这个距离（游戏单位）就留空。
LAND_AREA_MAX_DISTANCE = 300.0
# 常规时间回合数和每段加时的回合数（demo 没有写明时的默认值）。
DEFAULT_MAX_ROUNDS = 24
DEFAULT_OVERTIME_ROUNDS = 6

CT = "CT"
T = "T"
_SIDE = {"counter-terrorist": CT, "terrorist": T}

PARQUET_FILES = ("rounds", "team_rounds", "kills", "grenades", "positions")
NO_BOMBSITE_NOTE = "这张地图的 demo 里没有包点地点名，T 方进点只按下包时间判断"


class DemoError(Exception):
    """解析失败。str(e) 是给人看的一句原因。"""


@dataclass
class ParseResult:
    out_dir: Path
    map_name: str
    tick_rate: float
    duration_seconds: float | None
    server_name: str | None
    rounds: int
    score_a: int
    score_b: int
    team_names: dict[str, str | None]
    warnings: list[str] = field(default_factory=list)
    bombsite_places_missing: bool = False
    plant_start_estimated: bool = False


def parser_version() -> str:
    return f"awpy {version('awpy')}"


def check_demo_file(path: Path) -> None:
    """只读检查：文件存在、是普通文件、文件头是 CS2 demo。"""
    if not path.exists():
        raise DemoError(f"文件不存在：{path}")
    if not path.is_file():
        raise DemoError(f"不是文件：{path}")
    try:
        with path.open("rb") as f:
            head = f.read(len(DEMO_MAGIC))
    except OSError as e:
        raise DemoError(f"无法读取文件：{e.strerror or e}") from e
    if len(head) == 0:
        raise DemoError("文件是空的，不是 CS2 demo")
    if head != DEMO_MAGIC:
        raise DemoError("不是 CS2 demo（文件头不是 PBDEMS2）")


def open_demo(path: Path):
    from awpy import Demo, InvalidDemoError

    check_demo_file(path)
    try:
        return Demo(path)
    except InvalidDemoError as e:
        raise DemoError(f"文件损坏，无法解析：{e}") from e


def _load(demo, attr: str):
    """读取 awpy 的数据表；解析过程中出错一律视为文件损坏或不完整。"""
    try:
        return getattr(demo, attr)
    except DemoError:
        raise
    except Exception as e:  # awpy 对坏数据抛出的异常类型不固定
        raise DemoError(f"文件损坏或不完整，读取 {attr} 时出错：{e}") from e


def _call(demo, method: str, **kwargs):
    try:
        return getattr(demo, method)(**kwargs)
    except Exception as e:
        raise DemoError(f"文件损坏或不完整，读取 {method} 时出错：{e}") from e


def _clean_name(name: str | None) -> str:
    return (name or "").strip()


# ---------------------------------------------------------------------------
# 回合和队伍
# ---------------------------------------------------------------------------


def _live_rounds(demo) -> pl.DataFrame:
    """去掉拼刀局，按开始时间排序并从 1 重新编号。"""
    rounds = _load(demo, "rounds")
    if rounds.height == 0:
        raise DemoError("demo 里没有比赛回合")
    live = rounds.filter(~pl.col("is_knife_round").fill_null(False)).sort("start_tick")
    if live.height == 0:
        raise DemoError("demo 里只有拼刀局，没有比赛回合")
    return live.with_columns(
        pl.col("round_num").alias("source_round_num"),
        pl.int_range(1, live.height + 1, dtype=pl.Int32).alias("round_num"),
    )


def _assign_teams(rounds: pl.DataFrame, freeze_rows: pl.DataFrame) -> tuple[dict[str, str], dict[int, str]]:
    """返回 (每名选手属于 A 还是 B, 每回合 A 的阵营)。

    第一回合冻结时间结束时打 CT 的选手是 A，打 T 的是 B。之后才出现的选手，
    按他第一次出现的回合里和 A 是否同一阵营来定。
    """
    team_of: dict[str, str] = {}
    a_side: dict[int, str] = {}
    by_round = {
        rn: grp for (rn,), grp in freeze_rows.partition_by("round_num", as_dict=True).items()
    }
    previous_a_side = CT
    for rn in rounds["round_num"].to_list():
        grp = by_round.get(rn)
        players = [] if grp is None else list(zip(grp["steam_id"].to_list(), grp["side"].to_list()))
        if not team_of and players:
            for sid, side in players:
                team_of[sid] = "A" if side == CT else "B"
        votes = Counter()
        for sid, side in players:
            team = team_of.get(sid)
            if team == "A":
                votes[side] += 1
            elif team == "B":
                votes[CT if side == T else T] += 1
        side_a = votes.most_common(1)[0][0] if votes else previous_a_side
        a_side[rn] = side_a
        previous_a_side = side_a
        for sid, side in players:
            if sid not in team_of:
                team_of[sid] = "A" if side == side_a else "B"
    if not team_of:
        raise DemoError("demo 里找不到比赛选手")
    return team_of, a_side


def expected_a_side(round_num: int, max_rounds: int, overtime_rounds: int) -> str:
    """按换边规则，A 在这一回合应该是哪个阵营。"""
    half = max_rounds // 2
    if round_num <= half:
        return CT
    if round_num <= max_rounds:
        return T
    ot_half = max(overtime_rounds // 2, 1)
    h = (round_num - max_rounds - 1) // ot_half
    overtime_index, second_half = divmod(h, 2)
    return T if (overtime_index + second_half) % 2 == 0 else CT


def match_end_problem(score_a: int, score_b: int, max_rounds: int, overtime_rounds: int) -> str | None:
    """有一方达到获胜分就返回 None，否则返回原因。"""
    win, lose = max(score_a, score_b), min(score_a, score_b)
    need = max_rounds // 2 + 1
    if win == need and lose <= need - 2:
        return None
    ot_half = max(overtime_rounds // 2, 1)
    base = max_rounds // 2  # 常规时间打平时各自的分数
    if win > need and (win - base - ot_half - 1) % ot_half == 0:
        n = (win - base - ot_half - 1) // ot_half
        if base + ot_half * n <= lose <= base + ot_half * n + ot_half - 1:
            return None
    return f"没有一方达到获胜分（{score_a}:{score_b}），比赛可能提前结束（投降或断线）或 demo 不完整"


# ---------------------------------------------------------------------------
# 地点名
# ---------------------------------------------------------------------------


def nearest_area(points: pl.DataFrame, labelled: pl.DataFrame, max_distance: float) -> list[str | None]:
    """给每个点找最近的、带地点名的点，取它的地点名；太远就留空。

    points: 列 x, y, z。labelled: 列 x, y, z, area（area 不为空）。
    """
    if points.height == 0:
        return []
    if labelled.height == 0:
        return [None] * points.height
    # 按 32 个单位一格去重，减少比较次数
    ref = (
        labelled.select(
            (pl.col("x") / 32).round().cast(pl.Int32).alias("gx"),
            (pl.col("y") / 32).round().cast(pl.Int32).alias("gy"),
            (pl.col("z") / 32).round().cast(pl.Int32).alias("gz"),
            "area",
        )
        .group_by("gx", "gy", "gz")
        .agg(pl.col("area").mode().first())
        .select(
            (pl.col("gx") * 32).cast(pl.Float32).alias("rx"),
            (pl.col("gy") * 32).cast(pl.Float32).alias("ry"),
            (pl.col("gz") * 32).cast(pl.Float32).alias("rz"),
            "area",
        )
    )
    pts = points.select("x", "y", "z").with_row_index("i")
    out: list[str | None] = [None] * points.height
    chunk = max(1, 2_000_000 // max(ref.height, 1))
    for start in range(0, pts.height, chunk):
        part = pts.slice(start, chunk)
        best = (
            part.join(ref, how="cross")
            .with_columns(
                ((pl.col("x") - pl.col("rx")) ** 2 + (pl.col("y") - pl.col("ry")) ** 2 + (pl.col("z") - pl.col("rz")) ** 2).alias("d2")
            )
            .sort("d2")
            .group_by("i", maintain_order=True)
            .first()
        )
        for i, d2, area in best.select("i", "d2", "area").iter_rows():
            if d2 is not None and d2 <= max_distance**2:
                out[i] = area
    return out


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------


def _int_convar(convars: dict[str, str], name: str, default: int) -> int:
    try:
        value = int(convars.get(name) or default)
    except ValueError:
        return default
    return value if value > 0 else default


def build_match(demo_path: Path) -> tuple[dict[str, pl.DataFrame], dict[str, Any], ParseResult]:
    """解析 demo，返回 (五张表, meta, 摘要)。不写文件。"""
    demo = open_demo(demo_path)
    header = _load(demo, "header")
    map_name = header.get("map_name") or ""
    if not map_name:
        raise DemoError("文件损坏或不完整：读不出地图名")
    tick_rate = float(_load(demo, "tick_rate"))
    convars = _load(demo, "convars") or {}
    max_rounds = _int_convar(convars, "mp_maxrounds", DEFAULT_MAX_ROUNDS)
    overtime_rounds = _int_convar(convars, "mp_overtime_maxrounds", DEFAULT_OVERTIME_ROUNDS)
    warnings: list[str] = []

    rounds = _live_rounds(demo)
    source_nums = rounds["source_round_num"].to_list()
    if source_nums != list(range(source_nums[0], source_nums[0] + len(source_nums))):
        warnings.append("demo 里的回合号不连续，可能中途回档或 demo 不完整")
    knife = _load(demo, "rounds").height - rounds.height
    if knife:
        warnings.append(f"去掉了 {knife} 个拼刀局")

    # 抽样时刻：每回合从冻结时间结束到回合结束，每秒 8 次。
    step = max(1, round(tick_rate / SAMPLE_RATE_HZ))
    sample_rows = []
    for rn, fe, end in rounds.select("round_num", "freeze_end_tick", "end_tick").iter_rows():
        if fe is None or end is None or end < fe:
            continue
        for tick in range(fe, end + 1, step):
            sample_rows.append((tick, rn, fe))
    if not sample_rows:
        raise DemoError("文件损坏或不完整：没有可以抽样的回合时间")
    samples = pl.DataFrame(sample_rows, schema={"tick": pl.Int32, "round_num": pl.Int32, "freeze_end_tick": pl.Int32}, orient="row")

    snaps = _call(demo, "snapshots", ticks=samples["tick"].to_list())
    snaps = (
        snaps.filter(pl.col("side").is_in(list(_SIDE)), pl.col("steamid") != 0)
        .with_columns(
            pl.col("steamid").cast(pl.String).alias("steam_id"),
            pl.col("side").replace_strict(_SIDE).alias("side"),
            pl.col("tick").cast(pl.Int32),
        )
        .join(samples, on="tick", how="inner")
    )
    if snaps.height == 0:
        raise DemoError("文件损坏或不完整：读不到选手位置")

    freeze_rows = snaps.filter(pl.col("tick") == pl.col("freeze_end_tick"))
    team_of, a_side = _assign_teams(rounds, freeze_rows)
    team_expr = pl.col("steam_id").replace_strict(team_of, default=None)

    # 换边检查
    wrong_sides = [rn for rn, side in a_side.items() if side != expected_a_side(rn, max_rounds, overtime_rounds)]
    if wrong_sides:
        warnings.append("这些回合的阵营和换边规则对不上：" + "、".join(map(str, wrong_sides[:10])) + ("……" if len(wrong_sides) > 10 else ""))

    # 地点名（demo 自带）：只保留需要的时刻
    kills_raw = _load(demo, "kills")
    need_ticks = pl.concat([samples.select("tick"), kills_raw.select(pl.col("tick").cast(pl.Int32))]).unique()
    places = (
        _call(demo, "ticks", props=["m_szLastPlaceName"])
        .with_columns(pl.col("tick").cast(pl.Int32), pl.col("steamid").cast(pl.String).alias("steam_id"))
        .join(need_ticks, on="tick", how="semi")
        .select(
            "tick",
            "steam_id",
            pl.when(pl.col("m_szLastPlaceName").str.strip_chars() == "")
            .then(None)
            .otherwise(pl.col("m_szLastPlaceName"))
            .alias("area"),
        )
        .unique(subset=["tick", "steam_id"], keep="last")
    )

    # ---- rounds ----
    bomb = _load(demo, "bomb")
    plant_offset = round(PLANT_SECONDS * tick_rate)
    side_to_team = {}  # (round_num, side) -> team
    for rn, side in a_side.items():
        side_to_team[(rn, side)] = "A"
        side_to_team[(rn, T if side == CT else CT)] = "B"
    plant_start_estimated = False
    round_rows = []
    score = {"A": 0, "B": 0}
    no_winner = 0
    for r in rounds.iter_rows(named=True):
        rn, fe, end = r["round_num"], r["freeze_end_tick"], r["end_tick"]
        side = _SIDE.get(r["winner_side"] or "")
        winner = side_to_team.get((rn, side)) if side else None
        if winner:
            score[winner] += 1
        else:
            no_winner += 1
        in_round = bomb.filter(pl.col("tick").is_between(fe, end))
        starts = in_round.filter(pl.col("event") == "start_plant")["tick"].to_list()
        finishes = in_round.filter(pl.col("event") == "finish_plant")
        site = finishes["bombsite"][0] if finishes.height else None
        if starts:
            plant_tick = min(starts)
        elif finishes.height:
            plant_tick = max(fe, finishes["tick"][0] - plant_offset)
            plant_start_estimated = True
        else:
            plant_tick = None
        round_rows.append(
            {
                "round_num": rn,
                "start_tick": r["start_tick"],
                "freeze_end_tick": fe,
                "end_tick": end,
                "winner": winner,
                "win_reason": r["reason_name"],
                "bomb_site": site,
                "plant_tick": plant_tick,
                "score_a": score["A"],
                "score_b": score["B"],
            }
        )
    rounds_df = pl.DataFrame(
        round_rows,
        schema={
            "round_num": pl.Int32,
            "start_tick": pl.Int32,
            "freeze_end_tick": pl.Int32,
            "end_tick": pl.Int32,
            "winner": pl.String,
            "win_reason": pl.String,
            "bomb_site": pl.String,
            "plant_tick": pl.Int32,
            "score_a": pl.Int32,
            "score_b": pl.Int32,
        },
    )
    if no_winner:
        warnings.append(f"有 {no_winner} 个回合没有胜方，回合数和比分之和对不上")
    end_problem = match_end_problem(score["A"], score["B"], max_rounds, overtime_rounds)
    if end_problem:
        warnings.append(end_problem)

    # ---- team_rounds ----
    equip = (
        freeze_rows.with_columns(team_expr.alias("team"))
        .group_by("round_num", "team")
        .agg(pl.col("equipment_value").sum().cast(pl.Int32))
    )
    tr_rows = []
    for rn, side in a_side.items():
        for team, team_side in (("A", side), ("B", T if side == CT else CT)):
            value = equip.filter((pl.col("round_num") == rn) & (pl.col("team") == team))["equipment_value"]
            v = int(value[0]) if value.len() else 0
            tr_rows.append({"round_num": rn, "team": team, "side": team_side, "equipment_value": v, "buy_type": rules.classify_buy(rn, v)})
    team_rounds_df = pl.DataFrame(
        tr_rows,
        schema={"round_num": pl.Int32, "team": pl.String, "side": pl.String, "equipment_value": pl.Int32, "buy_type": pl.String},
    )

    # 回合归属：从本回合开始到下一回合开始
    bounds = rounds.select("round_num", pl.col("start_tick").cast(pl.Int32).alias("round_start")).sort("round_start")

    def with_round(df: pl.DataFrame, tick_col: str) -> pl.DataFrame:
        return (
            df.with_columns(pl.col(tick_col).cast(pl.Int32))
            .sort(tick_col)
            .join_asof(bounds, left_on=tick_col, right_on="round_start", strategy="backward")
            .filter(pl.col("round_num").is_not_null())
            .drop("round_start")
        )

    # ---- kills ----
    kills = with_round(kills_raw, "tick").with_row_index("seq")
    kills = kills.with_columns(
        pl.when(pl.col("attacker_steamid").is_null() | (pl.col("attacker_steamid") == 0))
        .then(None)
        .otherwise(pl.col("attacker_steamid").cast(pl.String))
        .alias("attacker_steam_id"),
        pl.col("victim_steamid").cast(pl.String).alias("victim_steam_id"),
        (
            pl.col("attacker_side").is_not_null()
            & pl.col("victim_side").is_not_null()
            & (pl.col("attacker_side") != pl.col("victim_side"))
        ).alias("enemy"),
    )
    first_seq = (
        kills.sort("seq")
        .group_by("round_num")
        .agg(
            pl.when(pl.col("enemy").any())
            .then(pl.col("seq").filter(pl.col("enemy")).first())
            .otherwise(pl.col("seq").first())
            .alias("first_seq")
        )
    )["first_seq"].to_list()
    att_place = places.rename({"steam_id": "attacker_steam_id", "area": "attacker_area"})
    vic_place = places.rename({"steam_id": "victim_steam_id", "area": "victim_area"})
    kills_df = (
        kills.join(att_place, on=["tick", "attacker_steam_id"], how="left")
        .join(vic_place, on=["tick", "victim_steam_id"], how="left")
        .sort("seq")
        .select(
            "tick",
            pl.col("round_num").cast(pl.Int32),
            "attacker_steam_id",
            "victim_steam_id",
            "weapon",
            pl.col("headshot").fill_null(False),
            "attacker_area",
            "victim_area",
            pl.col("seq").is_in(first_seq).alias("is_first_kill"),
        )
    )

    # ---- positions ----
    positions_df = (
        snaps.join(places, on=["tick", "steam_id"], how="left")
        .sort("tick", "steam_id")
        .select(
            "tick",
            pl.col("round_num").cast(pl.Int32),
            ((pl.col("tick") - pl.col("freeze_end_tick")) / tick_rate).cast(pl.Float32).alias("seconds"),
            "steam_id",
            "x",
            "y",
            "z",
            "area",
            (pl.col("health").fill_null(0) > 0).alias("is_alive"),
        )
    )

    # ---- grenades ----
    gren = _load(demo, "grenades")
    if gren.height:
        g = (
            gren.sort("tick")
            .group_by("entity_id", "entity_serial", maintain_order=True)
            .agg(
                pl.col("thrower_steamid").drop_nulls().first(),
                pl.col("type").first(),
                pl.col("tick").first().alias("throw_tick"),
                pl.col("x").first().alias("throw_x"),
                pl.col("y").first().alias("throw_y"),
                pl.col("z").first().alias("throw_z"),
                pl.col("tick").last().alias("land_tick"),
                pl.col("x").last().alias("land_x"),
                pl.col("y").last().alias("land_y"),
                pl.col("z").last().alias("land_z"),
            )
        )
        g = with_round(g, "throw_tick")
        labelled = positions_df.filter(pl.col("area").is_not_null()).select("x", "y", "z", "area")
        land_area = nearest_area(g.select(pl.col("land_x").alias("x"), pl.col("land_y").alias("y"), pl.col("land_z").alias("z")), labelled, LAND_AREA_MAX_DISTANCE)
        grenades_df = g.with_columns(
            pl.Series("land_area", land_area, dtype=pl.String),
            pl.when(pl.col("thrower_steamid").is_null() | (pl.col("thrower_steamid") == 0))
            .then(None)
            .otherwise(pl.col("thrower_steamid").cast(pl.String))
            .alias("thrower_steam_id"),
        ).select(
            pl.col("round_num").cast(pl.Int32),
            "thrower_steam_id",
            "type",
            pl.col("throw_tick").cast(pl.Int32),
            "throw_x",
            "throw_y",
            "throw_z",
            pl.col("land_tick").cast(pl.Int32),
            "land_x",
            "land_y",
            "land_z",
            "land_area",
        )
    else:
        grenades_df = pl.DataFrame(
            schema={
                "round_num": pl.Int32, "thrower_steam_id": pl.String, "type": pl.String,
                "throw_tick": pl.Int32, "throw_x": pl.Float32, "throw_y": pl.Float32, "throw_z": pl.Float32,
                "land_tick": pl.Int32, "land_x": pl.Float32, "land_y": pl.Float32, "land_z": pl.Float32, "land_area": pl.String,
            }
        )

    # ---- 名单和队名 ----
    names: dict[str, str] = {}
    for sid, name in snaps.sort("tick").select("steam_id", "name").iter_rows():
        if _clean_name(name):
            names[sid] = _clean_name(name)
    roster = _load(demo, "players")
    clan: dict[str, str] = {}
    for sid, name, team_name in roster.select(pl.col("steamid").cast(pl.String), "name", "team_clan_name").iter_rows():
        if sid not in names and _clean_name(name):
            names[sid] = _clean_name(name)
        if team_name and team_name.strip():
            clan[sid] = team_name.strip()
    team_names: dict[str, str | None] = {}
    for team in ("A", "B"):
        votes = Counter(clan[s] for s, t in team_of.items() if t == team and s in clan)
        team_names[team] = votes.most_common(1)[0][0] if votes else None

    bombsite_seen = positions_df.filter(pl.col("area").is_in(list(rules.BOMBSITE_PLACES))).height > 0
    if not bombsite_seen:
        warnings.append(NO_BOMBSITE_NOTE)
    if plant_start_estimated:
        warnings.append(f"demo 里没有“开始下包”事件，开始下包时间按下包完成时间减 {PLANT_SECONDS:g} 秒估算")

    meta = {
        "map": map_name,
        "parser": parser_version(),
        "sample_rate_hz": SAMPLE_RATE_HZ,
        "tick_rate": tick_rate,
        "source_file": demo_path.name,
        "rounds": rounds_df.height,
        "teams": [
            {"team": team, "name": team_names[team], "final_score": score[team]} for team in ("A", "B")
        ],
        "players": sorted(
            ({"steam_id": sid, "name": names.get(sid, ""), "team": team} for sid, team in team_of.items()),
            key=lambda p: (p["team"], p["name"]),
        ),
        "notes": {
            "teams": "A = 第一回合打 CT 的一方，整场不变",
            "seconds": "回合开始后的秒数从冻结时间结束算起",
            "land_area": f"道具落点区域取本场离落点最近的站位抽样点的地点名，超过 {LAND_AREA_MAX_DISTANCE:g} 个游戏单位留空，是近似值",
            "plant_tick": "开始下包的 tick；demo 没有开始下包事件时按下包完成时间减 3 秒估算",
        },
        "warnings": warnings,
    }
    tables = {
        "rounds": rounds_df,
        "team_rounds": team_rounds_df,
        "kills": kills_df,
        "grenades": grenades_df,
        "positions": positions_df,
    }
    result = ParseResult(
        out_dir=Path(),
        map_name=map_name,
        tick_rate=tick_rate,
        duration_seconds=header.get("playback_time"),
        server_name=header.get("server_name"),
        rounds=rounds_df.height,
        score_a=score["A"],
        score_b=score["B"],
        team_names=team_names,
        warnings=warnings,
        bombsite_places_missing=not bombsite_seen,
        plant_start_estimated=plant_start_estimated,
    )
    return tables, meta, result


def parse_demo(demo_path: str | Path, out_dir: str | Path) -> ParseResult:
    """解析一场 demo 并写出比赛明细。

    先写到同一目录下的临时目录，全部写完再换成 out_dir；失败时删除临时目录，
    不留下写了一半的输出。
    """
    demo_path = Path(demo_path)
    out_dir = Path(out_dir).resolve()
    tables, meta, result = build_match(demo_path)
    out_dir.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_dir.parent / f".{out_dir.name}.tmp-{time.time_ns()}"
    try:
        tmp.mkdir()
        for name in PARQUET_FILES:
            tables[name].write_parquet(tmp / f"{name}.parquet")
        (tmp / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        if out_dir.exists():
            shutil.rmtree(out_dir)
        tmp.rename(out_dir)
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    result.out_dir = out_dir
    return result


def read_roster(demo_path: str | Path) -> dict[str, Any]:
    """只读名单：地图、双方队伍（A/B）和选手。用来测量上传后多久能选队伍。"""
    demo_path = Path(demo_path)
    demo = open_demo(demo_path)
    header = _load(demo, "header")
    rounds = _live_rounds(demo)
    first = rounds.row(0, named=True)
    snap = _call(demo, "snapshots", ticks=[first["freeze_end_tick"]])
    snap = snap.filter(pl.col("side").is_in(list(_SIDE)), pl.col("steamid") != 0)
    roster = _load(demo, "players")
    clan = {
        str(sid): (team or "").strip()
        for sid, team in roster.select("steamid", "team_clan_name").iter_rows()
    }
    teams: dict[str, list[str]] = {"A": [], "B": []}
    team_names: dict[str, Counter] = {"A": Counter(), "B": Counter()}
    for sid, name, side in snap.select("steamid", "name", "side").iter_rows():
        team = "A" if _SIDE[side] == CT else "B"
        teams[team].append(_clean_name(name))
        if clan.get(str(sid)):
            team_names[team][clan[str(sid)]] += 1
    return {
        "map": header.get("map_name"),
        "teams": {
            team: {"name": (team_names[team].most_common(1)[0][0] if team_names[team] else None), "players": sorted(teams[team])}
            for team in ("A", "B")
        },
    }
