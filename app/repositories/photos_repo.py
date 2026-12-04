"""photos + photo_links 查询（去重命中、回收站、多孩并集，DESIGN §7.3/7.9）。"""

from __future__ import annotations

from typing import Any, Mapping

from app.repositories.base import BaseRepo


class PhotosRepo(BaseRepo):
    """照片 Repository。输出字段不含 GPS 坐标，原图路径仅服务层内部使用。"""

    TABLE = "photos"

    def find_by_sha256(self, digest: str) -> dict[str, Any] | None:
        """sha256 唯一索引命中即复用（R-13）。"""
        row = self.conn.execute(
            f"SELECT * FROM {self.TABLE} WHERE sha256 = ?", (digest,)
        ).fetchone()
        return dict(row) if row is not None else None

    def get(self, photo_id: int, include_deleted: bool = False) -> dict[str, Any] | None:
        """按主键读取；默认不返回已软删除记录。"""
        sql = f"SELECT * FROM {self.TABLE} WHERE id = ?"
        if not include_deleted:
            sql += " AND deleted_at IS NULL"
        row = self.conn.execute(sql, (photo_id,)).fetchone()
        return dict(row) if row is not None else None

    def list(
        self,
        child_id: int | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        include_deleted: bool = False,
    ) -> list[dict[str, Any]]:
        """按孩子/时间筛选；child_id 为 direct 归属 ∪ 关联实体归属（合影只存一份）。"""
        where: list[str] = []
        params: list[Any] = []
        if not include_deleted:
            where.append("p.deleted_at IS NULL")
        if child_id is not None:
            where.append(
                "(p.child_id = ? "
                "OR p.id IN (SELECT pl.photo_id FROM photo_links pl "
                "  WHERE pl.entity_type = 'milestone' AND pl.entity_id IN "
                "  (SELECT id FROM milestones WHERE child_id = ?)) "
                "OR p.id IN (SELECT pl.photo_id FROM photo_links pl "
                "  WHERE pl.entity_type = 'growth' AND pl.entity_id IN "
                "  (SELECT id FROM growth_records WHERE child_id = ?)))"
            )
            params.extend([child_id, child_id, child_id])
        if date_from:
            where.append("COALESCE(p.taken_at, substr(p.created_at, 1, 10)) >= ?")
            params.append(date_from)
        if date_to:
            where.append("COALESCE(p.taken_at, substr(p.created_at, 1, 10)) <= ?")
            params.append(date_to)
        clause = " WHERE " + " AND ".join(where) if where else ""
        sql = (
            f"SELECT p.* FROM {self.TABLE} p{clause} "
            "ORDER BY COALESCE(p.taken_at, p.created_at) DESC, p.id DESC"
        )
        return [dict(row) for row in self.conn.execute(sql, tuple(params)).fetchall()]

    def trash_list(self) -> list[dict[str, Any]]:
        """回收站：全部 deleted_at 非空的照片。"""
        rows = self.conn.execute(
            f"SELECT * FROM {self.TABLE} WHERE deleted_at IS NOT NULL "
            "ORDER BY deleted_at DESC, id DESC"
        ).fetchall()
        return [dict(row) for row in rows]

    def create(self, data: Mapping[str, Any]) -> dict[str, Any]:
        """插入并返回整行。"""
        row_id = self.insert(self.TABLE, data)
        return self.get(row_id, include_deleted=True)  # type: ignore[return-value]

    def update(self, photo_id: int, data: Mapping[str, Any]) -> dict[str, Any] | None:
        """更新归属等字段。"""
        items = dict(data)
        if items:
            assignments = ", ".join(f"{key} = ?" for key in items)
            self.conn.execute(
                f"UPDATE {self.TABLE} SET {assignments} WHERE id = ?",
                (*items.values(), photo_id),
            )
        return self.get(photo_id, include_deleted=True)

    def soft_delete(self, photo_id: int, deleted_at: str) -> int:
        """软删除：置 deleted_at（文件搬移由 service 负责）。"""
        cur = self.conn.execute(
            f"UPDATE {self.TABLE} SET deleted_at = ? WHERE id = ? AND deleted_at IS NULL",
            (deleted_at, photo_id),
        )
        return int(cur.rowcount or 0)

    def restore(self, photo_id: int) -> int:
        """从回收站恢复：清空 deleted_at。"""
        cur = self.conn.execute(
            f"UPDATE {self.TABLE} SET deleted_at = NULL WHERE id = ?", (photo_id,)
        )
        return int(cur.rowcount or 0)

    def links_for(self, photo_id: int) -> list[dict[str, Any]]:
        """反查照片挂在哪大事记/生长记录/食谱上。"""
        rows = self.conn.execute(
            "SELECT * FROM photo_links WHERE photo_id = ? ORDER BY id ASC",
            (photo_id,),
        ).fetchall()
        return [dict(row) for row in rows]
