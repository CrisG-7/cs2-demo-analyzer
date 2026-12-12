"""上传 demo：边收边写进 data/uploads/，收完再检查文件头。

没收完、太大或不是 demo 的文件都不留下，也不建比赛记录。
"""

import logging
import secrets
from pathlib import Path
from urllib.parse import unquote

from fastapi import APIRouter, Request
from sqlalchemy import text
from starlette.requests import ClientDisconnect

from analysis.demo_parser import DEMO_MAGIC
from app.errors import AppError
from db.engine import data_dir, transaction, utc_text
from worker import jobs

logger = logging.getLogger("uvicorn.error")
router = APIRouter()

MAX_BYTES = 600 * 1024 * 1024
# 还没收完的文件用这个后缀
UNFINISHED = ".part"
LOCAL_USER_EMAIL = "local@localhost"


def uploads_dir() -> Path:
    return data_dir() / "uploads"


def remove_unfinished() -> None:
    """Web 服务上次被强行停止时，可能留下收到一半的文件。"""
    for path in uploads_dir().glob(f"*{UNFINISHED}"):
        path.unlink(missing_ok=True)


def clean_filename(raw: str) -> str:
    """只留文件名本身，去掉路径和看不见的字符。文件名只用来显示，不用来存文件。"""
    name = unquote(raw).replace("\\", "/").rsplit("/", 1)[-1]
    return "".join(c for c in name if c.isprintable()).strip()[:255]


@router.post("/api/matches", status_code=201)
async def upload_demo(request: Request) -> dict[str, str]:
    """请求体就是文件本身，文件名经过编码放在 X-Filename 里。

    要求自定义的请求头还有一个作用：别的网站不能借用户的浏览器往这里上传。
    """
    filename = clean_filename(request.headers.get("x-filename", ""))
    if not filename:
        raise AppError(422, "invalid_request")
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > MAX_BYTES:
        raise AppError(413, "file_too_large")

    public_id = secrets.token_hex(12)
    uploads_dir().mkdir(parents=True, exist_ok=True)
    unfinished = uploads_dir() / f"{public_id}.dem{UNFINISHED}"
    finished = uploads_dir() / f"{public_id}.dem"
    try:
        size = await receive(request, unfinished)
        unfinished.rename(finished)
        create_match(public_id, filename, size, finished)
    except BaseException:  # 包括客户端断开和服务停止
        unfinished.unlink(missing_ok=True)
        finished.unlink(missing_ok=True)
        raise
    return {"id": public_id}


async def receive(request: Request, path: Path) -> int:
    size = 0
    head = b""
    try:
        with path.open("wb") as file:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_BYTES:
                    raise AppError(413, "file_too_large")
                if len(head) < len(DEMO_MAGIC):
                    head += chunk[: len(DEMO_MAGIC)]
                file.write(chunk)
    except ClientDisconnect as error:
        raise AppError(400, "upload_incomplete") from error
    if not head.startswith(DEMO_MAGIC):
        raise AppError(400, "not_a_demo")
    return size


def create_match(public_id: str, filename: str, size: int, path: Path) -> None:
    with transaction(write=True) as connection:
        retention_days = int(
            connection.execute(text("SELECT value FROM settings WHERE key = 'retention_days'")).scalar_one()
        )
        match_id = connection.execute(
            text("""
                INSERT INTO matches (public_id, user_id, original_filename, file_size, raw_path, expires_at)
                SELECT :public_id, id, :filename, :size, :raw_path, :expires_at FROM users WHERE email = :user
            """),
            {
                "public_id": public_id,
                "filename": filename,
                "size": size,
                "raw_path": str(path.relative_to(data_dir())),
                "expires_at": utc_text(retention_days * 24 * 3600),
                "user": LOCAL_USER_EMAIL,
            },
        ).lastrowid
        jobs.add(connection, jobs.READ_ROSTER, match_id)
