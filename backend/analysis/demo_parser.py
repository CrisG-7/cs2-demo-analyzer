"""解析一场 CS2 demo，写出比赛明细（SPEC-002 命令 1）。

输出基础比赛明细，以及按局回放、投掷轨迹与个人分析所需的证据。

约定：
- 队伍用 A / B：第一回合打 CT 的一方是 A，整场不变。
- 回合从冻结时间结束算起。
- 原始 demo 只读；不访问网络。
"""

from __future__ import annotations

import bisect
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
from analysis.death_events import FLAGS, death_events
from analysis.utility import active_throws

DEMO_MAGIC = b"PBDEMS2\x00"
SAMPLE_RATE_HZ = 8
EQUIPMENT_SECONDS = 10
# 没有“开始下包”事件时，用下包完成时间减去下包所需的时间。
PLANT_SECONDS = 3.0
# demo 里没有“购买时间结束”事件时，按 mp_buytime（秒）推算；它也没写时用这个默认值。
DEFAULT_BUY_SECONDS = 20
# 常规时间回合数和每段加时的回合数（demo 没有写明时的默认值）。
DEFAULT_MAX_ROUNDS = 24
DEFAULT_OVERTIME_ROUNDS = 6

CT = "CT"
T = "T"
_SIDE = {"counter-terrorist": CT, "terrorist": T}

PARQUET_FILES = ("rounds", "team_rounds", "kills", "grenades", "positions", "equipment", "utility",
                 "replay_frames", "replay_events", "throws", "flights")
NO_BOMBSITE_NOTE = "这张地图的 demo 里没有包点地点名（BombsiteA、BombsiteB），T 方进点只按下包时间判断"
# m_nWhichBombZone：0 不在包点范围里，1 是 A 点，2 是 B 点（用下包完成时下包人所在的包点核对过）
BOMB_ZONE_SITE = {1: "A", 2: "B"}
INCOMPLETE_LABEL = "比赛提前结束或 demo 不完整"


class DemoError(Exception):
    """解析失败。str(e) 是给人看的一句原因；code 分成两种，网站按它决定显示哪句话。"""

    DAMAGED = "damaged"  # 文件读不出来：损坏、不完整、不是 demo
    NO_MATCH = "no_match"  # 文件能读，但里面没有比赛回合或选手

    def __init__(self, message: str, code: str = DAMAGED):
        super().__init__(message)
        self.code = code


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
    incomplete: bool = False
    bombsite_places_missing: bool = False
    plant_start_estimated: bool = False
    # 买完以后每队的长枪数和护甲数：只写进核对表，不进 Parquet
    gear: list[dict[str, Any]] = field(default_factory=list)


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
        raise DemoError("demo 里没有比赛回合", DemoError.NO_MATCH)
    live = rounds.filter(~pl.col("is_knife_round").fill_null(False)).sort("start_tick")
    if live.height == 0:
        raise DemoError("demo 里只有拼刀局，没有比赛回合", DemoError.NO_MATCH)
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
        raise DemoError("demo 里找不到比赛选手", DemoError.NO_MATCH)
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
    return f"没有一方达到获胜分（A {score_a} : {score_b} B）：{INCOMPLETE_LABEL}"


def first_kill_flags(kills: pl.DataFrame) -> pl.Series:
    """每回合最早的一次击杀对手标为首杀。

    按筛选前的 source_order 核对同刻先后，旧明细使用原始 seq。
    自杀、误杀队友、摔死等（双方同阵营或没有击杀者）不算击杀对手；
    本回合没有击杀对手时不标首杀。
    """
    enemy = (
        pl.col("attacker_side").is_not_null()
        & pl.col("victim_side").is_not_null()
        & (pl.col("attacker_side") != pl.col("victim_side"))
    )
    if "weapon" in kills.columns:
        enemy &= ~pl.col("weapon").is_in(["world", "planted_c4"]).fill_null(False)
    key = "source_order" if "source_order" in kills.columns else "seq"
    order = ["tick", key] if "tick" in kills.columns else [key]
    first_seq = kills.filter(enemy).sort(order).group_by("round_num").agg(pl.col(key).first())[key]
    return kills[key].is_in(first_seq.implode()).alias("is_first_kill")


