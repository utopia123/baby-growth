"""R-03 健康检查、R-24 数据层初始化、WAL/PRAGMA 硬约定验证。"""

from __future__ import annotations

import sqlite3

from app.db.connection import db_connection

from tests.conftest import create_child, make_image_bytes, upload_photo


def test_healthz_ok(client):
    """正常路径：DB 可用且 integrity_check=ok。"""
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json() == {
        "code": 0,
        "data": {"status": "ok", "db": True, "integrity": "ok"},
        "message": "ok",
    }


def test_healthz_db_disconnected_returns_503(client, monkeypatch):
    """异常路径：DB 不可达必须返回 HTTP 503 + code 50001。"""

    def broken_connect():
        raise sqlite3.OperationalError("unable to open database file")

    monkeypatch.setattr("app.api.health.connect", broken_connect)
    response = client.get("/healthz")
    assert response.status_code == 503
    body = response.json()
    assert body["code"] == 50001
    assert "数据库不可用" in body["message"]


def test_healthz_integrity_failure_returns_503(client, monkeypatch):
    """异常路径：integrity_check 非 ok 同样 503 + 50001。"""

    class FakeConnection:
        def execute(self, sql):
            if "SELECT 1" in sql:
                return self
            return _FakeCursor(("database disk image is malformed",))

        def fetchone(self):
            return (1,)

        def close(self):
            pass

    class _FakeCursor:
        def __init__(self, value):
            self._value = value

        def fetchone(self):
            return self._value

    monkeypatch.setattr("app.api.health.connect", FakeConnection)
    response = client.get("/healthz")
    assert response.status_code == 503
    assert response.json()["code"] == 50001
    assert "完整性检查失败" in response.json()["message"]


def test_database_schema_and_pragmas(client):
    """T02 验收：建表、user_version、WAL、foreign_keys、busy_timeout、WHO 150 行。"""
    with db_connection() as conn:
        objects = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table','view')"
            ).fetchall()
        }
        for expected in (
            "children",
            "growth_records",
            "milestones",
            "photos",
            "photo_links",
            "recipes",
            "recipe_ingredients",
            "who_reference",
            "encyclopedia_versions",
            "encyclopedia_fts",
            "schema_meta",
        ):
            assert expected in objects, f"缺少库对象：{expected}"

        assert (
            conn.execute(
                "SELECT value FROM schema_meta WHERE key = 'user_version'"
            ).fetchone()[0]
            == "1"
        )
        assert conn.execute("PRAGMA journal_mode").fetchone()[0].lower() == "wal"
        assert conn.execute("PRAGMA foreign_keys").fetchone()[0] == 1
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 5000
        assert conn.execute("SELECT COUNT(*) FROM who_reference").fetchone()[0] == 150

        rows = conn.execute(
            "SELECT sex, indicator, COUNT(*) FROM who_reference GROUP BY sex, indicator"
        ).fetchall()
        assert len(rows) == 6
        assert all(row[2] == 25 for row in rows)


def test_foreign_key_cascade_on_child_delete(client):
    """异常/边界路径：删除儿童时生长与大事记级联、照片 child_id 置空。"""
    child = create_child(client)
    record = client.post(
        "/api/growth/records",
        json={"child_id": child["id"], "measured_at": "2025-06-01", "weight_kg": 7.2},
    ).json()["data"]
    milestone = client.post(
        "/api/milestones",
        json={
            "child_id": child["id"],
            "title": "第一次翻身",
            "occurred_at": "2025-06-02",
        },
    ).json()["data"]
    photo = upload_photo(client, make_image_bytes(400, 300), child["id"])["photo"]

    deleted = client.delete(f"/api/children/{child['id']}")
    assert deleted.status_code == 200
    with db_connection() as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM growth_records WHERE id = ?", (record["id"],)
        ).fetchone()[0] == 0
        assert conn.execute(
            "SELECT COUNT(*) FROM milestones WHERE id = ?", (milestone["id"],)
        ).fetchone()[0] == 0
        assert conn.execute(
            "SELECT child_id FROM photos WHERE id = ?", (photo["id"],)
        ).fetchone()[0] is None
