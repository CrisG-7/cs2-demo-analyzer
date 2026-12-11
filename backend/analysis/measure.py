"""命令 2：批量解析一个 demo 文件夹，测量耗时、内存和文件大小，生成报告和核对表。

用法（在 backend 目录）：
    uv run python -m analysis.measure <demo 文件夹> <输出目录>

输出目录里会有：
    测量报告.md            每场的耗时、内存峰值、明细大小、是否达标，以及汇总和建议
    核对表/<文件名>.md      每场的逐回合核对表
    matches/<文件名>/       每场的比赛明细（5 个 Parquet 文件和 meta.json）

每场在单独的子进程里解析；解析器和表格计算都限制为 2 个线程。
"""

from __future__ import annotations

import os

# 线程限制必须在导入 polars、awpy 之前设好，子进程也继承这些设置。
# AWPY_TICK_SEGMENTS 控制 awpy 并行解码的段数（awpy 文档没写，实测有效）。
THREAD_LIMIT = 2
THREAD_ENV = {
    "AWPY_TICK_SEGMENTS": str(THREAD_LIMIT),
    "RAYON_NUM_THREADS": str(THREAD_LIMIT),
    "POLARS_MAX_THREADS": str(THREAD_LIMIT),
}
os.environ.update(THREAD_ENV)

import argparse  # noqa: E402
import json  # noqa: E402
import platform  # noqa: E402
import shutil  # noqa: E402
import subprocess  # noqa: E402
import sys  # noqa: E402
import threading  # noqa: E402
from dataclasses import dataclass, field  # noqa: E402
from datetime import datetime  # noqa: E402
from importlib.metadata import version  # noqa: E402
from pathlib import Path  # noqa: E402
from typing import Any  # noqa: E402

from analysis.checklist import write_checklist  # noqa: E402
from analysis.demo_parser import INCOMPLETE_LABEL, SAMPLE_RATE_HZ  # noqa: E402

BACKEND_DIR = Path(__file__).resolve().parent.parent

# 达标线（SPEC-002）
MAX_MEMORY_MB = 2.5 * 1024
MAX_PARSE_SECONDS = 180.0
# 单场子进程最多运行多久，超过就停掉并记为失败
WORKER_TIMEOUT_SECONDS = 15 * 60

REPORT_NAME = "测量报告.md"
CHECKLIST_DIR = "核对表"
MATCHES_DIR = "matches"


@dataclass
class WorkerRun:
    payload: dict[str, Any]
    max_rss_mb: float
    exit_code: int


@dataclass
class DemoResult:
    file: str
    size_bytes: int
    parse: WorkerRun | None = None
    roster: WorkerRun | None = None
    output_bytes: int = 0
    error: str | None = None
    checklist: Path | None = None
    notes: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.error is None and self.parse is not None and bool(self.parse.payload.get("ok"))

    @property
    def parse_seconds(self) -> float | None:
        return self.parse.payload.get("seconds") if self.parse else None

    @property
    def memory_mb(self) -> float | None:
        return self.parse.max_rss_mb if self.parse else None

    @property
    def passed(self) -> bool:
        return (
            self.ok
            and self.memory_mb is not None
            and self.memory_mb <= MAX_MEMORY_MB
            and self.parse_seconds is not None
            and self.parse_seconds <= MAX_PARSE_SECONDS
        )


def _rss_mb(ru_maxrss: int) -> float:
    # macOS 以字节为单位，Linux 以 KB 为单位
    return ru_maxrss / (1024 * 1024) if sys.platform == "darwin" else ru_maxrss / 1024


