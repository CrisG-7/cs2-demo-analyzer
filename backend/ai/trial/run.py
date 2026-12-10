"""命令 3：用命令 2 生成的比赛明细试跑 DeepSeek 摘要。

用法（在 backend 目录）：
    uv run python -m ai.trial <结果目录> --match <名字> [--match <名字> ...] [--env-file <.env 路径>]

每场比赛研究队伍 A，分别请配置里的每个模型用中文和英文各写一次。
按 Anthropic 格式调用 DeepSeek，关闭思考模式；单次失败记录原因后继续，不自动重试。
累计费用达到上限就停止，已完成的结果照常写进报告。
"""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Protocol

from ai.trial.citations import CheckResult, check_output
from ai.trial.match_data import build_match_data
from ai.trial.pricing import Config, cost_micro, load_config, yuan
from ai.trial.prompts import build_messages
from analysis.checklist import load_match

REPORT_NAME = "摘要试跑报告.md"
KEY_NAME = "DEEPSEEK_API_KEY"
LANGUAGE_LABEL = {"zh": "中文", "en": "英文"}


class StopRun(Exception):
    """整次试跑都无法继续（没有 key、key 无效）。str(e) 是一句原因。"""


class CallFailed(Exception):
    """单次调用失败。str(e) 是原因。"""


@dataclass
class Reply:
    text: str
    input_tokens: int  # 未命中缓存的输入
    cache_read_tokens: int  # 命中缓存的输入
    output_tokens: int


class Sender(Protocol):
    def __call__(self, model: str, system: str, user: str) -> Reply: ...


@dataclass
class CallResult:
    match: str
    model: str
    language: str
    status: str  # ok / failed / skipped
    reason: str = ""
    reply: Reply | None = None
    seconds: float = 0.0
    peak: bool | None = None
    cost_micro: int = 0
    check: CheckResult | None = None

    @property
    def total_input(self) -> int:
        return 0 if self.reply is None else self.reply.input_tokens + self.reply.cache_read_tokens


@dataclass
class TrialResult:
    calls: list[CallResult] = field(default_factory=list)
    matches: list[dict] = field(default_factory=list)
    total_micro: int = 0
    stopped_reason: str = ""


# ---------------------------------------------------------------------------
# key
# ---------------------------------------------------------------------------


def read_key(env_file: Path | None, environ: dict[str, str]) -> str:
    """从 .env 文件（指定时）或环境变量读 key。找不到就抛 StopRun。"""
    if env_file is not None:
        if not env_file.is_file():
            raise StopRun(f"找不到 .env 文件：{env_file}")
        for line in env_file.read_text(encoding="utf-8").splitlines():
            name, sep, value = line.strip().partition("=")
            if sep and name.strip() == KEY_NAME:
                value = value.strip().strip('"').strip("'")
                if value:
                    return value
        raise StopRun(f".env 文件里没有 {KEY_NAME}：{env_file}")
    value = (environ.get(KEY_NAME) or "").strip()
    if not value:
        raise StopRun(f"没有 DeepSeek key：请设置环境变量 {KEY_NAME}，或用 --env-file 指定 .env 文件")
    return value


def scrub(text: str, secret: str) -> str:
    return text.replace(secret, "***") if secret else text


def deepseek_sender(config: Config, key: str, http_client=None) -> Sender:
    """真实调用：Anthropic 格式，关闭思考模式，不自动重试。http_client 只在测试里替换。"""
    import anthropic

    client = anthropic.Anthropic(
        api_key=key, base_url=config.base_url, max_retries=0, timeout=config.timeout_seconds, http_client=http_client
    )

    def send(model: str, system: str, user: str) -> Reply:
        try:
            msg = client.messages.create(
                model=model,
                max_tokens=config.max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
                thinking={"type": "disabled"},
            )
        except anthropic.AuthenticationError as e:
            raise StopRun(f"DeepSeek key 无效（接口返回 {e.status_code}），已停止") from None
        except anthropic.APIStatusError as e:
            raise CallFailed(scrub(f"接口返回 {e.status_code}：{e.message}", key)) from None
        except anthropic.APITimeoutError:
            raise CallFailed(f"超过 {config.timeout_seconds:g} 秒没有返回") from None
        except anthropic.APIConnectionError as e:
            raise CallFailed(scrub(f"连接失败：{e}", key)) from None
        text = "".join(getattr(b, "text", "") for b in msg.content if getattr(b, "type", "") == "text")
        u = msg.usage
        return Reply(
            text=text,
            input_tokens=u.input_tokens or 0,
            cache_read_tokens=u.cache_read_input_tokens or 0,
            output_tokens=u.output_tokens or 0,
        )

    return send


# ---------------------------------------------------------------------------
# 试跑
# ---------------------------------------------------------------------------


