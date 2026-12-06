"""手动一致性快照：.backup + integrity_check + manifest.sha256 + 状态（R-23/R-24）。"""

from __future__ import annotations

import json
import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from app.api.errors import ApiError
from app.config import (
    BACKUP_ASSETS_DIR,
    BACKUP_DAILY_DIR,
    BACKUP_DB_DIR,
    BACKUP_MONTHLY_DIR,
    BACKUP_STATUS_PATH,
    BACKUP_WEEKLY_DIR,
    BACKUPS_DIR,
    DATA_ROOT,
    DB_PATH,
    ENCYCLOPEDIA_DIR,
    PHOTOS_DIR,
    MANIFEST_PATH,
    RETENTION_DAILY,
    RETENTION_MONTHLY,
    RETENTION_WEEKLY,
    ensure_dirs,
)
from app.core.constants import CODE_INTERNAL, SNAPSHOT_DATE_FORMAT
from app.core.dates import now_datetime_str
from app.core.hashing import sha256_file

_REQUIRED_PATHS = {
    "db": BACKUP_DB_DIR,
    "daily": BACKUP_DAILY_DIR,
    "weekly": BACKUP_WEEKLY_DIR,
    "monthly": BACKUP_MONTHLY_DIR,
    "assets": BACKUP_ASSETS_DIR,
    "manifest": MANIFEST_PATH,
}


