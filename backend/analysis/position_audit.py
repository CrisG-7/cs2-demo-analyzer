"""SPEC-006 逐局抽查。只读已解析比赛，输出含选手名的本地 Markdown，禁止提交数据。

在 backend 下运行 python -m analysis.position_audit ../data/matches ../data/audit
"""

from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from decimal import Decimal, ROUND_HALF_UP
from html import escape
from math import dist
from pathlib import Path
from typing import Any
from urllib.parse import quote

import polars as pl

from analysis.advanced import build_advanced
from analysis.calibration import FOCUS, KIND, Sample, check_point, limits, write_calibration
from analysis.checklist import BUY_LABEL, TEMPO_LABEL, load_match, t_entry_seconds
from analysis.passages import verdict
from analysis.radar import MAPS
from analysis.rules import classify_tempo

PUSH = {"team": "有团队", "solo": "仅单人", "none": "无前压", "missing": "无法判定"}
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
    if value is None:
        return "—"
    ms = Decimal(str(value)).quantize(Decimal("0.001"), rounding=ROUND_HALF_UP)
    return str(ms).rstrip("0").rstrip(".") + " 秒"


def coords(values) -> str:
    if not values or None in values:
        return "坐标未记录"
    return "(" + ", ".join(f"{v:.2f}" for v in values) + ")"


