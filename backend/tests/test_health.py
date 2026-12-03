"""健康检查接口和错误响应格式。每次使用全新的临时数据库。"""

import pytest
from fastapi.testclient import TestClient

from app.main import app

UNAVAILABLE = {"error": {"code": "database_unavailable"}}


@pytest.fixture
def client():
    return TestClient(app)


def test_database_reachable(db_path, client):
    db_path.touch()  # 空文件就是一个空的 SQLite 数据库
    response = client.get("/api/health")
    assert (response.status_code, response.json()) == (200, {"status": "ok"})


def test_database_missing(db_path, client):
    response = client.get("/api/health")
    assert (response.status_code, response.json()) == (503, UNAVAILABLE)
    assert not db_path.exists()


def test_database_corrupted(db_path, client):
    db_path.write_bytes(b"not a database" * 100)
    response = client.get("/api/health")
    assert (response.status_code, response.json()) == (503, UNAVAILABLE)


def test_unknown_path_returns_code_only(client):
    response = client.get("/api/unknown")
    assert (response.status_code, response.json()) == (404, {"error": {"code": "not_found"}})
