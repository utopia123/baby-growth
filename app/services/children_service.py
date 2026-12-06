"""儿童档案 CRUD + 派生月龄/矫正月龄（R-06/R-07）。"""

from __future__ import annotations

import sqlite3
from datetime import date
from typing import Any, Mapping

from app.api.errors import ApiError
from app.core.constants import CODE_NOT_FOUND, CODE_VALIDATION
from app.core.dates import actual_age_months, corrected_age_months, parse_date
from app.repositories.children_repo import ChildrenRepo

_WRITABLE_FIELDS = (
    "name",
    "birth_date",
    "sex",
    "is_preterm",
    "gestational_weeks",
    "due_date",
)


class ChildService:
    """儿童档案服务。"""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.repo = ChildrenRepo(conn)

    def _enrich(self, row: dict[str, Any]) -> dict[str, Any]:
        """读时计算实际月龄与矫正月龄（不落库）。"""
        today = date.today().isoformat()
        result = dict(row)
        result["is_preterm"] = bool(row.get("is_preterm"))
        result["age_months"] = round(actual_age_months(row["birth_date"], today), 2)
        result["corrected_age_months"] = round(
            self.corrected_age_months(row, today), 2
        )
        return result

    def list(self) -> list[dict[str, Any]]:
        """列出全部档案。"""
        return [self._enrich(row) for row in self.repo.list_all()]

    def get(self, child_id: int) -> dict[str, Any]:
        """读取单个档案，不存在抛 40401。"""
        row = self.repo.get(child_id)
        if row is None:
            raise ApiError(CODE_NOT_FOUND, f"儿童档案不存在：child_id={child_id}")
        return self._enrich(row)

    def corrected_age_months(self, child: Mapping[str, Any], at: str) -> float:
        """按档案计算矫正月龄（R-07 公式）。"""
        return corrected_age_months(
            child["birth_date"],
            at,
            child.get("is_preterm", 0),
            child.get("gestational_weeks"),
            child.get("due_date"),
        )

    @staticmethod
    def _check_preterm(data: Mapping[str, Any], existing: Mapping[str, Any] | None = None) -> None:
        """早产儿必须有孕周或预产期，否则矫正月龄会被悄悄按足月算。"""
        merged = dict(existing or {})
        merged.update({key: value for key, value in data.items() if value is not None})
        if not merged.get("is_preterm"):
            return
        if merged.get("gestational_weeks") is None and not merged.get("due_date"):
            raise ApiError(
                CODE_VALIDATION,
                "早产儿需要填写出生孕周或预产期，否则无法计算矫正月龄",
            )

    def create(self, dto: Mapping[str, Any]) -> dict[str, Any]:
        """新建档案。"""
        data = self._normalize(dto, creating=True)
        self._check_preterm(data)
        try:
            parse_date(data["birth_date"])
            if data.get("due_date"):
                parse_date(data["due_date"])
        except ValueError as exc:
            raise ApiError(CODE_VALIDATION, f"日期格式须为 YYYY-MM-DD：{exc}") from exc
        with self.repo.transaction():
            row = self.repo.create(data)
        return self._enrich(row)

    def update(self, child_id: int, dto: Mapping[str, Any]) -> dict[str, Any]:
        """局部更新档案。"""
        if self.repo.get(child_id) is None:
            raise ApiError(CODE_NOT_FOUND, f"儿童档案不存在：child_id={child_id}")
        data = self._normalize(dto, creating=False)
        self._check_preterm(data, self.repo.get(child_id))
        try:
            if "birth_date" in data:
                parse_date(data["birth_date"])
            if data.get("due_date"):
                parse_date(data["due_date"])
        except ValueError as exc:
            raise ApiError(CODE_VALIDATION, f"日期格式须为 YYYY-MM-DD：{exc}") from exc
        with self.repo.transaction():
            row = self.repo.update(child_id, data)
        if row is None:
            raise ApiError(CODE_NOT_FOUND, f"儿童档案不存在：child_id={child_id}")
        return self._enrich(row)

    def delete(self, child_id: int) -> dict[str, bool]:
        """删除档案（FK 级联生长/大事记，照片 child_id 置空）。"""
        if self.repo.get(child_id) is None:
            raise ApiError(CODE_NOT_FOUND, f"儿童档案不存在：child_id={child_id}")
        with self.repo.transaction():
            self.repo.delete(child_id)
        return {"deleted": True}

    @staticmethod
    def _normalize(dto: Mapping[str, Any], creating: bool) -> dict[str, Any]:
        """过滤可写字段并把 bool 转为 0/1（与 DDL CHECK 对齐）。"""
        data: dict[str, Any] = {}
        for key in _WRITABLE_FIELDS:
            if key not in dto:
                continue
            # 可空字段（孕周/预产期）显式传 None 时允许清空；必填字段忽略 None
            if dto[key] is None and key in ("name", "birth_date", "sex", "is_preterm"):
                continue
            data[key] = dto[key]
        if "is_preterm" in data:
            data["is_preterm"] = 1 if data["is_preterm"] else 0
        if creating and ("name" not in data or "birth_date" not in data or "sex" not in data):
            raise ApiError(CODE_VALIDATION, "新建档案缺少必填字段 name/birth_date/sex")
        return data
