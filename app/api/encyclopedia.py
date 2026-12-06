"""百科版本/搜索/内容/tips/导入/回滚端点（R-19~R-22）。"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import FileResponse

from app.api.deps import get_db, verify_password
from app.api.errors import ApiError, ok
from app.config import CURRENT_HTML, INCOMING_DIR
from app.core.constants import CODE_NOT_FOUND, CODE_VALIDATION
from app.services.encyclopedia_service import EncyclopediaService

router = APIRouter(
    prefix="/api/encyclopedia",
    tags=["育儿百科"],
    dependencies=[Depends(verify_password)],
)


@router.get("/chapters")
def chapters(conn: sqlite3.Connection = Depends(get_db)) -> dict:
    """当前百科的章节列表：锚点 + 标题，供左侧导航用。"""
    return ok(EncyclopediaService(conn).chapters())


@router.get("/version")
def version(conn: sqlite3.Connection = Depends(get_db)) -> dict:
    """当前版本（尚未导入时返回空版本对象）。"""
    current = EncyclopediaService(conn).current_version()
    return ok(
        current
        or {
            "version": "",
            "source_url": None,
            "imported_at": None,
            "sha256": None,
            "chapter_count": 0,
            "is_current": False,
        }
    )


@router.get("/search")
def search(
    q: str = Query(..., min_length=1),
    limit: int = Query(default=20, ge=1, le=100),
    conn: sqlite3.Connection = Depends(get_db),
) -> dict:
    """FTS5 全文检索（中文子串命中）。"""
    return ok(EncyclopediaService(conn).search(q, limit))


@router.get("/content")
def content() -> FileResponse:
    """返回当前版本自包含 HTML；也可直接走静态挂载 /encyclopedia/current.html。"""
    if not CURRENT_HTML.exists():
        raise ApiError(CODE_NOT_FOUND, "百科尚未导入，请先在设置页导入 HTML")
    return FileResponse(str(CURRENT_HTML), media_type="text/html")


@router.get("/tips")
def tips() -> dict:
    """策展提示文本（与正文解耦）。"""
    return ok(EncyclopediaService.tips())


@router.post("/import")
async def import_html(
    request: Request, conn: sqlite3.Connection = Depends(get_db)
) -> dict:
    """导入：接受 ``{html_path}``（incoming/ 下文件名）或 multipart file。"""
    content_type = request.headers.get("content-type", "")
    html_path: str
    source_url: str | None = None
    allow_outside = False
    if "multipart/" in content_type:
        form = await request.form()
        upload = form.get("file")
        if upload is None or not hasattr(upload, "read"):
            raise ApiError(CODE_VALIDATION, "multipart 请求缺少 file 字段")
        filename = Path(str(getattr(upload, "filename", "") or "incoming.html")).name
        target = INCOMING_DIR / filename
        target.write_bytes(await upload.read())
        html_path = str(target)
        allow_outside = True  # 这是本接口自己写进 incoming 的文件
        raw_source = form.get("source_url")
        source_url = str(raw_source) if raw_source else None
    else:
        try:
            body = await request.json()
        except Exception as exc:
            raise ApiError(CODE_VALIDATION, "请求体须为 JSON 或 multipart") from exc
        if not isinstance(body, dict) or not body.get("html_path"):
            raise ApiError(CODE_VALIDATION, "缺少 html_path")
        html_path = str(body["html_path"])
        source_url = str(body["source_url"]) if body.get("source_url") else None

    return ok(EncyclopediaService(conn).import_html(html_path, source_url, allow_outside))


@router.post("/rollback")
def rollback(conn: sqlite3.Connection = Depends(get_db)) -> dict:
    """指针回退上一版本。"""
    return ok(EncyclopediaService(conn).rollback())
