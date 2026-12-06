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


def test_snapshot_includes_photo_assets(client):
    """快照必须把照片原图一起备走——数据库快照救不回照片。"""
    from tests.conftest import make_image_bytes

    child = create_child(client)
    upload = client.post(
        "/api/photos/upload",
        files={"file": ("a.jpg", make_image_bytes(), "image/jpeg")},
        data={"child_id": str(child["id"])},
    )
    assert upload.status_code == 201

    snapshot = client.post("/api/backup/snapshot").json()["data"]
    assets = snapshot["assets"]
    assert assets["linked"] + assets["copied"] >= 1

    day_dir = BACKUPS_DIR / assets["dir"]
    originals = day_dir / "photos" / "originals"
    assert originals.exists()
    assert any(path.is_file() for path in originals.rglob("*.jpg"))


def test_restore_script_recovers_deleted_rows(tmp_path):
    """--list 列出快照；--db 恢复后数据应回来，且恢复结果通过完整性检查。

    用 --target 恢复到临时文件：不碰线上库，也不受 Windows 上库文件被占用影响。
    """
    import os
    import subprocess
    import sys
    from pathlib import Path

    from app.config import BASE_DIR
    from app.db.connection import db_connection
    from app.services.backup_service import BackupService
    from app.services.children_service import ChildService
    from tests.conftest import reset_state

    reset_state()
    with db_connection() as conn:
        child = ChildService(conn).create(
            {"name": "待恢复", "birth_date": "2025-01-01", "sex": "M"}
        )
    snapshot = BackupService().create_snapshot()
    snapshot_path = BACKUPS_DIR / snapshot["file"]

    with db_connection() as conn:
        conn.execute("DELETE FROM children WHERE id = ?", (child["id"],))

    env = dict(os.environ)
    listing = subprocess.run(
        [sys.executable, "-m", "app.scripts.restore", "--list"],
        capture_output=True, text=True, env=env, cwd=str(Path(BASE_DIR)),
    )
    assert listing.returncode == 0, listing.stdout + listing.stderr
    assert snapshot["file"] in listing.stdout

    restored = tmp_path / "restored.db"
    result = subprocess.run(
        [
            sys.executable, "-m", "app.scripts.restore",
            "--db", str(snapshot_path), "--target", str(restored),
        ],
        capture_output=True, text=True, env=env, cwd=str(Path(BASE_DIR)),
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "integrity_check=ok" in result.stdout
    assert restored.exists()

    conn = sqlite3.connect(str(restored))
    rows = conn.execute("SELECT COUNT(*) FROM children").fetchone()[0]
    conn.close()
    assert rows == 1


def test_restore_endpoint_writes_to_target(client, tmp_path, monkeypatch):
    """网页上的恢复按钮：校验后原子替换，且不会把进程弄崩。"""
    from app.api import backup as backup_api
    from app.services import restore_service

    monkeypatch.setattr(backup_api, "EXIT_AFTER_RESTORE", False)
    monkeypatch.setattr(restore_service, "DB_PATH", tmp_path / "live.db")

    snapshot = client.post("/api/backup/snapshot").json()["data"]
    response = client.post("/api/backup/restore", json={"file": snapshot["file"]})

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["integrity"] == "ok"
    assert data["checked"] is True
    assert (tmp_path / "live.db").exists()
    assert not (tmp_path / "live.db.restoring").exists()


def test_restore_endpoint_rejects_unknown_snapshot(client, monkeypatch):
    from app.api import backup as backup_api

    monkeypatch.setattr(backup_api, "EXIT_AFTER_RESTORE", False)
    response = client.post("/api/backup/restore", json={"file": "db/daily/19990101.db"})
    assert response.status_code == 404
    assert response.json()["code"] == 40401


def test_restore_endpoint_requires_file(client):
    response = client.post("/api/backup/restore", json={})
    assert response.status_code == 400
    assert response.json()["code"] == 40001