def run_trial(
    results_dir: Path,
    match_names: list[str],
    config: Config,
    send: Sender,
    now: Callable[[], datetime] = lambda: datetime.now().astimezone(),
    progress: Callable[[str], None] = print,
) -> TrialResult:
    trial = TrialResult()
    prepared = []
    for name in match_names:
        match_dir = results_dir / "matches" / name
        if not (match_dir / "meta.json").is_file():
            raise StopRun(f"找不到比赛明细：{match_dir}（请先运行命令 2）")
        match = load_match(match_dir)
        data = build_match_data(match, "A")
        valid = {r["round"] for r in data["rounds"]}
        prepared.append((name, data, valid))
        trial.matches.append(
            {
                "name": name,
                "map": data["map"],
                "score": f"A {data['teams']['A']['final_score']} : {data['teams']['B']['final_score']} B",
                "team_name": data["teams"]["A"]["name"],
                "rounds": data["round_count"],
            }
        )

    plan = [(name, data, valid, model, lang) for name, data, valid in prepared for model in config.models for lang in config.languages]
    for i, (name, data, valid, model, lang) in enumerate(plan, 1):
        label = f"[{i}/{len(plan)}] {name} · {model} · {LANGUAGE_LABEL.get(lang, lang)}"
        if trial.total_micro >= config.cost_cap_micro:
            trial.stopped_reason = f"累计费用 {yuan(trial.total_micro)} 已达到上限 {yuan(config.cost_cap_micro)}，停止调用"
            trial.calls.append(CallResult(name, model, lang, "skipped", reason="已达到费用上限，未调用"))
            progress(f"{label}：跳过（已达到费用上限）")
            continue
        system, user = build_messages(data, lang)
        started_at = now()
        peak = config.is_peak(started_at)
        t0 = time.perf_counter()
        try:
            reply = send(model, system, user)
        except StopRun:
            raise
        except CallFailed as e:
            trial.calls.append(CallResult(name, model, lang, "failed", reason=str(e), seconds=time.perf_counter() - t0, peak=peak))
            progress(f"{label}：失败（{e}）")
            continue
        seconds = time.perf_counter() - t0
        cost = cost_micro(config, model, peak, reply.cache_read_tokens, reply.input_tokens, reply.output_tokens)
        trial.total_micro += cost
        check = check_output(reply.text, valid)
        trial.calls.append(CallResult(name, model, lang, "ok", reply=reply, seconds=seconds, peak=peak, cost_micro=cost, check=check))
        progress(f"{label}：完成，{yuan(cost)}，累计 {yuan(trial.total_micro)}")
    return trial


# ---------------------------------------------------------------------------
# 报告
# ---------------------------------------------------------------------------


def _fence(text: str) -> list[str]:
    return ["````text", text.rstrip(), "````"]


