"""快照状态/手动触发/列表端点（R-23/R-24）。"""

from __future__ import annotations

import sqlite3

import threading

from fastapi import APIRouter, Body, Depends

from app.api.deps import get_db, verify_password
from app.api.errors import ApiError, ok
from app.core.constants import CODE_VALIDATION
from app.services.backup_service import BackupService
from app.services.restore_service import restore_from_snapshot

router = APIRouter(
    prefix="/api/backup",
    tags=["备份"],
    dependencies=[Depends(verify_password)],
)


@router.get("/status")
def status(_conn: sqlite3.Connection = Depends(get_db)) -> dict:
    """备份状态：最近快照、integrity、manifest 与目录就绪情况。"""
    return ok(BackupService.status())


@router.post("/snapshot")
def snapshot(_conn: sqlite3.Connection = Depends(get_db)) -> dict:
    """手动触发一致性快照（integrity_check=ok 才计入有效）。"""
    return ok(BackupService().create_snapshot())


@router.get("/snapshots")
def snapshots(_conn: sqlite3.Connection = Depends(get_db)) -> dict:
    """列出已有日/周/月快照。"""
    return ok(BackupService.list_snapshots())


# 就地恢复后必须让进程重新打开数据库：Docker 的 restart: unless-stopped 会把容器拉起来。
# 测试里把它关掉，否则跑用例的进程会直接退出。
EXIT_AFTER_RESTORE = True


def _schedule_restart() -> None:
    """响应发出后再退出进程，让容器带着新库重启。"""
    import os

    def _exit() -> None:
        os._exit(0)

    threading.Timer(1.0, _exit).start()


@router.post("/restore")
def restore(
    payload: dict = Body(...),
    _conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """把指定快照恢复到当前库；成功后进程退出，由容器重启接管。"""
    relative = str(payload.get("file") or "").strip()
    if not relative:
        raise ApiError(CODE_VALIDATION, "缺少 file 参数")
    result = restore_from_snapshot(relative)
    if EXIT_AFTER_RESTORE:
        _schedule_restart()
    return ok(result)
