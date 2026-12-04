"""生长记录 CRUD + 曲线组装（实测点 + WHO 参考带，R-08/R-09）。"""

from __future__ import annotations

import sqlite3
from typing import Any, Mapping

from app.api.errors import ApiError
from app.core.constants import (
    CODE_CONFLICT,
    CODE_NOT_FOUND,
    CODE_VALIDATION,
    CURVE_CUTOFF_MONTHS,
)
from app.core.dates import actual_age_months, parse_date
from app.core.who import get_reference
from app.repositories.children_repo import ChildrenRepo
from app.repositories.growth_repo import GrowthRepo
from app.repositories.milestones_repo import MilestonesRepo
from app.services.children_service import ChildService

_METRIC_FIELD = {
    "weight": "weight_kg",
    "length": "length_cm",
    "head": "head_circumference_cm",
}
_WRITABLE_FIELDS = (
    "child_id",
    "measured_at",
    "weight_kg",
    "length_cm",
    "head_circumference_cm",
    "notes",
)


class GrowthService:
    """生长记录服务。"""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.repo = GrowthRepo(conn)
        self.children = ChildrenRepo(conn)
        self.child_service = ChildService(conn)
        self.milestones = MilestonesRepo(conn)

    def _require_child(self, child_id: int) -> dict[str, Any]:
        child = self.children.get(child_id)
        if child is None:
            raise ApiError(CODE_NOT_FOUND, f"儿童档案不存在：child_id={child_id}")
        return child

    def _enrich(self, row: dict[str, Any], child: Mapping[str, Any]) -> dict[str, Any]:
        """注入实际月龄与矫正月龄。"""
        measured = row["measured_at"]
        result = dict(row)
        result["age_months"] = round(actual_age_months(child["birth_date"], measured), 2)
        result["corrected_age_months"] = round(
            self.child_service.corrected_age_months(child, measured), 2
        )
        return result

    def list(
        self,
        child_id: int,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> list[dict[str, Any]]:
        """按孩子 + 日期范围列出记录。"""
        child = self._require_child(child_id)
        rows = self.repo.list_by_child(child_id, date_from, date_to)
        return [self._enrich(row, child) for row in rows]

    def create(self, dto: Mapping[str, Any]) -> dict[str, Any]:
        """新建记录：同 (child_id, measured_at) 已存在抛 40901（T03 验收）。"""
        data = self._normalize(dto)
        child = self._require_child(int(data["child_id"]))
        try:
            parse_date(data["measured_at"])
        except ValueError as exc:
            raise ApiError(CODE_VALIDATION, f"测量日期格式错误：{exc}") from exc
        with self.repo.transaction():
            if self.repo.find_by_child_date(data["child_id"], data["measured_at"]):
                raise ApiError(
                    CODE_CONFLICT,
                    f"该日期已有记录：child_id={data['child_id']} measured_at={data['measured_at']}",
                )
            row = self.repo.create(data)
        return self._enrich(row, child)

    def upsert(self, dto: Mapping[str, Any]) -> dict[str, Any]:
        """存在则更新、不存在则插入（类图方法；供内部与测试直接调用）。"""
        data = self._normalize(dto)
        child = self._require_child(int(data["child_id"]))
        with self.repo.transaction():
            existing = self.repo.find_by_child_date(
                data["child_id"], data["measured_at"]
            )
            if existing:
                row = self.repo.update(existing["id"], data)
            else:
                row = self.repo.create(data)
        return self._enrich(row, child)  # type: ignore[arg-type]

    def update(self, record_id: int, dto: Mapping[str, Any]) -> dict[str, Any]:
        """局部更新记录；改日期时同样校验唯一约束。"""
        existing = self.repo.get(record_id)
        if existing is None:
            raise ApiError(CODE_NOT_FOUND, f"生长记录不存在：id={record_id}")
        data = self._normalize(dto, require_child=False)
        data.pop("child_id", None)
        if "measured_at" in data:
            try:
                parse_date(data["measured_at"])
            except ValueError as exc:
                raise ApiError(CODE_VALIDATION, f"测量日期格式错误：{exc}") from exc
            duplicate = self.repo.find_by_child_date(
                existing["child_id"], data["measured_at"]
            )
            if duplicate and duplicate["id"] != record_id:
                raise ApiError(CODE_CONFLICT, "该日期已有记录")
        with self.repo.transaction():
            row = self.repo.update(record_id, data)
        child = self._require_child(existing["child_id"])
        return self._enrich(row, child)  # type: ignore[arg-type]

    def delete(self, record_id: int) -> dict[str, bool]:
        """删除记录并清理其 photo_links，不删除物理照片。"""
        existing = self.repo.get(record_id)
        if existing is None:
            raise ApiError(CODE_NOT_FOUND, f"生长记录不存在：id={record_id}")
        with self.repo.transaction():
            self.milestones.delete_links("growth", record_id)
            self.repo.delete(record_id)
        return {"deleted": True}

    def curve(self, child_id: int, metric: str) -> dict[str, Any]:
        """组装曲线：X 轴为矫正月龄，叠加 WHO P3/P50/P97 参考带。"""
        if metric not in _METRIC_FIELD:
            raise ApiError(
                CODE_VALIDATION,
                f"未知指标：{metric}（可选：{', '.join(_METRIC_FIELD)}）",
            )
        child = self._require_child(child_id)
        field = _METRIC_FIELD[metric]
        rows = self.repo.list_by_child(child_id)
        points: list[dict[str, Any]] = []
        for row in rows:
            value = row.get(field)
            if value is None:
                continue
            points.append(
                {
                    "measured_at": row["measured_at"],
                    "age_months_corrected": round(
                        self.child_service.corrected_age_months(child, row["measured_at"]),
                        3,
                    ),
                    "value": float(value),
                }
            )
        reference = get_reference(self.conn, child["sex"], metric)
        return {
            "points": points,
            "reference": reference,
            "sex": child["sex"],
            "cutoff_months": CURVE_CUTOFF_MONTHS,
        }

    @staticmethod
    def _normalize(
        dto: Mapping[str, Any], require_child: bool = True
    ) -> dict[str, Any]:
        """过滤可写字段，丢弃 None（避免覆盖为 NULL 之外的误写）。"""
        data: dict[str, Any] = {
            key: dto[key]
            for key in _WRITABLE_FIELDS
            if key in dto and dto[key] is not None
        }
        if require_child and "child_id" not in data:
            raise ApiError(CODE_VALIDATION, "缺少必填字段 child_id")
        if require_child and "measured_at" not in data:
            raise ApiError(CODE_VALIDATION, "缺少必填字段 measured_at")
        return data
