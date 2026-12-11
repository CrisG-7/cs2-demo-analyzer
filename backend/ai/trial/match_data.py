"""把一场比赛的明细整理成发给模型的数据。

只用 0.2.0 算得出的内容：比分、每回合胜负、双方购买类型和结果、T 方节奏、
每名选手的击杀和死亡、首杀和首死、狙击枪击杀、道具投掷数。
选手只用游戏名，不发 Steam ID。
"""

from __future__ import annotations

import json
from typing import Any

import polars as pl

from analysis.checklist import Match, round_table

SNIPER_WEAPONS = frozenset({"awp", "ssg08", "g3sg1", "scar20"})
GRENADE_TYPES = ("smoke", "flashbang", "he", "molotov", "decoy")


def build_match_data(match: Match, research_team: str = "A") -> dict[str, Any]:
    opponent = "B" if research_team == "A" else "A"
    table = round_table(match)
    rounds = []
    for r in table.iter_rows(named=True):
        rounds.append(
            {
                "round": r["round_num"],
                "A_side": r["a_side"],
                "winner": r["winner"],
                "win_reason": r["win_reason"],
                "A_buy": r["a_buy"],
                "A_equipment_per_player": round(r["a_equipment_pp"]),
                "A_money_per_player": round(r["a_money_pp"]),
                "B_buy": r["b_buy"],
                "B_equipment_per_player": round(r["b_equipment_pp"]),
                "B_money_per_player": round(r["b_money_pp"]),
                "T_tempo": r["t_tempo"],
                "T_entry_seconds": None if r["t_entry_seconds"] is None else round(r["t_entry_seconds"], 1),
                "bomb_site": r["bomb_site"],
                "score_after": f"{r['score_a']}:{r['score_b']}",
            }
        )

    team_of = {p["steam_id"]: p["team"] for p in match.players()}
    kills = match.kills.with_columns(
        pl.col("attacker_steam_id").replace_strict(team_of, default=None).alias("attacker_team"),
        pl.col("victim_steam_id").replace_strict(team_of, default=None).alias("victim_team"),
    )
    grenades = match.grenades
    players = []
    for p in match.players():
        sid = p["steam_id"]
        mine = kills.filter(pl.col("attacker_steam_id") == sid)
        enemy_kills = mine.filter(pl.col("victim_team") != pl.col("attacker_team"))
        thrown = grenades.filter(pl.col("thrower_steam_id") == sid)
        players.append(
            {
                "name": p["name"],
                "team": p["team"],
                "kills": enemy_kills.height,
                "deaths": kills.filter(pl.col("victim_steam_id") == sid).height,
                "first_kills": mine.filter(pl.col("is_first_kill")).height,
                "first_deaths": kills.filter(pl.col("is_first_kill") & (pl.col("victim_steam_id") == sid)).height,
                "sniper_kills": enemy_kills.filter(pl.col("weapon").is_in(list(SNIPER_WEAPONS))).height,
                "grenades_thrown": {t: thrown.filter(pl.col("type") == t).height for t in GRENADE_TYPES},
            }
        )

    teams = {t["team"]: t for t in match.meta["teams"]}
    return {
        "map": match.meta["map"],
        "research_team": research_team,
        "opponent_team": opponent,
        "teams": {
            team: {"name": match.team_name(team), "final_score": teams[team]["final_score"]} for team in ("A", "B")
        },
        "round_count": len(rounds),
        "rounds": rounds,
        "players": players,
    }


def to_prompt_json(data: dict[str, Any]) -> str:
    return json.dumps(data, ensure_ascii=False, separators=(",", ":"))