def route_label(entry, label) -> str:
    if entry["reason"] in ("missing", "no_entry"):
        return ENTRY[entry["reason"]]
    route = " → ".join(map(label, entry["path"]["steps"])) if entry.get("path") else "路线未识别"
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

    step = max(1, round(match.tick_rate / match.meta["sample_rate_hz"]))
    first_twenty = (
        match.positions.filter(pl.col("seconds") <= 20 + step / match.tick_rate)
        .sort("tick", "steam_id").partition_by("round_num", as_dict=True)
    )
    samples, comparison, focus_rows = [], [], []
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
            "| 状态 | 选手 | 站位大区 | 原始地点 | 报点 | 楼层 | 世界坐标 | 雷达坐标 |",
            "|---|---|---|---|---|---|---|---|",
        ])
        located = set()
        for state in ("alive", "dead"):
            for p in snap[state]:
                located.add(p["id"])
                status = "存活" if state == "alive" else "× " + seconds(p["seconds"])
                zone = label(p["zone"]) if state == "alive" else "—"
                body.append(
                    f"| {status} | {people([p['id']])} | {zone} | {safe(p['area'] or '—')} | "
                    f"{label(p.get('place'))} | {label(p['floor'])} "
                    f"| {coords(p['xyz'])} | {coords(p['point'])} |"
                )
        for sid in evidence["players"]:
            if sid not in located and players.get(sid) == team:
                body.append(f"| {SETUP[snap['status']]} | {people([sid])} | — | — | — | — | — | — |")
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

        winner = r["winner"] or ("平局" if r["win_reason"] == "round_draw" else "未知")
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
        new_events = push["events"]
        for event in new_events:
            body.append(f"- {KIND[event['kind']]}　{seconds(event['seconds'])}，{label(event['zone'])}，{people(event['people'])}")
        if new_events:
            body.append("")

        # 同一批存活 CT 位置分别复现旧版矩形判定和新版通道证据。第 20 秒后一帧只作参照。
        frames = defaultdict(dict)
        last, reference = {}, []
        eliminated = {p["id"]: tick_at(p["seconds"]) for p in evidence["setup"]["CT"]["dead"]}
        until = min(tick_at(20), r["end_tick"])
        if (rn,) in first_twenty:
            for pos in first_twenty[rn,].iter_rows(named=True):
                sid, tick = pos["steam_id"], pos["tick"]
                xyz = tuple(pos[k] for k in "xyz")
                uv = radar.project(*xyz) if radar else None
                floor = label(uv[2]) if uv else "—"
                point = coords(uv[:2]) if uv else "—"
                area = safe(pos["area"] or "—")
                if tick == freeze and sid in players:
                    side = "CT" if players[sid] == ct["team"] else "T"
                    spawn = radar.spawns[1 if side == "T" else 0] if radar else None
                    distance = f"{dist(uv[:2], spawn):.2f}" if uv and spawn else "—"
                    reference.append(f"| {side} | {people([sid])} | {area} | {floor} | {coords(xyz)} | {point} | {distance} |")
                if (players.get(sid) != ct["team"] or not pos["is_alive"]
                        or tick >= eliminated.get(sid, tick + 1) or not freeze <= tick <= min(until + step, r["end_tick"])):
                    continue
                zone = radar.push_at(*uv) if uv else None
                region = label(zone) if zone else ("区外" if uv else "未定位")
                result = check_point(raw_map, zone, pos["area"], xyz[2]) if uv else "未定位"
                row = f"{region} | {area} | {floor} | {coords(xyz)} | {point} | {result}"
                frames[tick][sid] = (zone, row, pos, uv)
                if tick <= until and uv:
                    if sid in last and result == "符合":
                        prev_tick, prev_floor, prev_zone, prev_row = last[sid]
                        if not prev_zone and prev_tick == tick - step and prev_floor == uv[2]:
                            crossings.setdefault(zone, (code, sid, prev_tick, prev_row, tick, row))
                    last[sid] = tick, uv[2], zone, row

        legacy = []
        conflict_tick = None
        for tick, frame in frames.items():
            if tick > until:
                break
            grouped = defaultdict(list)
            for sid, (zone, _, pos, _) in frame.items():
                if zone:
                    grouped[zone].append(sid)
                    if conflict_tick is None and not verdict(raw_map, zone, pos["area"], pos["z"]):
                        conflict_tick = tick
            legacy = [{"zone": zone, "people": ids, "kind": "old", "seconds": (tick - freeze) / match.tick_rate}
                      for zone, ids in grouped.items() if len(ids) >= 2]
            if legacy:
                break

        def describe(events):
            return "、".join(f"{KIND[e['kind']]} · {label(e['zone'])} {seconds(e['seconds'])}（{people(e['people'])}）"
                              for e in events)

        old = describe(legacy) or ("稳守" if radar else "无法判定")
        new = describe(new_events) if new_events and reason != "missing" else PUSH[reason]
        if reason == "missing" and new_events:
            new += "（已观察到" + describe(new_events) + "）"
        if legacy:
            examples["old"].append(code)
            if reason != "team":
                examples["changed"].append(code)
        reasons = []
        for e in legacy:
            for sid in e["people"]:
                _, _, pos, _ = frames[tick_at(e["seconds"])][sid]
                result = check_point(raw_map, e["zone"], pos["area"], pos["z"])
                if result != "符合":
                    reasons.append(f"{people([sid])} {safe(pos['area'] or '—')}，Z {pos['z']:.2f}，{result}")
        if reason == "missing":
            reasons.append("通道、高度或位置资料不足")
        if not legacy and reason == "solo":
            reasons.append("原版忽略单人事件")
        if reason == "team" and any(e["kind"] == "solo" for e in new_events):
            reasons.append("新增独立单人区域")
            examples["mixed"].append(code)
        if len([e for e in new_events if e["kind"] == "team"]) > len(legacy):
            reasons.append("保留各区首次团队事件")
        why = "，".join(reasons) or ("同帧团队结论一致" if legacy else "两版均未发现前压")
        comparison.append((code, old, new, why))
        body.extend([f"原版投影结论为{old}。{why}。", ""])

        focus = FOCUS.get((directory.name, rn)) if radar else None
        observed = new_events + legacy
        if focus:
            tick, zone = focus
            ids = [sid for sid, values in frames.get(tick, {}).items() if values[0] == zone]
            observed.append({"zone": zone, "people": ids, "kind": "focus", "seconds": (tick - freeze) / match.tick_rate})
        for e in observed:
            tick = tick_at(e["seconds"])
            marks = []
            for i, sid in enumerate(e["people"], 1):
                for when in (tick - step, tick, tick + step):
                    if sid in frames.get(when, {}):
                        _, _, pos, uv = frames[when][sid]
                        if uv:
                            marks.append((i, advanced["names"][sid], when, pos["area"], uv, pos["z"]))
            samples.append(Sample(raw_map, directory.name, rn, tick, e["seconds"], e["zone"], e["kind"], marks))

        def frame_table(ticks):
            rows = [
                "| 观察时刻 | tick | 存活 CT | 投影前压区 | 原始地点 | 楼层 | 世界 X, Y, Z | 雷达 U, V | 新版通道判定 |",
                "|---|---|---|---|---|---|---|---|---|",
            ]
            for tick in sorted(ticks):
                if not freeze <= tick <= r["end_tick"]:
                    continue
                sec = seconds((tick - freeze) / match.tick_rate)
                if tick > until:
                    sec += "（仅参照）"
                if not frames.get(tick):
                    rows.append(f"| {sec} | {tick} | 无存活位置记录 | — | — | — | — | — | — |")
                for sid, (_, row, _, _) in frames.get(tick, {}).items():
                    rows.append(f"| {sec} | {tick} | {people([sid])} | {row} |")
            return rows + [""]

        centers = {tick_at(e["seconds"]) for e in observed}
        if conflict_tick:
            centers.add(conflict_tick)
        if not centers:
            centers.add(until)
        body.extend(frame_table({tick + offset for tick in centers for offset in (-step, 0, step)}))
        if focus and radar:
            tick, zone = focus
            focus_rows.extend([
                f"## [{safe(directory.name)} · {code}]({quote(out.name)}#{code.lower()})", "",
                f"地图 {raw_map}，build {build}，{seconds((tick - freeze) / match.tick_rate)}，tick {tick}。"
                f"[查看叠图](地图校准.html#{quote(samples[-1].anchor)})", "",
                f"原版为{old}。本轮为{new}。{why}。", "",
                f"本处检查 {label(zone)}（{zone}）。{limits(raw_map, zone)}。", "",
                *frame_table({tick - step, tick, tick + step}),
            ])
        body.extend(["### 冻结结束 · 出生点参照", "",
                     "| 阵营 | 选手 | 原始地点 | 楼层 | 世界坐标 | 雷达坐标 | 距本方参照点（雷达单位） |",
                     "|---|---|---|---|---|---|---|", *reference, ""])
        snapshot("CT 第 20 秒", evidence["setup"]["CT"], ct["team"])
        snapshot("T 第 20 秒", evidence["setup"]["T"], t["team"])

        outcome = ("胜" if winner == t["team"] else "负") if r["winner"] else winner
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
                    f"- {people([sid])}　最后入口 {label('via:' + a['route'])}，{seconds(a['seconds'])}，"
                    f"tick {tick_at(a['seconds'])}，{safe(a['area'] or '—')}，{floor}，"
                    f"{coords(xyz)}，雷达 {coords(uv[:2] if uv else None)}"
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
            "| tick | 前压区 | 原始地点 | 楼层 | 世界坐标 | 雷达坐标 | 通道判定 |",
            "|---|---|---|---|---|---|---|",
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
        "samples": samples, "focus": focus_rows, "comparison": comparison,
    }


