"""错误码常量、业务异常与全局异常包装（DESIGN §7.2）。

约定：所有 API 返回 ``{code, data, message}``；Router 不手写错误响应，
Service / Repository 抛 ``ApiError``，由这里注册全局处理器统一包装。
"""

from __future__ import annotations

from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.config import STATIC_DIR
from app.core.constants import (
    CODE_CONFLICT,
    CODE_INTERNAL,
    CODE_NOT_FOUND,
    CODE_OK,
    CODE_UNAUTHORIZED,
    CODE_VALIDATION,
    ERROR_HTTP_STATUS,
)

# 这些前缀下的 404 必须返回 JSON；其余视为前端路由，交回 index.html 由 SPA 处理
_API_PREFIXES = ("/api", "/media", "/encyclopedia/", "/healthz")


class ApiError(Exception):
    """业务异常：携带错误码、提示与 HTTP 状态码。"""

    def __init__(
        self,
        code: int,
        message: str,
        http_status: int | None = None,
    ) -> None:
        self.code = code
        self.message = message
        self.http_status = http_status or ERROR_HTTP_STATUS.get(code, 400)
        super().__init__(message)


def ok(data: Any = None, message: str = "ok") -> dict[str, Any]:
    """构造成功响应体。"""
    return {"code": CODE_OK, "data": data, "message": message}


def error_body(code: int, message: str) -> dict[str, Any]:
    """构造失败响应体。"""
    return {"code": code, "data": None, "message": message}


def fail(
    code: int,
    message: str,
    http_status: int | None = None,
) -> JSONResponse:
    """直接构造失败 HTTP 响应（供健康检查等绕过依赖链的场景使用）。"""
    status = http_status or ERROR_HTTP_STATUS.get(code, 500)
    return JSONResponse(status_code=status, content=error_body(code, message))


def install_error_handlers(app: FastAPI) -> None:
    """在 FastAPI 应用上注册全局异常处理器。"""

    @app.exception_handler(ApiError)
    async def _api_error_handler(_request: Request, exc: ApiError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.http_status,
            content=error_body(exc.code, exc.message),
        )

    @app.exception_handler(RequestValidationError)
    async def _validation_handler(
        _request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        errors = exc.errors()
        first = errors[0] if errors else {}
        location = ".".join(str(part) for part in first.get("loc", ()))
        detail = first.get("msg", "参数校验失败")
        message = f"参数校验失败：{location} {detail}" if location else f"参数校验失败：{detail}"
        return JSONResponse(
            status_code=ERROR_HTTP_STATUS[CODE_VALIDATION],
            content=error_body(CODE_VALIDATION, message),
        )

    @app.exception_handler(StarletteHTTPException)
    async def _http_exception_handler(
        request: Request, exc: StarletteHTTPException
    ) -> JSONResponse | FileResponse:
        if exc.status_code == 404:
            # 前端是单页应用：/growth、/settings 这类路径在磁盘上没有对应文件，
            # 直接回 index.html 由 React Router 接管；接口路径仍然返回 JSON。
            path = request.url.path
            wants_html = "text/html" in request.headers.get("accept", "")
            index = STATIC_DIR / "index.html"
            if wants_html and not path.startswith(_API_PREFIXES) and index.exists():
                return FileResponse(index)
            return JSONResponse(
                status_code=404,
                content=error_body(CODE_NOT_FOUND, "资源不存在"),
            )
        if exc.status_code == 401:
            return JSONResponse(
                status_code=401,
                content=error_body(CODE_UNAUTHORIZED, "未授权：口令错误或缺失"),
            )
        if exc.status_code == 409:
            return JSONResponse(
                status_code=409,
                content=error_body(CODE_CONFLICT, str(exc.detail)),
            )
        return JSONResponse(
            status_code=exc.status_code,
            content=error_body(CODE_INTERNAL, str(exc.detail)),
        )

    @app.exception_handler(Exception)
    async def _unhandled_handler(_request: Request, exc: Exception) -> JSONResponse:
        # 生产场景可在此写日志；对外不暴露堆栈，统一 50001
        return JSONResponse(
            status_code=500,
            content=error_body(CODE_INTERNAL, f"内部错误：{exc}"),
        )
