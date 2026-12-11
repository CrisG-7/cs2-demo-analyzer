"""命令 1：解析一场 demo，写出比赛明细。

用法（在 backend 目录）：
    uv run python -m analysis.parse <demo 文件> <输出目录>
"""

from __future__ import annotations

import argparse
import sys
import time

from analysis.demo_parser import DemoError, parse_demo


def format_score(a: int, b: int) -> str:
    return f"A {a} : {b} B"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m analysis.parse", description="解析一场 CS2 demo，写出比赛明细。")
    ap.add_argument("demo", help=".dem 文件的路径")
    ap.add_argument("out_dir", help="输出目录，例如 results/0.2.0/matches/<文件名>/")
    args = ap.parse_args(argv)

    started = time.perf_counter()
    try:
        result = parse_demo(args.demo, args.out_dir)
    except DemoError as e:
        print(f"解析失败：{e}", file=sys.stderr)
        return 1
    elapsed = time.perf_counter() - started
    print(f"地图：{result.map_name}")
    print(f"回合数：{result.rounds}")
    print(f"比分：{format_score(result.score_a, result.score_b)}（A = 第一回合打 CT 的一方）")
    print(f"耗时：{elapsed:.1f} 秒")
    print(f"输出位置：{result.out_dir}")
    for w in result.warnings:
        print(f"注意：{w}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
