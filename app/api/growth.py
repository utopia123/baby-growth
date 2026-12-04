"""生长记录与曲线端点（R-08/R-09）。"""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_db, verify_password
from app.api.errors import ok
from app.schemas.growth import GrowthRecordCreate, GrowthRecordUpdate
from app.services.growth_service import GrowthService

router = APIRouter(
    prefix="/api/growth",
    tags=["生长记录"],
    dependencies=[Depends(verify_password)],
)


@router.get("/records")
def list_records(
    child_id: int = Query(..., ge=1),
    date_from: str | None = Query(default=None, alias="from"),
    date_to: str | None = Query(default=None, alias="to"),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """按孩子 + 日期范围列出记录。"""
    return ok(GrowthService(conn).list(child_id, date_from, date_to))


@router.post("/records", status_code=201)
def create_record(
    payload: GrowthRecordCreate,
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """新建记录；(child_id, measured_at) 重复返回 40901。"""
    return ok(GrowthService(conn).create(payload.model_dump()))


@router.put("/records/{record_id}")
def update_record(
    record_id: int,
    payload: GrowthRecordUpdate,
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """编辑记录（可部分）。"""
    return ok(
        GrowthService(conn).update(
            record_id, payload.model_dump(exclude_unset=True)
        )
    )


@router.delete("/records/{record_id}")
def delete_record(
    record_id: int, conn: sqlite3.Connection = Depends(get_db)
) -> dict:
    """删除记录。"""
    return ok(GrowthService(conn).delete(record_id))


@router.get("/curve")
def curve(
    child_id: int = Query(..., ge=1),
    metric: str = Query(default="weight", pattern="^(weight|length|head)$"),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """曲线数据：实测点（矫正月龄）+ WHO P3/P50/P97 参考带。"""
    return ok(GrowthService(conn).curve(child_id, metric))
