"""上传接口：收下文件、各种出错、中断时不留下文件。"""

import asyncio

import pytest

from analysis.demo_parser import DEMO_MAGIC
from app import uploads
from app.main import app

DEMO = DEMO_MAGIC + b"x" * 1000


def upload(client, body: bytes, filename: str = "12.10_dust2.dem"):
    return client.post("/api/matches", content=body, headers={"X-Filename": filename})


def stored_files(db) -> list[str]:
    folder = db.path.parent / "uploads"
    return sorted(p.name for p in folder.iterdir()) if folder.exists() else []


def assert_nothing_stored(db) -> None:
    assert stored_files(db) == []
    assert db.run("SELECT count(*) FROM matches") == [(0,)]
    assert db.run("SELECT count(*) FROM jobs") == [(0,)]


def test_upload_keeps_the_file_and_queues_reading_the_roster(db, client):
    response = upload(client, DEMO)
    assert response.status_code == 201
    public_id = response.json()["id"]
    assert (db.path.parent / "uploads" / f"{public_id}.dem").read_bytes() == DEMO
    assert db.run("SELECT public_id, status, original_filename, file_size, raw_path FROM matches") == [
        (public_id, "uploaded", "12.10_dust2.dem", len(DEMO), f"uploads/{public_id}.dem")
    ]
    assert db.run("SELECT type, status FROM jobs") == [("read_roster", "queued")]
    # 记在不能登录的本机用户名下
    assert db.run("SELECT users.email, users.status FROM users JOIN matches ON matches.user_id = users.id") == [
        ("local@localhost", "disabled")
    ]


@pytest.mark.parametrize("body", [b"", b"PBDEM", b"HL2DEMO\x00" + b"x" * 1000, b"PK\x03\x04" + b"x" * 1000])
def test_not_a_demo(db, client, body):
    response = upload(client, body)
    assert (response.status_code, response.json()) == (400, {"error": {"code": "not_a_demo"}})
    assert_nothing_stored(db)


def test_too_large(db, client, monkeypatch):
    monkeypatch.setattr(uploads, "MAX_BYTES", len(DEMO))
    assert upload(client, DEMO).status_code == 201
    response = upload(client, DEMO + b"x")
    assert (response.status_code, response.json()) == (413, {"error": {"code": "file_too_large"}})
    assert len(stored_files(db)) == 1


def test_too_large_without_declared_size(db, client, monkeypatch):
    monkeypatch.setattr(uploads, "MAX_BYTES", 500)
    chunks = (DEMO[i : i + 100] for i in range(0, len(DEMO), 100))
    response = client.post("/api/matches", content=chunks, headers={"X-Filename": "a.dem"})
    assert (response.status_code, response.json()) == (413, {"error": {"code": "file_too_large"}})
    assert_nothing_stored(db)


def test_limit_is_600_mb():
    assert uploads.MAX_BYTES == 629_145_600


def test_interrupted_upload_leaves_nothing(db):
    """浏览器取消、断网或关闭页面时，服务器只收到一部分就断开。"""
    messages = [
        {"type": "http.request", "body": DEMO, "more_body": True},
        {"type": "http.disconnect"},
    ]
    seen_while_uploading = []

    async def receive():
        if len(messages) == 1:
            seen_while_uploading.extend(stored_files(db))
        return messages.pop(0)

    async def send(_message):
        pass

    scope = {
        "type": "http", "http_version": "1.1", "method": "POST", "path": "/api/matches", "raw_path": b"/api/matches",
        "query_string": b"", "root_path": "", "scheme": "http", "client": ("127.0.0.1", 1), "server": ("127.0.0.1", 8000),
        "headers": [(b"x-filename", b"a.dem"), (b"content-length", b"999999")],
    }  # fmt: skip
    asyncio.run(app(scope, receive, send))
    assert len(seen_while_uploading) == 1 and seen_while_uploading[0].endswith(".part")
    assert_nothing_stored(db)


def test_filename_is_required(db, client):
    response = client.post("/api/matches", content=DEMO)
    assert (response.status_code, response.json()) == (422, {"error": {"code": "invalid_request"}})
    assert_nothing_stored(db)


@pytest.mark.parametrize(
    "header, shown",
    [
        ("%E5%86%B3%E8%B5%9B%20mirage.dem", "决赛 mirage.dem"),
        ("..%2F..%2Fapp.db", "app.db"),
        ("C%3A%5Cdemos%5Ca.dem", "a.dem"),
        ("a%00%0Ab.dem", "ab.dem"),
    ],
)
def test_filename_is_only_a_label(db, client, header, shown):
    public_id = upload(client, DEMO, header).json()["id"]
    assert db.run("SELECT original_filename FROM matches") == [(shown,)]
    assert stored_files(db) == [f"{public_id}.dem"]


def test_unfinished_files_are_removed_when_the_site_starts(db, client):
    public_id = upload(client, DEMO).json()["id"]
    (db.path.parent / "uploads" / "abc.dem.part").write_bytes(b"x")
    with client:  # 启动和停止一次
        assert stored_files(db) == [f"{public_id}.dem"]
