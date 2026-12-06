"""从快照恢复数据库（可选同时恢复照片与百科）。

用法（在 compose 目录下执行，先停掉容器）：

    docker compose down
    docker compose run --rm app python -m app.scripts.restore --list
    docker compose run --rm app python -m app.scripts.restore --db backups/db/daily/20261206.db
    docker compose run --rm app python -m app.scripts.restore \
        --db backups/db/daily/20261206.db --assets backups/assets/20261206
    docker compose up -d

设计要点：
- 恢复前先对目标文件算 sha256，与 ``backups/manifest.sha256`` 对账；
  对不上直接拒绝，绝不覆盖（除非显式 --force）。
- 覆盖前对现行库执行 ``wal_checkpoint(TRUNCATE)``，把 -wal 里的内容并回主库，
  否则新库和旧 -wal 混在一起会立刻损坏。
- 覆盖后再对恢复结果跑一次 ``PRAGMA integrity_check``，不通过则把原库还原回去。
"""

from __future__ import annotations

import argparse
import shutil
import sqlite3
import sys
from pathlib import Path

from app.config import BACKUP_ASSETS_DIR, BACKUP_DAILY_DIR, BACKUP_MONTHLY_DIR
from app.config import BACKUP_WEEKLY_DIR, BACKUPS_DIR, DATA_ROOT, DB_PATH, ENCYCLOPEDIA_DIR
from app.config import MANIFEST_PATH, PHOTOS_DIR
from app.core.hashing import sha256_file
from app.db.connection import close_thread_connection


def list_snapshots() -> int:
    """列出可用快照及校验状态。"""
    manifest = _read_manifest()
    rows: list[tuple[str, str, str]] = []
    for folder in (BACKUP_DAILY_DIR, BACKUP_WEEKLY_DIR, BACKUP_MONTHLY_DIR):
        if not folder.exists():
            continue
        for path in sorted(folder.glob("*.db")):
            relative = path.relative_to(BACKUPS_DIR).as_posix()
            expected = manifest.get(relative)
            actual = sha256_file(path)
            state = "ok" if expected == actual else ("缺清单" if expected is None else "校验失败")
            size = f"{path.stat().st_size / 1024:.0f} KB"
            rows.append((relative, size, state))
    if not rows:
        print("没有找到任何快照")
        return 1
    print(f"{'快照':40} {'大小':>10}  状态")
    for relative, size, state in rows:
        print(f"{relative:40} {size:>10}  {state}")
    assets = sorted(item.name for item in BACKUP_ASSETS_DIR.glob("*") if item.is_dir())
    print("\n素材快照：", "、".join(assets) if assets else "（无）")
    return 0


def _read_manifest() -> dict[str, str]:
    """解析 manifest.sha256 -> {相对路径: sha256}。"""
    if not MANIFEST_PATH.exists():
        return {}
    entries: dict[str, str] = {}
    for line in MANIFEST_PATH.read_text(encoding="utf-8").splitlines():
        if "  " not in line:
            continue
        digest, relative = line.split("  ", 1)
        entries[relative.strip()] = digest.strip()
    return entries


def _resolve(path_text: str) -> Path:
    """允许传相对路径（相对 backups/）或 data 目录下的绝对路径。"""
    candidate = Path(path_text)
    if candidate.is_absolute():
        return candidate
    if candidate.exists():
        return candidate
    return BACKUPS_DIR / candidate


def restore_db(snapshot: Path, force: bool, target: Path | None = None) -> int:
    if not snapshot.exists():
        print(f"找不到快照：{snapshot}")
        return 1

    relative = snapshot.relative_to(BACKUPS_DIR).as_posix() if snapshot.is_relative_to(BACKUPS_DIR) else ""
    expected = _read_manifest().get(relative)
    actual = sha256_file(snapshot)
    if expected and expected != actual:
        print(f"校验失败：manifest 记录 {expected[:12]}…，实际 {actual[:12]}…")
        if not force:
            print("已拒绝覆盖。确认无误请加 --force")
            return 1
    elif expected is None:
        print("提示：manifest 里没有这条快照的记录，跳过校验")

    destination_db = target or DB_PATH

    # Windows 上文件被任何连接持有就无法覆盖：先关掉本线程的复用连接
    close_thread_connection()

    backup_of_current = DB_PATH.with_suffix(".db.before-restore")
    if destination_db == DB_PATH and DB_PATH.exists():
        conn: sqlite3.Connection | None = None
        try:
            conn = sqlite3.connect(str(DB_PATH), timeout=5.0)
            conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        finally:
            if conn is not None:
                conn.close()
        shutil.copy2(DB_PATH, backup_of_current)
        print(f"现行库已备份到 {backup_of_current.name}")

    try:
        destination_db.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(snapshot, destination_db)
    except PermissionError:
        print("数据库文件仍被占用，请先停掉容器（docker compose down）再恢复")
        return 1
    for suffix in ("-wal", "-shm"):
        stale = Path(str(destination_db) + suffix)
        if stale.exists():
            stale.unlink()

    check: sqlite3.Connection | None = None
    try:
        check = sqlite3.connect(str(destination_db))
        integrity = str(check.execute("PRAGMA integrity_check").fetchone()[0]).lower()
    finally:
        if check is not None:
            check.close()

    if integrity != "ok":
        print(f"恢复后 integrity_check = {integrity}，正在回滚到恢复前状态")
        if backup_of_current.exists():
            shutil.copy2(backup_of_current, DB_PATH)
        return 1

    print(f"数据库已恢复：{snapshot.name}（integrity_check=ok）")
    return 0


def restore_assets(folder: Path) -> int:
    """把素材快照复制回 photos/originals 与 encyclopedia/。"""
    if not folder.exists():
        print(f"找不到素材快照：{folder}")
        return 1
    restored = 0
    for target_root in (PHOTOS_DIR / "originals", ENCYCLOPEDIA_DIR):
        relative_root = target_root.relative_to(DATA_ROOT)
        source_root = folder / relative_root
        if not source_root.exists():
            continue
        for path in source_root.rglob("*"):
            if not path.is_file():
                continue
            destination = target_root / path.relative_to(source_root)
            destination.parent.mkdir(parents=True, exist_ok=True)
            if destination.exists():
                continue
            shutil.copy2(path, destination)
            restored += 1
    print(f"素材已恢复 {restored} 个文件")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="从快照恢复孩子成长记录的数据")
    parser.add_argument("--list", action="store_true", help="列出可用快照")
    parser.add_argument("--db", help="要恢复的数据库快照路径")
    parser.add_argument("--assets", help="素材快照目录，如 backups/assets/20261206")
    parser.add_argument("--force", action="store_true", help="校验失败时仍然覆盖")
    parser.add_argument(
        "--target",
        help="恢复到另一个文件而不是当前库（用于演练或对比，不动线上数据）",
    )
    args = parser.parse_args(argv)

    if args.list:
        return list_snapshots()
    if not args.db and not args.assets:
        parser.print_help()
        return 2

    code = 0
    if args.db:
        target = Path(args.target) if args.target else None
        code = restore_db(_resolve(args.db), args.force, target)
        if code != 0:
            return code
    if args.assets:
        code = restore_assets(_resolve(args.assets))
    print("\n完成。如果容器还在跑，请重启：docker compose restart")
    return code


if __name__ == "__main__":
    sys.exit(main())
