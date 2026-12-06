"""SQLite 连接管理与事务边界（DESIGN §7.5）。

- 每连接：``foreign_keys=ON``、``busy_timeout=5000``、``synchronous=NORMAL``
- 库级：``journal_mode=WAL``（在 init_db 首次设置，后续连接幂等确认）
- 并发写：应用内单写者 ``threading.Lock`` + ``BEGIN IMMEDIATE`` 短事务
"""

from __future__ import annotations

import sqlite3
import threading
import time
from contextlib import contextmanager
from typing import Iterator

from app.config import DB_PATH

# 单写者锁：串行化所有写事务，避免 SQLITE_BUSY 与长事务
_write_lock = threading.Lock()

# journal_mode 是库级属性，只需成功设置一次。每次建连接都执行会去抢独占锁，
# 并发建连接时会以 "attempt to write a readonly database" 失败。
_wal_lock = threading.Lock()
_wal_ready = False


def _ensure_wal(conn: sqlite3.Connection) -> None:
    """首次连接时把库切到 WAL，之后不再重复执行。"""
    global _wal_ready
    if _wal_ready:
        return
    with _wal_lock:
        if _wal_ready:
            return
        try:
            conn.execute("PRAGMA journal_mode=WAL")
        except sqlite3.Error:
            # 库已被别的连接置为 WAL，或此刻拿不到锁：留待下次连接再确认
            return
        _wal_ready = True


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
    _ensure_wal(conn)
    return conn


# 线程内复用连接：Windows 上频繁 open/close WAL 库时，另一个连接可能瞬时
# 拿到只读句柄（写事务直接报 "attempt to write a readonly database"）。
# 实测 8 线程 × 40 轮：每次新建连接必现，线程内复用 0 次失败。
_local = threading.local()


def _checkout() -> sqlite3.Connection:
    """取本线程的连接；没有或已失效则新建。"""
    conn: sqlite3.Connection | None = getattr(_local, "conn", None)
    if conn is not None:
        try:
            conn.execute("SELECT 1")
            if conn.in_transaction:  # 上一轮异常退出残留的事务，先回滚
                conn.rollback()
            return conn
        except sqlite3.Error:
            try:
                conn.close()
            except sqlite3.Error:
                pass
            _local.conn = None
    conn = connect()
    _local.conn = conn
    return conn


def close_thread_connection() -> None:
    """关闭当前线程的连接（进程退出或需要释放文件句柄时调用）。"""
    conn: sqlite3.Connection | None = getattr(_local, "conn", None)
    if conn is not None:
        try:
            conn.close()
        except sqlite3.Error:
            pass
        _local.conn = None


def get_db() -> Iterator[sqlite3.Connection]:
    """FastAPI 依赖：复用本线程的连接，请求结束不关闭。"""
    yield _checkout()


@contextmanager
def db_connection() -> Iterator[sqlite3.Connection]:
    """脚本/CLI 使用的上下文管理器：``with db_connection() as conn:``。

    连接来自本线程的复用池，退出时不关闭，避免 WAL 库反复开关。
    """
    yield _checkout()


def _begin_immediate(conn: sqlite3.Connection, attempts: int = 5) -> None:
    """开启写事务。

    并发写时 SQLite 可能返回 SQLITE_BUSY/LOCKED，这类失败是瞬时的，
    退避重试几次即可；仍失败则退化为延迟事务，在第一次写入时再取锁。
    """
    for index in range(attempts):
        try:
            conn.execute("BEGIN IMMEDIATE")
            return
        except sqlite3.OperationalError as exc:
            message = str(exc).lower()
            transient = "locked" in message or "readonly" in message or "busy" in message
            if not transient:
                raise
            if index == attempts - 1:
                conn.execute("BEGIN")
                return
            time.sleep(0.02 * (index + 1))


@contextmanager
def write_transaction_lock() -> Iterator[None]:
    """只拿写锁、不开事务：用于整库替换这类不能与写事务交叉的动作。"""
    with _write_lock:
        yield


@contextmanager
def write_transaction(conn: sqlite3.Connection) -> Iterator[sqlite3.Connection]:
    """单写者事务上下文：拿锁 → BEGIN IMMEDIATE → commit/rollback。"""
    with _write_lock:
        _begin_immediate(conn)
        try:
            yield conn
        except Exception:
            conn.rollback()
            raise
        else:
            conn.commit()
