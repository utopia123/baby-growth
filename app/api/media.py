"""受口令保护的媒体端点（照片 / 百科正文）。

不使用 StaticFiles 直接挂载的原因：``/media`` 一旦是公开静态目录，口令就形同虚设，
任何人拿到 URL 都能绕开 API 看照片。这里统一走鉴权，并严格限制路径，
不允许 ``..`` 跳出允许目录。

``<img src>`` 无法自定义请求头，所以除了 ``X-App-Password``，还接受
浏览器自动携带的 ``app_pw`` cookie（前端保存口令时同步写入）与一次性查询参数。
"""

from __future__ import annotations

import mimetypes
from pathlib import Path
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Header, Query, Request
from fastapi.responses import FileResponse

from app.api.errors import ApiError
from app.config import APP_PASSWORD, ENCYCLOPEDIA_DIR, PHOTOS_DIR
from app.core.constants import CODE_NOT_FOUND, CODE_UNAUTHORIZED

router = APIRouter(tags=["媒体"])

COOKIE_NAME = "app_pw"


async def verify_media_access(
    request: Request,
    x_app_password: str | None = Header(default=None, alias="X-App-Password"),
    _pw: str | None = Query(default=None, alias="pw"),
) -> None:
    """口令为空时放行（内网直连场景）；设了口令则任一途径匹配即可。"""
    if not APP_PASSWORD:
        return
    cookie = request.cookies.get(COOKIE_NAME)
    provided = {
        x_app_password,
        _pw,
        cookie,
        unquote(cookie) if cookie else None,
    }
    if APP_PASSWORD not in provided:
        raise ApiError(CODE_UNAUTHORIZED, "未授权：口令错误或缺失")


def _resolve(root: Path, relative: str) -> Path:
    """把 URL 路径解析成磁盘路径，越界或不存在都按 404 处理。"""
    candidate = (root / relative).resolve()
    try:
        candidate.relative_to(root.resolve())
    except ValueError as exc:
        raise ApiError(CODE_NOT_FOUND, "资源不存在") from exc
    if not candidate.is_file():
        raise ApiError(CODE_NOT_FOUND, "资源不存在")
    return candidate


def _file_response(file_path: Path) -> FileResponse:
    media_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
    return FileResponse(
        file_path,
        media_type=media_type,
        headers={"Cache-Control": "private, max-age=86400"},
    )


@router.get("/media/{path:path}", response_model=None)
def get_photo_media(
    path: str,
    _guard: None = Depends(verify_media_access),
) -> FileResponse:
    """照片原图 / 缩略图 / 回收站文件。"""
    return _file_response(_resolve(PHOTOS_DIR, path))


@router.get("/encyclopedia/{path:path}", response_model=None)
def get_encyclopedia_media(
    path: str,
    _guard: None = Depends(verify_media_access),
) -> FileResponse:
    """百科正文与历史版本 HTML。"""
    return _file_response(_resolve(ENCYCLOPEDIA_DIR, path))
