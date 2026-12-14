"""为本地抽查生成可离线打开的雷达对照页。只读取核对表使用的观察结果和同一批位置。"""

from base64 import b64encode
from html import escape
from pathlib import Path

from analysis.places import labels
from analysis.radar import MAPS, UP


def push_samples(match, advanced):
    """按原始 tick 取触发者的当前帧及上一帧。"""
    if not advanced["radar"]:
        return []
    name = match.meta["map"]
    radar = MAPS[name]
    step = round(match.tick_rate / match.meta["sample_rate_hz"])
    start = dict(match.rounds.select("round_num", "freeze_end_tick").iter_rows())
    samples = []
    for rn, row in advanced["evidence"].items():
        if row["push"]["reason"] != "push":
            continue
        for e in row["push"]["events"]:
            tick = start[rn] + round(e["seconds"] * match.tick_rate)
            p = match.positions
            p = p.filter((p["round_num"] == rn) & p["tick"].is_in([tick - step, tick]) &
                         p["steam_id"].is_in(e["people"]) & p["is_alive"])
            marks = []
            for i, sid in enumerate(e["people"], 1):
                for point in p.filter(p["steam_id"] == sid).sort("tick").iter_rows(named=True):
                    uv = radar.project(point["x"], point["y"], point["z"])
                    if uv:
                        marks.append((i, advanced["names"][sid], point["tick"], point["area"], uv))
            samples.append((name, match.dir.name, rn, tick, e["seconds"], e["zone"], marks))
    return samples


STYLE = """
:root{color-scheme:dark;background:#090909;color:#f9f8f6;font:15px/1.65 system-ui,sans-serif}
body{margin:auto;max-width:1140px;padding:24px 16px 90px} a{color:#93bef6}
h1,h2,h3{line-height:1.3} h2{border-top:2px solid #f13936;padding-top:20px;margin-top:42px}
svg{background:#101010;max-width:100%;height:auto;width:100%} text{fill:white;paint-order:stroke;stroke:#090909;stroke-width:5px}
section{display:grid;grid-template-columns: minmax(0,1fr) minmax(0,1.1fr);gap:16px;align-items:start}
table{border-collapse:collapse;font-variant-numeric:tabular-nums;width:100%;font-size:14px}
td,th{padding:7px;border:1px solid #484848;text-align:left;overflow-wrap:anywhere}
th{color:#bdbdbd} b{color:#87bbff} details{padding:12px 0;border-top:1px solid #484848}
summary{cursor:pointer;font-weight:bold} .scroll{overflow:auto} p{color:#cbcbcb} small{color:#b4b4b4}
@media(max-width:780px){section{display:block}h1{font-size:25px}table{font-size:12px}}
"""


def box(rect, color, width):
    l, t, r, b = rect
    return (f'<rect x="{l}" y="{t}" width="{r-l}" height="{b-t}" fill="{color}" fill-opacity=".15" '
            f'stroke="{color}" stroke-width="{width}" stroke-dasharray="{width*3} {width*2}"/>')


def svg(name, elements, view="0 0 1024 1024", floor=UP):
    key = name if floor == UP else name + "_lower"
    return f'<svg viewBox="{view}"><use href="#{key}"/>{elements}</svg>'


def table(headers, rows):
    heads = "".join(f"<th>{h}</th>" for h in headers)
    cells = "".join("<tr>" + "".join(f"<td>{escape(str(x))}</td>" for x in row) + "</tr>" for row in rows)
    return f'<div class="scroll"><table><tr>{heads}</tr>{cells}</table></div>'


def detail(sample):
    name, game, rn, tick, seconds, zone, marks = sample
    radar = MAPS[name]
    places = labels(name)
    title = f"{escape(game)}　R{rn:02d}　{seconds:g} 秒　{places[zone]['zh']}"
    x1, y1, x2, y2 = rect = radar.pushes[zone]
    size = max(x2 - x1, y2 - y1) + 64
    view = f"{(x1+x2-size)/2} {(y1+y2-size)/2} {size} {size}"
    elements = box(rect, "#5b9bf0", 1)
    rows = []
    for i, player, when, area, (x, y, floor) in marks:
        inside = radar.push_at(x, y, floor) == zone
        current = when == tick
        rows.append((f"{i} · {player}", when, places.get(area, {}).get("zh", area or "—"),
                     f"{x:.2f}, {y:.2f}", "区内" if inside else "区外"))
        if floor != UP:
            continue
        if current:
            elements += (f'<rect x="{x-2}" y="{y-2}" width="4" height="4" fill="#5b9bf0" stroke="white" stroke-width=".5"/>'
                         f'<text x="{x+4}" y="{y-4}" font-size="7" style="stroke-width:1.8px">{i}</text>')
        else:
            elements += f'<circle cx="{x}" cy="{y}" r="2.2" stroke="#f0913a" stroke-width=".9" fill="none"/>'
    return (f'<details id="{name}-{rn}-{tick}-{zone}"><summary>{title}</summary><section>{svg(name, elements, view)}<div>'
            f'<p>上层 · U ∈ [{x1}, {x2})，V ∈ [{y1}, {y2})。首次同时满足条件的 tick 为 <b>{tick}</b>。</p>'
            + table(["编号及姓名", "tick", "地点", "U, V", "判定"], rows)
            + "</div></section></details>")