# ---------------------------------------------------------------------------
# 主流程
# ---------------------------------------------------------------------------


def buy_end_ticks(rounds: pl.DataFrame, ended: list[int], tick_rate: float, buy_seconds: float) -> dict[int, int]:
    """每回合购买时间结束的 tick：冻结时间结束后的第一个“购买时间结束”事件；没有事件就按购买时长推算。"""
    ended = sorted(ended)
    out: dict[int, int] = {}
    for rn, fe, end in rounds.select("round_num", "freeze_end_tick", "end_tick").iter_rows():
        if fe is None or end is None or end < fe:
            continue
        i = bisect.bisect_left(ended, fe)
        if i < len(ended) and ended[i] <= end:
            out[rn] = ended[i]
        else:
            out[rn] = min(end, fe + round(buy_seconds * tick_rate))
    return out


def after_buy(freeze_rows: pl.DataFrame, window: pl.DataFrame, purchases: pl.DataFrame) -> pl.DataFrame:
    """每名选手“买完以后”的装备价值、剩余金钱、长枪和护甲（SPEC-002 补充细节第 4 条）。

    freeze_rows：冻结时间结束时每名在场选手一行（round_num、steam_id、equipment_value、money、primary_weapon、armor）。
    window：从冻结时间结束到购买时间结束的每个 tick（round_num、tick、steam_id、money、armor、health）。
    purchases：购买时间内（冻结时间结束之后）买的长枪，每把一行（round_num、steam_id）。

    花费 = 购买时间内钱每次减少的数额之和（买枪、买甲、买道具都会让钱减少；击杀奖励让钱增加，不计入）。
    装备价值 = 冻结时间结束时的装备价值 + 花费；剩余金钱 = 冻结时间结束时的钱 − 花费，最少为 0。
    护甲 = 购买时间内活着时穿过护甲（护甲只能买，不能捡）。
    长枪 = 冻结时间结束时手上的长枪 + 购买时间内买的长枪（捡来的不算）；按队汇总时最多不超过在场人数。
    """
    spent = (
        window.sort("round_num", "steam_id", "tick")
        .group_by("round_num", "steam_id")
        .agg(
            (-pl.col("money").diff().clip(upper_bound=0)).sum().alias("spent"),
            ((pl.col("armor").fill_null(0) > 0) & (pl.col("health").fill_null(0) > 0)).any().alias("armored"),
        )
    )
    bought_long = purchases.group_by("round_num", "steam_id").agg(pl.len().alias("long_guns_bought"))
    return (
        freeze_rows.select("round_num", "steam_id", "equipment_value", "money", "primary_weapon", "armor")
        .join(spent, on=["round_num", "steam_id"], how="left")
        .join(bought_long, on=["round_num", "steam_id"], how="left")
        .select(
            "round_num",
            "steam_id",
            (pl.col("equipment_value").fill_null(0) + pl.col("spent").fill_null(0)).alias("equipment_value"),
            (pl.col("money").fill_null(0) - pl.col("spent").fill_null(0)).clip(lower_bound=0).alias("money"),
            (
                pl.col("primary_weapon").map_elements(rules.is_long_gun, return_dtype=pl.Boolean).fill_null(False).cast(pl.Int32)
                + pl.col("long_guns_bought").fill_null(0).cast(pl.Int32)
            ).alias("long_guns"),
            (pl.col("armored").fill_null(False) | (pl.col("armor").fill_null(0) > 0)).alias("armored"),
        )
    )


