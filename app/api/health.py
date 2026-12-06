"""健康检查端点：DB 连通性 + integrity 简检（R-03）。"""

from __future__ import annotations

import logging
import sqlite3

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from app.api.errors import fail, ok
from app.core.constants import CODE_INTERNAL
from app.db.connection import connect

logger = logging.getLogger(__name__)

router = APIRouter(tags=["健康检查"])


@router.get("/healthz", include_in_schema=False, response_model=None)
def healthz() -> JSONResponse | dict:
    """存活检查：只验证库能连、表能读，不做全库扫描。

    容器的 healthcheck 每 30 秒调一次，``PRAGMA integrity_check`` 会全库扫一遍，
    数据量大了就是持续抢锁。完整校验放在备份流程里做（create_snapshot）。
    对外也不回显底层异常原文，细节只写服务端日志。
    """
    conn: sqlite3.Connection | None = None
    try:
        conn = connect()
        conn.execute("SELECT 1 FROM sqlite_master LIMIT 1").fetchone()
    except Exception:  # noqa: BLE001 —— DB 缺失/损坏/不可达
        logger.exception("健康检查失败：数据库不可用")
        return fail(CODE_INTERNAL, "数据库不可用", http_status=503)
    finally:
        if conn is not None:
            conn.close()

    return ok({"status": "ok", "db": True})
