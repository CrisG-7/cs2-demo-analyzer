"""从比赛明细算出逐回合的购买类型和 T 方节奏，生成核对表（SPEC-002 命令 2）。

判断标准都在 analysis/rules.py。这里只读 Parquet，不改它。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import polars as pl

from analysis import rules
from analysis.demo_parser import NO_BOMBSITE_NOTE

BUY_LABEL = {rules.PISTOL: "手枪局", rules.ECO: "eco", rules.HALF: "半起", rules.FORCE: "强起", rules.FULL: "全起"}
TEMPO_LABEL = {rules.FAST: "快攻", rules.NORMAL: "常规", rules.SLOW: "慢打", rules.NO_ENTRY: "未进点"}
REASON_LABEL = {
    "terrorists_win": "CT 全部阵亡",
    "ct_win": "T 全部阵亡",
    "target_bombed": "炸弹爆炸",
    "bomb_defused": "拆除炸弹",
    "target_saved": "时间耗尽",
    "t_surrender": "T 方投降",
    "ct_surrender": "CT 方投降",
    "round_draw": "平局",
}


@dataclass
class Match:
    dir: Path
    meta: dict[str, Any]
    rounds: pl.DataFrame
    team_rounds: pl.DataFrame
    kills: pl.DataFrame
    grenades: pl.DataFrame
    positions: pl.DataFrame

    @property
    def tick_rate(self) -> float:
        return float(self.meta["tick_rate"])

    def team_name(self, team: str) -> str:
        for t in self.meta["teams"]:
            if t["team"] == team and t.get("name"):
                return t["name"]
        return f"队伍 {team}"

    def players(self, team: str | None = None) -> list[dict[str, str]]:
        return [p for p in self.meta["players"] if team is None or p["team"] == team]


def load_match(match_dir: str | Path) -> Match:
    d = Path(match_dir)
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
    return Match(
        dir=d,
        meta=meta,
        rounds=pl.read_parquet(d / "rounds.parquet"),
        team_rounds=pl.read_parquet(d / "team_rounds.parquet"),
        kills=pl.read_parquet(d / "kills.parquet"),
        grenades=pl.read_parquet(d / "grenades.parquet"),
        positions=pl.read_parquet(d / "positions.parquet"),
    )


def bombsite_places_present(match: Match) -> bool:
    """demo 里有没有包点地点名（BombsiteA、BombsiteB）。"""
    return match.positions.filter(pl.col("area").is_in(list(rules.BOMBSITE_PLACES))).height > 0


def t_entry_seconds(match: Match) -> dict[int, float | None]:
    """每回合 T 方进点用时（秒），取下面三种情况最早出现的一刻：

    1. 带 C4 的 T 进入包点区域；
    2. 至少 rules.ENTRY_MIN_T_IN_SITE 名存活的 T 同时在同一个包点区域里（带不带 C4 都算）；
    3. 开始下包。

    包点区域是地点名 BombsiteA、BombsiteB（positions.area），“同一个包点区域”就是地点名相同。
    C4 掉在地上或正在传递时没人带，只能靠第 2、3 种。
    """
    t_team = match.team_rounds.filter(pl.col("side") == "T").select("round_num", pl.col("team").alias("t_team"))
    team_of = pl.DataFrame(
        {"steam_id": [p["steam_id"] for p in match.players()], "team": [p["team"] for p in match.players()]},
        schema={"steam_id": pl.String, "team": pl.String},
    )
    in_site = (
        match.positions.filter(pl.col("is_alive"), pl.col("area").is_in(list(rules.BOMBSITE_PLACES)))
        .join(team_of, on="steam_id")
        .join(t_team, on="round_num")
        .filter(pl.col("team") == pl.col("t_team"))
    )
    carrier = in_site.filter(pl.col("has_bomb")).group_by("round_num").agg(pl.col("seconds").min())
    group = (
        in_site.group_by("round_num", "tick", "area")
        .agg(pl.len().alias("t_in_site"), pl.col("seconds").first())
        .filter(pl.col("t_in_site") >= rules.ENTRY_MIN_T_IN_SITE)
        .group_by("round_num")
        .agg(pl.col("seconds").min())
    )
    by_carrier = dict(carrier.iter_rows())
    by_group = dict(group.iter_rows())
    out: dict[int, float | None] = {}
    for rn, fe, plant in match.rounds.select("round_num", "freeze_end_tick", "plant_tick").iter_rows():
        candidates = [float(d[rn]) for d in (by_carrier, by_group) if rn in d]
        if plant is not None:
            candidates.append((plant - fe) / match.tick_rate)
        out[rn] = min(candidates) if candidates else None
    return out


def round_table(match: Match, gear: list[dict] | None = None) -> pl.DataFrame:
    """核对表的每一行（未格式化的值）。gear：买完以后每队的长枪数和护甲数。"""

    def team_cols(team: str) -> pl.DataFrame:
        t = team.lower()
        return match.team_rounds.filter(pl.col("team") == team).select(
            "round_num",
            pl.col("side").alias(f"{t}_side"),
            pl.col("player_count").alias(f"{t}_players"),
            (pl.col("equipment_value") / pl.col("player_count")).alias(f"{t}_equipment_pp"),
            (pl.col("money") / pl.col("player_count")).alias(f"{t}_money_pp"),
            pl.col("buy_type").alias(f"{t}_buy"),
        )

    df = (
        match.rounds.join(team_cols("A"), on="round_num", how="left")
        .join(team_cols("B"), on="round_num", how="left")
        .drop("b_side")
        .sort("round_num")
    )
    if gear:
        g = pl.DataFrame(gear, schema={"round_num": pl.Int32, "team": pl.String, "long_guns": pl.Int32, "armor": pl.Int32})
        for team in ("A", "B"):
            t = team.lower()
            df = df.join(
                g.filter(pl.col("team") == team).select(
                    "round_num", pl.col("long_guns").alias(f"{t}_long_guns"), pl.col("armor").alias(f"{t}_armor")
                ),
                on="round_num",
                how="left",
            )
    entry = t_entry_seconds(match)
    secs = [entry.get(rn) for rn in df["round_num"].to_list()]
    return df.with_columns(
        pl.Series("t_entry_seconds", secs, dtype=pl.Float64),
        pl.Series("t_tempo", [rules.classify_tempo(s) for s in secs], dtype=pl.String),
    )


def _money(v: float | None) -> str:
    return "—" if v is None else f"${round(v):,}"


def _gear(long_guns: int | None, armor: int | None) -> str:
    return "—" if long_guns is None or armor is None else f"{long_guns} / {armor}"


def render_checklist(match: Match, notes: list[str] | None = None, gear: list[dict] | None = None) -> str:
    """notes：解析时发现的注意事项；gear：每队的长枪数和护甲数。都由命令 2 从解析进程拿到后传进来。"""
    table = round_table(match, gear)
    score_a = next(t["final_score"] for t in match.meta["teams"] if t["team"] == "A")
    score_b = next(t["final_score"] for t in match.meta["teams"] if t["team"] == "B")
    lines = [
        f"# 逐回合核对表：{match.dir.name}",
        "",
        f"- 地图：{match.meta['map']}",
        f"- 比分：A {score_a} : {score_b} B",
        "- A = 第一回合打 CT 的一方，整场不变（换边后也不变）",
    ]
    for team in ("A", "B"):
        names = "、".join(p["name"] for p in match.players(team))
        lines.append(f"- 队伍 {team}：{match.team_name(team)}（{names}）")
    lines += [
        "",
        "判断标准（当前标准，阈值见 backend/analysis/rules.py）：",
        "",
        f"- 手枪局：第 {'、'.join(map(str, sorted(rules.PISTOL_ROUNDS)))} 回合；加时回合不算",
        f"- 手枪局后一回合（第 {'、'.join(map(str, sorted(rules.PISTOL_FOLLOWUP_ROUNDS)))} 回合）：赢下手枪局的一方一律记为全起，"
        "不看金额；输掉的一方按下面的标准照常判断",
        "- 购买类型（手枪局以外）：看买完以后（购买时间结束时，算上冻结时间结束后买的东西，不算捡来的枪和击杀奖励）"
        "的人均装备价值和人均剩余金钱（全队合计 ÷ 冻结时间结束时的在场人数）。"
        f"人均装备价值 ${rules.FULL_MIN_EQUIPMENT:,} 及以上为全起；低于 ${rules.ECO_MAX_EQUIPMENT:,} 为 eco；"
        f"${rules.ECO_MAX_EQUIPMENT:,} 至 ${rules.FULL_MIN_EQUIPMENT - 1:,} 之间时，人均剩余金钱 ${rules.HALF_MIN_MONEY:,} 及以上为半起，"
        "否则为强起",
        "- T 方进点用时：从冻结时间结束算起，取下面三种情况最早出现的一刻：带 C4 的 T 进入包点区域；"
        f"至少 {rules.ENTRY_MIN_T_IN_SITE} 名存活的 T 同时在同一个包点区域里（带不带 C4 都算）；开始下包。"
        f"包点区域指 demo 的地点名 {'、'.join(sorted(rules.BOMBSITE_PLACES))}",
        f"- T 方节奏：{rules.FAST_MAX_SECONDS:g} 秒以内为快攻，{rules.FAST_MAX_SECONDS:g} 至 {rules.NORMAL_MAX_SECONDS:g} 秒为常规，"
        f"超过 {rules.NORMAL_MAX_SECONDS:g} 秒为慢打；三种情况都没出现为未进点",
        "- 长枪数 / 护甲数：和装备价值一样按买完以后计的人数。长枪是步枪和狙击枪（捡来的不算），护甲包括半甲和全甲。只用来帮助核对，不参与判断",
    ]
    notes = list(notes or [])
    if not bombsite_places_present(match) and NO_BOMBSITE_NOTE not in notes:
        notes.append(NO_BOMBSITE_NOTE)
    if notes:
        lines += ["", "注意：", ""] + [f"- {n}" for n in notes]
    lines += [
        "",
        "| 回合号 | 胜方 | 获胜方式 | A 的阵营 | A 的人均装备价值 | A 的人均剩余金钱 | A 的长枪数 / 护甲数 | A 的购买类型 "
        "| B 的人均装备价值 | B 的人均剩余金钱 | B 的长枪数 / 护甲数 | B 的购买类型 | T 方进点用时（秒） | T 方节奏 | 下包点 |",
        "|---:|:---:|---|:---:|---:|---:|:---:|---|---:|---:|:---:|---|---:|---|:---:|",
    ]
    for r in table.iter_rows(named=True):
        secs = r["t_entry_seconds"]
        lines.append(
            "| "
            + " | ".join(
                [
                    str(r["round_num"]),
                    r["winner"] or "—",
                    REASON_LABEL.get(r["win_reason"] or "", r["win_reason"] or "—"),
                    r["a_side"] or "—",
                    _money(r["a_equipment_pp"]),
                    _money(r["a_money_pp"]),
                    _gear(r.get("a_long_guns"), r.get("a_armor")),
                    BUY_LABEL.get(r["a_buy"] or "", r["a_buy"] or "—"),
                    _money(r["b_equipment_pp"]),
                    _money(r["b_money_pp"]),
                    _gear(r.get("b_long_guns"), r.get("b_armor")),
                    BUY_LABEL.get(r["b_buy"] or "", r["b_buy"] or "—"),
                    "—" if secs is None else f"{secs:.1f}",
                    TEMPO_LABEL[r["t_tempo"]],
                    r["bomb_site"] or "—",
                ]
            )
            + " |"
        )
    return "\n".join(lines) + "\n"


def write_checklist(
    match_dir: str | Path, out_file: str | Path, notes: list[str] | None = None, gear: list[dict] | None = None
) -> Path:
    out = Path(out_file)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_checklist(load_match(match_dir), notes, gear), encoding="utf-8")
    return out
