"""两种任务：读名单、分析。

读 demo 的部分放在子进程里（限 2 个线程），内存用完就还，崩溃也不影响解析进程。
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

from sqlalchemy import text

from analysis.advanced import build_advanced, detail_revision, restore_advanced
from analysis.demo_parser import DemoError
from analysis.legacy_routes import LegacyRoutes
from analysis.measure_worker import read_payload
from analysis.report import build_overview, build_report, read_meta
from analysis.threads import THREAD_ENV
from db.engine import data_dir, transaction, utc_text
from worker import jobs
from worker.jobs import Job

BACKEND_DIR = Path(__file__).resolve().parents[1]
# 一场最多解析多久，超过就停掉
PARSE_TIMEOUT_SECONDS = 15 * 60

# 分析的步骤，写进 jobs.step，进度页按它显示
PARSE = "parse"
ECONOMY = "economy"
REPORT = "report"


class TaskError(Exception):
    """任务失败。code 给前端，str(e) 是详细原因，retry 表示再试一次有没有用。"""

    def __init__(self, code: str, detail: str, *, retry: bool):
        super().__init__(detail)
        self.code = code
        self.retry = retry


class Stopped(Exception):
    """解析进程正在停止。"""


def run(job: Job, stop: threading.Event) -> None:
    if job.type == jobs.READ_ROSTER:
        read_roster(job, stop)
    elif job.type == jobs.ANALYZE:
        analyze(job, stop)
    else:
        raise TaskError(job.failure_code, f"这个版本还不支持任务类型 {job.type}", retry=False)


def read_roster(job: Job, stop: threading.Event) -> None:
    roster = read_demo(job, stop, "roster", _raw_demo(job))["roster"]
    with transaction(write=True) as connection:
        jobs.succeed(connection, job)
        # 重试时先清掉上一次写了一半的名单
        connection.execute(text("DELETE FROM match_players WHERE match_id = :id"), {"id": job.match_id})
        connection.execute(text("DELETE FROM match_teams WHERE match_id = :id"), {"id": job.match_id})
        for key, team in roster["teams"].items():
            team_id = connection.execute(
                text("INSERT INTO match_teams (match_id, team_key, name) VALUES (:match, :key, :name)"),
                {"match": job.match_id, "key": key, "name": team["name"] or ""},
            ).lastrowid
            for player in team["players"]:
                connection.execute(
                    text("""
                        INSERT INTO match_players (match_id, team_id, steam_id, name)
                        VALUES (:match, :team, :steam_id, :name)
                    """),
                    {"match": job.match_id, "team": team_id, **player},
                )
        jobs.set_match(connection, job, status="awaiting_team", map_name=roster["map"])


def legacy_routes(match_id, overview):
    """只在缓存失效或首次换队时读同场旧依据，不依赖已上传的原件。"""
    sources = LegacyRoutes(overview)
    with transaction() as connection:
        records = connection.execute(
            text("""
                SELECT m.public_id, m.map_name, a.report_json, a.advanced_json
                FROM analyses a JOIN matches m ON m.id = a.match_id
                WHERE a.match_id=:id AND a.status='ready' AND a.report_json IS NOT NULL
            """),
            {"id": match_id},
        ).all()
    for record in records:
        sources.add(record)
    return sources


def analyze(job: Job, stop: threading.Event) -> None:
    with transaction() as connection:
        public_id, parquet_dir, focus, saved_overview = connection.execute(
            text("""
                SELECT matches.public_id, matches.parquet_dir, match_teams.team_key, matches.overview_json
                FROM analyses
                JOIN matches ON matches.id = analyses.match_id
                JOIN match_teams ON match_teams.id = analyses.focus_team_id
                WHERE analyses.id = :id
            """),
            {"id": job.analysis_id},
        ).one()

    # 一场比赛只解析一次：换成另一方，或上次停在后面的步骤时，直接用已有的明细。
    if parquet_dir is None:
        parquet_dir = f"matches/{public_id}"
        _parse(job, stop, data_dir() / parquet_dir, parquet_dir)
    match_dir = data_dir() / parquet_dir

    _start_step(job, ECONOMY)
    overview = json.loads(saved_overview) if saved_overview else build_overview(match_dir)
    report = build_report(overview, focus)

    _start_step(job, REPORT)
    # 新上传必须完整分析后才能清理原件。旧报告换队时允许仅展示可恢复的基础信息。
    report["_details"] = detail_revision(match_dir)
    if saved_overview:
        sources = legacy_routes(job.match_id, overview)
        report["players"], advanced = restore_advanced(match_dir, focus, sources)
        report.update(sources.cache())
    else:
        report["players"], advanced = build_advanced(match_dir, focus)
    _delete_raw_demo(job)
    with transaction(write=True) as connection:
        jobs.succeed(connection, job)
        jobs.set_match(connection, job, overview_json=json.dumps(overview, ensure_ascii=False))
        jobs.set_analysis(
            connection, job, status="ready", report_json=json.dumps(report, ensure_ascii=False),
            advanced_json=None if advanced.get("unavailable") else json.dumps(advanced, ensure_ascii=False),
            ready_at=utc_text(),
        )


def _parse(job: Job, stop: threading.Event, out_dir: Path, relative_dir: str) -> None:
    with transaction(write=True) as connection:
        jobs.start_step(connection, job, PARSE)
        jobs.set_match(connection, job, status="parsing", failure_code=None)
    read_demo(job, stop, "parse", _raw_demo(job), out_dir)
    with transaction(write=True) as connection:
        jobs.heartbeat_in(connection, job)
        jobs.set_match(connection, job, status="parsed", parquet_dir=relative_dir)
        for team in read_meta(out_dir)["teams"]:
            connection.execute(
                text("UPDATE match_teams SET final_score = :score WHERE match_id = :match AND team_key = :key"),
                {"score": team["final_score"], "match": job.match_id, "key": team["team"]},
            )


def _start_step(job: Job, step: str) -> None:
    with transaction(write=True) as connection:
        jobs.start_step(connection, job, step)


def _raw_path(job: Job) -> str | None:
    with transaction() as connection:
        return connection.execute(
            text("SELECT raw_path FROM matches WHERE id = :id"), {"id": job.match_id}
        ).scalar_one()


def _raw_demo(job: Job) -> Path:
    raw_path = _raw_path(job)
    if raw_path is None or not (data_dir() / raw_path).is_file():
        raise TaskError(job.failure_code, f"上传的 demo 不见了：{raw_path}", retry=False)
    return data_dir() / raw_path


def _delete_raw_demo(job: Job) -> None:
    raw_path = _raw_path(job)
    if raw_path is not None:
        (data_dir() / raw_path).unlink(missing_ok=True)
        with transaction(write=True) as connection:
            jobs.set_match(connection, job, raw_path=None)


def read_demo(job: Job, stop: threading.Event, mode: str, *args: Path) -> dict[str, Any]:
    """在子进程里读 demo，等待期间更新心跳。"""
    with tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        # 放进单独的进程组：终端里按 Ctrl+C 时由解析进程来收尾，子进程不会自己先退出。
        process = subprocess.Popen(
            [sys.executable, "-m", "analysis.measure_worker", mode, *map(str, args)],
            cwd=BACKEND_DIR,
            env={**os.environ, **THREAD_ENV},
            stdout=out,
            stderr=err,
            start_new_session=True,
        )
        started = beat = time.monotonic()
        try:
            while process.poll() is None:
                if stop.wait(0.1):
                    raise Stopped
                now = time.monotonic()
                if now - started > PARSE_TIMEOUT_SECONDS:
                    raise TaskError(
                        job.failure_code, f"超过 {PARSE_TIMEOUT_SECONDS / 60:g} 分钟没有完成，已停止", retry=True
                    )
                if now - beat >= jobs.HEARTBEAT_SECONDS:
                    jobs.heartbeat(job)
                    beat = now
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
        out.seek(0)
        err.seek(0)
        payload = read_payload(out.read().decode("utf-8", "replace"), err.read().decode("utf-8", "replace"), process.returncode)
    if payload["ok"]:
        return payload
    # 文件本身有问题时，再试一次结果也一样
    code = jobs.DEMO_DAMAGED if payload.get("code") == DemoError.DAMAGED else job.failure_code
    raise TaskError(code, payload["error"], retry="code" not in payload)
