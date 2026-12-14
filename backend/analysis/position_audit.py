"""SPEC-006 逐局抽查。只读已解析比赛，输出含选手名的本地 Markdown，禁止提交数据。

在 backend 下运行 python -m analysis.position_audit ../data/check ../data/audit
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from html import escape
from pathlib import Path
from typing import Any
from urllib.parse import quote

import polars as pl

from analysis.advanced import build_advanced
from analysis.calibration import push_samples, write_calibration
from analysis.checklist import BUY_LABEL, TEMPO_LABEL, load_match, t_entry_seconds
from analysis.radar import MAPS
from analysis.rules import classify_tempo

PUSH = {
    "push": "团队前压", "none": "稳守 · 无人进区", "solo": "稳守 · 仅一人",
    "different": "稳守 · 错时异区", "separate": "稳守 · 同时异区", "staggered": "稳守 · 同区错时", "missing": "无法判定",
}
SETUP = {
    "ok": "完整", "ended": "回合已结束", "missing": "缺少站位记录",
    "incomplete": "记录不全", "unknown_zone": "分区缺失", "all_dead": "全员阵亡",
}
ENTRY = {
    "carrier": "携包者进点", "plant": "有效下包开始", "group": "至少三人同刻进同一包点",
    "no_entry": "未进点", "missing": "记录不足",
}
PACE = {**TEMPO_LABEL, "missing": "无法判定"}


def safe(value: str) -> str:
    """昵称来自比赛文件，不允许插入 HTML、链接或截断表格。"""
    text = escape(" ".join(value.split()))
    for char in "\\|\x60[]*_~":
        text = text.replace(char, f"&#{ord(char)};")
    return text


def seconds(value: float | None) -> str:
    return "—" if value is None else f"{value:.6f}".rstrip("0").rstrip(".") + " 秒"


def coords(values) -> str:
    if not values or None in values:
        return "坐标未记录"
    return "(" + ", ".join(f"{v:.2f}" for v in values) + ")"


def route_label(entry, label) -> str:
    if entry["reason"] in ("missing", "no_entry"):
        return ENTRY[entry["reason"]]
    route = label(entry["route"]) if entry["route"] else "路线未识别"
    return f"{route} → {entry['site'] or '包点未确定'}"


def write_match(directory: Path, out: Path) -> dict[str, Any]:
    match = load_match(directory)
    _, advanced = build_advanced(directory, "A")
    raw_map = match.meta["map"]
    build = (match.meta.get("map_version") or {}).get("build_num")
    radar = MAPS.get(raw_map) if advanced["radar"] else None
    names = {sid: safe(name) for sid, name in advanced["names"].items()}
    sides = {(r["round_num"], r["side"]): r for r in match.team_rounds.iter_rows(named=True)}
    players = {p["steam_id"]: p["team"] for p in match.players()}

    def label(key):
        return safe(advanced["labels"].get(key, {}).get("zh") or key) if key else "—"

    def people(ids):
        return "、".join(names.get(p, "姓名未记录") for p in ids) or "—"

    def tick_at(sec):
        return freeze + round(sec * match.tick_rate)

    first_twenty = (
        match.positions.filter(pl.col("seconds") <= 20)
        .sort("tick", "steam_id").partition_by("round_num", as_dict=True)
    )
    step = max(1, round(match.tick_rate / match.meta["sample_rate_hz"]))
    previous = t_entry_seconds(match)
    index = [
        f"# {safe(directory.name)} · {safe(raw_map)}",
        "",
        f"比赛版本依据为 demo 头 build_num {build or '未记录'}。每秒 {match.tick_rate:g} tick，"
        f"每隔 {step} tick 记录一组位置。比赛中的 A 队第一回合打 CT，换边后队号不变。",
        "",
        "时间从冻结结束计，坐标按地图世界 X、Y、Z 排列，雷达坐标基于 1024 × 1024。"
        "经济筛选看另一队的购买类型。站位和前压使用独立分区，前压区边界待用户抽查。",
        "",
        "| 回合 | CT 队 / 购买 | T 队 / 购买 | CT 防守 | T 首次进点 | 进攻节奏 | 入口 → 目标 | 胜方 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    body = []
    examples = defaultdict(list)
    tempo = Counter()
    changes = []
    crossings = {}
    route_counts = Counter()

    def snapshot(title, snap, team):
        sampled = snap["sampled"]
        sample = f"{seconds(sampled)}（tick {tick_at(sampled)}）" if sampled is not None else "—"
        body.extend([
            f"### {title} · {team} 队",
            "",
            f"目标 {seconds(snap['target'])}，实际取样 {sample}。{SETUP[snap['status']]}。"
            f"已定位存活 {len(snap['alive'])} 人，阵亡 {len(snap['dead'])} 人，在场 {snap['total']} 人。",
            "",
            "| 状态 | 选手 | 站位大区 | 地点 | 楼层 | 世界坐标 | 雷达坐标 |",
            "|---|---|---|---|---|---|---|",
        ])
        located = set()
        for state in ("alive", "dead"):
            for p in snap[state]:
                located.add(p["id"])
                status = "存活" if state == "alive" else "× " + seconds(p["seconds"])
                zone = label(p["zone"]) if state == "alive" else "—"
                body.append(
                    f"| {status} | {people([p['id']])} | {zone} | {label(p['area'])} | {label(p['floor'])} "
                    f"| {coords(p['xyz'])} | {coords(p['point'])} |"
                )
        for sid in evidence["players"]:
            if sid not in located and players.get(sid) == team:
                body.append(f"| {SETUP[snap['status']]} | {people([sid])} | — | — | — | — | — |")
        body.append("")

    for r in match.rounds.sort("round_num").iter_rows(named=True):
        rn = r["round_num"]
        freeze = r["freeze_end_tick"]
        code = f"R{rn:02d}"
        evidence = advanced["evidence"][rn]
        push, entry = evidence["push"], evidence["entry"]
        ct, t = sides[rn, "CT"], sides[rn, "T"]
        reason = push["reason"]
        tempo[entry["pace"]] += 1
        examples[reason].append(code)
        route = route_label(entry, label)
        if entry["seconds"] is not None:
            route_counts[route] += 1
            if not entry["route"]:
                examples["unknown"].append(code)
        elif entry["reason"] == "missing":
            examples["entry_missing"].append(code)
        if previous[rn] != entry["seconds"] or classify_tempo(previous[rn]) != entry["pace"]:
            changes.append(
                f"{code}　旧规则 {seconds(previous[rn])}，当前 {seconds(entry['seconds'])}，依据为 {ENTRY[entry['reason']]}。"
            )

        winner = r["winner"] or "平局"
        index.append(
            f"| [{code}](#{code.lower()}) | {ct['team']} / {BUY_LABEL[ct['buy_type']]} "
            f"| {t['team']} / {BUY_LABEL[t['buy_type']]} | {PUSH[reason]} | {seconds(entry['seconds'])} "
            f"| {PACE[entry['pace']]} | {route} | {winner} |"
        )
        body.extend([
            f"## {code}", "",
            f"CT 为 {ct['team']} 队，对方{BUY_LABEL[t['buy_type']]}。"
            f"T 为 {t['team']} 队，对方{BUY_LABEL[ct['buy_type']]}。"
            f"冻结结束 tick {freeze}，回合结束 {seconds(evidence['end'])}，胜方 {winner}。",
            "", f"### CT 防守 · {PUSH[reason]}", "",
        ])
        for i, event in enumerate(push["events"]):
            detail = ("首次触发" if i == 0 else "同时触发") if reason == "push" else "反例"
            body.append(f"- {detail}　{seconds(event['seconds'])}，{label(event['zone'])}，{people(event['people'])}")
        if push["events"]:
            body.append("")

        # 取首次触发（或反例）的相邻两帧，逐人列出同一时刻的 CT。没有事件时展示观察末帧。
        frames = {}
        last = {}
        eliminated = {p["id"]: tick_at(p["seconds"]) for p in evidence["setup"]["CT"]["dead"]}
        if (rn,) in first_twenty:
            for pos in first_twenty[rn,].iter_rows(named=True):
                sid, tick = pos["steam_id"], pos["tick"]
                if players.get(sid) != ct["team"] or not pos["is_alive"] or tick >= eliminated.get(sid, tick + 1):
                    continue
                xyz = [pos[k] for k in "xyz"]
                projected = radar.project(*xyz) if radar and None not in xyz else None
                zone = radar.push_at(*projected) if projected else None
                floor = label(projected[2]) if projected else "—"
                point = coords(projected[:2]) if projected else "—"
                area = label(pos["area"])
                region = label(zone) if zone else ("区外" if projected else "未定位")
                row = f"{region} | {area} | {floor} | {coords(xyz)} | {point}"
                frames.setdefault(tick, []).append((sid, row))
                if projected and sid in last:
                    prev_tick, prev_proj, prev_zone, prev_row = last[sid]
                    if zone and not prev_zone and prev_tick == tick - step and prev_proj[2] == projected[2]:
                        crossings.setdefault(zone, (code, sid, prev_tick, prev_row, tick, row))
                if projected:
                    last[sid] = tick, projected, zone, row

        ticks = {tick_at(e["seconds"]) + offset for e in push["events"] for offset in (-step, 0, step)}
        if not ticks and frames:
            ticks = {max(frames)}
        if ticks:
            body.extend([
                "| 观察时刻 | tick | 存活 CT | 前压区 | 地点 | 楼层 | 世界坐标 | 雷达坐标 |",
                "|---|---|---|---|---|---|---|---|",
            ])
            for tick in sorted(ticks):
                if not freeze <= tick <= min(tick_at(20), r["end_tick"]):
                    continue
                sec = seconds((tick - freeze) / match.tick_rate)
                if tick not in frames:
                    body.append(f"| {sec} | {tick} | 无存活位置记录 | — | — | — | — | — |")
                for sid, row in frames.get(tick, []):
                    body.append(f"| {sec} | {tick} | {people([sid])} | {row} |")
            body.append("")
        snapshot("CT 第 20 秒", evidence["setup"]["CT"], ct["team"])
        snapshot("T 第 20 秒", evidence["setup"]["T"], t["team"])

        outcome = ("胜" if winner == t["team"] else "负") if r["winner"] else "平局"
        body.extend([
            "### T 首次进点", "",
            f"{route}。{ENTRY[entry['reason']]}，{seconds(entry['seconds'])}，{PACE[entry['pace']]}，"
            f"T 方{outcome}。触发人员 {people(entry['people'])}。",
            "",
        ])
        if r.get("plant_tick") is not None:
            plant = seconds((r["plant_tick"] - freeze) / match.tick_rate)
            estimated = "（按完成时间回推）" if r.get("plant_estimated") else ""
            body.append(f"实际下包点 {r['bomb_site'] or '未记录'}，下包开始 {plant}{estimated}。")
        else:
            body.append("本局未完成下包。")
        body.append("")
        if entry["seconds"] is not None:
            approaches = {a["id"]: a for a in entry.get("approaches", [])}
            for sid in entry["people"]:
                a = approaches.get(sid)
                if not a:
                    body.append(f"- {people([sid])}　未找到可核实的入口记录")
                    continue
                xyz = a["xyz"]
                uv = radar.project(*xyz) if radar and xyz and None not in xyz else None
                floor = label(uv[2]) if uv else "—"
                body.append(
                    f"- {people([sid])}　最后入口 {label(a['route'])}，{seconds(a['seconds'])}，"
                    f"{label(a['area'])}，{floor}，{coords(xyz)}"
                )
            body.append("")
            if entry["snapshot"]:
                snapshot("首次进点站位", entry["snapshot"], t["team"])
            else:
                body.extend(["首次进点的站位记录缺失。", ""])

    index.extend(["", "## 前压区边界", "",
                  "以下按分区列出同一名存活 CT 相邻帧由区外进入区内的首组样本。单人跨过边界不能判为团队前压。",
                  "矩形含左、上边，不含右、下边。边界和样本均待抽查。", ""])
    for zone in (advanced["radar"] or {}).get("pushes", []):
        index.append(f"**{label(zone['id'])}**　{label(zone['floor'])}，雷达顶点 " +
                     "、".join(coords(p) for p in zone["polygon"]))
        index.append("")
        if zone["id"] not in crossings:
            index.extend(["本场未找到连续两帧跨入此区的 CT 样本。", ""])
            continue
        code, sid, prev_tick, prev_row, tick, row = crossings[zone["id"]]
        index.extend([
            f"[{code}](#{code.lower()})　{people([sid])}", "",
            "| tick | 前压区 | 地点 | 楼层 | 世界坐标 | 雷达坐标 |",
            "|---|---|---|---|---|---|",
            f"| {prev_tick} | {prev_row} |",
            f"| {tick} | {row} |", "",
        ])
    if route_counts:
        index.extend(["## 已进点回合的路线", ""])
        for route, n in route_counts.most_common():
            index.append(f"- {route}　{n} 局")
        index.append("")
    out.write_text("\n".join(index + body), encoding="utf-8")
    return {
        "name": directory.name, "map": raw_map, "build": build, "path": quote(out.name),
        "tempo": tempo, "examples": examples, "changes": changes,
        "samples": push_samples(match, advanced),
    }


def generate(source: Path, destination: Path) -> Path:
    directories = sorted(p.parent for p in source.glob("*/meta.json"))
    if not directories:
        raise ValueError(f"{source} 下找不到比赛子目录")
    destination.mkdir(parents=True, exist_ok=True)
    results = [write_match(d, destination / f"{d.name}.md") for d in directories]
    write_calibration(destination / "地图校准.html", [s for r in results for s in r["samples"]])
    totals = sum((r["tempo"] for r in results), Counter())
    index = [
        "# 0.4.0 · 站位、前压与进攻路线核对表", "",
        "[打开地图校准与前压证据](地图校准.html) · 在浏览器中展开回合，对照前一帧和首次触发位置。", "",
        f"真实比赛 {len(results)} 场，覆盖 {len(set(r['map'] for r in results))} 张地图，共 {totals.total()} 局。"
        "点比赛名可查看逐局记录，点回合号可直接查看该局证据。", "",
        "本表由本地比赛明细生成。边界、路线归类与团队前压判定均待抽查。"
        "下面的汇总按回合去重，同刻触发多个区域仍只算一局。", "",
        "| 比赛 | 地图 | build | 回合 | 前压 | 防守未知 | 快攻 | 常规 | 慢打 | 未进点 | 进点未知 | 路线未识别 |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    ordered = ("fast", "normal", "slow", "no_entry", "missing")
    for r in results:
        c, examples = r["tempo"], r["examples"]
        index.append(
            f"| [{safe(r['name'])}]({r['path']}) | {safe(r['map'])} | {r['build'] or '—'} | {c.total()} "
            f"| {len(examples['push'])} | {len(examples['missing'])} | " +
            " | ".join(str(c[key]) for key in ordered) + f" | {len(examples['unknown'])} |"
        )
    index.extend(["", "## 抽查入口", ""])
    for key, title in {**PUSH, "unknown": "路线未识别", "entry_missing": "首次进点无法判定"}.items():
        index.extend([f"### {title}", ""])
        rows = []
        for r in results:
            codes = r["examples"][key]
            if codes:
                links = "、".join(f"[{code}]({r['path']}#{code.lower()})" for code in codes)
                rows.append(f"- {safe(r['name'])}　{links}")
        index.extend(rows or ["本批未观察到。"])
        index.append("")
    index.extend(["## 与 0.2.0 进点口径逐回合比对", "",
                  "、".join(f"{PACE[key]} {totals[key]} 局" for key in ordered) + "。", ""])
    changes = [f"- {safe(r['name'])}　{row}" for r in results for row in r["changes"]]
    index.extend(changes or ["按相同明细调用 0.2.0 的进点计算，逐回合用时、节奏一致。"])
    path = destination / "索引.md"
    path.write_text("\n".join(index) + "\n", encoding="utf-8")
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="逐场生成站位、前压和进攻路线核对表")
    parser.add_argument("source", type=Path, help="已解析比赛的父目录")
    parser.add_argument("destination", type=Path, help="仅供本地抽查的输出目录")
    args = parser.parse_args()
    print(generate(args.source, args.destination))
