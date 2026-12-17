"""为本地抽查生成可离线打开的雷达对照页。只读取核对表使用的观察结果和同一批位置。"""

from base64 import b64encode
from dataclasses import dataclass
from html import escape
from pathlib import Path

from analysis.passages import PASSAGES, verdict
from analysis.places import CHANNELS, POINTS, labels
from analysis.radar import MAPS, UP
from analysis.route_paths import route_labels

# SPEC-006 M13 原版三个待抽查样本。只定位待检查的原始帧，不指定新判定。
FOCUS = {
    ("12.5_mirage", 10): (39495, "Underpass"),
    ("12.10_nuke", 13): (67153, "Lobby"),
    ("11.28_anubis2", 8): (57643, "Bridge"),
}
KIND = {"team": "团队", "solo": "单人", "old": "团队", "focus": "边界复核"}


@dataclass(frozen=True)
class Sample:
    name: str
    game: str
    rn: int
    tick: int
    seconds: float
    zone: str
    kind: str
    marks: list

    @property
    def anchor(self):
        return f"{self.game}-{self.rn}-{self.tick}-{self.zone}-{self.kind}"


def check_point(name, zone, area, z):
    """明确的相邻通道需与依据不足的落点分开。"""
    if not zone:
        return "矩形外"
    valid = verdict(name, zone, area, z)
    if valid is False:
        return "排除 · 相邻通道" if area in PASSAGES[name][zone].adjacent.split() else "排除 · 高度不符"
    return "符合" if valid else "缺失 · 通道或高度待定"


def limits(name, zone):
    p = PASSAGES[name][zone]
    x, y, r, b = MAPS[name].pushes[zone]
    return (f"U ∈ [{x}, {r})，V ∈ [{y}, {b})，Z ∈ [{p.low}, {p.high}]，"
            f"通道 {p.areas}，相邻通道 {p.adjacent or '未单列'}")