def equipment_at_ten(
    rounds: pl.DataFrame,
    freeze_rows: pl.DataFrame,
    snapshots: pl.DataFrame,
    kills: pl.DataFrame,
    tick_rate: float,
) -> pl.DataFrame:
    """按冻结结束时的在场选手逐一取第 10 秒装备。只使用精确帧，不能用相邻帧替代。"""
    offset = round(EQUIPMENT_SECONDS * tick_rate)
    windows = {
        rn: (fe, min(end, fe + offset))
        for rn, fe, end in rounds.select("round_num", "freeze_end_tick", "end_tick").iter_rows()
        if fe is not None and end is not None
    }
    dead = {
        (rn, sid)
        for rn, sid, tick in kills.select("round_num", "victim_steam_id", "tick").iter_rows()
        if rn in windows and windows[rn][0] <= tick <= windows[rn][1]
    }
    observed = {
        (tick, str(sid)): (health, primary, inventory)
        for tick, sid, health, primary, inventory in snapshots.select(
            "tick", "steamid", "health", "primary_weapon", "inventory"
        ).iter_rows()
    }
    rows = []
    for rn, sid in freeze_rows.select("round_num", "steam_id").unique().sort("round_num", "steam_id").iter_rows():
        start, until = windows[rn]
        tick = start + offset
        health, primary, inventory = observed.get((tick, sid), (None, None, None))
        status = "recorded"
        if (rn, sid) in dead:
            status = "dead"
        elif until < tick:
            status = "ended"
        elif health is not None and health <= 0:
            status = "dead"
        elif health is None or not (primary or inventory):
            status = "missing"

        # 手持道具时 active_weapon 不代表背包。没有主武器但背包有效的手枪局也算已记录。
        sniper = None
        if status == "recorded":
            items = [primary] if primary else inventory.split(",")
            sniper = any(item.strip().removeprefix("weapon_") in rules.SNIPER_WEAPONS for item in items)
        rows.append((rn, sid, tick, status, primary if status == "recorded" else None, sniper))

    return pl.DataFrame(
        rows, orient="row",
        schema={"round_num": pl.Int32, "steam_id": pl.String, "tick": pl.Int32,
                "status": pl.String, "primary_weapon": pl.String, "sniper": pl.Boolean},
    )


def _int_convar(convars: dict[str, str], name: str, default: int) -> int:
    try:
        value = int(convars.get(name) or default)
    except ValueError:
        return default
    return value if value > 0 else default


def opening_balances(snaps, starts, roster, team_of):
    """同一队用当局实际出场名单。任一人缺失或同刻重复时，放弃该队的 P3 判断。"""
    balances = {}
    for tick, sid, amount in snaps.select("tick", "steamid", "money").iter_rows():
        key = tick, str(sid)
        balances[key] = amount if key not in balances else None
    totals = {}
    for rn, sid in roster.select("round_num", "steam_id").unique().iter_rows():
        key = rn, team_of.get(sid)
        amount = balances.get((starts.get(rn), sid))
        prior = totals.get(key, 0)
        totals[key] = None if prior is None or amount is None or amount < 0 else prior + amount
    return totals


