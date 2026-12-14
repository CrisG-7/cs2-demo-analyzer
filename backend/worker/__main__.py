"""解析进程：从任务表领任务，一次处理一个。

用法（在 backend 目录）：
    uv run python -m worker
start.sh 会自动启动它。收到 Ctrl+C 或 SIGTERM 时，把手上的任务放回队列再退出。
"""

from __future__ import annotations

import os
import signal
import threading

from analysis.threads import THREAD_ENV

# 要在导入 polars 之前设好
os.environ.update(THREAD_ENV)

import logging  # noqa: E402

from worker.loop import run_forever  # noqa: E402


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s [解析进程] %(message)s", datefmt="%H:%M:%S")
    stop = threading.Event()
    for name in (signal.SIGINT, signal.SIGTERM):
        signal.signal(name, lambda *_: stop.set())
    run_forever(stop)


if __name__ == "__main__":
    main()
