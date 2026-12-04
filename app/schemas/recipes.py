"""食谱与食材入参/出参模型。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class IngredientIn(BaseModel):
    """食材入参。"""

    name: str = Field(min_length=1, max_length=80)
    quantity: str | None = None
    allergen_flag: bool = False


class IngredientOut(BaseModel):
    """食材出参。"""

    id: int
    name: str
    quantity: str | None = None
    allergen_flag: bool = False
    sort_order: int = 0


class RecipeBase(BaseModel):
    """食谱核心字段。"""

    title: str = Field(min_length=1, max_length=120)
    min_age_months: int = Field(ge=0)
    max_age_months: int = Field(ge=0)
    steps: list[str] = Field(default_factory=list)
    ingredients: list[IngredientIn] = Field(default_factory=list)
    cover_photo_id: int | None = None
    notes: str | None = None


class RecipeCreate(RecipeBase):
    """新建食谱入参。"""


class RecipeUpdate(BaseModel):
    """编辑食谱入参（可部分更新；ingredients 给出时全量替换）。"""

    title: str | None = None
    min_age_months: int | None = Field(default=None, ge=0)
    max_age_months: int | None = Field(default=None, ge=0)
    steps: list[str] | None = None
    ingredients: list[IngredientIn] | None = None
    cover_photo_id: int | None = None
    notes: str | None = None


class RecipeOut(BaseModel):
    """食谱出参。"""

    id: int
    title: str
    min_age_months: int
    max_age_months: int
    steps: list[str] = Field(default_factory=list)
    ingredients: list[IngredientOut] = Field(default_factory=list)
    cover_photo_id: int | None = None
    notes: str | None = None
    created_at: str | None = None
    updated_at: str | None = None


class RecipeDetail(BaseModel):
    """详情出参：食谱 + 策展提示（含 ch05 深链）。"""

    recipe: RecipeOut
    tips: dict
