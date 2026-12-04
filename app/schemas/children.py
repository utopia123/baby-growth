"""儿童档案入参/出参模型。"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ChildBase(BaseModel):
    """档案核心字段（与 DDL 一致）。"""

    name: str = Field(min_length=1, max_length=60)
    birth_date: str = Field(description="出生日期 YYYY-MM-DD")
    sex: Literal["M", "F"]
    is_preterm: bool = False
    gestational_weeks: int | None = Field(default=None, ge=20, le=45)
    due_date: str | None = Field(default=None, description="预产期 YYYY-MM-DD")


class ChildCreate(ChildBase):
    """新建档案入参。"""


class ChildUpdate(BaseModel):
    """编辑档案入参（全部字段可选）。"""

    name: str | None = None
    birth_date: str | None = None
    sex: Literal["M", "F"] | None = None
    is_preterm: bool | None = None
    gestational_weeks: int | None = Field(default=None, ge=20, le=45)
    due_date: str | None = None


class ChildOut(ChildBase):
    """档案出参：附带读时计算的派生月龄。"""

    id: int
    age_months: float = 0.0
    corrected_age_months: float = 0.0
    created_at: str | None = None
    updated_at: str | None = None
