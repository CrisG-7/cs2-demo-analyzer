"""任务表：领取、心跳、完成、失败和重试。

一个任务最多运行 3 次。领取时 attempts 加 1，之后的每次写入都核对 attempts：
任务已经被别人重新领走时，原来那次运行的结果作废。
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import Connection, text

from db.engine import transaction, utc_text

MAX_ATTEMPTS = 3
# 处理任务时每隔几秒更新一次心跳；这么久没更新就当作中断。
HEARTBEAT_SECONDS = 5
STALE_SECONDS = 30

# 失败代码，由前端按语言显示原因
DEMO_DAMAGED = "demo_damaged"
ROSTER_FAILED = "roster_failed"
ANALYSIS_FAILED = "analysis_failed"

READ_ROSTER = "read_roster"
ANALYZE = "analyze"


class JobLost(Exception):
    """这个任务已经不归这次运行管（超时后被重新领走，或比赛被删除）。"""


@dataclass(frozen=True)
class Job:
    id: int
    type: str
    match_id: int
    analysis_id: int | None
    attempts: int

    @property
    def failure_code(self) -> str:
        return ROSTER_FAILED if self.type == READ_ROSTER else ANALYSIS_FAILED


def add(connection: Connection, type_: str, match_id: int, analysis_id: int | None = None) -> None:
    connection.execute(
        text("INSERT INTO jobs (type, match_id, analysis_id) VALUES (:type, :match_id, :analysis_id)"),
        {"type": type_, "match_id": match_id, "analysis_id": analysis_id},
    )


def claim() -> Job | None:
    """领取排在最前面的任务：会员优先，再按先后。只有仍在排队的才能领。"""
    with transaction(write=True) as connection:
        row = connection.execute(
            text("""
                UPDATE jobs SET status = 'running', attempts = attempts + 1, step = NULL,
                    started_at = :now, heartbeat_at = :now, finished_at = NULL
                WHERE status = 'queued' AND id = (
                    SELECT id FROM jobs WHERE status = 'queued' ORDER BY priority DESC, created_at, id LIMIT 1
                )
                RETURNING id, type, match_id, analysis_id, attempts
            """),
            {"now": utc_text()},
        ).first()
        if row is None:
            return None
        job = Job(*row)
        if job.type == READ_ROSTER:
            set_match(connection, job, status="reading_roster", failure_code=None)
        else:
            set_analysis(connection, job, status="running", failure_code=None)
        return job


def _update(connection: Connection, job: Job, **values) -> None:
    columns = ", ".join(f"{name} = :{name}" for name in values)
    result = connection.execute(
        text(f"UPDATE jobs SET {columns} WHERE id = :id AND status = 'running' AND attempts = :owned"),
        {**values, "id": job.id, "owned": job.attempts},
    )
    if result.rowcount != 1:
        raise JobLost(job)


def set_match(connection: Connection, job: Job, **values) -> None:
    columns = ", ".join(f"{name} = :{name}" for name in values)
    connection.execute(text(f"UPDATE matches SET {columns} WHERE id = :id"), {**values, "id": job.match_id})


def set_analysis(connection: Connection, job: Job, **values) -> None:
    columns = ", ".join(f"{name} = :{name}" for name in values)
    connection.execute(text(f"UPDATE analyses SET {columns} WHERE id = :id"), {**values, "id": job.analysis_id})


def heartbeat(job: Job) -> None:
    with transaction(write=True) as connection:
        heartbeat_in(connection, job)


def heartbeat_in(connection: Connection, job: Job) -> None:
    _update(connection, job, heartbeat_at=utc_text())


def start_step(connection: Connection, job: Job, step: str) -> None:
    _update(connection, job, step=step, heartbeat_at=utc_text())


def succeed(connection: Connection, job: Job) -> None:
    _update(connection, job, status="succeeded", finished_at=utc_text())


def put_back(job: Job) -> None:
    """解析进程正常停止时放回队列，这次不算次数。"""
    with transaction(write=True) as connection:
        _update(connection, job, status="queued", step=None, attempts=job.attempts - 1)
        _waiting_again(connection, job)


def fail(job: Job, code: str, detail: str, *, retry: bool) -> bool:
    """记下这次失败。还能重试就放回队列，否则标为失败。返回是否会重试。"""
    with transaction(write=True) as connection:
        return _fail(connection, job, code, detail, retry=retry)


def _fail(connection: Connection, job: Job, code: str, detail: str, *, retry: bool) -> bool:
    if retry and job.attempts < MAX_ATTEMPTS:
        _update(connection, job, status="queued", step=None, error_detail=detail)
        _waiting_again(connection, job)
        return True
    _update(connection, job, status="failed", error_detail=detail, finished_at=utc_text())
    if job.type == READ_ROSTER:
        set_match(connection, job, status="failed", failure_code=code)
    else:
        set_analysis(connection, job, status="failed", failure_code=code)
        # 停在解析这一步，说明整场比赛都没有明细；已经解析过的比赛不受影响。
        connection.execute(
            text("UPDATE matches SET status = 'failed', failure_code = :code WHERE id = :id AND status = 'parsing'"),
            {"code": code, "id": job.match_id},
        )
    return False


def _waiting_again(connection: Connection, job: Job) -> None:
    if job.type == READ_ROSTER:
        set_match(connection, job, status="uploaded")
    else:
        set_analysis(connection, job, status="queued")


def recover_stale() -> list[Job]:
    """心跳停了的任务（解析进程崩溃或被强行结束）：重新排队，满 3 次就标为失败。"""
    with transaction(write=True) as connection:
        rows = connection.execute(
            text("""
                SELECT id, type, match_id, analysis_id, attempts FROM jobs
                WHERE status = 'running' AND heartbeat_at < :limit
            """),
            {"limit": utc_text(-STALE_SECONDS)},
        ).all()
        jobs = [Job(*row) for row in rows]
        for job in jobs:
            _fail(connection, job, job.failure_code, f"第 {job.attempts} 次运行中断，没有心跳", retry=True)
        return jobs
