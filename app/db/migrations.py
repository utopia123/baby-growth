"""``schema_meta.user_version`` 迁移框架（P0 仅 v1，预留升级钩子）。"""

from __future__ import annotations

import sqlite3

# 当前 schema 版本；升级时递增并在 MIGRATIONS 中登记对应函数
CURRENT_VERSION = 1


def ensure_schema_meta(conn: sqlite3.Connection) -> None:
    """确保 schema_meta 表与 user_version 行存在（幂等）。"""
    conn.execute(
        "CREATE TABLE IF NOT EXISTS schema_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)"
    )
    conn.execute(
        "INSERT OR IGNORE INTO schema_meta(key, value) VALUES ('user_version', ?)",
        (str(CURRENT_VERSION),),
    )


def get_user_version(conn: sqlite3.Connection) -> int:
    """读取当前库版本；缺失视为 0。"""
    ensure_schema_meta(conn)
    row = conn.execute(
        "SELECT value FROM schema_meta WHERE key = 'user_version'"
    ).fetchone()
    return int(row[0]) if row and str(row[0]).isdigit() else 0


def _migrate_to_v1(conn: sqlite3.Connection) -> None:
    """v1：由 schema.sql 建表，此处无需额外 DDL（保留钩子保持框架完整）。"""
    conn.execute(
        "INSERT OR REPLACE INTO schema_meta(key, value) VALUES ('user_version', '1')"
    )


# 版本号 -> 迁移函数；P1/P2 升级在此登记，P0 只有 v1
MIGRATIONS = {1: _migrate_to_v1}


def migrate(conn: sqlite3.Connection) -> int:
    """按序执行缺失的迁移，返回最终版本号。"""
    ensure_schema_meta(conn)
    current = get_user_version(conn)
    for version in sorted(MIGRATIONS):
        if version > current:
            MIGRATIONS[version](conn)
            current = version
    return current
