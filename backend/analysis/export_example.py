"""仅用于本地生成已批准的只读样例。代号对照表在工作树 data 下，不随产品分发。"""

import json
import re
import sys
from pathlib import Path

from analysis.advanced import build_advanced
from analysis.research import research
from analysis.heat import heat_for_player
from analysis.replay import replay_data
from analysis.throws import throws_data, throw_details
from analysis.report import build_overview, build_report, read_meta, round_detail


def export(directory, mapping, target):
    players = read_meta(directory)["players"]
    ids = {p["steam_id"] for p in players}
    assert set(mapping) == ids and set(mapping.values()) == set(range(1, 11))
    assert all((mapping[p["steam_id"]] <= 5) == (p["team"] == "B") for p in players)
    aliases = {sid: f"p{i:02}" for sid, i in mapping.items()}
    aliases.update({p["name"]: f'PLAYER {mapping[p["steam_id"]]:02}' for p in players})

    def clean(value):
        if isinstance(value, dict):
            return {clean(k): clean(v) for k, v in value.items()}
        if isinstance(value, (list, tuple)):
            return [clean(v) for v in value]
        return aliases.get(value, value)

    def store(path, data):
        text = json.dumps(clean(data), ensure_ascii=False, separators=(",", ":"), allow_nan=False)
        if any(key in text for key in aliases) or re.search(r"7656\d{13}|\.dem\b|/Users/|https?://", text):
            raise ValueError("发现私人标识或外部资源")
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text + "\n")

    overview = build_overview(directory)
    assert len(overview["rounds"]) == 21 and read_meta(directory)["map"] == "de_mirage"
    teams = {team: {"name": None, "score": sum(r["winner"] == team for r in overview["rounds"])}
             for team in "AB"}
    for team in "AB":
        cards, advanced = build_advanced(directory, team)
        cards.sort(key=lambda card: mapping[card["id"]])
        extra = research(directory, overview, team)
        extra["roster"].sort(key=lambda p: mapping[p["id"]])
        store(target / f"{team}.json", {
            "id": "example", "map": "de_mirage", "filename": "", "uploaded_at": "", "focus": team,
            "teams": teams, **overview, **extra, **build_report(overview, team), "players": cards, "advanced": advanced,
        })
        if team == "B":
            store(target.parent.parent / "src/pages/home/roster.json", [{
                "name": c["name"], "k": c["k"], "d": c["d"], "sniper": c["sniper_kills"],
                "first": advanced["habits"][c["id"]]["kills"], "fd": c["deaths"],
                **{side: [advanced["labels"][v["place"]] for v in visits]
                   for side, visits in c["visits"].items()},
            } for c in cards])
    for r in overview["rounds"]:
        rn = r["round"]
        store(target / "rounds" / f"{rn}.json", round_detail(directory, rn))
        replay = replay_data(directory, rn)
        replay["roster"].sort(key=lambda p: mapping[p["id"]])
        store(target / "replay" / f"{rn}.json", replay)
    for sid in mapping:
        store(target / "heat" / f"{aliases[sid]}.json", heat_for_player(directory, sid))
    store(target / "throws.json", throws_data(directory))
    for record in throw_details(directory):
        store(target / "throws" / f"{record['id']}.json", record)


if __name__ == "__main__":
    export(Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text()), Path(sys.argv[3]))
