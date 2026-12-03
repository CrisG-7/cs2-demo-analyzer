from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import text

from db.engine import make_engine

ALEMBIC_INI = Path(__file__).resolve().parents[1] / "alembic.ini"


class Database:
    """通过迁移命令操作一个全新的临时数据库。"""

    def __init__(self, path: Path):
        self.path = path
        self.config = Config(str(ALEMBIC_INI))

    def upgrade(self) -> None:
        command.upgrade(self.config, "head")

    def downgrade(self) -> None:
        command.downgrade(self.config, "base")

    def run(self, sql: str, **params) -> list[tuple]:
        """执行一条 SQL 并提交，返回查询结果。"""
        with make_engine().begin() as connection:
            result = connection.execute(text(sql), params)
            return [tuple(row) for row in result] if result.returns_rows else []

    def insert(self, table: str, **values) -> int:
        columns = ", ".join(values)
        params = ", ".join(f":{name}" for name in values)
        with make_engine().begin() as connection:
            result = connection.execute(
                text(f"INSERT INTO {table} ({columns}) VALUES ({params})"), values
            )
            return result.lastrowid


@pytest.fixture
def db_path(tmp_path, monkeypatch) -> Path:
    path = tmp_path / "app.db"
    monkeypatch.setenv("CS2_DB_PATH", str(path))
    return path


@pytest.fixture
def db(db_path) -> Database:
    database = Database(db_path)
    database.upgrade()
    return database
