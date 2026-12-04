"""百科版本、搜索命中与 tips 模型。"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel


class VersionOut(BaseModel):
    """版本信息（version.json 与 DB 一致）。"""

    version: str
    source_url: str | None = None
    imported_at: str | None = None
    sha256: str | None = None
    chapter_count: int = 0
    is_current: bool = True


class SearchHit(BaseModel):
    """FTS5 命中项。"""

    chapter: str
    anchor: str
    title: str
    snippet: str


class SearchResult(BaseModel):
    """搜索出参。"""

    hits: list[SearchHit] = []
    total: int = 0


class ImportResult(BaseModel):
    """导入结果：含冒烟验证结论。"""

    version: str
    chapter_count: int
    smoke_test: str
    reused: bool = False


class TipsPayload(BaseModel):
    """策展提示（tips.json 原文，键为 growth/recipe/milestone）。"""

    growth: dict[str, Any] = {}
    recipe: dict[str, Any] = {}
    milestone: dict[str, Any] = {}
