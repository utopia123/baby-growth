"""R-13 去重、R-14 缩略图、R-15 GPS 剥离、R-16 浏览与软删除。"""

from __future__ import annotations

import io
from pathlib import Path

from PIL import Image

from app.db.connection import db_connection

from app.config import PHOTOS_DIR, RECYCLE_DIR

from tests.conftest import (
    create_child,
    make_gps_jpeg_bytes,
    make_image_bytes,
    upload_photo,
)


def _file_from_url(url: str) -> Path:
    """把 /media/... URL 还原为磁盘路径。"""
    return PHOTOS_DIR / url.replace("/media/", "", 1)


def test_sha256_dedup_second_upload_reused(client):
    """R-13：同一文件二次上传 reused=true、不新增记录、不新增文件。"""
    child = create_child(client)
    data = make_image_bytes(1200, 900)
    first = client.post(
        "/api/photos/upload",
        files={"file": ("a.jpg", data, "image/jpeg")},
        data={"child_id": str(child["id"])},
    )
    assert first.status_code == 201
    first_data = first.json()["data"]
    assert first_data["reused"] is False

    second = client.post(
        "/api/photos/upload",
        files={"file": ("renamed.jpg", data, "image/jpeg")},
        data={"child_id": str(child["id"])},
    )
    assert second.status_code == 200  # 复用不返回 201
    second_data = second.json()["data"]
    assert second_data["reused"] is True
    assert second_data["photo"]["id"] == first_data["photo"]["id"]

    with db_connection() as conn:
        assert conn.execute("SELECT COUNT(*) FROM photos").fetchone()[0] == 1
    assert len(list((PHOTOS_DIR / "originals").rglob("*.*"))) == 1
    assert len(list((PHOTOS_DIR / "thumbs").rglob("*.webp"))) == 1


def test_unsupported_image_returns_readable_400(client):
    """上传非图片（如 iPhone 的 HEIC）时应返回 40001 中文提示，而不是 500 内部错误。"""
    heic = b"\x00\x00\x00\x18ftypheic\x00\x00\x00\x00mif1heic"
    response = client.post(
        "/api/photos/upload",
        files={"file": ("IMG_0001.HEIC", heic, "application/octet-stream")},
    )
    assert response.status_code == 400
    body = response.json()
    assert body["code"] == 40001
    assert "不支持的图片格式" in body["message"]
    assert "0x" not in body["message"]


def test_webp_thumbnail_and_dto_privacy(client):
    """R-14/R-15：WebP 缩略图长边<=800；列表 DTO 不暴露原图路径与 GPS 坐标。"""
    create_child(client)
    data = make_image_bytes(1600, 1200, (30, 90, 160))
    photo = upload_photo(client, data)["photo"]

    thumb_file = _file_from_url(photo["thumb_url"])
    assert thumb_file.exists()
    assert str(thumb_file).endswith(".webp")
    with Image.open(thumb_file) as thumb:
        assert thumb.format == "WEBP"
        assert max(thumb.size) <= 800
        assert max(thumb.size) > 0

    listed = client.get("/api/photos").json()["data"]
    assert len(listed) == 1
    item = listed[0]
    assert item["thumb_url"].startswith("/media/thumbs/")
    assert "file_path" not in item
    assert "thumb_path" not in item
    assert "gps_lat" not in item and "gps_lon" not in item and "location" not in item
    assert item["gps_stripped"] is True


def test_gps_exif_is_stripped_on_upload(client):
    """R-15：带 GPS 的照片上传后必须剥离定位并置 gps_stripped=1。"""
    create_child(client)
    data = make_gps_jpeg_bytes(1200, 900)

    # 前置条件：构造的数据确实带 GPS 标签
    original_exif = Image.open(io.BytesIO(data)).getexif()
    assert 34853 in original_exif, "测试夹具未写入 GPS，用例无效"

    response = client.post(
        "/api/photos/upload",
        files={"file": ("gps.jpg", data, "image/jpeg")},
    )
    assert response.status_code == 201, response.text
    photo = response.json()["data"]["photo"]
    assert photo["gps_stripped"] is True

    stored = _file_from_url(photo["original_url"])
    assert stored.exists()
    with Image.open(stored) as stored_img:
        assert 34853 not in stored_img.getexif(), "归档原图仍保留 GPS 定位信息"

    detail = client.get(f"/api/photos/{photo['id']}").json()["data"]
    assert "gps_lat" not in detail and "gps_lon" not in detail


