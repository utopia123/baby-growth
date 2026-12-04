"""大事记 CRUD + 新建绑照片原子事务 + 封面维护（R-11/R-12）。"""

from __future__ import annotations

import sqlite3
from typing import Any, Mapping

from app.api.errors import ApiError
from app.core.constants import CODE_NOT_FOUND, CODE_VALIDATION, ENTITY_MILESTONE
from app.core.dates import parse_date
from app.repositories.children_repo import ChildrenRepo
from app.repositories.milestones_repo import MilestonesRepo
from app.repositories.photos_repo import PhotosRepo
from app.services.photos_service import photo_to_dto

_WRITABLE_FIELDS = ("title", "category", "occurred_at", "description")


class MilestoneService:
    """大事记服务。"""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.repo = MilestonesRepo(conn)
        self.children = ChildrenRepo(conn)
        self.photos = PhotosRepo(conn)

    def _enrich(self, row: dict[str, Any]) -> dict[str, Any]:
        """附加关联照片与封面。"""
        links = self.repo.links_for(ENTITY_MILESTONE, int(row["id"]))
        photo_ids = [int(link["photo_id"]) for link in links]
        cover_photo_id = next(
            (int(link["photo_id"]) for link in links if link["is_cover"]), None
        )
        attached: list[dict[str, Any]] = []
        for pid in photo_ids:
            photo_row = self.photos.get(pid, include_deleted=True)
            if photo_row is not None:
                attached.append(photo_to_dto(self.conn, photo_row))
        result = dict(row)
        result["photo_ids"] = photo_ids
        result["cover_photo_id"] = cover_photo_id
        result["photos"] = attached
        return result

    def list(
        self,
        child_id: int,
        category: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> list[dict[str, Any]]:
        """按孩子 + 筛选条件时间倒序列出。"""
        if self.children.get(child_id) is None:
            raise ApiError(CODE_NOT_FOUND, f"儿童档案不存在：child_id={child_id}")
        rows = self.repo.list_by_child(child_id, category, date_from, date_to)
        return [self._enrich(row) for row in rows]

    def get(self, milestone_id: int) -> dict[str, Any]:
        """读取单条大事记。"""
        row = self.repo.get(milestone_id)
        if row is None:
            raise ApiError(CODE_NOT_FOUND, f"大事记不存在：id={milestone_id}")
        return self._enrich(row)

    def create_with_photos(self, dto: Mapping[str, Any]) -> dict[str, Any]:
        """单事务写入 milestone + photo_links，失败全回滚（R-12）。"""
        if not dto.get("child_id"):
            raise ApiError(CODE_VALIDATION, "缺少必填字段 child_id")
        child_id = int(dto["child_id"])
        if self.children.get(child_id) is None:
            raise ApiError(CODE_NOT_FOUND, f"儿童档案不存在：child_id={child_id}")
        title = str(dto.get("title", "")).strip()
        if not title:
            raise ApiError(CODE_VALIDATION, "标题不能为空")
        occurred_at = str(dto.get("occurred_at", "")).strip()
        try:
            parse_date(occurred_at)
        except ValueError as exc:
            raise ApiError(CODE_VALIDATION, f"发生日期格式错误：{exc}") from exc

        photo_ids = [int(pid) for pid in (dto.get("photo_ids") or [])]
        cover_photo_id = dto.get("cover_photo_id")
        self._validate_photos(photo_ids, cover_photo_id)

        with self.repo.transaction():
            row = self.repo.create(
                {
                    "child_id": child_id,
                    "title": title,
                    "category": str(dto.get("category") or "成长"),
                    "occurred_at": occurred_at,
                    "description": dto.get("description"),
                }
            )
            self.repo.set_links(ENTITY_MILESTONE, row["id"], photo_ids, cover_photo_id)
        return self.get(row["id"])

    def update(self, milestone_id: int, dto: Mapping[str, Any]) -> dict[str, Any]:
        """局部更新；photo_ids 给出时全量替换关联并重建封面。"""
        existing = self.repo.get(milestone_id)
        if existing is None:
            raise ApiError(CODE_NOT_FOUND, f"大事记不存在：id={milestone_id}")
        data = {
            key: dto[key]
            for key in _WRITABLE_FIELDS
            if key in dto and dto[key] is not None
        }
        if "title" in data and not str(data["title"]).strip():
            raise ApiError(CODE_VALIDATION, "标题不能为空")
        if "occurred_at" in data:
            try:
                parse_date(data["occurred_at"])
            except ValueError as exc:
                raise ApiError(CODE_VALIDATION, f"发生日期格式错误：{exc}") from exc

        photo_ids = dto.get("photo_ids")
        cover_photo_id = dto.get("cover_photo_id")
        if photo_ids is not None:
            ids = [int(pid) for pid in photo_ids]
            self._validate_photos(ids, cover_photo_id)
        with self.repo.transaction():
            if data:
                self.repo.update(milestone_id, data)
            if photo_ids is not None:
                self.repo.set_links(
                    ENTITY_MILESTONE, milestone_id, ids, cover_photo_id
                )
        return self.get(milestone_id)

    def delete(self, milestone_id: int) -> dict[str, bool]:
        """删除大事记与关联，不删除物理照片（R-12）。"""
        if self.repo.get(milestone_id) is None:
            raise ApiError(CODE_NOT_FOUND, f"大事记不存在：id={milestone_id}")
        with self.repo.transaction():
            self.repo.delete_links(ENTITY_MILESTONE, milestone_id)
            self.repo.delete(milestone_id)
        return {"deleted": True}

    def _validate_photos(
        self, photo_ids: list[int], cover_photo_id: int | None
    ) -> None:
        """校验照片存在、封面在照片集合内（多态无物理外键，由 service 保证）。"""
        for pid in photo_ids:
            if self.photos.get(pid, include_deleted=True) is None:
                raise ApiError(CODE_NOT_FOUND, f"照片不存在：id={pid}")
        if cover_photo_id is not None and int(cover_photo_id) not in photo_ids:
            raise ApiError(CODE_VALIDATION, "封面照片必须在 photo_ids 中")
