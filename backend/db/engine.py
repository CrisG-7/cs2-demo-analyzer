"""数据库连接：SQLite，每次连接都打开外键检查并使用 WAL 模式。"""

import os
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path

from sqlalchemy import Connection, Engine, NullPool, create_engine, event

# 数据库文件放在仓库根目录的 data/ 下，已被 Git 忽略。
DEFAULT_PATH = Path(__file__).resolve().parents[2] / "data" / "app.db"


def database_path() -> Path:
    """CS2_DB_PATH 用来指定其他位置，例如测试用的临时数据库。"""
    return Path(os.environ.get("CS2_DB_PATH") or DEFAULT_PATH)


def data_dir() -> Path:
    """上传的文件和比赛明细放在数据库文件旁边：uploads/ 和 matches/。"""
    return database_path().resolve().parent


def utc_text(offset_seconds: float = 0) -> str:
    """当前 UTC 时间（可加减秒数），格式和数据库里的一致，例如 2026-12-03T10:00:00.123Z。"""
    moment = datetime.now(UTC) + timedelta(seconds=offset_seconds)
    return moment.strftime("%Y-%m-%dT%H:%M:%S.") + f"{moment.microsecond // 1000:03d}Z"


def make_engine(*, create: bool = False) -> Engine:
    """只有迁移命令可以新建数据库文件；网站连接时文件不存在就报错。"""
    path = database_path()
    if create:
        path.parent.mkdir(parents=True, exist_ok=True)
    mode = "rwc" if create else "rw"
    engine = create_engine(
        f"sqlite:///{path.resolve().as_uri()}?mode={mode}&uri=true", poolclass=NullPool
    )

    @event.listens_for(engine, "connect")
    def set_pragmas(connection, _record):
        # 关掉 sqlite3 自动管理事务，改由下面的 BEGIN 开始，建表语句才能一起回滚。
        connection.isolation_level = None
        cursor = connection.cursor()
        cursor.execute("PRAGMA foreign_keys = ON")
        cursor.execute("PRAGMA journal_mode = WAL")
        cursor.close()

    @event.listens_for(engine, "begin")
    def begin_transaction(connection):
        immediate = connection.get_execution_options().get("immediate")
        connection.exec_driver_sql("BEGIN IMMEDIATE" if immediate else "BEGIN")

    return engine


@contextmanager
def transaction(*, write: bool = False) -> Iterator[Connection]:
    """一个事务，正常结束时提交，出错时撤销。

    会写数据的用 write=True：一开始就拿写锁，网站和解析进程同时写时排队等待，
    而不是读完再写时才发现数据已经变了。
    """
    engine = make_engine()
    if write:
        engine = engine.execution_options(immediate=True)
    with engine.begin() as connection:
        yield connection
