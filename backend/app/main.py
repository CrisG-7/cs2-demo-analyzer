"""Web 服务入口。"""

import logging

from fastapi import FastAPI
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from app.errors import AppError, register_error_handlers
from db.engine import make_engine

logger = logging.getLogger("uvicorn.error")

# 自带的接口文档页会从外部地址加载脚本，所以关掉。
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
register_error_handlers(app)


@app.get("/api/health")
def health() -> dict[str, str]:
    try:
        with make_engine().connect() as connection:
            connection.execute(text("SELECT count(*) FROM sqlite_master"))
    except SQLAlchemyError as error:
        logger.error("数据库连接失败：%s", error)
        raise AppError(503, "database_unavailable") from error
    return {"status": "ok"}
