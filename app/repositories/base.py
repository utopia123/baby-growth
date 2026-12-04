"""通用 CRUD 基类：连接注入、参数化 SQL、事务边界（DESIGN §3.2 BaseRepo）。"""

from __future__ import annotations

import re
import sqlite3
from contextlib import contextmanager
from typing import Any, Iterator, Mapping

from app.db.connection import write_transaction

_TABLE_RE = re.compile(r"^[a-z][a-z0-9_]*$")


def _safe_table(table: str) -> str:
    """校验表名，防止 SQL 注入（表名不能参数化，必须白名单式校验）。"""
    if not _TABLE_RE.fullmatch(table):
        raise ValueError(f"非法表名：{table}")
    return table


class BaseRepo:
    """所有 Repository 的基类，持有 sqlite3.Connection。"""

    TABLE = ""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def find_by(self, table: str, row_id: int) -> dict[str, Any] | None:
        """按主键查一行，返回 dict（不存在返回 None）。"""
        row = self.conn.execute(
            f"SELECT * FROM {_safe_table(table)} WHERE id = ?", (row_id,)
        ).fetchone()
        return dict(row) if row is not None else None

    def insert(self, table: str, data: Mapping[str, Any]) -> int:
        """插入一行，返回自增主键。"""
        table = _safe_table(table)
        items = dict(data)
        if not items:
            raise ValueError("插入数据不能为空")
        columns = ", ".join(items.keys())
        placeholders = ", ".join("?" for _ in items)
        cur = self.conn.execute(
            f"INSERT INTO {table} ({columns}) VALUES ({placeholders})",
            tuple(items.values()),
        )
        return int(cur.lastrowid or 0)

    def update(self, table: str, row_id: int, data: Mapping[str, Any]) -> int:
        """按主键更新，返回受影响行数。"""
        table = _safe_table(table)
        items = dict(data)
        if not items:
            return 0
        assignments = ", ".join(f"{key} = ?" for key in items)
        cur = self.conn.execute(
            f"UPDATE {table} SET {assignments} WHERE id = ?",
            (*items.values(), row_id),
        )
        return int(cur.rowcount or 0)

    def delete(self, table: str, row_id: int) -> int:
        """按主键删除，返回受影响行数。"""
        cur = self.conn.execute(
            f"DELETE FROM {_safe_table(table)} WHERE id = ?", (row_id,)
        )
        return int(cur.rowcount or 0)

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """复用全局单写者事务上下文。"""
        with write_transaction(self.conn) as conn:
            yield conn
