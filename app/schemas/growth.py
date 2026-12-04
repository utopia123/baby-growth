"""生长记录、曲线点与 WHO 参考带模型。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class GrowthRecordBase(BaseModel):
    """生长记录核心字段。"""

    child_id: int = Field(ge=1)
    measured_at: str = Field(description="测量日期 YYYY-MM-DD")
    weight_kg: float | None = Field(default=None, gt=0)
    length_cm: float | None = Field(default=None, gt=0)
    head_circumference_cm: float | None = Field(default=None, gt=0)
    notes: str | None = None


class GrowthRecordCreate(GrowthRecordBase):
    """新建记录入参。"""


class GrowthRecordUpdate(BaseModel):
    """编辑记录入参（child_id 不可改）。"""

    measured_at: str | None = None
    weight_kg: float | None = Field(default=None, gt=0)
    length_cm: float | None = Field(default=None, gt=0)
    head_circumference_cm: float | None = Field(default=None, gt=0)
    notes: str | None = None


class GrowthRecordOut(GrowthRecordBase):
    """记录出参：附带实际月龄与矫正月龄。"""

    id: int
    age_months: float = 0.0
    corrected_age_months: float = 0.0
    created_at: str | None = None
    updated_at: str | None = None


class CurvePoint(BaseModel):
    """曲线实测点：X 轴为矫正月龄。"""

    measured_at: str
    age_months_corrected: float
    value: float


class ReferencePoint(BaseModel):
    """WHO 参考带单点。"""

    age_months: int
    p3: float
    p50: float
    p97: float


class CurveData(BaseModel):
    """曲线接口出参。"""

    points: list[CurvePoint]
    reference: list[ReferencePoint]
    sex: str
    cutoff_months: int = 24
