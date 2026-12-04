"""pytest 公共 fixtures：临时 DATA_ROOT、隔离数据库、可运行 TestClient。

关键点：config.py 在 import 时即固化全部路径常量，因此必须在导入任何 app 模块
之前设置 DATA_ROOT，否则测试会写到真实 /data 目录。
"""

from __future__ import annotations

import io
import os
import shutil
import tempfile
from pathlib import Path

_QA_ROOT = Path(tempfile.mkdtemp(prefix="baby-growth-qa-"))
os.environ["DATA_ROOT"] = str(_QA_ROOT)
os.environ["APP_PASSWORD"] = ""  # 默认关闭口令；鉴权用例用 monkeypatch 单独开启

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402
from PIL.TiffImagePlugin import IFDRational  # noqa: E402

from app.config import BACKUPS_DIR, ENCYCLOPEDIA_DIR, PHOTOS_DIR  # noqa: E402
from app.db.connection import db_connection  # noqa: E402
from app.main import app  # noqa: E402

_BASE_DIR = Path(__file__).resolve().parent.parent

# 业务表（who_reference / schema_meta 属于 seed 与元信息，不清理）
_BUSINESS_TABLES = (
    "photo_links",
    "photos",
    "growth_records",
    "milestones",
    "recipe_ingredients",
    "recipes",
    "encyclopedia_fts",
    "encyclopedia_versions",
    "children",
)


def reset_state() -> None:
    """把一个测试用例前的库与文件恢复为干净初始态（用例之间完全独立）。"""
    with db_connection() as conn:
        existing = {
            row[0]
            for row in conn.execute(
                "SELECT name FROM sqlite_master WHERE type IN ('table')"
            ).fetchall()
        }
        for table in _BUSINESS_TABLES:
            if table in existing:
                conn.execute(f"DELETE FROM {table}")
    for root in (PHOTOS_DIR, ENCYCLOPEDIA_DIR, BACKUPS_DIR):
        if root.exists():
            for child in root.iterdir():
                if child.is_dir():
                    shutil.rmtree(child)
                else:
                    child.unlink()
        root.mkdir(parents=True, exist_ok=True)
    (BACKUPS_DIR / "manifest.sha256").touch()


@pytest.fixture(scope="session", autouse=True)
def _init_database_once() -> None:
    """会话开始先建库并灌 WHO seed，保证首个 reset_state 有表可清。"""
    from app.db.init_db import init_db

    init_db()


@pytest.fixture()
def client():
    """每个用例独立干净状态；关闭 raise_server_exceptions 以便断言 5xx 响应体。"""
    reset_state()
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


def make_image_bytes(
    width: int = 1200,
    height: int = 900,
    color: tuple[int, int, int] = (120, 180, 220),
    fmt: str = "JPEG",
) -> bytes:
    """生成可上传的图片字节（默认 1200×900，用于验证缩略图长边<=800）。"""
    image = Image.new("RGB", (width, height), color)
    buffer = io.BytesIO()
    image.save(buffer, format=fmt)
    return buffer.getvalue()


def make_gps_jpeg_bytes(
    width: int = 1200,
    height: int = 900,
    color: tuple[int, int, int] = (100, 150, 200),
) -> bytes:
    """生成带 EXIF GPS 定位标签的 JPEG（用于验证 R-15 GPS 剥离）。"""
    image = Image.new("RGB", (width, height), color)
    exif = image.getexif()
    exif[34853] = {
        1: "N",
        2: (
            IFDRational(31, 1),
            IFDRational(13, 1),
            IFDRational(450000, 10000),
        ),
        3: "E",
        4: (
            IFDRational(121, 1),
            IFDRational(28, 1),
            IFDRational(120000, 10000),
        ),
    }
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", exif=exif)
    return buffer.getvalue()


def create_child(client, name: str = "测试宝宝", **overrides) -> dict:
    """快速创建儿童档案，返回接口 data。"""
    payload = {
        "name": name,
        "birth_date": "2025-01-01",
        "sex": "M",
        "is_preterm": False,
    }
    payload.update(overrides)
    response = client.post("/api/children", json=payload)
    assert response.status_code == 201, response.text
    return response.json()["data"]


def upload_photo(client, data: bytes, child_id: int | None = None) -> dict:
    """快速上传照片，返回接口 data（含 photo/reused）。"""
    files = {"file": ("sample.jpg", data, "image/jpeg")}
    form = {} if child_id is None else {"child_id": str(child_id)}
    response = client.post("/api/photos/upload", files=files, data=form)
    assert response.status_code in (200, 201), response.text
    return response.json()["data"]
