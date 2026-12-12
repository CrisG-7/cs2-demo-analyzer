"""报告页的数据：概览、经济和回合详情（SPEC-003）。

都从比赛明细（Parquet 和 meta.json）算出。只写代号（A / B、full、ct_win 等），
队名和文字由页面按语言显示。判断标准在 analysis/rules.py。
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

import polars as pl

from analysis import rules
from analysis.weapons import weapon_name

# 报告里购买类型的排列顺序
BUY_ORDER = (rules.FULL, rules.HALF, rules.FORCE, rules.ECO, rules.PISTOL)

# 回合结束后、冻结时间里“武器 world、自己杀自己”的记录是选手离开服务器，不是击杀。
LEFT_SERVER_WEAPON = "world"
C4_WEAPON = "planted_c4"


def other_team(team: str) -> str:
    return "B" if team == "A" else "A"


def _average(total: int, players: int) -> int | None:
    """全队合计折算成人均，取整到美元（和 0.2.0 的核对表一致）。没有人在场时为空。"""
    return round(total / players) if players > 0 else None


def read_meta(match_dir: str | Path) -> dict[str, Any]:
    return json.loads((Path(match_dir) / "meta.json").read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# 概览：和研究哪一方无关，一场比赛算一次
# ---------------------------------------------------------------------------


def build_overview(match_dir: str | Path) -> dict[str, Any]:
    """每回合的胜方、双方阵营、购买类型和人均装备价值，以及按半场的分段。"""
    d = Path(match_dir)
    teams_of: dict[int, dict[str, Any]] = {}
    team_rounds = pl.read_parquet(d / "team_rounds.parquet")
    for r in team_rounds.iter_rows(named=True):
        teams_of.setdefault(r["round_num"], {})[r["team"]] = {
            "side": r["side"],
            "buy": r["buy_type"],
            "equipment": _average(r["equipment_value"], r["player_count"]),
        }

    rounds: list[dict[str, Any]] = []
    sections: list[dict[str, Any]] = []
    for r in pl.read_parquet(d / "rounds.parquet").sort("round_num").iter_rows(named=True):
        rn = r["round_num"]
        rounds.append(
            {
                "round": rn,
                "pistol": rules.is_pistol_round(rn),
                "winner": r["winner"],
                "win_reason": r["win_reason"],
                "teams": teams_of[rn],
            }
        )
        overtime, half = rules.half_of(rn)
        if not sections or (sections[-1]["overtime"], sections[-1]["half"]) != (overtime, half):
            sides = {team: teams_of[rn][team]["side"] for team in ("A", "B")}
            sections.append({"overtime": overtime, "half": half, "sides": sides, "rounds": []})
        sections[-1]["rounds"].append(rn)
    return {"sections": sections, "rounds": rounds}


# ---------------------------------------------------------------------------
# 研究对象的视角：半场比分、手枪局、每种买法、5 种经济情境
# ---------------------------------------------------------------------------


def build_report(overview: dict[str, Any], focus: str) -> dict[str, Any]:
    rounds = overview["rounds"]
    by_num = {r["round"]: r for r in rounds}
    return {
        "halves": _half_scores(overview, by_num, focus),
        "pistols": [{"round": r["round"], "winner": r["winner"]} for r in rounds if r["pistol"]],
        "buys": [
            {"buy": buy, **_count([r for r in rounds if r["teams"][focus]["buy"] == buy], focus)}
            for buy in BUY_ORDER
        ],
        "situations": [
            _situation(key, [by_num[rn] for rn in nums], focus)
            for key, nums in economy_situations(rounds, focus).items()
        ],
    }


def economy_situations(rounds: list[dict[str, Any]], focus: str) -> dict[str, list[int]]:
    """5 种关键经济局各有哪些回合（SPEC-003 补充细节第 5 条）。"""
    opponent = other_team(focus)
    winner = {r["round"]: r["winner"] for r in rounds}

    def same_half(a: int, b: int) -> bool:
        return rules.half_of(a) == rules.half_of(b)

    def lost(rn: int) -> bool:
        return winner.get(rn) == opponent

    def after_losing_streak(rn: int) -> bool:
        before = range(rn - rules.LOSING_STREAK_ROUNDS, rn)
        return not rules.is_pistol_round(rn) and all(same_half(p, rn) and lost(p) for p in before)

    def opponent_buy(r: dict[str, Any]) -> str:
        return r["teams"][opponent]["buy"]

    nums = list(winner)
    return {
        "after_pistol_loss": [n for n in nums if rules.is_pistol_round(n - 1) and lost(n - 1)],
        "third_after_pistol_win": [n for n in nums if rules.is_pistol_round(n - 2) and winner.get(n - 2) == focus],
        "after_losing_streak": [n for n in nums if after_losing_streak(n)],
        "opponent_eco": [r["round"] for r in rounds if opponent_buy(r) == rules.ECO],
        "opponent_force_or_half": [r["round"] for r in rounds if opponent_buy(r) in (rules.FORCE, rules.HALF)],
    }


def _count(rounds: list[dict[str, Any]], focus: str) -> dict[str, int]:
    """回合数和胜负。平局的回合（没有胜方）不算胜也不算负。"""
    return {
        "rounds": len(rounds),
        "wins": sum(r["winner"] == focus for r in rounds),
        "losses": sum(r["winner"] == other_team(focus) for r in rounds),
    }


def _situation(key: str, rounds: list[dict[str, Any]], focus: str) -> dict[str, Any]:
    bought = Counter(r["teams"][focus]["buy"] for r in rounds)
    counts = _count(rounds, focus)
    return {
        "key": key,
        "rounds": [r["round"] for r in rounds],
        "buys": [{"buy": buy, "count": bought[buy]} for buy in BUY_ORDER if bought[buy]],
        "wins": counts["wins"],
        "losses": counts["losses"],
    }


def _half_scores(overview: dict[str, Any], by_num: dict[int, dict[str, Any]], focus: str) -> list[dict[str, Any]]:
    """上半场、下半场各一格；有加时就把全部加时合成一格，阵营为空。"""
    cells: list[dict[str, Any]] = []
    overtime_rounds: list[dict[str, Any]] = []
    for section in overview["sections"]:
        rounds = [by_num[rn] for rn in section["rounds"]]
        if section["overtime"]:
            overtime_rounds += rounds
        else:
            cells.append({"half": section["half"], "side": section["sides"][focus], **_count(rounds, focus)})
    if overtime_rounds:
        cells.append({"half": None, "side": None, **_count(overtime_rounds, focus)})
    return cells


# ---------------------------------------------------------------------------
# 回合详情：点开时从比赛明细里查
# ---------------------------------------------------------------------------


def round_detail(match_dir: str | Path, round_num: int) -> dict[str, Any] | None:
    """一个回合的购买、击杀顺序、下包和结束。没有这个回合时返回 None。"""
    d = Path(match_dir)
    this_round = pl.col("round_num") == round_num
    found = pl.read_parquet(d / "rounds.parquet").filter(this_round)
    if found.height == 0:
        return None
    r = found.row(0, named=True)
    meta = read_meta(d)

    def seconds(tick: int | None) -> float | None:
        return None if tick is None else round((tick - r["freeze_end_tick"]) / meta["tick_rate"], 2)

    teams = {
        t["team"]: {
            "side": t["side"],
            "buy": t["buy_type"],
            "equipment_total": t["equipment_value"],
            "equipment": _average(t["equipment_value"], t["player_count"]),
            "money": _average(t["money"], t["player_count"]),
        }
        for t in pl.read_parquet(d / "team_rounds.parquet").filter(this_round).iter_rows(named=True)
    }
    players = {p["steam_id"]: p for p in meta["players"]}

    def player(steam_id: str | None) -> dict[str, Any] | None:
        p = players.get(steam_id or "")
        return p and {"name": p["name"], "side": teams[p["team"]]["side"]}

    kills = []
    for k in pl.read_parquet(d / "kills.parquet").filter(this_round).iter_rows(named=True):
        self_inflicted = k["attacker_steam_id"] in (None, k["victim_steam_id"])
        in_play = r["freeze_end_tick"] <= k["tick"] <= r["end_tick"]
        if self_inflicted and k["weapon"] == LEFT_SERVER_WEAPON and not in_play:
            continue
        cause = "c4" if k["weapon"] == C4_WEAPON else "suicide" if self_inflicted else "kill"
        kills.append(
            {
                "seconds": seconds(k["tick"]),
                "cause": cause,
                "attacker": player(k["attacker_steam_id"]) if cause == "kill" else None,
                "victim": player(k["victim_steam_id"]),
                "weapon": weapon_name(k["weapon"]) if cause == "kill" else None,
                "headshot": cause == "kill" and k["headshot"],
            }
        )
    return {
        "round": round_num,
        "winner": r["winner"],
        "win_reason": r["win_reason"],
        "end_seconds": seconds(r["end_tick"]),
        "bomb_site": r["bomb_site"],
        "plant_seconds": seconds(r["plant_tick"]),
        "teams": teams,
        "kills": kills,
    }
