"""照片上传/浏览/删除/回收站/维护端点（R-13~R-16）。"""

from __future__ import annotations

import mimetypes
import sqlite3

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse

from app.api.deps import get_db, verify_password
from app.api.errors import ok
from app.services.photos_service import PhotoService

router = APIRouter(
    prefix="/api/photos",
    tags=["照片相册"],
    dependencies=[Depends(verify_password)],
)


@router.post("/upload", response_model=None)
async def upload_photo(
    file: UploadFile = File(...),
    child_id: int | None = Form(default=None),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict | JSONResponse:
    """上传：sha256 命中复用（200），新文件 201。"""
    data = await file.read()
    photo, reused = PhotoService(conn).upload(data, file.filename or "", child_id)
    body = ok({"photo": photo, "reused": reused})
    return body if reused else JSONResponse(status_code=201, content=body)


@router.get("/trash")
def list_trash(conn: sqlite3.Connection = Depends(get_db)) -> dict:
    """回收站列表（须在 /{photo_id} 之前声明）。"""
    return ok(PhotoService(conn).trash_list())


@router.post("/purge-gps")
def purge_gps(conn: sqlite3.Connection = Depends(get_db)) -> dict:
    """一键清除所有原图 GPS（须在 /{photo_id} 之前声明）。"""
    return ok(PhotoService(conn).purge_all_gps())


@router.get("")
def list_photos(
    child_id: int | None = Query(default=None),
    date_from: str | None = Query(default=None, alias="from"),
    date_to: str | None = Query(default=None, alias="to"),
    include_deleted: bool = Query(default=False),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """按孩子/时间列出照片；列表只返回缩略图 URL。"""
    return ok(
        PhotoService(conn).list(child_id, date_from, date_to, include_deleted)
    )


@router.get("/{photo_id}")
def get_photo(
    photo_id: int, conn: sqlite3.Connection = Depends(get_db)
) -> dict:
    """照片详情（含反向关联）。"""
    return ok(PhotoService(conn).get(photo_id))


@router.get("/{photo_id}/original")
def download_original(
    photo_id: int, conn: sqlite3.Connection = Depends(get_db)
) -> FileResponse:
    """下载原图：仅详情/下载显式调用，列表绝不返回原图路径。"""
    path, name = PhotoService(conn).original_file(photo_id)
    media_type = mimetypes.guess_type(name)[0] or "application/octet-stream"
    return FileResponse(path=str(path), filename=name, media_type=media_type)


@router.put("/{photo_id}")
async def update_photo(
    photo_id: int,
    request: Request,
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """修改归属；同时兼容 JSON 与表单请求体（省略 child_id 表示改为未归属）。"""
    content_type = request.headers.get("content-type", "")
    raw: object = None
    try:
        if "multipart/" in content_type or "x-www-form-urlencoded" in content_type:
            form = await request.form()
            raw = form.get("child_id")
        else:
            body = await request.json()
            raw = body.get("child_id") if isinstance(body, dict) else None
    except Exception:
        raw = None
    child_id: int | None = None
    if raw not in (None, ""):
        child_id = int(raw)
    return ok(PhotoService(conn).update_child(photo_id, child_id))


@router.delete("/{photo_id}")
def delete_photo(
    photo_id: int, conn: sqlite3.Connection = Depends(get_db)
) -> dict:
    """软删除：文件移入 recycle/。"""
    return ok(PhotoService(conn).soft_delete(photo_id))


@router.post("/{photo_id}/restore")
def restore_photo(
    photo_id: int, conn: sqlite3.Connection = Depends(get_db)
) -> dict:
    """从回收站恢复。"""
    return ok(PhotoService(conn).restore(photo_id))
