"""报告页的数据：概览、经济和回合详情（SPEC-003）。

都从比赛明细（Parquet 和 meta.json）算出。只写代号（A / B、full、ct_win 等），
队名和文字由页面按语言显示。判断标准在 analysis/rules.py。
"""

from __future__ import annotations

import json
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path
from typing import Any

import polars as pl

from analysis import rules
from analysis.death_events import FLAGS, group_deaths, read_deaths, round_events
from analysis.plant import plant_info
from analysis.radar import MAPS
from analysis.weapons import weapon_key, weapon_name

# 报告里购买类型的排列顺序
BUY_ORDER = (rules.FULL, rules.HALF, rules.FORCE, rules.ECO, rules.PISTOL)

# 没有正常起枪的买法
LOW_BUYS = frozenset({rules.ECO, rules.HALF, rules.FORCE})

# 基础报告或进阶数据结构、标定变了就加 1。存下来的旧报告打开时按新的重算。
REPORT_VERSION = 13


def player_names(roster):
    counts = Counter(p["name"].casefold() for p in roster)
    # 预留全部原名，包括昵称本身已经带有区分后缀的选手。
    used = set(counts)
    names = {}
    for i, player in enumerate(roster, 1):
        name = player["name"]
        if counts[name.casefold()] > 1:
            suffix = i
            while f"{name} · #{suffix}".casefold() in used:
                suffix += 1
            name = f"{name} · #{suffix}"
            used.add(name.casefold())
        names[player["steam_id"]] = name
    return names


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
# 研究对象的视角：半场比分、手枪局、每种买法、关键经济局
# ---------------------------------------------------------------------------


def build_report(overview: dict[str, Any], focus: str) -> dict[str, Any]:
    rounds = overview["rounds"]
    by_num = {r["round"]: r for r in rounds}
    return {
        "version": REPORT_VERSION,
        "halves": _half_scores(overview, by_num, focus),
        "pistols": [{"round": r["round"], "winner": r["winner"]} for r in rounds if r["pistol"]],
        "buys": [_buy(buy, [r for r in rounds if r["teams"][focus]["buy"] == buy], focus) for buy in BUY_ORDER],
        "key_rounds": key_rounds(rounds, focus),
    }


def up_to_date(report: dict[str, Any], overview: dict[str, Any], focus: str) -> dict[str, Any]:
    """存下来的报告。是旧版本算的就重算，不用重新上传。"""
    return report if report.get("version") == REPORT_VERSION else build_report(overview, focus)


def key_rounds(rounds: list[dict[str, Any]], focus: str) -> list[dict[str, Any]]:
    """关键经济局和原因（SPEC-003 补充细节第 5 条）。

    只列两类：研究对象没有正常起枪的回合；研究对象全起，却输给对方 eco、半起或强起的回合（被翻盘）。
    每个原因是一个代号，被翻盘时带上对方的买法，连输时带上回合数。平局的回合不算输。
    """
    opponent = other_team(focus)

    def buys(r: dict[str, Any]) -> tuple[str, str]:
        return r["teams"][focus]["buy"], r["teams"][opponent]["buy"]

    def was_upset(r: dict[str, Any]) -> bool:
        mine, theirs = buys(r)
        return r["winner"] == opponent and mine == rules.FULL and theirs in LOW_BUYS

    found = []
    previous: dict[str, Any] | None = None  # 同一半场的上一回合
    streak = 0  # 同一半场里，到上一回合为止连输了几回合
    opponent_score = 0
    for r in rounds:
        rn = r["round"]
        if previous is not None and rules.half_of(previous["round"]) != rules.half_of(rn):
            previous, streak = None, 0

        mine, theirs = buys(r)
        upset = was_upset(r)
        reasons: list[dict[str, Any]] = []
        if upset:
            reasons.append({"key": "upset_by", "buy": theirs})
        elif mine in LOW_BUYS:
            if r["winner"] == focus and theirs == rules.FULL:
                reasons.append({"key": "upset_win"})
            if previous is not None and previous["winner"] == opponent:
                if previous["pistol"]:
                    reasons.append({"key": "lost_pistol"})
                if was_upset(previous):
                    reasons.append({"key": "full_upset_before"})
                if buys(previous) == (rules.FULL, rules.FULL):
                    reasons.append({"key": "full_lost_before"})
            if streak >= rules.LOSING_STREAK_ROUNDS:
                reasons.append({"key": "losing_streak", "count": streak})
        if upset or mine in LOW_BUYS:
            if rules.is_last_round_of_half(rn):
                reasons.append({"key": "last_round_of_half"})
            if rn <= rules.REGULATION_ROUNDS and opponent_score == rules.NEAR_MATCH_POINT_SCORE:
                reasons.append({"key": "opponent_on_11"})
            if opponent_score == rules.match_point_score(rn):
                reasons.append({"key": "opponent_match_point"})
            found.append({"round": rn, "reasons": reasons})

        lost = r["winner"] == opponent
        streak = streak + 1 if lost else 0
        opponent_score += lost
        previous = r
    return found


