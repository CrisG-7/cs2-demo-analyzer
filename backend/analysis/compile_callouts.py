"""从项目 callout.json 提取六图使用的稳定 ID、轮廓和同点名称。"""

import json
import sys
from pathlib import Path

from analysis.radar import MAPS


def extract(m):
    en = {p["id"]: p["name"] for g in m["en"] if g["priority"] == 1 for p in g["points"]}
    pairs = {link["zhId"]: en[k] for link in m["links"] if link["relation"] == "same"
             for k in link["enIds"] if k in en}
    for p in m["zh"]["points"]:
        name = p["name"]
        english = pairs.get(p["id"], name)
        if m["id"] == "de_mirage" and english == "Window":
            english = {"VIP": "Mid Window", "窗户": "Market Window"}[name]
        yield {"id": p["id"], "zh": name, "en": english, "floor": p["floor"], "polygon": p["polygon"]}


if __name__ == "__main__":
    data = json.loads(Path(sys.argv[1]).read_text())
    points = {m["id"]: list(extract(m)) for m in data["maps"] if m["id"] in MAPS}
    assert points.keys() == MAPS.keys()
    Path(__file__).with_name("callouts.json").write_text(json.dumps(points, ensure_ascii=False, separators=(",", ":"))
                                                       .replace('},{"id"', '},\n{"id"') + "\n")
