"""从快照恢复：网页按钮与 CLI 共用的一段逻辑。

要点：
- 先把快照复制成临时文件并校验完整性，确认没问题才动线上库；
- 用 ``os.replace`` 原子替换，替换瞬间才生效，中途失败不会留下半个库；
- 替换后清掉残留的 -wal / -shm，否则新库会和旧日志文件对不上。
"""

from __future__ import annotations

import os
import shutil
import sqlite3
from pathlib import Path
from typing import Any

from app.api.errors import ApiError
from app.config import BACKUPS_DIR, DB_PATH, MANIFEST_PATH
from app.core.constants import CODE_NOT_FOUND, CODE_VALIDATION
from app.core.hashing import sha256_file
from app.db.connection import write_transaction_lock


def _manifest() -> dict[str, str]:
    if not MANIFEST_PATH.exists():
        return {}
    entries: dict[str, str] = {}
    for line in MANIFEST_PATH.read_text(encoding="utf-8").splitlines():
        if "  " not in line:
            continue
        digest, relative = line.split("  ", 1)
        entries[relative.strip()] = digest.strip()
    return entries


def _integrity(path: Path) -> str:
    conn: sqlite3.Connection | None = None
    try:
        conn = sqlite3.connect(str(path))
        return str(conn.execute("PRAGMA integrity_check").fetchone()[0]).lower()
    finally:
        if conn is not None:
            conn.close()


def restore_from_snapshot(relative: str, target: Path | None = None) -> dict[str, Any]:
    """把某份快照恢复到 ``target``（默认当前库）。"""
    snapshot = (BACKUPS_DIR / relative).resolve()
    if not snapshot.exists() or snapshot.suffix != ".db":
        raise ApiError(CODE_NOT_FOUND, f"快照不存在：{relative}")

    expected = _manifest().get(relative)
    actual = sha256_file(snapshot)
    if expected and expected != actual:
        raise ApiError(
            CODE_VALIDATION,
            f"校验失败：清单记录 {expected[:12]}…，实际 {actual[:12]}…，已拒绝恢复",
        )

    destination = target or DB_PATH
    staging = destination.with_name(destination.name + ".restoring")
    shutil.copy2(snapshot, staging)
    integrity = _integrity(staging)
    if integrity != "ok":
        staging.unlink(missing_ok=True)
        raise ApiError(CODE_VALIDATION, f"快照本身损坏：integrity_check={integrity}")

    if destination.exists():
        shutil.copy2(destination, destination.with_suffix(".db.before-restore"))

    # 替换动作放进写锁里，避免和正在进行的写事务交叉
    with write_transaction_lock():
        # 新库必须配空的 -wal/-shm，否则会拿旧日志去回放新库，直接坏库。
        # 删不掉就说明还有连接占着，宁可中止也不能带着旧日志继续。
        for suffix in ("-wal", "-shm"):
            stale = Path(str(destination) + suffix)
            if not stale.exists():
                continue
            try:
                stale.unlink()
            except Exception as exc:  # noqa: BLE001 —— 任何删不掉的情况都要中止
                staging.unlink(missing_ok=True)
                raise ApiError(
                    CODE_VALIDATION,
                    "还有连接占着数据库（-wal 删不掉），无法就地恢复。"
                    "请先 docker compose down，再用命令行恢复："
                    f"python -m app.scripts.restore --db {relative}",
                ) from exc

        try:
            os.replace(staging, destination)
        except Exception as exc:  # noqa: BLE001
            staging.unlink(missing_ok=True)
            raise ApiError(
                CODE_VALIDATION,
                "数据库文件仍被占用，无法就地恢复。请先执行 docker compose down，"
                f"再用命令行恢复：python -m app.scripts.restore --db {relative}",
            ) from exc

    return {
        "file": relative,
        "integrity": integrity,
        "size_bytes": destination.stat().st_size,
        "checked": bool(expected),
    }