def run_worker(args: list[str], timeout: float = WORKER_TIMEOUT_SECONDS) -> WorkerRun:
    """在子进程里运行 measure_worker，返回它的 JSON 结果和这个进程自己的内存峰值。"""
    import tempfile

    env = {**os.environ, **THREAD_ENV}
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        proc = subprocess.Popen(
            [sys.executable, "-m", "analysis.measure_worker", *args],
            cwd=BACKEND_DIR,
            env=env,
            stdout=out,
            stderr=err,
        )
        timed_out = threading.Event()

        def kill() -> None:
            timed_out.set()
            proc.kill()

        timer = threading.Timer(timeout, kill)
        timer.start()
        try:
            _, status, usage = os.wait4(proc.pid, 0)
        finally:
            timer.cancel()
        proc.returncode = os.waitstatus_to_exitcode(status)
        out.seek(0)
        err.seek(0)
        stdout = out.read().decode("utf-8", "replace")
        stderr = err.read().decode("utf-8", "replace")
    payload: dict[str, Any] | None = None
    for line in reversed(stdout.strip().splitlines()):
        try:
            payload = json.loads(line)
            break
        except json.JSONDecodeError:
            continue
    if timed_out.is_set():
        payload = {"ok": False, "error": f"超过 {timeout / 60:g} 分钟没有完成，已停止"}
    elif payload is None:
        last = stderr.strip().splitlines()[-1] if stderr.strip() else ""
        payload = {"ok": False, "error": f"解析进程异常退出（退出码 {proc.returncode}）{('：' + last) if last else ''}"}
    return WorkerRun(payload=payload, max_rss_mb=_rss_mb(usage.ru_maxrss), exit_code=proc.returncode)


def _dir_size(path: Path) -> int:
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file())


def measure_demo(demo: Path, out_dir: Path) -> DemoResult:
    result = DemoResult(file=demo.name, size_bytes=demo.stat().st_size)
    match_dir = out_dir / MATCHES_DIR / demo.stem
    checklist = out_dir / CHECKLIST_DIR / f"{demo.stem}.md"
    result.roster = run_worker(["roster", str(demo)])
    result.parse = run_worker(["parse", str(demo), str(match_dir)])
    if not result.parse.payload.get("ok"):
        result.error = result.parse.payload.get("error") or "解析失败"
        # 这次失败了：去掉以前运行留下的明细和核对表，免得和报告对不上
        shutil.rmtree(match_dir, ignore_errors=True)
        checklist.unlink(missing_ok=True)
        return result
    result.output_bytes = _dir_size(match_dir)
    result.notes = list(result.parse.payload.get("warnings") or [])
    result.checklist = write_checklist(match_dir, checklist, result.notes, result.parse.payload.get("gear"))
    return result


def find_demos(demo_dir: Path) -> list[Path]:
    return sorted((p for p in demo_dir.iterdir() if p.is_file() and p.suffix.lower() == ".dem"), key=lambda p: p.name)


# ---------------------------------------------------------------------------
# 本机信息
# ---------------------------------------------------------------------------


def _run(cmd: list[str]) -> str:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=30, check=False).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return ""


def machine_info() -> dict[str, str]:
    info = {"model": "", "cpu": "", "cores": str(os.cpu_count() or ""), "memory": ""}
    if sys.platform == "darwin":
        model_id = _run(["sysctl", "-n", "hw.model"])
        name = ""
        for line in _run(["system_profiler", "SPHardwareDataType"]).splitlines():
            if line.strip().startswith("Model Name:"):
                name = line.split(":", 1)[1].strip()
        info["model"] = f"{name}（{model_id}）" if name else model_id
        info["cpu"] = _run(["sysctl", "-n", "machdep.cpu.brand_string"])
        mem = _run(["sysctl", "-n", "hw.memsize"])
        info["memory"] = f"{int(mem) / 1024**3:.0f} G" if mem.isdigit() else ""
    else:
        try:
            info["model"] = Path("/sys/devices/virtual/dmi/id/product_name").read_text().strip()
        except OSError:
            info["model"] = platform.node()
        try:
            for line in Path("/proc/cpuinfo").read_text().splitlines():
                if line.startswith("model name"):
                    info["cpu"] = line.split(":", 1)[1].strip()
                    break
            for line in Path("/proc/meminfo").read_text().splitlines():
                if line.startswith("MemTotal:"):
                    info["memory"] = f"{int(line.split()[1]) / 1024**2:.1f} G"
                    break
        except OSError:
            pass
    return info


