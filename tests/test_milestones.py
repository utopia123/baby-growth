"""R-11 大事记时间线 CRUD、R-12 新建+绑照片原子事务与封面维护。"""

from __future__ import annotations

from app.db.connection import db_connection
from app.repositories.milestones_repo import MilestonesRepo

from tests.conftest import create_child, make_image_bytes, upload_photo


def test_milestone_crud_and_photo_binding(client):
    """正常路径：新建+绑照片、封面唯一、倒序列表、删除不删物理照片。"""
    child = create_child(client)
    p1 = upload_photo(client, make_image_bytes(500, 400), child["id"])["photo"]
    p2 = upload_photo(client, make_image_bytes(500, 400, (9, 9, 9)), child["id"])["photo"]

    created = client.post(
        "/api/milestones",
        json={
            "child_id": child["id"],
            "title": "第一次翻身",
            "category": "里程碑",
            "occurred_at": "2025-06-01",
            "description": "<p>今天翻身啦</p>",
            "photo_ids": [p1["id"], p2["id"]],
            "cover_photo_id": p2["id"],
        },
    )
    assert created.status_code == 201
    milestone = created.json()["data"]
    assert set(milestone["photo_ids"]) == {p1["id"], p2["id"]}
    assert milestone["cover_photo_id"] == p2["id"]
    assert len(milestone["photos"]) == 2

    with db_connection() as conn:
        covers = conn.execute(
            "SELECT COUNT(*) FROM photo_links WHERE entity_type='milestone' "
            "AND entity_id=? AND is_cover=1",
            (milestone["id"],),
        ).fetchone()[0]
        assert covers == 1

    # 时间线倒序
    client.post(
        "/api/milestones",
        json={
            "child_id": child["id"],
            "title": "出生",
            "occurred_at": "2025-01-01",
        },
    )
    titles = [m["title"] for m in client.get(
        f"/api/milestones?child_id={child['id']}"
    ).json()["data"]]
    assert titles == ["第一次翻身", "出生"]

    # 编辑同步 photo_links
    changed = client.put(
        f"/api/milestones/{milestone['id']}",
        json={"photo_ids": [p1["id"]], "cover_photo_id": p1["id"]},
    )
    assert changed.status_code == 200
    assert changed.json()["data"]["photo_ids"] == [p1["id"]]
    assert changed.json()["data"]["cover_photo_id"] == p1["id"]

    # 删除大事记：关联清空，但照片仍在
    assert client.delete(f"/api/milestones/{milestone['id']}").status_code == 200
    with db_connection() as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM photo_links WHERE entity_type='milestone' "
            "AND entity_id=?",
            (milestone["id"],),
        ).fetchone()[0] == 0
        assert conn.execute(
            "SELECT COUNT(*) FROM photos WHERE id IN (?, ?)", (p1["id"], p2["id"])
        ).fetchone()[0] == 2
    assert len(client.get("/api/photos").json()["data"]) == 2


def test_create_with_photos_rolls_back_on_injected_failure(client, monkeypatch):
    """R-12 原子性：事务中途注入失败，milestone 与 photo_links 必须全部回滚。"""
    child = create_child(client)
    photo = upload_photo(client, make_image_bytes(500, 400))["photo"]

    def injected_failure(*args, **kwargs):
        raise RuntimeError("注入的绑照片失败")

    monkeypatch.setattr(MilestonesRepo, "set_links", injected_failure)

    response = client.post(
        "/api/milestones",
        json={
            "child_id": child["id"],
            "title": "应当回滚的大事记",
            "occurred_at": "2025-06-01",
            "photo_ids": [photo["id"]],
            "cover_photo_id": photo["id"],
        },
    )
    assert response.status_code == 500, response.text
    assert response.json()["code"] == 50001

    with db_connection() as conn:
        assert conn.execute(
            "SELECT COUNT(*) FROM milestones WHERE child_id = ?", (child["id"],)
        ).fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM photo_links").fetchone()[0] == 0
        assert conn.execute(
            "SELECT COUNT(*) FROM photos WHERE id = ?", (photo["id"],)
        ).fetchone()[0] == 1


def test_invalid_photo_or_cover_rejected(client):
    """异常路径：照片不存在/封面不在绑定集合内 → 4xx，且不写入任何关联。"""
    child = create_child(client)
    photo = upload_photo(client, make_image_bytes(500, 400))["photo"]

    missing = client.post(
        "/api/milestones",
        json={
            "child_id": child["id"],
            "title": "坏数据",
            "occurred_at": "2025-06-01",
            "photo_ids": [99999],
        },
    )
    assert missing.status_code == 404
    assert missing.json()["code"] == 40401

    bad_cover = client.post(
        "/api/milestones",
        json={
            "child_id": child["id"],
            "title": "坏封面",
            "occurred_at": "2025-06-01",
            "photo_ids": [photo["id"]],
            "cover_photo_id": 99999,
        },
    )
    assert bad_cover.status_code == 400
    assert bad_cover.json()["code"] == 40001

    with db_connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM milestones").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM photo_links").fetchone()[0] == 0


def test_category_and_date_filters(client):
    """边界路径：类别与时间范围筛选。"""
    child = create_child(client)
    for day, category in (
        ("2025-05-01", "成长"),
        ("2025-06-01", "里程碑"),
        ("2025-07-01", "里程碑"),
    ):
        assert client.post(
            "/api/milestones",
            json={
                "child_id": child["id"],
                "title": f"{category}-{day}",
                "category": category,
                "occurred_at": day,
            },
        ).status_code == 201

    filtered = client.get(
        f"/api/milestones?child_id={child['id']}&category=里程碑"
        "&from=2025-06-01&to=2025-06-30"
    ).json()["data"]
    assert [m["occurred_at"] for m in filtered] == ["2025-06-01"]
