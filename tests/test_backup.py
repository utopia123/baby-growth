"""R-23 手动一致性快照、R-24 备份目录结构与 manifest。"""

from __future__ import annotations

import sqlite3

from app.config import (
    BACKUP_ASSETS_DIR,
    BACKUP_DAILY_DIR,
    BACKUP_MONTHLY_DIR,
    BACKUP_WEEKLY_DIR,
    BACKUPS_DIR,
    MANIFEST_PATH,
)
from app.core.hashing import sha256_file

from tests.conftest import create_child


def test_backup_directories_ready(client):
    """R-24：db/{daily,weekly,monthly}、assets、exports 目录与 manifest 就位。"""
    from app.config import EXPORTS_DIR

    for path in (
        BACKUP_DAILY_DIR,
        BACKUP_WEEKLY_DIR,
        BACKUP_MONTHLY_DIR,
        BACKUP_ASSETS_DIR,
        EXPORTS_DIR,
        MANIFEST_PATH,
    ):
        assert path.exists(), f"缺少备份目录/文件：{path}"


def test_snapshot_integrity_and_manifest(client):
    """R-23：.backup 产物自包含、integrity=ok、manifest.sha256 与文件校验和一致。"""
    child = create_child(client, name="备份测试宝")
    client.post(
        "/api/growth/records",
        json={"child_id": child["id"], "measured_at": "2025-06-01", "weight_kg": 7.7},
    )

    response = client.post("/api/backup/snapshot")
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["integrity"] == "ok"
    assert data["file"].startswith("db/daily/") and data["file"].endswith(".db")
    assert data["size_bytes"] > 0

    target = BACKUPS_DIR / data["file"]
    assert target.exists()
    assert data["manifest_sha256"] == sha256_file(target)

    manifest = MANIFEST_PATH.read_text(encoding="utf-8")
    assert f"{data['manifest_sha256']}  {data['file']}" in manifest

    # 快照必须是自包含且含业务数据的单文件（证明走的是 .backup 而非空文件/cp 活动库）
    # 必须显式 close：Windows 上未关闭的 sqlite 连接会锁住 .db 文件，影响后续用例清理
    snapshot_conn = sqlite3.connect(str(target))
    try:
        assert snapshot_conn.execute("PRAGMA integrity_check").fetchone()[0] == "ok"
        assert snapshot_conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='children'"
        ).fetchone()
        assert snapshot_conn.execute("SELECT COUNT(*) FROM children").fetchone()[0] == 1
        assert snapshot_conn.execute("SELECT COUNT(*) FROM growth_records").fetchone()[0] == 1
    finally:
        snapshot_conn.close()

    status = client.get("/api/backup/status").json()["data"]
    assert status["last_integrity"] == "ok"
    assert status["manifest_ok"] is True
    assert status["last_file"] == data["file"]
    assert status["retention"] == {"daily": 7, "weekly": 4, "monthly": 12}
    assert all(status["dirs"].values())

    snapshots = client.get("/api/backup/snapshots").json()["data"]
    assert any(
        s["file"] == data["file"] and s["integrity"] == "ok" for s in snapshots
    )


def test_snapshot_twice_upserts_manifest_line(client):
    """边界路径：同日多次快照在 manifest 中覆盖同一行，不产生重复条目。"""
    create_child(client)
    assert client.post("/api/backup/snapshot").status_code == 200
    assert client.post("/api/backup/snapshot").status_code == 200
    lines = [
        line
        for line in MANIFEST_PATH.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]
    assert len(lines) == 1
    assert len(client.get("/api/backup/snapshots").json()["data"]) == 1
