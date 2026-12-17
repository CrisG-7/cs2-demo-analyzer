"""SPEC-004 D01、D08。第 10 秒是绝对时点，与击杀、购买和位置抽样无关。"""

import polars as pl

from analysis.demo_parser import equipment_at_ten


def test_exact_equipment_excludes_missing_eliminated_and_short_rounds():
    # 10 tick/s；每 1000 tick 开始一局。R6 在第 9 秒就结束。
    rounds = pl.DataFrame({
        "round_num": list(range(1, 8)),
        "freeze_end_tick": [1000 * n for n in range(1, 8)],
        "end_tick": [1000 * n + (90 if n == 6 else 300) for n in range(1, 8)],
    })
    lineup = rounds.select("round_num", pl.lit("101").alias("steam_id"))
    kills = pl.DataFrame({"round_num": [5], "tick": [5080], "victim_steam_id": ["101"]})
    snapshots = pl.DataFrame(
        [
            (1060, 101, 100, "awp", "knife,awp"),
            (1100, 101, 100, "awp", "knife,awp"),
            (2100, 101, 100, "weapon_ssg08", "knife,weapon_ssg08"),
            (2110, 101, 100, None, "knife"),
            (3089, 101, 100, "awp", "knife,awp"),
            (3090, 101, 100, None, "knife"),
            (3100, 101, 100, None, "knife,usp_silencer"),
            (4100, 101, 100, "ak47", "knife,ak47"),
            (4110, 101, 100, "awp", "knife,awp"),
            (5100, 101, 0, "awp", "knife,awp"),
            (6100, 101, 100, "awp", "knife,awp"),  # 回合已结束
            (7099, 101, 100, "awp", "knife,awp"),
            (7100, 101, 100, None, None),  # 相邻两帧都有，目标帧缺少装备
            (7101, 101, 100, "awp", "knife,awp"),
            (7100, 202, 100, "awp", "knife,awp"),  # 不在本局名单
        ],
        schema=["tick", "steamid", "health", "primary_weapon", "inventory"], orient="row",
    )
    result = equipment_at_ten(rounds, lineup, snapshots, kills, 10)
    assert result["status"].to_list() == ["recorded"] * 4 + ["dead", "ended", "missing"]
    assert result["sniper"].to_list() == [True, True, False, False, None, None, None]
    assert result.filter("sniper")["round_num"].to_list() == [1, 2]
    assert result.filter(pl.col("status") != "recorded")["primary_weapon"].null_count() == 3
