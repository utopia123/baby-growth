"""首次启动幂等初始化：建目录 → 执行 DDL → 导入 WHO → 写 user_version（R-24/T02）。"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from app.config import ensure_dirs
from app.core.constants import CODE_INTERNAL
from app.api.errors import ApiError
from app.db.connection import db_connection
from app.db.migrations import CURRENT_VERSION, ensure_schema_meta
from app.scripts.import_who_csv import import_who

SCHEMA_PATH = Path(__file__).with_name("schema.sql")


def _load_schema_sql() -> str:
    """读取 DDL；SQLite < 3.34 无 trigram 分词器时回退 unicode61（§7.11）。"""
    return SCHEMA_PATH.read_text(encoding="utf-8")


def _apply_schema(conn: sqlite3.Connection) -> None:
    """执行 DDL，必要时回退分词器后重试。"""
    sql = _load_schema_sql()
    try:
        conn.executescript(sql)
    except sqlite3.OperationalError as exc:
        if "trigram" not in str(exc).lower():
            raise ApiError(CODE_INTERNAL, f"建表失败：{exc}") from exc
        # 回退：替换 trigram 为 unicode61（中文短语 MATCH 仍可用双引号）
        fallback = sql.replace("tokenize = 'trigram'", "tokenize = 'unicode61'")
        conn.executescript(fallback)


def init_db() -> None:
    """幂等初始化数据库与目录结构；可重复调用，不覆盖已有数据。"""
    ensure_dirs()
    with db_connection() as conn:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
        _apply_schema(conn)
        ensure_schema_meta(conn)
        conn.execute(
            "INSERT OR REPLACE INTO schema_meta(key, value) VALUES ('user_version', ?)",
            (str(CURRENT_VERSION),),
        )
        import_who(conn)
