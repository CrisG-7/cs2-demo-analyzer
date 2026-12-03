"""错误响应只返回代码，由前端按用户的语言显示说明：{"error": {"code": "not_found"}}"""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException

HTTP_CODES = {404: "not_found", 405: "method_not_allowed"}


class AppError(Exception):
    def __init__(self, status: int, code: str):
        super().__init__(code)
        self.status = status
        self.code = code


def error_response(status: int, code: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code}}, status_code=status)


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, error: AppError):
        return error_response(error.status, error.code)

    @app.exception_handler(HTTPException)
    async def handle_http_error(_request: Request, error: HTTPException):
        return error_response(error.status_code, HTTP_CODES.get(error.status_code, "request_failed"))

    @app.exception_handler(RequestValidationError)
    async def handle_invalid_request(_request: Request, _error: RequestValidationError):
        return error_response(422, "invalid_request")

    @app.exception_handler(Exception)
    async def handle_unexpected(_request: Request, _error: Exception):
        return error_response(500, "internal_error")
