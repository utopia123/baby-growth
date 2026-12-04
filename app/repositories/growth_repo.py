"""growth_records 查询（强制 child_id 过滤，DESIGN §7.3）。"""

from __future__ import annotations

from typing import Any, Mapping

from app.repositories.base import BaseRepo


class GrowthRepo(BaseRepo):
    """生长记录 Repository。"""

    TABLE = "growth_records"

    def list_by_child(
        self,
        child_id: int,
        date_from: str | None = None,
        date_to: str | None = None,
    ) -> list[dict[str, Any]]:
        """按孩子 + 可选日期范围倒序返回记录。"""
        sql = f"SELECT * FROM {self.TABLE} WHERE child_id = ?"
        params: list[Any] = [child_id]
        if date_from:
            sql += " AND measured_at >= ?"
            params.append(date_from)
        if date_to:
            sql += " AND measured_at <= ?"
            params.append(date_to)
        sql += " ORDER BY measured_at ASC, id ASC"
        return [dict(row) for row in self.conn.execute(sql, tuple(params)).fetchall()]

    def get(self, record_id: int) -> dict[str, Any] | None:
        """按主键读取。"""
        return self.find_by(self.TABLE, record_id)

    def find_by_child_date(
        self, child_id: int, measured_at: str
    ) -> dict[str, Any] | None:
        """利用 UNIQUE(child_id, measured_at) 查重。"""
        row = self.conn.execute(
            f"SELECT * FROM {self.TABLE} WHERE child_id = ? AND measured_at = ?",
            (child_id, measured_at),
        ).fetchone()
        return dict(row) if row is not None else None

    def create(self, data: Mapping[str, Any]) -> dict[str, Any]:
        """插入并返回整行。"""
        row_id = self.insert(self.TABLE, data)
        return self.get(row_id)  # type: ignore[return-value]

    def update(self, record_id: int, data: Mapping[str, Any]) -> dict[str, Any] | None:
        """局部更新并刷新 updated_at。"""
        items = {key: value for key, value in data.items() if key != "updated_at"}
        prefix = ", ".join(f"{key} = ?" for key in items) + ", " if items else ""
        values: list[Any] = list(items.values())
        self.conn.execute(
            f"UPDATE {self.TABLE} SET {prefix}"
            "updated_at = strftime('%Y-%m-%d %H:%M:%S','now') WHERE id = ?",
            (*values, record_id),
        )
        return self.get(record_id)

    def delete(self, record_id: int) -> int:
        """删除记录（同时清理该记录的 photo_links，由 service 负责）。"""
        return super().delete(self.TABLE, record_id)
