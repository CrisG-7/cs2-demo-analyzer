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

BUY_LABEL = {rules.PISTOL: "手枪局", rules.ECO: "eco", rules.FORCE: "force", rules.FULL: "全起"}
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
    return match.positions.filter(pl.col("area").is_in(list(rules.BOMBSITE_PLACES))).height > 0


def t_entry_seconds(match: Match) -> dict[int, float | None]:
    """每回合 T 方进点用时：第一名存活的 T 进入包点地点，或开始下包，取较早的一个。"""
    t_team = match.team_rounds.filter(pl.col("side") == "T").select("round_num", pl.col("team").alias("t_team"))
    team_of = pl.DataFrame(
        {"steam_id": [p["steam_id"] for p in match.players()], "team": [p["team"] for p in match.players()]},
        schema={"steam_id": pl.String, "team": pl.String},
    )
    use_places = bombsite_places_present(match)
    entered: dict[int, float] = {}
    if use_places:
        first = (
            match.positions.filter(pl.col("is_alive"), pl.col("area").is_in(list(rules.BOMBSITE_PLACES)))
            .join(team_of, on="steam_id")
            .join(t_team, on="round_num")
            .filter(pl.col("team") == pl.col("t_team"))
            .group_by("round_num")
            .agg(pl.col("seconds").min())
        )
        entered = dict(first.iter_rows())
    out: dict[int, float | None] = {}
    for rn, fe, plant in match.rounds.select("round_num", "freeze_end_tick", "plant_tick").iter_rows():
        candidates = []
        if rn in entered:
            candidates.append(float(entered[rn]))
        if plant is not None:
            candidates.append((plant - fe) / match.tick_rate)
        out[rn] = min(candidates) if candidates else None
    return out


def round_table(match: Match) -> pl.DataFrame:
    """核对表的每一行（未格式化的值）。"""
    tr = match.team_rounds
    a = tr.filter(pl.col("team") == "A").select("round_num", pl.col("side").alias("a_side"), pl.col("equipment_value").alias("a_value"), pl.col("buy_type").alias("a_buy"))
    b = tr.filter(pl.col("team") == "B").select("round_num", pl.col("equipment_value").alias("b_value"), pl.col("buy_type").alias("b_buy"))
    entry = t_entry_seconds(match)
    df = match.rounds.join(a, on="round_num", how="left").join(b, on="round_num", how="left").sort("round_num")
    secs = [entry.get(rn) for rn in df["round_num"].to_list()]
    return df.with_columns(
        pl.Series("t_entry_seconds", secs, dtype=pl.Float64),
        pl.Series("t_tempo", [rules.classify_tempo(s) for s in secs], dtype=pl.String),
    )


def _money(v: int | None) -> str:
    return "—" if v is None else f"${v:,}"


def render_checklist(match: Match, notes: list[str] | None = None) -> str:
    """notes：解析时发现的注意事项（命令 2 从解析进程拿到后传进来）。"""
    table = round_table(match)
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
        "判断标准（初始标准，阈值见 backend/analysis/rules.py）：",
        "",
        f"- 手枪局：第 {'、'.join(map(str, sorted(rules.PISTOL_ROUNDS)))} 回合；加时回合不算",
        f"- 购买类型：冻结时间结束时全队装备价值合计，低于 ${rules.FORCE_MIN_VALUE:,} 为 eco，"
        f"${rules.FORCE_MIN_VALUE:,} 至 ${rules.FULL_MIN_VALUE - 1:,} 为 force，${rules.FULL_MIN_VALUE:,} 及以上为全起",
        f"- T 方进点用时：从冻结时间结束算起，第一名 T 进入包点地点（{'、'.join(sorted(rules.BOMBSITE_PLACES))}）或开始下包，取较早的一个",
        f"- T 方节奏：{rules.FAST_MAX_SECONDS:g} 秒以内为快攻，{rules.FAST_MAX_SECONDS:g} 至 {rules.NORMAL_MAX_SECONDS:g} 秒为常规，"
        f"超过 {rules.NORMAL_MAX_SECONDS:g} 秒为慢打；回合结束前没人进包点也没下包为未进点",
    ]
    notes = list(notes or [])
    if not bombsite_places_present(match) and NO_BOMBSITE_NOTE not in notes:
        notes.append(NO_BOMBSITE_NOTE)
    if notes:
        lines += ["", "注意：", ""] + [f"- {n}" for n in notes]
    lines += [
        "",
        "| 回合号 | 胜方 | 获胜方式 | A 的阵营 | A 的装备价值 | A 的购买类型 | B 的装备价值 | B 的购买类型 | T 方进点用时（秒） | T 方节奏 | 下包点 |",
        "|---:|:---:|---|:---:|---:|---|---:|---|---:|---|:---:|",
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
                    _money(r["a_value"]),
                    BUY_LABEL.get(r["a_buy"] or "", r["a_buy"] or "—"),
                    _money(r["b_value"]),
                    BUY_LABEL.get(r["b_buy"] or "", r["b_buy"] or "—"),
                    "—" if secs is None else f"{secs:.1f}",
                    TEMPO_LABEL[r["t_tempo"]],
                    r["bomb_site"] or "—",
                ]
            )
            + " |"
        )
    return "\n".join(lines) + "\n"


def write_checklist(match_dir: str | Path, out_file: str | Path, notes: list[str] | None = None) -> Path:
    out = Path(out_file)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(render_checklist(load_match(match_dir), notes), encoding="utf-8")
    return out
