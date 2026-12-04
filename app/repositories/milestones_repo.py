"""milestones + photo_links 查询（含多态关联维护，DESIGN §7.7）。"""

from __future__ import annotations

from typing import Any, Iterable, Mapping

from app.core.constants import ENTITY_GROWTH, ENTITY_MILESTONE
from app.repositories.base import BaseRepo


class MilestonesRepo(BaseRepo):
    """大事记 Repository，兼管 photo_links 的多态关联。"""

    TABLE = "milestones"

    def list_by_child(
        self,
        child_id: int,
        category: str | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> list[dict[str, Any]]:
        """按孩子 + 筛选条件倒序返回大事记。"""
        sql = f"SELECT * FROM {self.TABLE} WHERE child_id = ?"
        params: list[Any] = [child_id]
        if category:
            sql += " AND category = ?"
            params.append(category)
        if date_from:
            sql += " AND occurred_at >= ?"
            params.append(date_from)
        if date_to:
            sql += " AND occurred_at <= ?"
            params.append(date_to)
        sql += " ORDER BY occurred_at DESC, id DESC"
        return [dict(row) for row in self.conn.execute(sql, tuple(params)).fetchall()]

    def get(self, milestone_id: int) -> dict[str, Any] | None:
        """按主键读取。"""
        return self.find_by(self.TABLE, milestone_id)

    def create(self, data: Mapping[str, Any]) -> dict[str, Any]:
        """插入并返回整行。"""
        row_id = self.insert(self.TABLE, data)
        return self.get(row_id)  # type: ignore[return-value]

    def update(self, milestone_id: int, data: Mapping[str, Any]) -> dict[str, Any] | None:
        """局部更新并刷新 updated_at。"""
        items = {key: value for key, value in data.items() if key != "updated_at"}
        prefix = ", ".join(f"{key} = ?" for key in items) + ", " if items else ""
        values: list[Any] = list(items.values())
        self.conn.execute(
            f"UPDATE {self.TABLE} SET {prefix}"
            "updated_at = strftime('%Y-%m-%d %H:%M:%S','now') WHERE id = ?",
            (*values, milestone_id),
        )
        return self.get(milestone_id)

    def delete(self, milestone_id: int) -> int:
        """删除大事记本体（调用方需先显式删 photo_links，物理照片保留）。"""
        return super().delete(self.TABLE, milestone_id)

    # ---------- photo_links 多态关联 ----------

    def links_for(self, entity_type: str, entity_id: int) -> list[dict[str, Any]]:
        """列出某实体的全部关联。"""
        rows = self.conn.execute(
            "SELECT * FROM photo_links WHERE entity_type = ? AND entity_id = ? "
            "ORDER BY is_cover DESC, id ASC",
            (entity_type, entity_id),
        ).fetchall()
        return [dict(row) for row in rows]

    def set_links(
        self,
        entity_type: str,
        entity_id: int,
        photo_ids: Iterable[int],
        cover_photo_id: int | None = None,
    ) -> None:
        """全量替换实体关联：先清空，再按 is_cover 规则写入（每实体至多 1 封面）。"""
        self.conn.execute(
            "DELETE FROM photo_links WHERE entity_type = ? AND entity_id = ?",
            (entity_type, entity_id),
        )
        unique_ids = list(dict.fromkeys(int(pid) for pid in photo_ids))
        cover = int(cover_photo_id) if cover_photo_id is not None else None
        if cover is not None and cover not in unique_ids:
            unique_ids.append(cover)
        for photo_id in unique_ids:
            self.conn.execute(
                "INSERT INTO photo_links(photo_id, entity_type, entity_id, is_cover) "
                "VALUES (?, ?, ?, ?)",
                (photo_id, entity_type, entity_id, 1 if photo_id == cover else 0),
            )

    def delete_links(self, entity_type: str, entity_id: int) -> int:
        """删除实体全部关联（不碰物理照片）。"""
        cur = self.conn.execute(
            "DELETE FROM photo_links WHERE entity_type = ? AND entity_id = ?",
            (entity_type, entity_id),
        )
        return int(cur.rowcount or 0)

    def linked_photo_ids_for_child(self, child_id: int) -> set[int]:
        """经大事记/生长记录关联到该孩子的照片 id 集合（合影并集逻辑，§7.3）。"""
        rows = self.conn.execute(
            "SELECT DISTINCT pl.photo_id FROM photo_links pl WHERE "
            "(pl.entity_type = ? AND pl.entity_id IN "
            " (SELECT id FROM milestones WHERE child_id = ?)) OR "
            "(pl.entity_type = ? AND pl.entity_id IN "
            " (SELECT id FROM growth_records WHERE child_id = ?))",
            (ENTITY_MILESTONE, child_id, ENTITY_GROWTH, child_id),
        ).fetchall()
        return {int(row[0]) for row in rows}