def overview(name):
    radar = MAPS[name]
    public = radar.public(name)
    places = labels(name)

    def local(key):
        return " / ".join(places[key].values())

    title = escape(name[3:].upper())
    out = [f'<h2 id="map-{name}">{title}</h2>',
           f'<p>原点 {radar.origin}，比例 {radar.scale:g}。CT、T 出生区参照 {radar.spawns}，A、B 包点参照 {radar.sites}。</p>']
    if radar.split is not None:
        out.append(f"<p>世界 Z &lt; {radar.split} 时使用下层，站位归 B 点。等于分界值使用上层。跨层箭头在斜坡衔接。</p>")
    for floor in public["floors"]:
        layer = floor["id"]
        elements = ""
        if layer == UP:
            for i, rect in enumerate(radar.pushes.values(), 1):
                elements += box(rect, "#5b9bf0", 3)
                elements += f'<text font-size="24" x="{rect[0]+6}" y="{rect[1]+26}">{i}</text>'
        for item in public["sites"] + public["spawns"]:
            if item["floor"] == layer:
                u, v = item["point"]
                elements += f'<text text-anchor="middle" font-size="28" x="{u}" y="{v}">{item.get("site", item.get("side"))}</text>'
        lines = ""
        for i, route in enumerate(public["routes"], 1):
            for seg in route["segments"]:
                if seg["floor"] == layer:
                    pts = " ".join(f"{x},{y}" for x, y in seg["line"])
                    x, y = seg["line"][0]
                    lines += (f'<polyline points="{pts}" stroke="#f0913a" stroke-width="6" fill="none" marker-end="url(#arrow)"/>'
                              f'<text x="{x}" y="{y-6}" font-size="23">{i}</text>')
        out.append(f'<h3>{local(layer)}</h3><section>{svg(name,elements,floor=layer)}{svg(name,lines,floor=layer)}</section>')
    out += ["<h3>站位分区 · 自上而下取首个命中区域</h3>",
            table(["大区", "左、上、右、下"], [(local(z), r) for z, r in radar.partitions]),
            "<h3>前压区 · 左图蓝色虚线</h3>",
            table(["编号", "区域", "左、上、右、下"], [(i, local(z), r) for i, (z, r) in enumerate(radar.pushes.items(), 1)]),
            "<h3>入口与目标 · 右图橙色箭头</h3>",
            table(["编号", "入口", "目标", "允许的原始地点", "入口矩形"],
                  [(i, local(g.name), g.site, g.areas, g.rect) for i, g in enumerate(radar.gates, 1)])]
    return "".join(out)


def write_calibration(path, samples):
    assets = Path(__file__).resolve().parents[2] / "frontend/public/radar"
    html = ['<!doctype html><html lang="zh"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">',
            f'<title>0.4.0 地图校准与前压证据</title><style>{STYLE}</style><body>',
            '<svg width="0" height="0" style="display:block;width:0"><defs>',
            '<marker id="arrow" markerWidth="5" markerHeight="5" refX="4" refY="2.5" orient="auto"><path d="M0 0 L5 2.5 L0 5Z" fill="#f0913a"/></marker>']
    for image in sorted(assets.glob("de_*.png")):
        encoded = b64encode(image.read_bytes()).decode("ascii")
        html.append(f'<image id="{image.stem}" width="1024" height="1024" href="data:image/png;base64,{encoded}"/>')
    html += ['</defs></svg><h1>地图校准与前压证据</h1>',
             '<p>比赛版本 10955 · 0.4.0 本地抽查 · 区域边界待用户核对。展开回合查看触发前一帧的橙色空心圆和触发帧的蓝色实心方块。编号对应表中选手，重合时以数值为准。</p>',
             '<p>地点来自 demo。前压区独立按雷达坐标判断，区域含左、上边，不含右、下边。先按原始精度判定，再将表中坐标显示到两位小数。每局只计首次同区同时出现的存活 CT。</p>',
             '　'.join(f'<a href="#map-{name}">{name[3:].upper()}</a>' for name in MAPS),
             f'<h2>同时前压 · {len(samples)} 组证据</h2>']
    # 仅调整阅读顺序，优先检查跨地点、临界时刻。所有样本均来自当次计算。
    def priority(sample):
        _, _, _, tick, sec, _, marks = sample
        areas = {m[3] for m in marks if m[2] == tick}
        return (len(areas) == 1 and sec != 20, sample[1], sample[2])
    html.extend(detail(s) for s in sorted(samples, key=priority))
    html.append('<h2>换算与路线</h2><p>底图固定为 1024 × 1024，左上角是原点。U = (X − 原点 X) ÷ 比例，V = (原点 Y − Y) ÷ 比例。入口同时核对楼层、地点与矩形。箭头只表示进点方向。<a href="https://github.com/MurkyYT/cs2-map-icons">雷达与参数来源</a></p>')
    html.extend(overview(name) for name in MAPS)
    path.write_text("\n".join(html) + "</body></html>", encoding="utf-8")
