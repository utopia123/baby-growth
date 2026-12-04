"""SQLite 连接管理与事务边界（DESIGN §7.5）。

- 每连接：``foreign_keys=ON``、``busy_timeout=5000``、``synchronous=NORMAL``
- 库级：``journal_mode=WAL``（在 init_db 首次设置，后续连接幂等确认）
- 并发写：应用内单写者 ``threading.Lock`` + ``BEGIN IMMEDIATE`` 短事务
"""

from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from typing import Iterator

from app.config import DB_PATH

# 单写者锁：串行化所有写事务，避免 SQLITE_BUSY 与长事务
_write_lock = threading.Lock()


def connect() -> sqlite3.Connection:
    """创建一个配置完整的数据库连接（autocommit 模式，事务显式管理）。"""
    conn = sqlite3.connect(
        str(DB_PATH),
        timeout=5.0,
        check_same_thread=False,
        isolation_level=None,
    )
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    conn.execute("PRAGMA busy_timeout=5000")
    conn.execute("PRAGMA synchronous=NORMAL")
    # 首次连接即把新库切到 WAL；已是 WAL 时该语句为轻量 no-op
    conn.execute("PRAGMA journal_mode=WAL")
    return conn


def get_db() -> Iterator[sqlite3.Connection]:
    """FastAPI 依赖：每请求一个连接，请求结束关闭。"""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def db_connection() -> Iterator[sqlite3.Connection]:
    """脚本/CLI 使用的上下文管理器：``with db_connection() as conn:``。"""
    conn = connect()
    try:
        yield conn
    finally:
        conn.close()


@contextmanager
def write_transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """单写者事务上下文：拿锁 → BEGIN IMMEDIATE → commit/rollback。"""
    with _write_lock:
        conn.execute("BEGIN IMMEDIATE")
        try:
            yield conn
        except Exception:
            conn.rollback()
            raise
        else:
            conn.commit()