def test_process_image_and_strip_gps_in_file_regression(tmp_path):
    """R-15 回归：process_image 标记与字节均剥离 GPS；strip_gps_in_file 真改文件且幂等。"""
    from app.core.image import process_image, strip_gps_in_file

    data = make_gps_jpeg_bytes(640, 480)
    original_exif = Image.open(io.BytesIO(data)).getexif()
    assert 34853 in original_exif, "测试夹具未写入 GPS，用例无效"

    processed = process_image(data)
    assert processed.gps_found is True
    assert processed.gps_stripped is True
    with Image.open(io.BytesIO(processed.original_bytes)) as cleaned:
        assert 34853 not in cleaned.getexif(), "process_image 产出的原图仍含 GPS"

    target = tmp_path / "with_gps.jpg"
    target.write_bytes(data)
    assert strip_gps_in_file(target) is True, "strip_gps_in_file 未改写带 GPS 文件"
    with Image.open(target) as stored:
        assert 34853 not in stored.getexif(), "就地清除后文件仍含 GPS"
    assert strip_gps_in_file(target) is False, "无 GPS 文件重复清除应返回 False（幂等）"


def test_soft_delete_hides_from_list_but_keeps_file_in_recycle(client):
    """R-16：软删除后列表不可见、回收站可见、文件仍在 recycle/ 且可恢复。"""
    child = create_child(client)
    photo = upload_photo(client, make_image_bytes(900, 700), child["id"])["photo"]
    original = _file_from_url(photo["original_url"])
    thumb = _file_from_url(photo["thumb_url"])
    assert original.exists() and thumb.exists()

    deleted = client.delete(f"/api/photos/{photo['id']}")
    assert deleted.status_code == 200
    assert deleted.json()["data"] == {"deleted": True}

    assert client.get(f"/api/photos?child_id={child['id']}").json()["data"] == []
    trash = client.get("/api/photos/trash").json()["data"]
    assert [p["id"] for p in trash] == [photo["id"]]
    assert trash[0]["deleted_at"]

    recycled_original = RECYCLE_DIR / "originals" / original.relative_to(PHOTOS_DIR / "originals")
    recycled_thumb = RECYCLE_DIR / "thumbs" / thumb.relative_to(PHOTOS_DIR / "thumbs")
    assert recycled_original.exists(), "回收站中应有原图文件"
    assert recycled_thumb.exists(), "回收站中应有缩略图文件"
    assert not original.exists() and not thumb.exists()

    restored = client.post(f"/api/photos/{photo['id']}/restore")
    assert restored.status_code == 200
    assert restored.json()["data"]["deleted_at"] is None
    assert len(client.get(f"/api/photos?child_id={child['id']}").json()["data"]) == 1
    assert client.get("/api/photos/trash").json()["data"] == []
    assert original.exists() and thumb.exists()


def test_upload_unknown_child_returns_40401(client):
    """异常路径：上传时指定不存在的 child_id 返回 40401。"""
    response = client.post(
        "/api/photos/upload",
        files={"file": ("x.jpg", make_image_bytes(320, 240), "image/jpeg")},
        data={"child_id": "98765"},
    )
    assert response.status_code == 404
    assert response.json()["code"] == 40401


def test_update_photo_owner(client):
    """边界路径：改归属可用；改为未归属后按任一孩子查询均不可见。"""
    a = create_child(client, name="A")
    b = create_child(client, name="B")
    photo = upload_photo(client, make_image_bytes(500, 400), a["id"])["photo"]

    changed = client.put(f"/api/photos/{photo['id']}", json={"child_id": b["id"]})
    assert changed.status_code == 200
    assert changed.json()["data"]["child_id"] == b["id"]
    assert client.get(f"/api/photos?child_id={a['id']}").json()["data"] == []
    assert len(client.get(f"/api/photos?child_id={b['id']}").json()["data"]) == 1

    unassigned = client.put(f"/api/photos/{photo['id']}", json={"child_id": None})
    assert unassigned.status_code == 200
    assert unassigned.json()["data"]["child_id"] is None
    assert client.get(f"/api/photos?child_id={b['id']}").json()["data"] == []
