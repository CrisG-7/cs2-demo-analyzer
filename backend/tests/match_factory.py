"""手写一场小比赛的明细（Parquet + meta.json），供不需要 demo 的测试使用。"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

import polars as pl

from analysis import rules

TICK_RATE = 64.0
A_PLAYERS = [(f"7656119800000000{i}", f"A{i}") for i in range(1, 6)]
B_PLAYERS = [(f"7656119800000001{i}", f"B{i}") for i in range(1, 6)]
ALL_STEAM_IDS = [sid for sid, _ in A_PLAYERS + B_PLAYERS]


@dataclass
class TAt:
    """某一时刻一名 T 的状态。player 是 T 方第几名选手（0 至 4）。"""

    seconds: float
    player: int
    zone: str | None  # 所在包点区域：A（地点名 BombsiteA）、B（BombsiteB）或 None
    has_bomb: bool = False
    alive: bool = True


@dataclass
class RoundSpec:
    winner: str = "A"
    win_reason: str = "ct_win"
    a_side: str = "CT"
    # 全队合计（美元），默认 5 人
    a_value: int = 25_000
    a_money: int = 5_000
    a_players: int = 5
    b_value: int = 25_000
    b_money: int = 5_000
    b_players: int = 5
    entry_seconds: float | None = None  # 这一刻带 C4 的 T 和另外 2 名 T 一起进入 B 点
    plant_seconds: float | None = None  # 开始下包的时间
    bomb_site: str | None = None
    t_states: list[TAt] = field(default_factory=list)  # 额外的 T 方状态


def entry_group(seconds: float, zone: str = "B") -> list[TAt]:
    """带 C4 的 T 和另外 2 名存活的 T 同时进入一个包点区域。"""
    return [TAt(seconds, 0, zone, has_bomb=True), TAt(seconds, 1, zone), TAt(seconds, 2, zone)]


def make_match(directory: Path, specs: list[RoundSpec], *, map_name: str = "de_test", bombsite_places: bool = True) -> Path:
    """bombsite_places=False 时地点名里没有 BombsiteA、BombsiteB（模拟缺少包点地点名的地图）。"""
    directory.mkdir(parents=True, exist_ok=True)
    rounds, team_rounds, positions, kills, grenades = [], [], [], [], []
    score = {"A": 0, "B": 0}
    winner_of = {rn: s.winner for rn, s in enumerate(specs, 1)}
    for rn, s in enumerate(specs, 1):
        fe = 10_000 * rn
        end = fe + int(100 * TICK_RATE)
        score[s.winner] += 1
        plant_tick = None if s.plant_seconds is None else fe + int(s.plant_seconds * TICK_RATE)
        rounds.append(
            {
                "round_num": rn, "start_tick": fe - 1000, "freeze_end_tick": fe, "end_tick": end,
                "winner": s.winner, "win_reason": s.win_reason, "bomb_site": s.bomb_site, "plant_tick": plant_tick,
                "score_a": score["A"], "score_b": score["B"],
            }
        )
        b_side = "T" if s.a_side == "CT" else "CT"
        team_rounds += [
            {"round_num": rn, "team": "A", "side": s.a_side, "player_count": s.a_players, "equipment_value": s.a_value,
             "money": s.a_money,
             "buy_type": rules.classify_buy(rn, s.a_value, s.a_money, s.a_players, rules.won_previous_pistol(rn, "A", winner_of))},
            {"round_num": rn, "team": "B", "side": b_side, "player_count": s.b_players, "equipment_value": s.b_value,
             "money": s.b_money,
             "buy_type": rules.classify_buy(rn, s.b_value, s.b_money, s.b_players, rules.won_previous_pistol(rn, "B", winner_of))},
        ]
        t_players = A_PLAYERS if s.a_side == "T" else B_PLAYERS
        ct_players = B_PLAYERS if s.a_side == "T" else A_PLAYERS
        for sid, _ in A_PLAYERS + B_PLAYERS:
            positions.append(_pos(fe, rn, 0.0, sid, None, alive=True, has_bomb=(sid == t_players[0][0])))
        # 3 名 CT 一开始就在 B 点区域，不能算 T 进点
        for sid, _ in ct_players[:3]:
            positions.append(_pos(fe + 8, rn, 0.125, sid, "B", alive=True, has_bomb=False))
        states = list(s.t_states)
        if s.entry_seconds is not None:
            states += entry_group(s.entry_seconds)
        for st in states:
            sec = st.seconds
            positions.append(_pos(fe + int(sec * TICK_RATE), rn, sec, t_players[st.player][0], st.zone, alive=st.alive, has_bomb=st.has_bomb))
        kills += [
            {"tick": fe + 500, "round_num": rn, "attacker_steam_id": ct_players[0][0], "victim_steam_id": t_players[2][0], "weapon": "awp",
             "headshot": True, "attacker_area": "CTSpawn", "victim_area": "Mid", "is_first_kill": True},
            {"tick": fe + 900, "round_num": rn, "attacker_steam_id": t_players[0][0], "victim_steam_id": ct_players[1][0], "weapon": "ak47",
             "headshot": False, "attacker_area": "Mid", "victim_area": "Mid", "is_first_kill": False},
        ]
        grenades.append(
            {"round_num": rn, "thrower_steam_id": t_players[0][0], "type": "smoke", "throw_tick": fe + 100,
             "throw_x": 0.0, "throw_y": 0.0, "throw_z": 0.0, "land_tick": fe + 200, "land_x": 100.0, "land_y": 100.0, "land_z": 0.0, "land_area": None}
        )
    if not bombsite_places:
        for p in positions:
            if p["area"] in ("BombsiteA", "BombsiteB"):
                p["area"] = "SiteArea"

    pl.DataFrame(rounds, schema={
        "round_num": pl.Int32, "start_tick": pl.Int32, "freeze_end_tick": pl.Int32, "end_tick": pl.Int32, "winner": pl.String,
        "win_reason": pl.String, "bomb_site": pl.String, "plant_tick": pl.Int32, "score_a": pl.Int32, "score_b": pl.Int32,
    }).write_parquet(directory / "rounds.parquet")
    pl.DataFrame(team_rounds, schema={
        "round_num": pl.Int32, "team": pl.String, "side": pl.String, "player_count": pl.Int32, "equipment_value": pl.Int32,
        "money": pl.Int32, "buy_type": pl.String,
    }).write_parquet(directory / "team_rounds.parquet")
    pl.DataFrame(positions, schema={
        "tick": pl.Int32, "round_num": pl.Int32, "seconds": pl.Float32, "steam_id": pl.String, "x": pl.Float32, "y": pl.Float32,
        "z": pl.Float32, "area": pl.String, "is_alive": pl.Boolean, "has_bomb": pl.Boolean, "bomb_zone": pl.String,
    }).write_parquet(directory / "positions.parquet")
    pl.DataFrame(kills, schema={
        "tick": pl.Int32, "round_num": pl.Int32, "attacker_steam_id": pl.String, "victim_steam_id": pl.String, "weapon": pl.String,
        "headshot": pl.Boolean, "attacker_area": pl.String, "victim_area": pl.String, "is_first_kill": pl.Boolean,
    }).write_parquet(directory / "kills.parquet")
    pl.DataFrame(grenades, schema={
        "round_num": pl.Int32, "thrower_steam_id": pl.String, "type": pl.String, "throw_tick": pl.Int32, "throw_x": pl.Float32,
        "throw_y": pl.Float32, "throw_z": pl.Float32, "land_tick": pl.Int32, "land_x": pl.Float32, "land_y": pl.Float32,
        "land_z": pl.Float32, "land_area": pl.String,
    }).write_parquet(directory / "grenades.parquet")
    meta = {
        "map": map_name,
        "parser": "test",
        "sample_rate_hz": 8,
        "tick_rate": TICK_RATE,
        "teams": [{"team": "A", "name": "Alpha", "final_score": score["A"]}, {"team": "B", "name": None, "final_score": score["B"]}],
        "players": [{"steam_id": sid, "name": n, "team": "A"} for sid, n in A_PLAYERS]
        + [{"steam_id": sid, "name": n, "team": "B"} for sid, n in B_PLAYERS],
    }
    (directory / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    return directory


def _pos(tick: int, rn: int, seconds: float, sid: str, zone: str | None, *, alive: bool, has_bomb: bool) -> dict:
    area = {"A": "BombsiteA", "B": "BombsiteB"}.get(zone or "", "Mid")
    return {
        "tick": tick, "round_num": rn, "seconds": seconds, "steam_id": sid, "x": 0.0, "y": 0.0, "z": 0.0, "area": area,
        "is_alive": alive, "has_bomb": has_bomb, "bomb_zone": zone,
    }