# ---------------------------------------------------------------------------
# 报告
# ---------------------------------------------------------------------------


def _mb(n_bytes: float) -> str:
    if n_bytes < 1024:
        return f"{int(n_bytes)} 字节"
    if n_bytes < 100 * 1024:
        return f"{n_bytes / 1024:.1f} KB"
    return f"{n_bytes / 1024**2:.1f} MB"


def _mem(mb: float | None) -> str:
    if mb is None:
        return "—"
    return f"{mb / 1024:.2f} G" if mb >= 1024 else f"{mb:.0f} MB"


def _secs(s: float | None) -> str:
    return "—" if s is None else f"{s:.1f} 秒"


def _clock(s: float | None) -> str:
    if not s:
        return "—"
    m, sec = divmod(int(round(s)), 60)
    return f"{m}:{sec:02d}"


def _fit(xs: list[float], ys: list[float]) -> tuple[float, float] | None:
    """最小二乘直线 y = a + b·x；点太少或 x 都一样时返回 None。"""
    n = len(xs)
    if n < 2:
        return None
    mx, my = sum(xs) / n, sum(ys) / n
    sxx = sum((x - mx) ** 2 for x in xs)
    if sxx == 0:
        return None
    b = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
    return my - b * mx, b


def suggestions(results: list[DemoResult]) -> list[str]:
    ok = [r for r in results if r.ok and r.memory_mb is not None and r.parse_seconds is not None]
    if not ok:
        return ["没有解析成功的场次，无法给出建议。"]
    sizes = [r.size_bytes / 1024**2 for r in ok]
    mems = [r.memory_mb for r in ok]
    secs = [r.parse_seconds for r in ok]
    biggest = max(ok, key=lambda r: r.size_bytes)
    lines = []

    limits = []
    mem_fit, time_fit = _fit(sizes, mems), _fit(sizes, secs)
    if mem_fit and mem_fit[1] > 0:
        limits.append(((MAX_MEMORY_MB - mem_fit[0]) / mem_fit[1], "内存"))
    if time_fit and time_fit[1] > 0:
        limits.append(((MAX_PARSE_SECONDS - time_fit[0]) / time_fit[1], "耗时"))
    if limits:
        raw, which = min(limits)
        suggested = max(50, int(raw / 2 // 50 * 50))
        beyond = "，超出了这次实测的范围，是外推的估计" if suggested > max(sizes) else ""
        lines.append(
            f"单文件上限：建议 {suggested} MB。理由：实测最大的 {biggest.file}（{_mb(biggest.size_bytes)}）"
            f"内存峰值 {_mem(biggest.memory_mb)}、耗时 {_secs(biggest.parse_seconds)}；按这 {len(ok)} 场拟合，"
            f"{which}最先碰到达标线，约在 {raw:.0f} MB 的 demo，取一半留余量{beyond}。"
        )
    else:
        lines.append(
            f"单文件上限：数据不够拟合，暂按实测最大的 {_mb(biggest.size_bytes)} 作为已验证范围；理由：只有这个大小以内测过。"
        )

    pos_sizes = []
    for r in ok:
        p = r.checklist.parent.parent / MATCHES_DIR / Path(r.file).stem / "positions.parquet" if r.checklist else None
        if p and p.exists():
            pos_sizes.append(p.stat().st_size)
    worst_mem, worst_secs = max(mems), max(secs)
    if worst_mem <= MAX_MEMORY_MB / 2 and worst_secs <= MAX_PARSE_SECONDS / 2:
        pos_note = f"，站位明细每场最大 {_mb(max(pos_sizes))}" if pos_sizes else ""
        lines.append(
            f"抽样频率：建议保持每秒 {SAMPLE_RATE_HZ} 次。理由：最慢一场 {_secs(worst_secs)}、内存峰值最高 {_mem(worst_mem)}，"
            f"都不到达标线的一半{pos_note}，抽样密度不是瓶颈；要不要改，看报告页站位图的效果再定。"
        )
    else:
        lines.append(
            f"抽样频率：建议先降到每秒 {SAMPLE_RATE_HZ // 2} 次再测。理由：最慢一场 {_secs(worst_secs)}、内存峰值最高 {_mem(worst_mem)}，"
            f"已超过达标线的一半，站位抽样是明细里最大的一部分。"
        )
    return lines


def size_section(ok: list[DemoResult]) -> list[str]:
    """按录制时长折算每分钟的 demo 大小，帮助判断文件大小的差异从哪里来。"""
    rows = []
    for r in ok:
        p = r.parse.payload
        minutes = (p.get("duration_seconds") or 0) / 60
        if minutes > 0:
            rows.append((r, p, r.size_bytes / 1024**2 / minutes))
    if not rows:
        return []
    lines = [
        "",
        "文件大小和录制时长：",
        "",
        "| 文件名 | 服务器 | tick 频率 | 比赛时长 | 文件大小 | 每分钟大小 |",
        "|---|---|---:|---:|---:|---:|",
    ]
    for r, p, per_min in rows:
        lines.append(
            f"| {r.file} | {p.get('server_name') or '—'} | {p['tick_rate']:g} | {_clock(p.get('duration_seconds'))} | {_mb(r.size_bytes)} | {per_min:.1f} MB |"
        )
    per = [x[2] for x in rows]
    ticks = {x[1]["tick_rate"] for x in rows}
    if len(rows) >= 2 and max(per) >= 2 * min(per):
        by_server: dict[str, list[float]] = {}
        for _, p, v in rows:
            by_server.setdefault(p.get("server_name") or "未知", []).append(v)
        servers = "；".join(f"{name}：{min(v):.1f} 至 {max(v):.1f} MB" for name, v in by_server.items())
        tick_note = "tick 频率都相同，" if len(ticks) == 1 else ""
        lines += [
            "",
            f"{tick_note}按录制时长折算后，每分钟大小仍相差 {max(per) / min(per):.1f} 倍（按服务器分：{servers}）。"
            "所以大文件不只是因为比赛更长；推测是不同服务器录进 demo 的数据量不同，这一点只是猜测，没有核实。",
        ]
    return lines


def _failure_guess(r: DemoResult) -> str:
    if not r.ok:
        return r.error or "解析失败"
    reasons = []
    if r.memory_mb is not None and r.memory_mb > MAX_MEMORY_MB:
        reasons.append(f"内存峰值 {_mem(r.memory_mb)} 超过 2.5G，可能是 demo 太大或站位抽样太密")
    if r.parse_seconds is not None and r.parse_seconds > MAX_PARSE_SECONDS:
        reasons.append(f"耗时 {_secs(r.parse_seconds)} 超过 3 分钟，可能是 demo 太长或机器太慢")
    return "；".join(reasons)


def render_report(results: list[DemoResult], demo_dir: Path, out_dir: Path, machine: dict[str, str], started: datetime) -> str:
    ok = [r for r in results if r.ok]
    passed = [r for r in results if r.passed]
    lines = [
        "# 解析测量报告（0.2.0）",
        "",
        f"- 运行日期：{started.strftime('%Y-%m-%d %H:%M')}（本机时间，UTC{started.strftime('%z')[:3]}:{started.strftime('%z')[3:]}）",
        f"- 本机型号：{machine['model'] or '未知'}",
        f"- CPU：{machine['cpu'] or '未知'}，{machine['cores'] or '?'} 核",
        f"- 内存：{machine['memory'] or '未知'}",
        f"- 线程数：解析器和表格计算都限制为 {THREAD_LIMIT} 个线程（"
        + "、".join(f"{k}={v}" for k, v in THREAD_ENV.items())
        + "）",
        f"- awpy 版本：{version('awpy')}（polars {version('polars')}，Python {platform.python_version()}）",
        f"- demo 文件夹：{demo_dir}（{len(results)} 个 .dem 文件）",
        f"- 输出目录：{out_dir}",
        f"- 站位抽样：每秒 {SAMPLE_RATE_HZ} 次",
        "- 达标线：内存峰值不超过 2.5G，完整解析耗时不超过 3 分钟",
        "",
        "## 每场结果",
        "",
        "| 文件名 | 文件大小 | 地图 | tick 频率 | 比赛时长 | 回合数 | 比分 | 只读名单耗时 | 完整解析耗时 | 内存峰值 | 明细文件大小 | 是否达标 | 成功或失败原因 |",
        "|---|---:|---|---:|---:|---:|---|---:|---:|---:|---:|:---:|---|",
    ]
    for r in results:
        p = r.parse.payload if r.parse else {}
        roster_secs = r.roster.payload.get("seconds") if r.roster and r.roster.payload.get("ok") else None
        score = f"A {p['score_a']} : {p['score_b']} B" if r.ok else "—"
        outcome = "成功" if r.ok else f"失败：{r.error}"
        if r.ok and p.get("incomplete"):
            outcome += f"；{INCOMPLETE_LABEL}"
        if r.ok and not r.passed:
            outcome += "；" + _failure_guess(r)
        lines.append(
            "| "
            + " | ".join(
                [
                    r.file,
                    _mb(r.size_bytes),
                    p.get("map", "—") if r.ok else "—",
                    f"{p['tick_rate']:g}" if r.ok else "—",
                    _clock(p.get("duration_seconds")) if r.ok else "—",
                    str(p["rounds"]) if r.ok else "—",
                    score,
                    _secs(roster_secs),
                    _secs(r.parse_seconds) if r.ok else "—",
                    _mem(r.memory_mb) if r.ok else "—",
                    _mb(r.output_bytes) if r.ok else "—",
                    "是" if r.passed else "否",
                    outcome,
                ]
            )
            + " |"
        )

    lines += ["", "## 汇总", ""]
    lines.append(f"- 共 {len(results)} 场：成功 {len(ok)} 场，失败 {len(results) - len(ok)} 场；达标 {len(passed)} 场。")
    if ok:
        def stat(values: list[float], fmt) -> str:
            return f"{fmt(max(values))} / {fmt(sum(values) / len(values))}"

        roster_secs = [r.roster.payload["seconds"] for r in ok if r.roster and r.roster.payload.get("ok")]
        lines += [
            "",
            "| 项目 | 最大值 / 平均值 |",
            "|---|---|",
            f"| 文件大小 | {stat([r.size_bytes for r in ok], _mb)} |",
            f"| 只读名单耗时 | {stat(roster_secs, _secs) if roster_secs else '—'} |",
            f"| 完整解析耗时 | {stat([r.parse_seconds for r in ok], _secs)} |",
            f"| 内存峰值 | {stat([r.memory_mb for r in ok], _mem)} |",
            f"| 明细文件大小 | {stat([r.output_bytes for r in ok], _mb)} |",
        ]
    lines += size_section(ok)
    not_passed = [r for r in results if not r.passed]
    if not_passed:
        lines += ["", "没达标的场次和原因猜测：", ""]
        lines += [f"- {r.file}：{_failure_guess(r)}" for r in not_passed]
    else:
        lines += ["", "全部达标。"]

    lines += [
        "",
        "## 线程限制的核对",
        "",
        f"同一时间最多 {THREAD_LIMIT} 个线程在算时，CPU 时间 ÷ 实际耗时不会超过 {THREAD_LIMIT}。",
        "",
        "| 文件名 | 完整解析耗时 | CPU 时间 | CPU 时间 ÷ 耗时 |",
        "|---|---:|---:|---:|",
    ]
    for r in ok:
        cpu = r.parse.payload.get("cpu_seconds")
        ratio = cpu / r.parse_seconds if cpu is not None and r.parse_seconds else None
        lines.append(f"| {r.file} | {_secs(r.parse_seconds)} | {_secs(cpu)} | {'—' if ratio is None else f'{ratio:.2f}'} |")

    noted = [r for r in ok if r.notes]
    lines += ["", "## 各场的注意事项", ""]
    if noted:
        for r in noted:
            lines += [f"- {r.file}：" + "；".join(r.notes)]
    else:
        lines.append("无。每场的回合数都等于双方比分之和，有一方达到获胜分，换边和选手实际阵营一致，包点地点名齐全。")

    lines += ["", "## 建议", "", "以下只是建议，标准由负责人确认后才写回技术方案。", ""]
    lines += [f"- {s}" for s in suggestions(results)]

    lines += [
        "",
        "## 说明",
        "",
        "- 完整解析耗时：子进程里从打开 demo 到写完比赛明细的时间，不含 Python 启动。",
        "- 内存峰值：解析子进程的最大常驻内存，包括 Python 本身和 awpy 映射进内存的 demo 文件。每场一个进程，互不累加。",
        "- 只读名单耗时：在另一个子进程里只读出地图、双方队伍（A / B）和选手的时间。",
        "- 比赛时长：demo 的录制时长。1G = 1024 MB。",
        "- 购买类型用的是“买完以后”的装备价值和剩余金钱：在场人数取冻结时间结束时；购买时间结束取 demo 里的“购买时间结束”事件"
        "（没有事件时按 mp_buytime 推算）。花费是这段时间里每名选手的钱每次减少的数额之和（买枪、买甲、买道具都会让钱减少，"
        "击杀奖励让钱增加，不计入）。装备价值 = 冻结时间结束时的装备价值 + 花费；剩余金钱 = 冻结时间结束时的钱 − 花费，最少为 0。"
        "长枪数 = 冻结时间结束时手上的长枪 + 购买时间内买的长枪，最多不超过在场人数，捡来的不算；护甲数 = 购买时间内活着时穿过护甲的人数。"
        "买了又退回的极少见，按买了算。",
        f"- 逐回合核对表在 `{CHECKLIST_DIR}/`，比赛明细在 `{MATCHES_DIR}/`。",
    ]
    return "\n".join(lines) + "\n"


def measure_folder(demo_dir: str | Path, out_dir: str | Path, progress=print) -> tuple[list[DemoResult], Path]:
    demo_dir = Path(demo_dir).resolve()
    out_dir = Path(out_dir).resolve()
    if not demo_dir.is_dir():
        raise FileNotFoundError(f"demo 文件夹不存在：{demo_dir}")
    demos = find_demos(demo_dir)
    if not demos:
        raise FileNotFoundError(f"文件夹里没有 .dem 文件：{demo_dir}")
    out_dir.mkdir(parents=True, exist_ok=True)
    started = datetime.now().astimezone()
    machine = machine_info()
    results = []
    for i, demo in enumerate(demos, 1):
        progress(f"[{i}/{len(demos)}] {demo.name} …")
        r = measure_demo(demo, out_dir)
        if r.ok:
            progress(f"    成功：{_secs(r.parse_seconds)}，内存峰值 {_mem(r.memory_mb)}，{'达标' if r.passed else '未达标'}")
        else:
            progress(f"    失败：{r.error}")
        results.append(r)
    report = out_dir / REPORT_NAME
    report.write_text(render_report(results, demo_dir, out_dir, machine, started), encoding="utf-8")
    return results, report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m analysis.measure", description="批量解析 demo 文件夹，生成测量报告和核对表。")
    ap.add_argument("demo_dir", help="demo 文件夹，例如项目根目录的 demo/")
    ap.add_argument("out_dir", help="输出目录，例如项目根目录的 results/0.2.0/")
    args = ap.parse_args(argv)
    try:
        results, report = measure_folder(args.demo_dir, args.out_dir)
    except FileNotFoundError as e:
        print(f"无法开始：{e}", file=sys.stderr)
        return 1
    ok = sum(r.ok for r in results)
    print(f"完成：{len(results)} 场，成功 {ok} 场，达标 {sum(r.passed for r in results)} 场。")
    print(f"测量报告：{report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
