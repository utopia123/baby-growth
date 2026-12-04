"""children 表查询。"""

from __future__ import annotations

from typing import Any, Mapping

from app.repositories.base import BaseRepo


class ChildrenRepo(BaseRepo):
    """儿童档案 Repository。"""

    TABLE = "children"

    def list_all(self) -> list[dict[str, Any]]:
        """返回全部档案（记录很少，无需分页）。"""
        rows = self.conn.execute(
            "SELECT * FROM children ORDER BY created_at ASC, id ASC"
        ).fetchall()
        return [dict(row) for row in rows]

    def get(self, child_id: int) -> dict[str, Any] | None:
        """按 id 读取档案。"""
        return self.find_by(self.TABLE, child_id)

    def create(self, data: Mapping[str, Any]) -> dict[str, Any]:
        """新建档案并返回整行。"""
        row_id = self.insert(self.TABLE, data)
        return self.get(row_id)  # type: ignore[return-value]

    def update(self, child_id: int, data: Mapping[str, Any]) -> dict[str, Any] | None:
        """局部更新并返回整行。"""
        items = {key: value for key, value in data.items() if key != "updated_at"}
        # updated_at 用 SQL 表达式而非绑定参数，避免客户端时间漂移
        prefix = ", ".join(f"{key} = ?" for key in items) + ", " if items else ""
        values: list[Any] = list(items.values())
        self.conn.execute(
            f"UPDATE children SET {prefix}"
            "updated_at = strftime('%Y-%m-%d %H:%M:%S','now') WHERE id = ?",
            (*values, child_id),
        )
        return self.get(child_id)

    def delete(self, child_id: int) -> int:
        """删除档案（生长/大事记 FK 级联，照片 child_id 置空由 FK 处理）。"""
        return super().delete(self.TABLE, child_id)
