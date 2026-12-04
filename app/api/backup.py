"""快照状态/手动触发/列表端点（R-23/R-24）。"""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends

from app.api.deps import get_db, verify_password
from app.api.errors import ok
from app.services.backup_service import BackupService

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
