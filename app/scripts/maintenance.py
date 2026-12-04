"""维护动作：一键清除所有原图 GPS、回收站清理（R-15）。"""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta

from app.config import ORIGINALS_DIR, RECYCLE_DIR
from app.core.constants import DATETIME_FORMAT, RECYCLE_RETENTION_DAYS
from app.core.image import strip_gps_in_file
from app.db.connection import db_connection, write_transaction


def purge_all_gps() -> int:
    """遍历原图（含回收站）就地剥离 GPS，返回实际改写文件数。"""
    processed = 0
    for root in (ORIGINALS_DIR, RECYCLE_DIR):
        if not root.exists():
            continue
        for path in root.rglob("*"):
            if path.is_file() and "originals" in path.parts:
                if strip_gps_in_file(path):
                    processed += 1
    return processed


def clean_recycle(retention_days: int = RECYCLE_RETENTION_DAYS) -> int:
    """清理超过保留期的回收站照片（同时删 DB 行与物理文件；FK 自动清关联）。"""
    cutoff = datetime.now() - timedelta(days=retention_days)
    removed = 0
    with db_connection() as conn:
        rows = conn.execute(
            "SELECT id, deleted_at, file_path, thumb_path FROM photos "
            "WHERE deleted_at IS NOT NULL"
        ).fetchall()
        for row in rows:
            raw = str(row["deleted_at"] or "")[:19]
            try:
                deleted_at = datetime.strptime(raw, DATETIME_FORMAT)
            except ValueError:
                continue
            if deleted_at >= cutoff:
                continue
            with write_transaction(conn):
                conn.execute("DELETE FROM photos WHERE id = ?", (row["id"],))
            for relative in (str(row["file_path"]), str(row["thumb_path"])):
                (RECYCLE_DIR / relative).unlink(missing_ok=True)
            removed += 1
    return removed


def main() -> None:
    """CLI：``--purge-gps`` / ``--clean-recycle``；无参数时执行两项。"""
    parser = argparse.ArgumentParser(description="孩子成长记录 · 维护动作")
    parser.add_argument("--purge-gps", action="store_true", help="清除全部原图 GPS")
    parser.add_argument("--clean-recycle", action="store_true", help="清理过期回收站")
    args = parser.parse_args()

    do_gps = args.purge_gps or not (args.purge_gps or args.clean_recycle)
    do_recycle = args.clean_recycle or not (args.purge_gps or args.clean_recycle)
    if do_gps:
        print(f"GPS 清除：改写 {purge_all_gps()} 张原图")
    if do_recycle:
        print(f"回收站清理：移除 {clean_recycle()} 张照片")


if __name__ == "__main__":
    main()