class BackupService:
    """快照服务：只读业务库，写 backups/ 目录。"""

    def __init__(self, conn: sqlite3.Connection | None = None) -> None:
        # conn 仅为接口一致性保留；快照必须另开连接走 sqlite3 .backup API
        self.conn = conn

    @staticmethod
    def ensure_dirs() -> dict[str, bool]:
        """确保 R-24 要求的目录结构就位。"""
        ensure_dirs()
        MANIFEST_PATH.touch(exist_ok=True)
        return {name: path.exists() for name, path in _REQUIRED_PATHS.items()}

    def create_snapshot(self) -> dict[str, Any]:
        """生成 daily 一致性快照；integrity_check 非 ok 则不写 manifest、不记有效备份。"""
        dirs = self.ensure_dirs()
        if not all(dirs.values()):
            raise ApiError(CODE_INTERNAL, "备份目录结构创建失败")

        day = datetime.now().strftime(SNAPSHOT_DATE_FORMAT)
        target = BACKUP_DAILY_DIR / f"{day}.db"
        source: sqlite3.Connection | None = None
        destination: sqlite3.Connection | None = None
        try:
            source = sqlite3.connect(str(DB_PATH), timeout=5.0)
            destination = sqlite3.connect(str(target), timeout=5.0)
            source.backup(destination)  # 在线备份 API：自动合并 WAL，产出自包含单文件
        finally:
            if destination is not None:
                destination.close()
            if source is not None:
                source.close()

        check: sqlite3.Connection | None = None
        try:
            check = sqlite3.connect(str(target))
            integrity = str(check.execute("PRAGMA integrity_check").fetchone()[0]).lower()
        finally:
            if check is not None:
                check.close()
        if integrity != "ok":
            target.unlink(missing_ok=True)
            raise ApiError(CODE_INTERNAL, f"快照 integrity_check 失败：{integrity}，未计入有效备份")

        assets = self.snapshot_assets(day)

        digest = sha256_file(target)
        relative = f"db/daily/{target.name}"
        self._upsert_manifest(relative, digest)
        status = {
            "last_snapshot": now_datetime_str(),
            "last_integrity": integrity,
            "manifest_ok": True,
            "last_file": relative,
        }
        BACKUP_STATUS_PATH.write_text(
            json.dumps(status, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        return {
            "file": relative,
            "integrity": integrity,
            "manifest_sha256": digest,
            "size_bytes": target.stat().st_size,
            "assets": assets,
        }

    def snapshot_assets(self, day: str | None = None) -> dict[str, Any]:
        """把照片原图与百科正文硬链接进 backups/assets/<day>/。

        同一分区内 os.link 零拷贝；跨分区自动退化为复制。已存在的文件跳过，
        因此重复调用是增量的。这是唯一能救回「照片丢了」的那份备份。
        """
        day = day or datetime.now().strftime(SNAPSHOT_DATE_FORMAT)
        target_root = BACKUP_ASSETS_DIR / day
        sources = (PHOTOS_DIR / "originals", ENCYCLOPEDIA_DIR)
        linked = copied = skipped = total_bytes = 0
        for source_dir in sources:
            if not source_dir.exists():
                continue
            for path in source_dir.rglob("*"):
                if not path.is_file() or path.name.startswith("."):
                    continue
                destination = target_root / path.relative_to(DATA_ROOT)
                if destination.exists():
                    skipped += 1
                    continue
                destination.parent.mkdir(parents=True, exist_ok=True)
                try:
                    os.link(path, destination)
                    linked += 1
                except OSError:
                    shutil.copy2(path, destination)
                    copied += 1
                total_bytes += path.stat().st_size
        self._prune_assets()
        return {
            "dir": f"assets/{day}",
            "linked": linked,
            "copied": copied,
            "skipped": skipped,
            "bytes": total_bytes,
        }

    @staticmethod
    def _prune_assets() -> None:
        """只保留最近 RETENTION_DAILY 份素材快照。"""
        if not BACKUP_ASSETS_DIR.exists():
            return
        snapshots = sorted(
            (item for item in BACKUP_ASSETS_DIR.iterdir() if item.is_dir()),
            key=lambda item: item.name,
        )
        if len(snapshots) <= RETENTION_DAILY:
            return
        for stale in snapshots[: len(snapshots) - RETENTION_DAILY]:
            shutil.rmtree(stale, ignore_errors=True)

    @staticmethod
    def status() -> dict[str, Any]:
        """读取备份状态（供设置页核对三项产物）。"""
        state: dict[str, Any] = {
            "last_snapshot": None,
            "last_integrity": None,
            "manifest_ok": False,
        }
        if BACKUP_STATUS_PATH.exists():
            loaded: dict[str, Any] = {}
            try:
                parsed = json.loads(BACKUP_STATUS_PATH.read_text(encoding="utf-8"))
                if isinstance(parsed, dict):
                    loaded = parsed
            except (OSError, ValueError):
                loaded = {}
            state.update(loaded)
        state["manifest_ok"] = bool(state.get("manifest_ok")) and MANIFEST_PATH.exists()
        state["retention"] = {
            "daily": RETENTION_DAILY,
            "weekly": RETENTION_WEEKLY,
            "monthly": RETENTION_MONTHLY,
        }
        state["dirs"] = {name: path.exists() for name, path in _REQUIRED_PATHS.items()}
        state["data_root"] = str(DATA_ROOT)
        return state

    @staticmethod
    def list_snapshots() -> list[dict[str, Any]]:
        """列出日/周/月快照及其校验状态。"""
        manifest = MANIFEST_PATH.read_text(encoding="utf-8") if MANIFEST_PATH.exists() else ""
        verified = {
            line.split("  ", 1)[1].strip()
            for line in manifest.splitlines()
            if "  " in line
        }
        result: list[dict[str, Any]] = []
        for snapshot_type, directory in (
            ("daily", BACKUP_DAILY_DIR),
            ("weekly", BACKUP_WEEKLY_DIR),
            ("monthly", BACKUP_MONTHLY_DIR),
        ):
            if not directory.exists():
                continue
            for path in sorted(directory.glob("*.db"), reverse=True):
                relative = f"db/{snapshot_type}/{path.name}"
                result.append(
                    {
                        "type": snapshot_type,
                        "file": relative,
                        "date": path.stem,
                        "size": path.stat().st_size,
                        "integrity": "ok" if relative in verified else "unknown",
                    }
                )
        return result

    @staticmethod
    def _upsert_manifest(relative: str, digest: str) -> None:
        """manifest 每行 ``<sha256>  <相对路径>``；同日快照覆盖旧行。"""
        lines: list[str] = []
        if MANIFEST_PATH.exists():
            lines = [
                line
                for line in MANIFEST_PATH.read_text(encoding="utf-8").splitlines()
                if line.strip() and not line.endswith(f"  {relative}")
            ]
        lines.append(f"{digest}  {relative}")
        MANIFEST_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")


def ensure_backup_dirs() -> dict[str, bool]:
    """模块级便捷入口（备份容器与脚本共用）。"""
    return BackupService.ensure_dirs()


def backup_root() -> Path:
    """返回备份根目录（仅用于展示/脚本，容器路径为 /data/backups）。"""
    return BACKUPS_DIR
