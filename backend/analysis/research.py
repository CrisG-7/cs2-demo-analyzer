"""同场报告的研究名单和关键经济段。每次按可用明细求证，不向旧报告回填推算金额。"""

from pathlib import Path

import polars as pl

from analysis.report import other_team, player_names, read_meta


def research(directory: Path | None, overview: dict, focus: str) -> dict:
    roster = []
    balances = {}
    if directory:
        try:
            players = read_meta(directory)["players"]
            names = player_names(players)
            roster = [{"id": p["steam_id"], "name": names[p["steam_id"]], "team": p["team"]} for p in players]
        except (OSError, ValueError, KeyError, TypeError):
            pass
        try:
            rows = pl.read_parquet(directory / "team_rounds.parquet")
            for row in rows.iter_rows(named=True):
                if row.get("team") == focus and (n := row.get("player_count")) and n > 0:
                    balances[row["round_num"]] = (row.get("cash_before"), row.get("money"), n)
        except (OSError, pl.exceptions.PolarsError, KeyError, TypeError):
            pass
    return {"roster": roster, **economic_decisions(overview, focus, balances)}


def economic_decisions(overview, focus, balances):
    """先在原半场内识别选局理由，再对段排名。背景 eco 只有独立命中时才成为关键行。"""
    opponent = other_team(focus)
    by_round = {r["round"]: r for r in overview["rounds"]}
    segments = []
    incomplete = []
    for section in overview["sections"]:
        numbers = section["rounds"]
        scope = set(numbers)

        def buy(rn):
            return by_round[rn]["teams"][focus].get("buy")

        last = None
        covered_until = 0
        for rn in numbers:
            row = by_round[rn]
            winner = row.get("winner")
            choices = row["teams"]
            won_upset = (winner in choices and choices[winner].get("buy") in ("force", "eco")
                         and choices[other_team(winner)].get("buy") == "full")
            key = {"round": rn}
            if won_upset:
                key["upset"] = winner
                a, b = (choices[t].get("equipment") for t in "AB")
                key["gap"] = abs(a - b) if a is not None and b is not None else None
            if rn > covered_until and winner == opponent and rn + 1 in scope and buy(rn + 1) == "eco":
                covered_until = rn + 1
                while covered_until + 1 in scope and buy(covered_until + 1) == "eco":
                    covered_until += 1
                key["eco_end"] = covered_until
            if buy(rn) in ("force", "half"):
                cash, left, count = balances.get(rn, (None, None, 0))
                if cash is None or not count:
                    incomplete.append(rn)
                elif 2500 * count <= cash <= 3500 * count:
                    key["cash"] = round(cash / count)
                    key["left"] = round(left / count) if left is not None else None
            if len(key) == 1:
                continue
            priority = 1 if won_upset else 2 if "eco_end" in key else 3
            if not last or not (rn <= last["end"] or (
                won_upset and last["rows"][-1].get("upset") and last["rows"][-1]["round"] == rn - 1
            )):
                last = {"rows": [], "end": rn, "priority": priority, "gap": -1}
                segments.append(last)
            last["rows"].append(key)
            last["end"] = max(last["end"], key.get("eco_end", rn))
            last["priority"] = min(last["priority"], priority)
            if key.get("gap") is not None:
                last["gap"] = max(last["gap"], key["gap"])
    ranked = sorted(segments, key=lambda s: (s["priority"], -s["gap"], s["rows"][0]["round"]))
    for i, segment in enumerate(ranked):
        segment["featured"] = i < 3
    return {"segments": segments, "cash_missing": incomplete}
