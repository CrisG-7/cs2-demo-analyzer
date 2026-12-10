"""读出模型写的要点，检查引用的回合号是否存在于这场比赛。"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

# 正文里提到的回合号，例如“第 7 回合”“回合 7”“round 7”“R7”
_ROUND_IN_TEXT = re.compile(r"第\s*(\d+)\s*(?:个)?回合|回合\s*(\d+)|\b[Rr]ounds?\s*(\d+)|\bR(\d+)\b")


@dataclass
class Point:
    text: str
    rounds: list[int]
    missing_rounds: list[int] = field(default_factory=list)  # 引用了但比赛里没有的
    text_rounds: list[int] = field(default_factory=list)  # 正文里提到的回合号
    missing_text_rounds: list[int] = field(default_factory=list)


@dataclass
class CheckResult:
    parsed: bool
    points: list[Point]
    note: str = ""
    error: str = ""

    @property
    def point_count(self) -> int:
        return len(self.points)

    @property
    def without_rounds(self) -> int:
        return sum(1 for p in self.points if not p.rounds)

    @property
    def missing(self) -> list[int]:
        found: list[int] = []
        for p in self.points:
            for n in p.missing_rounds + p.missing_text_rounds:
                if n not in found:
                    found.append(n)
        return found


def _extract_json(text: str) -> dict | None:
    s = text.strip()
    fence = re.search(r"```(?:json)?\s*(.*?)```", s, re.S)
    if fence:
        s = fence.group(1).strip()
    start, end = s.find("{"), s.rfind("}")
    if start < 0 or end <= start:
        return None
    try:
        obj = json.loads(s[start : end + 1])
    except json.JSONDecodeError:
        return None
    return obj if isinstance(obj, dict) else None


def _as_round(value) -> int | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        m = re.search(r"\d+", value)
        return int(m.group()) if m else None
    return None


def rounds_in_text(text: str) -> list[int]:
    found = []
    for m in _ROUND_IN_TEXT.finditer(text):
        n = int(next(g for g in m.groups() if g))
        if n not in found:
            found.append(n)
    return found


def check_output(text: str, valid_rounds: set[int]) -> CheckResult:
    obj = _extract_json(text)
    if obj is None or not isinstance(obj.get("points"), list):
        return CheckResult(parsed=False, points=[], error="输出不是约定的 JSON 格式，无法逐条检查")
    points = []
    for item in obj["points"]:
        if isinstance(item, str):
            item = {"text": item, "rounds": []}
        if not isinstance(item, dict):
            continue
        raw = item.get("rounds") or []
        if not isinstance(raw, list):
            raw = [raw]
        rounds = [n for n in (_as_round(v) for v in raw) if n is not None]
        text_value = str(item.get("text", "")).strip()
        in_text = rounds_in_text(text_value)
        points.append(
            Point(
                text=text_value,
                rounds=rounds,
                missing_rounds=[n for n in rounds if n not in valid_rounds],
                text_rounds=in_text,
                missing_text_rounds=[n for n in in_text if n not in valid_rounds and n not in rounds],
            )
        )
    return CheckResult(parsed=True, points=points, note=str(obj.get("note") or "").strip())
