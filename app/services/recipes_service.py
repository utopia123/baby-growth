"""食谱 CRUD + 月龄筛选 + 详情提示拼装（R-17/R-18）。"""

from __future__ import annotations

import json
import sqlite3
from datetime import date
from typing import Any, Mapping

from app.api.errors import ApiError
from app.config import TIPS_JSON_PATH
from app.core.constants import ANCHOR_RECIPE, CODE_NOT_FOUND, CODE_VALIDATION
from app.core.dates import actual_age_months, now_datetime_str
from app.repositories.children_repo import ChildrenRepo
from app.repositories.milestones_repo import MilestonesRepo
from app.repositories.recipes_repo import RecipesRepo

# tips.json 缺失时的兜底文本（与 seeds/encyclopedia/tips.json 保持一致）
_DEFAULT_TIPS: dict[str, Any] = {
    "growth": {
        "title": "生长曲线解读",
        "text": "WHO 百分位参考带用于观察生长趋势，第 3～97 百分位之间通常属常见范围；早产儿请按矫正月龄对照。",
        "anchor": "ch_growth",
    },
    "recipe": {
        "title": "辅食添加原则",
        "text": "满 6 月龄、富铁起步、单一引入观察 3~5 天",
        "anchor": ANCHOR_RECIPE,
    },
    "milestone": {
        "title": "里程碑参考",
        "text": "里程碑时间有个体差异，略有早晚不必焦虑；持续倒退或消失请咨询医生。",
        "anchor": "ch_milestone",
    },
}


