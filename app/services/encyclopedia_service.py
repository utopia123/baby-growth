"""百科版本读取、搜索、tips、导入与回滚编排（R-19~R-22）。"""

from __future__ import annotations

import shutil
import sqlite3
from typing import Any

from app.api.errors import ApiError
from app.config import CURRENT_HTML, VERSIONS_DIR
from app.core.constants import CODE_NOT_FOUND
from app.repositories.encyclopedia_repo import EncyclopediaRepo
from app.scripts.import_encyclopedia import (
    _version_payload,
    import_encyclopedia,
    list_chapters,
    write_version_json,
)
from app.db.connection import write_transaction
from app.services.recipes_service import load_tips


# 章节导航缓存：current.html 的 mtime -> 章节列表
_CHAPTER_CACHE: dict[str, tuple[float, list[dict[str, str]]]] = {}


class EncyclopediaService:
    """百科服务：正文只读，联动靠深链 + 提示卡。"""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.repo = EncyclopediaRepo(conn)

    @staticmethod
    def _public(row: dict[str, Any] | None) -> dict[str, Any] | None:
        """把 DB 行转为出参（is_current 转 bool）。"""
        if row is None:
            return None
        result = dict(row)
        result["is_current"] = bool(row.get("is_current"))
        return result

    def current_version(self) -> dict[str, Any] | None:
        """当前版本信息。"""
        return self._public(self.repo.current_version())

    def search(self, query: str, limit: int = 20) -> dict[str, Any]:
        """FTS5 搜索；命中项含 chapter/anchor/title/snippet。"""
        hits, total = self.repo.search(query, limit)
        return {"hits": hits, "total": total}

    @staticmethod
    def tips() -> dict[str, Any]:
        """策展提示（与百科正文解耦）。"""
        return load_tips()

    def import_html(
        self,
        html_path: str,
        source_url: str | None = None,
        allow_outside: bool = False,
    ) -> dict[str, Any]:
        """导入新版 HTML（幂等 + 冒烟验证）。

        ``allow_outside`` 只给「上传接口自己写到 incoming 后的绝对路径」用；
        网页传入的路径一律限制在 incoming/ 内。
        """
        return import_encyclopedia(
            self.conn, html_path, source_url, allow_outside=allow_outside
        )

    def chapters(self) -> list[dict[str, str]]:
        """当前百科的章节列表（锚点 + 中文标题），供左侧导航渲染。

        直接从 current.html 现算并按时长缓存：换一本书也不用改代码。
        """
        if not CURRENT_HTML.exists():
            return []
        stamp = CURRENT_HTML.stat().st_mtime
        cached = _CHAPTER_CACHE.get("value")
        if cached and cached[0] == stamp:
            return cached[1]
        document = CURRENT_HTML.read_text(encoding="utf-8", errors="replace")
        chapters = list_chapters(document)
        _CHAPTER_CACHE["value"] = (stamp, chapters)
        return chapters

    def rollback(self) -> dict[str, str]:
        """把 current.html 指针回退到上一版本并同步 DB 与 version.json。"""
        current = self.repo.current_version()
        previous = self.repo.previous_version()
        if previous is None:
            raise ApiError(CODE_NOT_FOUND, "没有可回滚的上一版本")
        if current is not None and current["version"] == previous["version"]:
            raise ApiError(CODE_NOT_FOUND, "已经是更早版本，无法继续回滚")

        with write_transaction(self.conn):
            self.repo.set_current(int(previous["id"]))

        source_file = VERSIONS_DIR / previous["version"] / previous["file_name"]
        if source_file.exists():
            shutil.copyfile(source_file, CURRENT_HTML)
        write_version_json(
            _version_payload(
                previous["version"],
                previous["file_name"],
                previous["sha256"],
                previous.get("source_url"),
                int(previous["chapter_count"]),
                [],
                previous.get("imported_at") or "",
            )
        )
        return {"version": previous["version"]}
