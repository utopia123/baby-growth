"""大事记端点（R-11/R-12）。"""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_db, verify_password
from app.api.errors import ok
from app.schemas.milestones import MilestoneCreate, MilestoneUpdate
from app.services.milestones_service import MilestoneService

router = APIRouter(
    prefix="/api/milestones",
    tags=["大事记"],
    dependencies=[Depends(verify_password)],
)


@router.get("")
def list_milestones(
    child_id: int = Query(..., ge=1),
    category: str | None = None,
    date_from: str | None = Query(default=None, alias="from"),
    date_to: str | None = Query(default=None, alias="to"),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """按孩子 + 筛选条件倒序列出。"""
    return ok(
        MilestoneService(conn).list(child_id, category, date_from, date_to)
    )


@router.post("", status_code=201)
def create_milestone(
    payload: MilestoneCreate,
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """新建大事记并原子绑定照片。"""
    return ok(MilestoneService(conn).create_with_photos(payload.model_dump()))


@router.get("/{milestone_id}")
def get_milestone(
    milestone_id: int, conn: sqlite3.Connection = Depends(get_db)
) -> dict:
    """读取单条大事记。"""
    return ok(MilestoneService(conn).get(milestone_id))


@router.put("/{milestone_id}")
def update_milestone(
    milestone_id: int,
    payload: MilestoneUpdate,
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """编辑大事记（同步 photo_links）。"""
    return ok(
        MilestoneService(conn).update(
            milestone_id, payload.model_dump(exclude_unset=True)
        )
    )


@router.delete("/{milestone_id}")
def delete_milestone(
    milestone_id: int, conn: sqlite3.Connection = Depends(get_db)
) -> dict:
    """删除大事记（不删物理照片）。"""
    return ok(MilestoneService(conn).delete(milestone_id))
