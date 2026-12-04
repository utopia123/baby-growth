"""儿童档案 5 个端点（R-06/R-07）。"""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends

from app.api.deps import get_db, verify_password
from app.api.errors import ok
from app.schemas.children import ChildCreate, ChildUpdate
from app.services.children_service import ChildService

router = APIRouter(
    prefix="/api/children",
    tags=["儿童档案"],
    dependencies=[Depends(verify_password)],
)


@router.get("")
def list_children(conn: sqlite3.Connection = Depends(get_db)) -> dict:
    """列出全部档案（含派生月龄）。"""
    return ok(ChildService(conn).list())


@router.post("", status_code=201)
def create_child(
    payload: ChildCreate, conn: sqlite3.Connection = Depends(get_db)
) -> dict:
    """新建档案。"""
    return ok(ChildService(conn).create(payload.model_dump()))


@router.get("/{child_id}")
def get_child(
    child_id: int, conn: sqlite3.Connection = Depends(get_db)
) -> dict:
    """读取单个档案。"""
    return ok(ChildService(conn).get(child_id))


@router.put("/{child_id}")
def update_child(
    child_id: int,
    payload: ChildUpdate,
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """编辑档案（可部分）。"""
    return ok(
        ChildService(conn).update(
            child_id, payload.model_dump(exclude_unset=True)
        )
    )


@router.delete("/{child_id}")
def delete_child(
    child_id: int, conn: sqlite3.Connection = Depends(get_db)
) -> dict:
    """删除档案（级联记录、照片置空）。"""
    return ok(ChildService(conn).delete(child_id))