def _count(rounds: list[dict[str, Any]], focus: str) -> dict[str, int]:
    """胜负。平局的回合（没有胜方）不算胜也不算负。"""
    return {
        "wins": sum(r["winner"] == focus for r in rounds),
        "losses": sum(r["winner"] == other_team(focus) for r in rounds),
    }


def _buy(buy: str, rounds: list[dict[str, Any]], focus: str) -> dict[str, Any]:
    return {"buy": buy, "rounds": [r["round"] for r in rounds], **_count(rounds, focus)}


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
    rounds = pl.read_parquet(d / "rounds.parquet")
    previous = rounds.filter(pl.col("round_num") <= round_num)
    found = previous.filter(this_round)
    if found.height == 0:
        return None
    r = found.row(0, named=True)
    meta = read_meta(d)

    zero, end = r.get("freeze_end_tick"), r.get("end_tick")
    hz = meta.get("tick_rate")
    version = (meta.get("map_version") or {}).get("build_num")
    radar = MAPS.get(meta.get("map")) if version in (None, 10955) else None

    def seconds(tick: int | None) -> float | None:
        if tick is None or zero is None or not hz or hz <= 0:
            return None
        elapsed = Decimal(tick - zero) / Decimal(str(hz))
        return float(elapsed.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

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
    names = player_names(meta["players"])

    def player(steam_id: str | None) -> dict[str, Any] | None:
        p = players.get(steam_id or "")
        return p and {"name": names[steam_id], "side": teams[p["team"]]["side"]}

    table = read_deaths(d)
    events = group_deaths(table, rounds.to_dicts(), players)[round_num]
    incomplete = False
    fields = meta.get("kill_fields", {})
    kills = []
    targets = []
    untimed = []
    for k in round_events(r, events, meta):
        if k["round_num"] is None:
            incomplete = True
            continue
        cause = k["cause"]
        if not k["victim_steam_id"] or (cause == "kill" and not k["attacker_steam_id"]):
            incomplete = True
        raw = k.get("weapon") if cause == "kill" else None
        event = {
            "seq": k["seq"],
            **({"order_unknown": True} if k.get("order_unknown") else {}),
            "seconds": seconds(k["tick"]),
            "cause": cause,
            "attacker": player(k["attacker_steam_id"]) if cause == "kill" else None,
            "victim": player(k["victim_steam_id"]),
            "weapon": weapon_name(raw) or None,
            "weapon_key": weapon_key(raw) or None,
            **{key: k.get(key) if cause == "kill" and fields.get(key, True) else None for key in FLAGS},
        }
        if event["seconds"] is None:
            # 局号明确但时刻缺失的事件单列，不能塞入已排序的击杀流。
            incomplete = True
            untimed.append(event)
            continue
        kills.append(event)
        target = None
        if end is not None and zero <= k["tick"] <= end:
            target = {
                "seconds": (k["tick"] - zero) / hz,
                "player": k["attacker_steam_id"] if cause == "kill" else None,
            }
            if radar and radar.split is not None:
                prefix = "attacker_" if target["player"] else "victim_"
                point = radar.project(*(k.get(prefix + axis) for axis in "xyz"))
                if point:
                    target["eventFloor"] = point[2]
        targets.append(target)
    plant = plant_info(r)
    return {
        "round": round_num,
        "winner": r["winner"],
        "win_reason": r["win_reason"],
        "score": {team: (previous["winner"] == team).sum() for team in ("A", "B")},
        "end_seconds": seconds(r["end_tick"]),
        "bomb_site": plant.site,
        "planted": plant.planted,
        "plant_seconds": seconds(plant.tick),
        "plant_recorded": plant.recorded,
        "plant_estimated": plant.estimated,
        "teams": teams,
        "kills_recorded": table is not None,
        "kills_incomplete": incomplete,
        "kill_targets": targets,
        "untimed_kills": untimed,
        "kills": kills,
    }
