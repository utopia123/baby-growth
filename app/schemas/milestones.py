"""大事记入参/出参模型。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class MilestoneBase(BaseModel):
    """大事记核心字段。"""

    child_id: int = Field(ge=1)
    title: str = Field(min_length=1, max_length=120)
    category: str = "成长"
    occurred_at: str = Field(description="发生日期 YYYY-MM-DD")
    description: str | None = Field(default=None, description="富文本 HTML，前端渲染须 sanitize")
    photo_ids: list[int] = Field(default_factory=list)
    cover_photo_id: int | None = None


class MilestoneCreate(MilestoneBase):
    """新建大事记（原子绑照片，R-12）。"""


class MilestoneUpdate(BaseModel):
    """编辑大事记（可部分更新，photo_ids 给出时全量替换关联）。"""

    title: str | None = None
    category: str | None = None
    occurred_at: str | None = None
    description: str | None = None
    photo_ids: list[int] | None = None
    cover_photo_id: int | None = None


class MilestoneOut(MilestoneBase):
    """大事记出参：含封面与关联照片 id。"""

    id: int
    cover_photo_id: int | None = None
    photo_ids: list[int] = Field(default_factory=list)
    photos: list[dict] = Field(default_factory=list)
    created_at: str | None = None
    updated_at: str | None = None
