"""照片上传/sha256 去重/缩略图/GPS 剥离/软删除/归属修改（R-13~R-16）。"""

from __future__ import annotations

import io
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path
from typing import Any

from app.api.errors import ApiError
from app.config import ORIGINALS_DIR, PHOTOS_DIR, RECYCLE_DIR
from app.core.constants import CODE_NOT_FOUND, CODE_VALIDATION, DATETIME_FORMAT, MEDIA_PREFIX
from app.core.dates import now_datetime_str
from app.core.hashing import sha256_stream
from app.core.image import process_image, strip_gps_in_file
from app.db.connection import write_transaction
from app.repositories.children_repo import ChildrenRepo
from app.repositories.milestones_repo import MilestonesRepo
from app.repositories.photos_repo import PhotosRepo


def photo_to_dto(
    conn: sqlite3.Connection, row: dict[str, Any], include_links: bool = False
) -> dict[str, Any]:
    """对外 DTO：仅 URL，不含 file_path 与 GPS 坐标（DESIGN §7.9）。"""
    file_path = str(row["file_path"])
    thumb_path = str(row["thumb_path"])
    if row.get("deleted_at"):
        # 软删除后文件在 recycle/ 下，URL 随之切换
        file_path = f"recycle/{file_path}"
        thumb_path = f"recycle/{thumb_path}"
    links: list[dict[str, Any]] = []
    if include_links:
        links = [
            {
                "entity_type": link["entity_type"],
                "entity_id": link["entity_id"],
                "is_cover": bool(link["is_cover"]),
            }
            for link in PhotosRepo(conn).links_for(int(row["id"]))
        ]
    return {
        "id": int(row["id"]),
        "child_id": row.get("child_id"),
        "taken_at": row.get("taken_at"),
        "thumb_url": f"{MEDIA_PREFIX}/{thumb_path}",
        "original_url": f"{MEDIA_PREFIX}/{file_path}",
        "gps_stripped": bool(row.get("gps_stripped", 1)),
        "deleted_at": row.get("deleted_at"),
        "created_at": row.get("created_at"),
        "links": links,
    }