def load_tips() -> dict[str, Any]:
    """读取策展提示；文件缺失或损坏时回退内置文案。"""
    try:
        if TIPS_JSON_PATH.exists():
            data = json.loads(TIPS_JSON_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data:
                return data
    except (OSError, ValueError):
        return _DEFAULT_TIPS
    return _DEFAULT_TIPS


class RecipeService:
    """食谱服务（recipes 为全局数据，不按 child_id 隔离）。"""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self.repo = RecipesRepo(conn)
        self.children = ChildrenRepo(conn)
        self.link_repo = MilestonesRepo(conn)

    def _enrich(self, row: dict[str, Any]) -> dict[str, Any]:
        """解析 steps_json 并装配食材。"""
        try:
            steps = json.loads(row.get("steps_json") or "[]")
        except ValueError:
            steps = []
        result = dict(row)
        result["steps"] = steps if isinstance(steps, list) else []
        # DDL 存 0/1，对外契约是 boolean（与 web/src/types 的 Ingredient 对齐）
        result["ingredients"] = [
            {**item, "allergen_flag": bool(item.get("allergen_flag"))}
            for item in self.repo.ingredients(int(row["id"]))
        ]
        return result

    def list(
        self,
        child_id: int | None = None,
        min_age: int | None = None,
        max_age: int | None = None,
        ingredient: str | None = None,
    ) -> list[dict[str, Any]]:
        """按当前月龄/月龄区间/食材筛选食谱。"""
        child_age: float | None = None
        if child_id is not None:
            child = self.children.get(child_id)
            if child is None:
                raise ApiError(CODE_NOT_FOUND, f"儿童档案不存在：child_id={child_id}")
            child_age = round(actual_age_months(child["birth_date"], date.today()), 2)
        rows = self.repo.list_recipes(child_age, min_age, max_age, ingredient)
        return [self._enrich(row) for row in rows]

    def get(self, recipe_id: int) -> dict[str, Any]:
        """读取食谱详情本体。"""
        row = self.repo.get(recipe_id)
        if row is None:
            raise ApiError(CODE_NOT_FOUND, f"食谱不存在：id={recipe_id}")
        return self._enrich(row)

    def detail(self, recipe_id: int) -> dict[str, Any]:
        """详情 + ch05 辅食原则提示（R-18）。"""
        return {"recipe": self.get(recipe_id), "tips": load_tips()}

    def create(self, dto: Mapping[str, Any]) -> dict[str, Any]:
        """新建食谱（含食材，原子写入）。"""
        title = str(dto.get("title", "")).strip()
        if not title:
            raise ApiError(CODE_VALIDATION, "标题不能为空")
        min_age = int(dto.get("min_age_months", 0))
        max_age = int(dto.get("max_age_months", 0))
        if min_age < 0 or max_age < min_age:
            raise ApiError(CODE_VALIDATION, "适用月龄区间不合法")
        ingredients = dto.get("ingredients") or []
        with self.repo.transaction():
            row = self.repo.create(
                {
                    "title": title,
                    "min_age_months": min_age,
                    "max_age_months": max_age,
                    "steps_json": json.dumps(list(dto.get("steps") or []), ensure_ascii=False),
                    "cover_photo_id": dto.get("cover_photo_id"),
                    "notes": dto.get("notes"),
                }
            )
            self.repo.replace_ingredients(row["id"], ingredients)
        return self.get(row["id"])

    def update(self, recipe_id: int, dto: Mapping[str, Any]) -> dict[str, Any]:
        """局部更新；ingredients/steps 给出时全量替换。"""
        if self.repo.get(recipe_id) is None:
            raise ApiError(CODE_NOT_FOUND, f"食谱不存在：id={recipe_id}")
        data: dict[str, Any] = {}
        if "title" in dto and dto["title"] is not None:
            title = str(dto["title"]).strip()
            if not title:
                raise ApiError(CODE_VALIDATION, "标题不能为空")
            data["title"] = title
        if "min_age_months" in dto and dto["min_age_months"] is not None:
            data["min_age_months"] = int(dto["min_age_months"])
        if "max_age_months" in dto and dto["max_age_months"] is not None:
            data["max_age_months"] = int(dto["max_age_months"])
        min_age = data.get("min_age_months")
        max_age = data.get("max_age_months")
        if (min_age is not None and min_age < 0) or (
            min_age is not None and max_age is not None and max_age < min_age
        ):
            raise ApiError(CODE_VALIDATION, "适用月龄区间不合法")
        if "steps" in dto and dto["steps"] is not None:
            data["steps_json"] = json.dumps(list(dto["steps"]), ensure_ascii=False)
        if "cover_photo_id" in dto:
            data["cover_photo_id"] = dto["cover_photo_id"]
        if "notes" in dto:
            data["notes"] = dto["notes"]
        ingredients = dto.get("ingredients")
        with self.repo.transaction():
            if data:
                self.repo.update(recipe_id, data)
            if ingredients is not None:
                self.repo.replace_ingredients(recipe_id, ingredients)
        return self.get(recipe_id)

    def export_all(self) -> dict[str, Any]:
        """导出全部食谱（含食材），可直接手改后再导入。"""
        recipes: list[dict[str, Any]] = []
        for summary in self.list(None, None, None, None):
            detail = self.get(int(summary["id"]))
            recipes.append(
                {
                    "title": detail.get("title"),
                    "min_age_months": detail.get("min_age_months"),
                    "max_age_months": detail.get("max_age_months"),
                    "steps": detail.get("steps") or [],
                    "notes": detail.get("notes"),
                    "ingredients": [
                        {
                            "name": item.get("name"),
                            "quantity": item.get("quantity"),
                            "allergen_flag": int(item.get("allergen_flag") or 0),
                        }
                        for item in (detail.get("ingredients") or [])
                    ],
                }
            )
        return {
            "format": "baby-growth/recipes",
            "version": 1,
            "exported_at": now_datetime_str(),
            "count": len(recipes),
            "recipes": recipes,
        }

    def import_payload(self, payload: Mapping[str, Any], mode: str = "skip") -> dict[str, Any]:
        """导入食谱。mode=skip 跳过同名；mode=overwrite 覆盖同名。"""
        if mode not in {"skip", "overwrite"}:
            raise ApiError(CODE_VALIDATION, "mode 只能是 skip 或 overwrite")
        items = payload.get("recipes")
        if not isinstance(items, list):
            raise ApiError(CODE_VALIDATION, "文件格式不对：缺少 recipes 数组")

        existing_by_title = {
            str(row["title"]).strip(): int(row["id"])
            for row in self.list(None, None, None, None)
        }
        created = updated = skipped = 0
        failed: list[str] = []
        for item in items:
            if not isinstance(item, Mapping):
                failed.append("存在不是对象的条目")
                continue
            title = str(item.get("title") or "").strip()
            if not title:
                failed.append("有条目缺少标题")
                continue
            dto = {
                "title": title,
                "min_age_months": int(item.get("min_age_months") or 0),
                "max_age_months": int(item.get("max_age_months") or 0),
                "steps": item.get("steps") or [],
                "notes": item.get("notes"),
                "ingredients": item.get("ingredients") or [],
            }
            target = existing_by_title.get(title)
            try:
                if target is None:
                    created_row = self.create(dto)
                    existing_by_title[title] = int(created_row["id"])
                    created += 1
                elif mode == "overwrite":
                    self.update(target, dto)
                    updated += 1
                else:
                    skipped += 1
            except ApiError as exc:
                failed.append(f"{title}：{exc.message}")
        return {
            "created": created,
            "updated": updated,
            "skipped": skipped,
            "failed": failed,
            "total": len(items),
        }

    def delete(self, recipe_id: int) -> dict[str, bool]:
        """删除食谱及关联，不删除物理照片。"""
        if self.repo.get(recipe_id) is None:
            raise ApiError(CODE_NOT_FOUND, f"食谱不存在：id={recipe_id}")
        with self.repo.transaction():
            self.link_repo.delete_links("recipe", recipe_id)
            self.repo.delete(recipe_id)
        return {"deleted": True}