def build_match(demo_path: Path) -> tuple[dict[str, pl.DataFrame], dict[str, Any], ParseResult]:
    """解析 demo，返回 (明细表, meta, 摘要)。不写文件。"""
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

    # 地点名和所在包点（demo 自带）：只保留需要的时刻
    kills_raw = _load(demo, "kills")
    shots = _load(demo, "shots")
    utility_ticks = shots.filter(pl.col("weapon").is_in([
        "weapon_flashbang", "weapon_smokegrenade", "weapon_molotov", "weapon_incgrenade", "weapon_hegrenade"
    ])).select(pl.col("tick").cast(pl.Int32))
    need_ticks = pl.concat([samples.select("tick"), kills_raw.select(pl.col("tick").cast(pl.Int32)), utility_ticks]).unique()
    places = (
        _call(demo, "ticks", props=["m_szLastPlaceName", "m_nWhichBombZone"])
        .with_columns(pl.col("tick").cast(pl.Int32), pl.col("steamid").cast(pl.String).alias("steam_id"))
        .join(need_ticks, on="tick", how="semi")
        .select(
            "tick",
            "steam_id",
            pl.when(pl.col("m_szLastPlaceName").str.strip_chars() == "")
            .then(None)
            .otherwise(pl.col("m_szLastPlaceName"))
            .alias("area"),
            pl.col("m_nWhichBombZone").replace_strict(BOMB_ZONE_SITE, default=None, return_dtype=pl.String).alias("bomb_zone"),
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
        starts = in_round.filter(pl.col("event") == "start_plant")
        finishes = in_round.filter(pl.col("event") == "finish_plant")
        # 只有下包完成的回合才有下包点和下包时间；开始下包后被打断、没下完的不算
        site = finishes["bombsite"][0] if finishes.height else None
        plant_tick = None
        planter = None
        estimated = False
        if finishes.height:
            finished_at = finishes["tick"][0]
            planter = finishes["steamid"][0] or None
            if planter is not None:
                starts = starts.filter(pl.col("steamid") == planter)
            started = [t for t in starts["tick"] if t <= finished_at]
            if started:
                plant_tick = max(started)  # 完成的那一次是从哪个 tick 开始的
            else:
                plant_tick = max(fe, finished_at - plant_offset)
                estimated = True
                plant_start_estimated = True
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
                "planter_steam_id": str(planter) if planter else None,
                "plant_estimated": estimated,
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
            "planter_steam_id": pl.String,
            "plant_estimated": pl.Boolean,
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
    # 在场人数取冻结时间结束时；装备价值、剩余金钱、长枪和护甲取“买完以后”（见 after_buy）。
    try:
        ended = [int(t) for t in demo.events["buytime_ended"]["tick"].to_list()]
    except Exception:  # 没有这个事件时按购买时长推算
        ended = []
    buy_seconds = _int_convar(convars, "mp_buytime", DEFAULT_BUY_SECONDS)
    buy_end = buy_end_ticks(rounds, ended, tick_rate, buy_seconds)
    fe_of = dict(rounds.select("round_num", "freeze_end_tick").iter_rows())
    window_ticks = pl.DataFrame(
        [(t, rn) for rn, be in buy_end.items() for t in range(fe_of[rn], be + 1)],
        schema={"tick": pl.Int32, "round_num": pl.Int32},
        orient="row",
    )
    window = (
        _call(demo, "snapshots", ticks=window_ticks["tick"].to_list())
        .filter(pl.col("side").is_in(list(_SIDE)), pl.col("steamid") != 0)
        .select(pl.col("tick").cast(pl.Int32), pl.col("steamid").cast(pl.String).alias("steam_id"), "money", "armor", "health")
        .join(window_ticks, on="tick")
    )
    items = _load(demo, "item_events")
    purchases = (
        items.filter(pl.col("action") == "purchase")
        .select(pl.col("tick").cast(pl.Int32), pl.col("steamid").cast(pl.String).alias("steam_id"), "item")
        .filter(pl.col("item").map_elements(rules.is_long_gun, return_dtype=pl.Boolean))
        .join(window_ticks, on="tick")
        .filter(pl.col("tick") > pl.col("round_num").replace_strict(fe_of, return_dtype=pl.Int32))
    )
    per_player = after_buy(freeze_rows, window, purchases)
    freeze_team = {
        (rn, team): row
        for rn, team, *row in (
            per_player.with_columns(team_expr.alias("team"))
            .group_by("round_num", "team")
            .agg(
                pl.len().alias("player_count"),
                pl.col("equipment_value").sum(),
                pl.col("money").sum(),
                pl.col("long_guns").sum(),
                pl.col("armored").sum().alias("armor"),
            )
            .with_columns(pl.min_horizontal("long_guns", "player_count").alias("long_guns"))
            .select("round_num", "team", "player_count", "equipment_value", "money", "long_guns", "armor")
            .iter_rows()
        )
    }
    # 冻结开始已发放新一局的现金。首购事件可能晚于实际扣款，不能取首购前一帧。
    starts = dict(rounds.select("round_num", "start_tick").iter_rows())
    before = _call(demo, "snapshots", ticks=list(starts.values()))
    cash = opening_balances(before, starts, freeze_rows, team_of)
    tr_rows, gear = [], []
    winner_of = dict(rounds_df.select("round_num", "winner").iter_rows())
    for rn, side in a_side.items():
        for team, team_side in (("A", side), ("B", T if side == CT else CT)):
            players, value, money, long_guns, armor = freeze_team.get((rn, team), (0, 0, 0, 0, 0))
            tr_rows.append(
                {
                    "round_num": rn, "team": team, "side": team_side, "player_count": players, "equipment_value": value,
                    "money": money, "cash_before": cash.get((rn, team)),
                    "buy_type": rules.classify_buy(rn, value, money, players, rules.won_previous_pistol(rn, team, winner_of)),
                }
            )
            gear.append({"round_num": rn, "team": team, "long_guns": long_guns, "armor": armor})
    team_rounds_df = pl.DataFrame(
        tr_rows,
        schema={
            "round_num": pl.Int32, "team": pl.String, "side": pl.String, "player_count": pl.Int32,
            "equipment_value": pl.Int32, "money": pl.Int32, "cash_before": pl.Int32, "buy_type": pl.String,
        },
    )

    # 回合归属：从本回合开始到下一回合开始
    bounds = rounds.select("round_num", pl.col("start_tick").cast(pl.Int32).alias("round_start")).sort("round_start")

    def with_round(df: pl.DataFrame, tick_col: str) -> pl.DataFrame:
        return (
            df.with_columns(pl.col(tick_col).cast(pl.Int32))
            .sort(tick_col, maintain_order=True)
            .join_asof(bounds, left_on=tick_col, right_on="round_start", strategy="backward")
            .filter(pl.col("round_num").is_not_null())
            .drop("round_start")
        )

    # ---- kills ----
    events = _load(demo, "events")
    deaths = events["player_death"] if "player_death" in events.names else None
    enriched, kill_fields = death_events(kills_raw, deaths)
    kills = with_round(enriched, "tick")
    kills = kills.with_columns(
        pl.when(pl.col("attacker_steamid").is_null() | (pl.col("attacker_steamid") == 0))
        .then(None)
        .otherwise(pl.col("attacker_steamid").cast(pl.String))
        .alias("attacker_steam_id"),
        pl.col("victim_steamid").cast(pl.String).alias("victim_steam_id"),
    )
    kills = kills.with_columns(first_kill_flags(kills))
    att_place = places.select("tick", pl.col("steam_id").alias("attacker_steam_id"), pl.col("area").alias("attacker_area"))
    vic_place = places.select("tick", pl.col("steam_id").alias("victim_steam_id"), pl.col("area").alias("victim_area"))
    kills_df = (
        kills.join(att_place, on=["tick", "attacker_steam_id"], how="left")
        .join(vic_place, on=["tick", "victim_steam_id"], how="left")
        .sort("tick", "source_order")
        .select(
            "tick",
            pl.col("round_num").cast(pl.Int32),
            "attacker_steam_id",
            "victim_steam_id",
            "weapon",
            "seq",
            "source_order",
            "assister_steam_id",
            "assist_recorded",
            *FLAGS,
            "attacker_area",
            "victim_area",
            *[pl.col(k).cast(pl.Float32) if k in kills.columns else pl.lit(None, dtype=pl.Float32).alias(k)
              for k in ("attacker_x", "attacker_y", "attacker_z")],
            "victim_x",
            "victim_y",
            "victim_z",
            "is_first_kill",
        )
    )

    # ---- equipment ----
    # 独立于位置的取样周期；不将观察点向前或向后吸附到位置帧。
    offset = round(EQUIPMENT_SECONDS * tick_rate)
    targets = [
        fe + offset for fe, end in rounds.select("freeze_end_tick", "end_tick").iter_rows()
        if fe is not None and end is not None and fe + offset <= end
    ]
    equipment = equipment_at_ten(
        rounds, freeze_rows, _call(demo, "snapshots", ticks=targets) if targets else snaps.clear(), kills_df, tick_rate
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
            # 缺少携包记录时保留未知，交给进点判断结合同帧地点及其他持包者处理。
            (pl.col("has_bomb").cast(pl.Boolean) if "has_bomb" in snaps.columns
             else pl.lit(None, dtype=pl.Boolean).alias("has_bomb")),
            "bomb_zone",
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
        grenades_df = g.with_columns(
            # demo 里道具落点只有坐标；落点区域等有地图资料后再补（SPEC-004、SPEC-006）
            pl.lit(None, dtype=pl.String).alias("land_area"),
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

    # 主动事件和真实轨迹分开存放，换队和重开报告无需读取原文件。
    raw = with_round(events["weapon_fire"], "tick") if "weapon_fire" in events.names else None
    utility = active_throws(rounds_df, freeze_rows, with_round(shots, "tick"), raw)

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
        warnings.append(f"demo 里没有“开始下包”事件，开始下包时间按下包完成时间减去下包所需的时间（约 {PLANT_SECONDS:g} 秒）估算")

    meta = {
        "map": map_name,
        "map_version": {"build_num": header.get("build_num")},
        "parser": parser_version(),
        "kill_fields": kill_fields,
        "sample_rate_hz": SAMPLE_RATE_HZ,
        "tick_rate": tick_rate,
        "teams": [
            {"team": team, "name": team_names[team], "final_score": score[team]} for team in ("A", "B")
        ],
        "players": sorted(
            ({"steam_id": sid, "name": names.get(sid, ""), "team": team} for sid, team in team_of.items()),
            key=lambda p: (p["team"], p["name"]),
        ),
    }
    tables = {
        "rounds": rounds_df,
        "team_rounds": team_rounds_df,
        "kills": kills_df,
        "grenades": grenades_df,
        "positions": positions_df,
        "equipment": equipment,
        "utility": utility,
    }
    # 共用同一个 demo、同一份位置和事件基线。清理上传文件前，四张新表一起落盘。
    from analysis.replay import capture_replay
    from analysis.throws import capture_throws

    tables.update(capture_replay(demo, tables, meta, snaps))
    tables.update(capture_throws(demo, tables, meta, places))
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
        incomplete=end_problem is not None,
        bombsite_places_missing=not bombsite_seen,
        gear=gear,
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
    """只读名单：地图、双方队伍（A/B）和选手。上传后先用它，让玩家选研究哪一方。"""
    demo_path = Path(demo_path)
    demo = open_demo(demo_path)
    header = _load(demo, "header")
    map_name = header.get("map_name") or ""
    if not map_name:
        raise DemoError("文件损坏或不完整：读不出地图名")
    rounds = _live_rounds(demo)
    first = rounds.row(0, named=True)
    snap = _call(demo, "snapshots", ticks=[first["freeze_end_tick"]])
    snap = snap.filter(pl.col("side").is_in(list(_SIDE)), pl.col("steamid") != 0)
    roster = _load(demo, "players")
    clan = {
        str(sid): (team or "").strip()
        for sid, team in roster.select("steamid", "team_clan_name").iter_rows()
    }
    players: dict[str, list[dict[str, str]]] = {"A": [], "B": []}
    team_names: dict[str, Counter] = {"A": Counter(), "B": Counter()}
    for sid, name, side in snap.select("steamid", "name", "side").iter_rows():
        team = "A" if _SIDE[side] == CT else "B"
        players[team].append({"steam_id": str(sid), "name": _clean_name(name)})
        if clan.get(str(sid)):
            team_names[team][clan[str(sid)]] += 1
    if not players["A"] or not players["B"]:
        raise DemoError("demo 里找不到比赛选手", DemoError.NO_MATCH)
    return {
        "map": map_name,
        "teams": {
            team: {
                "name": (team_names[team].most_common(1)[0][0] if team_names[team] else None),
                "players": sorted(players[team], key=lambda p: p["name"]),
            }
            for team in ("A", "B")
        },
    }
