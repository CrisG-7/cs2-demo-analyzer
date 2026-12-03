"""数据库连接：SQLite，每次连接都打开外键检查并使用 WAL 模式。"""

import os
from pathlib import Path

from sqlalchemy import Engine, NullPool, create_engine, event

# 数据库文件放在仓库根目录的 data/ 下，已被 Git 忽略。
DEFAULT_PATH = Path(__file__).resolve().parents[2] / "data" / "app.db"


def database_path() -> Path:
    """CS2_DB_PATH 用来指定其他位置，例如测试用的临时数据库。"""
    return Path(os.environ.get("CS2_DB_PATH") or DEFAULT_PATH)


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
        connection.exec_driver_sql("BEGIN")

    return engine
