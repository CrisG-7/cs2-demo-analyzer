"""仅用构造比赛复核本地抽查工具，不读真实用户目录。"""

import json

import polars as pl
from match_factory import A_PLAYERS, RoundSpec, make_match

from analysis.calibration import FOCUS
from analysis.places import POINTS
from analysis.position_audit import generate
from analysis.radar import MAPS


def test_preview_preserves_old_rectangle_and_current_channel_evidence(tmp_path, monkeypatch):
    source = tmp_path / "matches"
    output = tmp_path / "audit"
    directory = make_match(source / "example", [RoundSpec()], map_name="de_mirage")
    meta_file = directory / "meta.json"
    meta = json.loads(meta_file.read_text())
    meta["map_version"] = {"build_num": 10955}
    meta["players"][0]["name"] = "A|<script>unsafe</script>"
    meta_file.write_text(json.dumps(meta))
    death = directory / "kills.parquet"
    pl.read_parquet(death).clear().write_parquet(death)
    frame_file = directory / "positions.parquet"
    old = pl.read_parquet(frame_file)
    radar = MAPS["de_mirage"]
    left, top, right, bottom = radar.pushes["Underpass"]
    center = (left + right) / 2, (top + bottom) / 2
    rows = []
    for i in range(162):
        for player in old.filter(pl.col("seconds") == 0).to_dicts():
            sid = player["steam_id"]
            ct = sid in {s for s, _ in A_PLAYERS}
            player.update(tick=10000 + i * 8, seconds=i / 8)
            u, v = radar.spawns[0 if ct else 1]
            if i >= 160 and sid == A_PLAYERS[0][0]:
                player.update(area="Underpass", z=-335)
                u, v = center
            if i >= 160 and sid == A_PLAYERS[1][0]:
                player.update(area="Catwalk", z=-170)
                u, v = center
            player.update(x=radar.origin[0] + radar.scale * u, y=radar.origin[1] - radar.scale * v)
            rows.append(player)
    pl.DataFrame(rows, schema=old.schema).write_parquet(frame_file)
    monkeypatch.setitem(FOCUS, ("example", 1), (11280, "Underpass"))
    index = generate(source, output).read_text()
    assert "团队 1 局" in index and "仅单人 1 局" in index
    focus = (output / "重点抽查.md").read_text()
    assert all(s in focus for s in ("11272", "11280", "11288", "仅参照", "Catwalk", "Underpass", "排除", "符合"))
    detail = (output / "example.md").read_text()
    assert all(s in detail for s in ("出生点参照", "CT 第 20 秒", "T 第 20 秒", "T 首次进点"))
    html = (output / "地图校准.html").read_text()
    assert "example-1-11280-Underpass-focus" in html
    assert "<script>" not in html and "<script>" not in focus
    assert all(p["id"] in html for points in POINTS.values() for p in points)
