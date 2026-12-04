"""健康检查端点：DB 连通性 + integrity 简检（R-03）。"""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.api.errors import fail, ok
from app.core.constants import CODE_INTERNAL
from app.db.connection import connect

router = APIRouter(tags=["健康检查"])


@router.get("/healthz", include_in_schema=False, response_model=None)
def healthz() -> JSONResponse | dict:
    """返回 DB 状态；DB 不可用时 HTTP 503 + code 50001。"""
    conn: sqlite3.Connection | None = None
    try:
        conn = connect()
        conn.execute("SELECT 1").fetchone()
        integrity = conn.execute("PRAGMA integrity_check").fetchone()[0]
    except Exception as exc:  # DB 缺失/损坏/不可达
        return fail(CODE_INTERNAL, f"数据库不可用：{exc}", http_status=503)
    finally:
        if conn is not None:
            conn.close()

    if str(integrity).lower() != "ok":
        return fail(CODE_INTERNAL, f"数据库完整性检查失败：{integrity}", http_status=503)

    return ok({"status": "ok", "db": True, "integrity": "ok"})
