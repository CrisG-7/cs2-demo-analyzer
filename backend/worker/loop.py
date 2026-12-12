"""任务循环。"""

from __future__ import annotations

import logging
import threading
import traceback

from sqlalchemy.exc import SQLAlchemyError

from worker import jobs, tasks

logger = logging.getLogger("worker")

# 没有任务时隔多久再看一次
POLL_SECONDS = 1.0


def run_forever(stop: threading.Event) -> None:
    while not stop.is_set():
        try:
            worked = run_once(stop)
        except SQLAlchemyError as error:
            # 数据库暂时不可用（例如正在升级）：任务留在表里，过一会儿再试
            logger.error("数据库出错：%s", error)
            worked = False
        if not worked:
            stop.wait(POLL_SECONDS)


def run_once(stop: threading.Event | None = None) -> bool:
    """处理一个任务。没有任务时返回 False。"""
    stop = stop or threading.Event()
    for job in jobs.recover_stale():
        logger.warning("任务 %s 中断过，第 %s 次", job.id, job.attempts)
    job = jobs.claim()
    if job is None:
        return False
    logger.info("任务 %s 开始：%s，第 %s 次", job.id, job.type, job.attempts)
    try:
        _process(job, stop)
    except jobs.JobLost:
        logger.warning("任务 %s 已经不归这次运行管，结果作废", job.id)
    return True


def _process(job: jobs.Job, stop: threading.Event) -> None:
    try:
        tasks.run(job, stop)
        logger.info("任务 %s 完成", job.id)
    except tasks.Stopped:
        jobs.put_back(job)
        logger.info("任务 %s 放回队列", job.id)
    except tasks.TaskError as error:
        _failed(job, error.code, str(error), retry=error.retry)
    except (jobs.JobLost, SQLAlchemyError):
        raise  # 写不进数据库，也就记不下失败；心跳停止后会重新排队
    except Exception:
        _failed(job, job.failure_code, traceback.format_exc(), retry=True)


def _failed(job: jobs.Job, code: str, detail: str, *, retry: bool) -> None:
    again = jobs.fail(job, code, detail, retry=retry)
    logger.error("任务 %s 失败（%s），%s：%s", job.id, code, "会重试" if again else "不再重试", detail)
