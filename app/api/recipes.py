"""食谱端点（R-17/R-18）。"""

from __future__ import annotations

import sqlite3

from fastapi import APIRouter, Depends, Query

from app.api.deps import get_db, verify_password
from app.api.errors import ok
from app.schemas.recipes import RecipeCreate, RecipeUpdate
from app.services.recipes_service import RecipeService

router = APIRouter(
    prefix="/api/recipes",
    tags=["食谱管理"],
    dependencies=[Depends(verify_password)],
)


@router.get("")
def list_recipes(
    child_id: int | None = Query(default=None),
    min_age: int | None = Query(default=None, ge=0),
    max_age: int | None = Query(default=None, ge=0),
    ingredient: str | None = Query(default=None),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """按当前月龄/区间/食材筛选（child_id 仅用于算月龄，不隔离）。"""
    return ok(RecipeService(conn).list(child_id, min_age, max_age, ingredient))


@router.post("", status_code=201)
def create_recipe(
    payload: RecipeCreate,
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """新建食谱。"""
    return ok(RecipeService(conn).create(payload.model_dump()))


@router.get("/{recipe_id}")
def get_recipe(
    recipe_id: int, conn: sqlite3.Connection = Depends(get_db)
) -> dict:
    """详情：食谱 + ch05 辅食原则提示。"""
    return ok(RecipeService(conn).detail(recipe_id))


@router.put("/{recipe_id}")
def update_recipe(
    recipe_id: int,
    payload: RecipeUpdate,
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """编辑食谱（可部分）。"""
    return ok(
        RecipeService(conn).update(
            recipe_id, payload.model_dump(exclude_unset=True)
        )
    )


@router.delete("/{recipe_id}")
def delete_recipe(
    recipe_id: int, conn: sqlite3.Connection = Depends(get_db)
) -> dict:
    """删除食谱。"""
    return ok(RecipeService(conn).delete(recipe_id))
