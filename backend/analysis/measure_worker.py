"""解析用的子进程：每场 demo 在单独的进程里解析，内存用完就还，崩溃也不影响调用它的程序。

由 analysis.measure（命令 2）和 worker（网站的解析进程）调用，最后一行输出 JSON：
    python -m analysis.measure_worker parse <demo> <输出目录>
    python -m analysis.measure_worker roster <demo>
"""

from __future__ import annotations

import json
import os
import sys
import threading
import time
from typing import Any


def exit_with_parent() -> None:
    """调用它的程序被强行结束时，这个子进程也退出，不留在后台继续解析。"""
    parent = os.getppid()

    def watch() -> None:
        while os.getppid() == parent:
            time.sleep(1)
        os._exit(1)

    threading.Thread(target=watch, daemon=True).start()


def read_payload(stdout: str, stderr: str, exit_code: int) -> dict[str, Any]:
    """从子进程的输出里取出最后一行 JSON；没有的话说明它异常退出了。"""
    for line in reversed(stdout.strip().splitlines()):
        try:
            return json.loads(line)
        except json.JSONDecodeError:
            continue
    last = stderr.strip().splitlines()[-1] if stderr.strip() else ""
    return {"ok": False, "error": f"解析进程异常退出（退出码 {exit_code}）{('：' + last) if last else ''}"}


def main(argv: list[str]) -> int:
    exit_with_parent()
    from analysis.demo_parser import DemoError, parse_demo, read_roster

    mode = argv[0]
    started = time.perf_counter()
    cpu0 = os.times()
    try:
        if mode == "parse":
            result = parse_demo(argv[1], argv[2])
            payload = {
                "ok": True,
                "map": result.map_name,
                "tick_rate": result.tick_rate,
                "duration_seconds": result.duration_seconds,
                "server_name": result.server_name,
                "rounds": result.rounds,
                "score_a": result.score_a,
                "score_b": result.score_b,
                "warnings": result.warnings,
                "incomplete": result.incomplete,
                "bombsite_places_missing": result.bombsite_places_missing,
                "gear": result.gear,
            }
        elif mode == "roster":
            payload = {"ok": True, "roster": read_roster(argv[1])}
        else:
            print(json.dumps({"ok": False, "error": f"未知的模式：{mode}"}, ensure_ascii=False))
            return 2
    except DemoError as e:
        payload = {"ok": False, "error": str(e), "code": e.code}
    elapsed = time.perf_counter() - started
    cpu1 = os.times()
    payload["pid"] = os.getpid()
    payload["seconds"] = elapsed
    payload["cpu_seconds"] = (cpu1.user - cpu0.user) + (cpu1.system - cpu0.system)
    print(json.dumps(payload, ensure_ascii=False))
    return 0 if payload["ok"] else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