def render_report(trial: TrialResult, config: Config, started: datetime, stop_reason: str = "") -> str:
    lines = [
        "# DeepSeek 摘要试跑报告（0.2.0）",
        "",
        f"- 运行时间：{started.strftime('%Y-%m-%d %H:%M')}（本机时间，UTC{started.strftime('%z')[:3]}:{started.strftime('%z')[3:]}）",
        f"- 接口：{config.base_url}（Anthropic 格式，关闭思考模式，最多输出 {config.max_tokens} tokens，不自动重试）",
        f"- 模型：{'、'.join(config.models)}；语言：{'、'.join(LANGUAGE_LABEL.get(x, x) for x in config.languages)}",
        "- 研究队伍：每场都是队伍 A（第一回合打 CT 的一方）",
        f"- 费用上限：{yuan(config.cost_cap_micro)}；累计费用：**{yuan(trial.total_micro)}**",
        "- 发给模型的数据：比分、每回合胜负和获胜方式、双方购买类型和装备价值、T 方节奏、下包点、每名选手的击杀和死亡、首杀和首死、狙击枪击杀、道具投掷数。选手只用游戏名，不含 Steam ID。",
    ]
    if stop_reason or trial.stopped_reason:
        lines.append(f"- 提前停止：{stop_reason or trial.stopped_reason}")
    lines += ["", "## 比赛", "", "| 比赛 | 地图 | 比分 | 回合数 | 队伍 A |", "|---|---|---|---:|---|"]
    for m in trial.matches:
        lines.append(f"| {m['name']} | {m['map']} | {m['score']} | {m['rounds']} | {m['team_name']} |")

    lines += ["", "## 价格（元 / 百万 tokens）", "", "| 模型 | 时段 | 输入（命中缓存） | 输入（未命中缓存） | 输出 |", "|---|---|---:|---:|---:|"]
    for model in config.models:
        for peak in (True, False):
            p = config.prices(model, peak)
            lines.append(f"| {model} | {'高峰' if peak else '空闲'} | {p['cache_hit']:g} | {p['cache_miss']:g} | {p['output']:g} |")
    lines += ["", "高峰时段为北京时间周一至周五 9:00–12:00、14:00–18:00，其余为空闲时段（法定节假日也按高峰价算，费用只会估高）。"]

    lines += [
        "",
        "## 汇总",
        "",
        "| # | 比赛 | 模型 | 语言 | 结果 | 要点条数 | 没附回合号 | 不存在的回合号 | 输入 tokens（其中命中缓存） | 输出 tokens | 耗时 | 时段 | 费用 |",
        "|---:|---|---|---|---|---:|---:|---|---:|---:|---:|---|---:|",
    ]
    for i, c in enumerate(trial.calls, 1):
        if c.status == "ok":
            ch = c.check
            status = "完成" if ch.parsed else "完成（格式不对）"
            missing = "、".join(map(str, ch.missing)) or "无"
            lines.append(
                f"| {i} | {c.match} | {c.model} | {LANGUAGE_LABEL.get(c.language, c.language)} | {status} | {ch.point_count} | {ch.without_rounds} | {missing} | "
                f"{c.total_input}（{c.reply.cache_read_tokens}） | {c.reply.output_tokens} | {c.seconds:.1f} 秒 | {'高峰' if c.peak else '空闲'} | {yuan(c.cost_micro)} |"
            )
        else:
            status = "失败" if c.status == "failed" else "未调用"
            lines.append(
                f"| {i} | {c.match} | {c.model} | {LANGUAGE_LABEL.get(c.language, c.language)} | {status}：{c.reason} | — | — | — | — | — | "
                f"{f'{c.seconds:.1f} 秒' if c.status == 'failed' else '—'} | — | — |"
            )
    lines += ["", f"总费用：**{yuan(trial.total_micro)}**（{len([c for c in trial.calls if c.status == 'ok'])} 次成功调用）"]

    lines += ["", "## 每次的结果"]
    for i, c in enumerate(trial.calls, 1):
        lines += ["", f"### {i}. {c.match} · {c.model} · {LANGUAGE_LABEL.get(c.language, c.language)}", ""]
        if c.status != "ok":
            lines.append(f"- 结果：{'失败' if c.status == 'failed' else '未调用'}，{c.reason}")
            continue
        ch = c.check
        lines += [
            f"- 输入 tokens：{c.total_input}（其中命中缓存 {c.reply.cache_read_tokens}）；输出 tokens：{c.reply.output_tokens}",
            f"- 耗时：{c.seconds:.1f} 秒；时段：{'高峰' if c.peak else '空闲'}；费用：{yuan(c.cost_micro)}",
        ]
        if not ch.parsed:
            lines.append(f"- 引用检查：{ch.error}")
        else:
            lines.append(f"- 要点 {ch.point_count} 条，没附回合号 {ch.without_rounds} 条，不存在的回合号：{'、'.join(map(str, ch.missing)) or '无'}")
            lines += ["", "| # | 要点 | 引用的回合 | 检查 |", "|---:|---|---|---|"]
            for j, p in enumerate(ch.points, 1):
                problems = []
                if not p.rounds:
                    problems.append("没附回合号")
                if p.missing_rounds:
                    problems.append("不存在：" + "、".join(map(str, p.missing_rounds)))
                if p.missing_text_rounds:
                    problems.append("正文提到不存在的回合：" + "、".join(map(str, p.missing_text_rounds)))
                cited = "、".join(map(str, p.rounds)) or "—"
                text = p.text.replace("|", "\\|").replace("\n", " ")
                lines.append(f"| {j} | {text} | {cited} | {'；'.join(problems) or '通过'} |")
            if ch.note:
                lines += ["", f"模型的说明：{ch.note}"]
        lines += ["", "原文："] + _fence(c.reply.text)
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None, environ: dict[str, str] | None = None, sender_factory=None) -> int:
    import os

    ap = argparse.ArgumentParser(prog="python -m ai.trial", description="用命令 2 的比赛明细试跑 DeepSeek 摘要。")
    ap.add_argument("results_dir", help="命令 2 的输出目录，例如项目根目录的 results/0.2.0/")
    ap.add_argument("--match", action="append", required=True, help="比赛名（results/0.2.0/matches/ 下的目录名），可以写多次")
    ap.add_argument("--env-file", help="放 DEEPSEEK_API_KEY 的 .env 文件；不写就读环境变量")
    ap.add_argument("--report", help="报告写到哪里，默认是结果目录下的“摘要试跑报告.md”")
    args = ap.parse_args(argv)

    results_dir = Path(args.results_dir).resolve()
    report = Path(args.report).resolve() if args.report else results_dir / REPORT_NAME
    config = load_config()
    started = datetime.now().astimezone()
    key = ""
    try:
        key = read_key(Path(args.env_file).resolve() if args.env_file else None, os.environ if environ is None else environ)
        send = (sender_factory or deepseek_sender)(config, key)
        trial = run_trial(results_dir, args.match, config, send)
    except StopRun as e:
        print(scrub(f"已停止：{e}", key), file=sys.stderr)
        return 1
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(scrub(render_report(trial, config, started), key), encoding="utf-8")
    ok = sum(c.status == "ok" for c in trial.calls)
    print(f"完成：{len(trial.calls)} 次中成功 {ok} 次，总费用 {yuan(trial.total_micro)}。")
    if trial.stopped_reason:
        print(trial.stopped_reason)
    print(f"试跑报告：{report}")
    return 0
