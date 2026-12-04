"""公共依赖：可选口令鉴权、数据库连接、child_id 合法性校验（R-04/R-05）。"""

from __future__ import annotations

import sqlite3

from fastapi import Header

from app.api.errors import ApiError
from app.config import APP_PASSWORD
from app.core.constants import CODE_NOT_FOUND, CODE_UNAUTHORIZED
from app.db.connection import get_db  # noqa: F401  —— 供路由直接 Depends(get_db)


async def verify_password(
    x_app_password: str | None = Header(default=None, alias="X-App-Password"),
) -> None:
    """校验单一口令：APP_PASSWORD 为空时关闭鉴权（仅内网绑定）。"""
    if APP_PASSWORD and x_app_password != APP_PASSWORD:
        raise ApiError(CODE_UNAUTHORIZED, "未授权：口令错误或缺失")


def require_child_id(child_id: int, conn: sqlite3.Connection) -> int:
    """校验 child_id 存在；业务 Repository 再据此强制过滤。"""
    row = conn.execute("SELECT id FROM children WHERE id = ?", (child_id,)).fetchone()
    if row is None:
        raise ApiError(CODE_NOT_FOUND, f"儿童档案不存在：child_id={child_id}")
    return child_id