STYLE = """
:root{color-scheme:dark;background:#090909;color:#f9f8f6;font:15px/1.65 system-ui,sans-serif}
body{margin:auto;max-width:1140px;padding:24px 16px 90px} a{color:#93bef6}
h1,h2,h3{line-height:1.3} h2{border-top:2px solid #f13936;padding-top:20px;margin-top:42px}
svg{background:#101010;max-width:100%;height:auto;width:100%} text{fill:white;paint-order:stroke;stroke:#090909;stroke-width:5px}
section{display:grid;grid-template-columns: minmax(0,1fr) minmax(0,1.1fr);gap:16px;align-items:start}
table{border-collapse:collapse;font-variant-numeric:tabular-nums;width:100%;font-size:14px}
td,th{padding:7px;border:1px solid #484848;text-align:left;overflow-wrap:anywhere}
th{color:#bdbdbd} b{color:#87bbff} details{padding:12px 0;border-top:1px solid #484848}
details:target{border-color:#f0913a}summary{cursor:pointer;font-weight:bold} .scroll{overflow:auto} p{color:#cbcbcb} small{color:#b4b4b4}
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
    name, tick, zone = sample.name, sample.tick, sample.zone
    radar = MAPS[name]
    places = labels(name)
    title = (f"{escape(sample.game)}　R{sample.rn:02d}　{sample.seconds:g} 秒　"
             f"{KIND[sample.kind]} · {escape(places.get(zone, {}).get('zh', zone))}")
    x1, y1, x2, y2 = rect = radar.pushes[zone]
    size = max(x2 - x1, y2 - y1) + 64
    view = f"{(x1+x2-size)/2} {(y1+y2-size)/2} {size} {size}"
    elements = box(rect, "#5b9bf0", 1)
    rows = []
    for i, player, when, area, (x, y, floor), z in sample.marks:
        same_zone = radar.push_at(x, y, floor) == zone
        result = check_point(name, zone if same_zone else None, area, z)
        if when > tick and sample.seconds == 20:
            result += " · 超过 20 秒"
        rows.append((f"{i} · {player}", when, area or "—", floor, f"{z:.2f}", f"{x:.2f}, {y:.2f}", result))
        if floor != UP:
            continue
        if when == tick:
            color = "#5b9bf0" if result == "符合" else "#e95f5f"
            elements += (f'<rect x="{x-2}" y="{y-2}" width="4" height="4" fill="{color}" stroke="white" stroke-width=".5"/>'
                         f'<text x="{x+4}" y="{y-4}" font-size="7" style="stroke-width:1.8px">{i}</text>')
        else:
            color = "#f0913a" if when < tick else "#56d39d"
            elements += f'<circle cx="{x}" cy="{y}" r="2.2" stroke="{color}" stroke-width=".9" fill="none"/>'
    expanded = " open" if sample.kind == "focus" else ""
    return (f'<details id="{escape(sample.anchor)}"{expanded}><summary>{title}</summary><section>{svg(name, elements, view)}<div>'
            f'<p>上层 · {escape(limits(name, zone))}。核对帧为 <b>{tick}</b>。</p>'
            + table(["编号及姓名", "tick", "原始地点", "楼层", "Z", "U, V", "新版判定"], rows)
            + "</div></section></details>")


def point_table(name):
    rows = []
    for p in POINTS[name]:
        channel = CHANNELS[name][p["id"]]
        low, high = channel.get("min", -10000), channel.get("max", 10000)
        rows.append((p["id"], p["zh"], p["en"], "下层" if p.get("floor") == "2" else "上层",
                     ", ".join(channel["areas"]) or "未标定", f"[{low}, {high}]",
                     " ".join(f"({u},{v})" for u, v in p["polygon"])))
    return ('<details><summary>报点多边形、名称与通道 · ' + str(len(rows)) + ' 项</summary>'
            + table(["稳定 ID", "中文", "英文或原名", "楼层", "原始地点", "Z", "雷达边界顶点"], rows)
            + '</details>')


def overview(name):
    radar = MAPS[name]
    public = radar.public(name)
    places = route_labels(name, labels(name), public)

    def local(key):
        return " / ".join(dict.fromkeys(places[key].values())) if key in places else key

    title = escape(name[3:].upper())
    out = [f'<h2 id="map-{name}">{title}</h2>',
           f'<p>原点 {radar.origin}，比例 {radar.scale:g}。CT、T 出生区参照 {radar.spawns}，A、B 包点参照 {radar.sites}。</p>']
    if radar.split is not None:
        out.append(f"<p>世界 Z &lt; {radar.split} 时使用下层，站位归 B 点。等于分界值使用上层。跨层箭头在斜坡与 K1 楼梯衔接。</p>")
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
            table(["编号", "原始区域", "区域", "边界、高度与通道"],
                  [(i, z, local(z), limits(name, z)) for i, z in enumerate(radar.pushes, 1)]),
            point_table(name),
            "<h3>入口与目标 · 右图橙色箭头</h3>",
            table(["编号", "入口", "目标", "允许的原始地点", "入口矩形"],
                  [(i, local("via:" + g.name), g.site, g.areas, g.rect) for i, g in enumerate(radar.gates, 1)]
                  + ([(len(radar.gates) + 1, local("via:Secret"), "B", "Outside → Secret → Tunnels", "按出口复核")]
                     if name == "de_nuke" else []))]
    if public["branches"]:
        out += ["<h3>可核实的来路与出口 · 仅供校准</h3>",
                table(["通道", "入口前路径或跨层出口"], [
                    (local(b["group"]), " → ".join(local(k) for k in b["steps"]))
                    for b in public["branches"]])]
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
             '<p>比赛版本 10955 · 0.4.0 本地抽查 · 结论待用户核对。展开回合对照前一帧的橙色空心圆、'
             '核对帧的方块和下一帧的绿色空心圆。蓝色方块符合新版条件，红色方块不计入。编号对应表中选手，重合时以数值为准。</p>',
             '<p>区域含左、上边，不含右、下边。先按原始精度判断，再显示两位小数。'
             '前 20 秒包含第 20 秒。团队取同区同时的首次事件，始终未组队则逐人取首次单人事件。'
             '原版对照仅要求两名存活 CT 同帧进入同一区的矩形投影。</p>',
             '　'.join(f'<a href="#map-{name}">{name[3:].upper()}</a>' for name in MAPS)]
    for kind, title in (("focus", "三处边界抽查"), ("team", "新版团队"), ("solo", "新版单人"), ("old", "原版团队对照")):
        subset = [s for s in samples if s.kind == kind]
        html.append(f'<h2>{title} · {len(subset)} 组</h2>')
        html.extend(detail(s) for s in subset)
    html.append('<h2>换算与路线</h2><p>底图固定为 1024 × 1024，左上角是原点。U = (X − 原点 X) ÷ 比例，V = (原点 Y − Y) ÷ 比例。入口同时核对楼层、地点与矩形。箭头只表示进点方向。<a href="https://github.com/MurkyYT/cs2-map-icons">雷达与参数来源</a></p>'
                '<p>报点在同层多边形内按面积由小到大选取符合原始地点与高度的区域。表中 ±10000 为世界坐标保护范围。'
                '上层楼面使用 upper，下层使用 lower。前压区还区分交叠通道。Mirage 下水道中标为 Catwalk 或 Ladder 且 Z 低于 −200 时待定，'
                '标为 Underpass 且 Z 落在 [−200,30] 时排除。Cache 中路标为 Mid 且 Z 落在 (1770,1880] 时排除。</p>')
    html.extend(overview(name) for name in MAPS)
    path.write_text("\n".join(html) + "</body></html>", encoding="utf-8")
