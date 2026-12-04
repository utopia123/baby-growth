"""照片出参模型：仅暴露缩略图 URL 与详情用原图 URL，绝不含 GPS 坐标。"""

from __future__ import annotations

from pydantic import BaseModel


class PhotoLinkOut(BaseModel):
    """照片关联的反查信息。"""

    entity_type: str
    entity_id: int
    is_cover: bool = False


class PhotoOut(BaseModel):
    """照片出参（DESIGN §7.9）。"""

    id: int
    child_id: int | None = None
    taken_at: str | None = None
    thumb_url: str
    original_url: str
    gps_stripped: bool = True
    deleted_at: str | None = None
    created_at: str | None = None
    links: list[PhotoLinkOut] = []


class UploadResult(BaseModel):
    """上传结果：reused=true 表示 sha256 命中未落新文件。"""

    photo: PhotoOut
    reused: bool = False
