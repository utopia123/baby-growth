"""统一响应模型、分页模型与错误响应模型（DESIGN §7.2）。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ApiResponse(BaseModel):
    """统一响应体 ``{code, data, message}``；实际响应由 api/errors.ok 构造。"""

    code: int = 0
    data: Any = None
    message: str = "ok"


class ErrorResponse(BaseModel):
    """错误响应体（code != 0，data 为 None）。"""

    code: int
    data: Any = None
    message: str


class PageParams(BaseModel):
    """通用分页参数（P0 列表较少，预留给后续导出/检索）。"""

    limit: int = Field(default=50, ge=1, le=500)
    offset: int = Field(default=0, ge=0)


class DeletedResponse(BaseModel):
    """删除操作统一回执。"""

    deleted: bool = True