def generate(source: Path, destination: Path) -> Path:
    directories = sorted(p.parent for p in source.glob("*/meta.json"))
    if not directories:
        raise ValueError(f"{source} 下找不到比赛子目录")
    destination.mkdir(parents=True, exist_ok=True)
    results = [write_match(d, destination / f"{d.name}.md") for d in directories]
    write_calibration(destination / "地图校准.html", [s for r in results for s in r["samples"]])
    totals = sum((r["tempo"] for r in results), Counter())
    counts = Counter({key: sum(len(r["examples"][key]) for r in results) for key in (*PUSH, "old", "mixed")})
    examples = [
        "# 三处边界 · 新旧判定及相邻帧", "",
        "原版依同层矩形投影，新版另核对原始通道与高度。第 20 秒计入，之后一帧仅供核对。"
        "单人和团队按区域分别保留，整局有团队则归团队。下表保留同帧所有存活 CT，按原始精度判定。", "",
        "本材料只展示计算依据。用户反馈由产品单独记录。", "",
    ]
    for result in results:
        examples.extend(result["focus"])
    (destination / "重点抽查.md").write_text("\n".join(examples), encoding="utf-8")
    summary = (f"原版按矩形投影复算为团队 {counts['old']} 局、未触发团队 {totals.total() - counts['old']} 局。"
               f"新版有团队 {counts['team']} 局，"
               f"其中混合 {counts['mixed']} 局。仅单人 {counts['solo']} 局，无前压 {counts['none']} 局，"
               f"无法判定 {counts['missing']} 局。")
    changes = [
        "# 逐局前压新旧对照", "", summary, "",
        "旧版取首次有两名存活 CT 同帧落在同区矩形的时刻。新版在同一帧检查楼层、通道和高度，"
        "同一地区首次满足团队时按团队记入，否则保留每人的首次单人事件。", "",
        "| 场次与回合 | 原版矩形 | 新版判定 | 差异依据 |", "|---|---|---|---|",
    ]
    for result in results:
        for code, old, new, why in result["comparison"]:
            changes.append(f"| [{safe(result['name'])} {code}]({result['path']}#{code.lower()}) | {old} | {new} | {why} |")
    (destination / "逐局前压对照.md").write_text("\n".join(changes) + "\n", encoding="utf-8")
    index = [
        "# 0.4.0 · 站位、前压与进攻路线核对表", "",
        "[三处边界与相邻帧](重点抽查.md) · [逐局前压差异](逐局前压对照.md) · [六图校准和实测叠图](地图校准.html)", "",
        f"真实比赛 {len(results)} 场，覆盖 {len(set(r['map'] for r in results))} 张地图，共 {totals.total()} 局。"
        "点比赛名查看逐局记录，点回合号查看冻结结束、前压、站位及进点证据。", "",
        summary, "",
        "| 比赛 | 地图 | build | 回合 | 原版团队 | 新版有团队 | 其中混合 | 仅单人 | 无前压 | 防守未知 | 快攻 | 常规 | 慢打 | 未进点 | 进点未知 | 路线未识别 |",
        "|" + "---|" * 16,
    ]
    ordered = ("fast", "normal", "slow", "no_entry", "missing")
    for r in results:
        c, examples = r["tempo"], r["examples"]
        index.append(
            f"| [{safe(r['name'])}]({r['path']}) | {safe(r['map'])} | {r['build'] or '—'} | {c.total()} | "
            + " | ".join(str(len(examples[key])) for key in ("old", "team", "mixed", "solo", "none", "missing"))
            + " | " + " | ".join(str(c[key]) for key in ordered) + f" | {len(examples['unknown'])} |"
        )
    index.extend(["", "## 抽查入口", ""])
    for key, title in {"changed": "原版有团队，本轮已调整", **PUSH, "mixed": "有团队且另有单人", "unknown": "路线未识别", "entry_missing": "首次进点无法判定"}.items():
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