class PhotoService:
    """照片服务。"""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.repo = PhotosRepo(conn)
        self.link_repo = MilestonesRepo(conn)
        self.children = ChildrenRepo(conn)

    def upload(
        self, data: bytes, filename: str = "", child_id: int | None = None
    ) -> tuple[dict[str, Any], bool]:
        """上传：sha256 命中复用；否则剥离 GPS、生成缩略图、落盘并入库。"""
        del filename  # 扩展名由 Pillow 识别的实际格式决定，避免伪造后缀
        digest = sha256_stream(io.BytesIO(data))
        if child_id is not None and self.children.get(child_id) is None:
            raise ApiError(CODE_NOT_FOUND, f"儿童档案不存在：child_id={child_id}")

        with write_transaction(self.conn):
            existing = self.repo.find_by_sha256(digest)
            if existing is not None:
                return photo_to_dto(self.conn, existing), True

            try:
                processed = process_image(data)
            except Exception as exc:  # Pillow 无法识别格式时抛 UnidentifiedImageError
                if "cannot identify image file" in str(exc) or exc.__class__.__name__ == "UnidentifiedImageError":
                    raise ApiError(
                        CODE_VALIDATION,
                        "不支持的图片格式。目前支持 JPG / PNG / WebP / GIF / BMP；"
                        "iPhone 拍的 HEIC 照片请先在相册里导出为 JPG 再上传。",
                    ) from exc
                raise
            taken = datetime.strptime(processed.taken_at[:19], DATETIME_FORMAT)
            name = f"{taken.strftime('%Y%m%d_%H%M%S')}_{digest[:8]}{processed.ext}"
            subdir = taken.strftime("%Y/%m")
            rel_original = f"originals/{subdir}/{name}"
            rel_thumb = f"thumbs/{subdir}/{name}.webp"
            original_path = PHOTOS_DIR / rel_original
            thumb_path = PHOTOS_DIR / rel_thumb
            try:
                original_path.parent.mkdir(parents=True, exist_ok=True)
                thumb_path.parent.mkdir(parents=True, exist_ok=True)
                original_path.write_bytes(processed.original_bytes)
                thumb_path.write_bytes(processed.thumb_bytes)
                row = self.repo.create(
                    {
                        "child_id": child_id,
                        "file_path": rel_original,
                        "thumb_path": rel_thumb,
                        "taken_at": processed.taken_at,
                        "sha256": digest,
                        "gps_stripped": 1 if processed.gps_stripped else 0,
                    }
                )
            except Exception:
                # 落盘成功但入库失败时回滚文件，避免孤儿文件
                original_path.unlink(missing_ok=True)
                thumb_path.unlink(missing_ok=True)
                raise

        return photo_to_dto(self.conn, row), False

    def list(
        self,
        child_id: int | None = None,
        date_from: str | None = None,
        date_to: str | None = None,
        include_deleted: bool = False,
    ) -> list[dict[str, Any]]:
        """按孩子/时间列出未删除照片（或回收站）。"""
        rows = self.repo.list(child_id, date_from, date_to, include_deleted)
        return [photo_to_dto(self.conn, row) for row in rows]

    def trash_list(self) -> list[dict[str, Any]]:
        """回收站列表。"""
        return [photo_to_dto(self.conn, row) for row in self.repo.trash_list()]

    def get(self, photo_id: int, include_deleted: bool = False) -> dict[str, Any]:
        """照片详情（含反向关联）。"""
        row = self.repo.get(photo_id, include_deleted=include_deleted)
        if row is None:
            raise ApiError(CODE_NOT_FOUND, f"照片不存在：id={photo_id}")
        return photo_to_dto(self.conn, row, include_links=True)

    def original_file(self, photo_id: int) -> tuple[Path, str]:
        """返回原图绝对路径与文件名；仅详情/下载端点显式调用。"""
        row = self.repo.get(photo_id, include_deleted=True)
        if row is None:
            raise ApiError(CODE_NOT_FOUND, f"照片不存在：id={photo_id}")
        relative = str(row["file_path"])
        if row.get("deleted_at"):
            relative = f"recycle/{relative}"
        path = PHOTOS_DIR / relative
        if not path.exists():
            raise ApiError(CODE_NOT_FOUND, "原图文件不存在")
        return path, path.name

    def update_child(
        self, photo_id: int, child_id: int | None
    ) -> dict[str, Any]:
        """修改归属（child_id=None 表示改为未归属合影）。"""
        row = self.repo.get(photo_id, include_deleted=True)
        if row is None:
            raise ApiError(CODE_NOT_FOUND, f"照片不存在：id={photo_id}")
        if child_id is not None and self.children.get(child_id) is None:
            raise ApiError(CODE_NOT_FOUND, f"儿童档案不存在：child_id={child_id}")
        with write_transaction(self.conn):
            updated = self.repo.update(photo_id, {"child_id": child_id})
        return photo_to_dto(self.conn, updated)  # type: ignore[arg-type]

    def soft_delete(self, photo_id: int) -> dict[str, bool]:
        """软删除：置 deleted_at 并把原图/缩略图移入 recycle/（不立即删物理文件）。"""
        row = self.repo.get(photo_id)
        if row is None:
            raise ApiError(CODE_NOT_FOUND, f"照片不存在：id={photo_id}")
        with write_transaction(self.conn):
            changed = self.repo.soft_delete(photo_id, now_datetime_str())
            if changed:
                self._move_to_recycle(str(row["file_path"]))
                self._move_to_recycle(str(row["thumb_path"]))
        return {"deleted": True}

    def restore(self, photo_id: int) -> dict[str, Any]:
        """从回收站恢复：反向搬移文件并清空 deleted_at。"""
        row = self.repo.get(photo_id, include_deleted=True)
        if row is None:
            raise ApiError(CODE_NOT_FOUND, f"照片不存在：id={photo_id}")
        with write_transaction(self.conn):
            self.repo.restore(photo_id)
            self._restore_from_recycle(str(row["file_path"]))
            self._restore_from_recycle(str(row["thumb_path"]))
        return self.get(photo_id)

    def purge_all_gps(self) -> dict[str, int]:
        """全库原图清除 GPS（维护动作，R-15）；返回实际改写文件数。"""
        processed = 0
        candidates = [ORIGINALS_DIR, RECYCLE_DIR]
        for root in candidates:
            if not root.exists():
                continue
            for path in root.rglob("*"):
                if path.is_file() and "originals" in path.parts:
                    if strip_gps_in_file(path):
                        processed += 1
        return {"processed": processed}

    @staticmethod
    def _move_to_recycle(relative: str) -> None:
        """把 photos 下的相对路径文件移入 recycle/，保留原相对结构。"""
        source = PHOTOS_DIR / relative
        target = RECYCLE_DIR / relative
        if source.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(source), str(target))

    @staticmethod
    def _restore_from_recycle(relative: str) -> None:
        """把 recycle/ 下的文件移回 photos/ 原位置。"""
        source = RECYCLE_DIR / relative
        target = PHOTOS_DIR / relative
        if source.exists():
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(source), str(target))
