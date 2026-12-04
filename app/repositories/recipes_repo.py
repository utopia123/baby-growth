"""recipes + recipe_ingredients 查询（月龄筛选与食材，DESIGN §7.3）。"""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from app.repositories.base import BaseRepo


class RecipesRepo(BaseRepo):
    """食谱 Repository（recipes 为全局数据，不按 child_id 隔离）。"""

    TABLE = "recipes"
    INGREDIENT_TABLE = "recipe_ingredients"

    def list_recipes(
        self,
        child_age_months: float | None = None,
        min_age: int | None = None,
        max_age: int | None = None,
        ingredient: str | None = None,
    ) -> list[dict[str, Any]]:
        """按当前月龄/月龄区间/食材筛选，返回食谱列表。"""
        where: list[str] = []
        params: list[Any] = []
        if child_age_months is not None:
            where.append("min_age_months <= ? AND max_age_months >= ?")
            params.extend([child_age_months, child_age_months])
        if min_age is not None:
            where.append("max_age_months >= ?")
            params.append(min_age)
        if max_age is not None:
            where.append("min_age_months <= ?")
            params.append(max_age)
        if ingredient:
            where.append(
                "EXISTS (SELECT 1 FROM recipe_ingredients ri "
                "WHERE ri.recipe_id = recipes.id AND ri.name LIKE ?)"
            )
            params.append(f"%{ingredient}%")
        clause = " WHERE " + " AND ".join(where) if where else ""
        rows = self.conn.execute(
            f"SELECT * FROM {self.TABLE}{clause} "
            "ORDER BY min_age_months ASC, id ASC",
            tuple(params),
        ).fetchall()
        return [dict(row) for row in rows]

    def get(self, recipe_id: int) -> dict[str, Any] | None:
        """按主键读取。"""
        return self.find_by(self.TABLE, recipe_id)

    def create(self, data: Mapping[str, Any]) -> dict[str, Any]:
        """插入并返回整行。"""
        row_id = self.insert(self.TABLE, data)
        return self.get(row_id)  # type: ignore[return-value]

    def update(self, recipe_id: int, data: Mapping[str, Any]) -> dict[str, Any] | None:
        """局部更新并刷新 updated_at。"""
        items = {key: value for key, value in data.items() if key != "updated_at"}
        prefix = ", ".join(f"{key} = ?" for key in items) + ", " if items else ""
        values: list[Any] = list(items.values())
        self.conn.execute(
            f"UPDATE {self.TABLE} SET {prefix}"
            "updated_at = strftime('%Y-%m-%d %H:%M:%S','now') WHERE id = ?",
            (*values, recipe_id),
        )
        return self.get(recipe_id)

    def delete(self, recipe_id: int) -> int:
        """删除食谱（食材经 FK 级联删除）。"""
        return super().delete(self.TABLE, recipe_id)

    def ingredients(self, recipe_id: int) -> list[dict[str, Any]]:
        """按 sort_order 返回食材。"""
        rows = self.conn.execute(
            f"SELECT * FROM {self.INGREDIENT_TABLE} WHERE recipe_id = ? "
            "ORDER BY sort_order ASC, id ASC",
            (recipe_id,),
        ).fetchall()
        return [dict(row) for row in rows]

    def replace_ingredients(
        self, recipe_id: int, ingredients: Sequence[Mapping[str, Any]]
    ) -> None:
        """全量替换食材列表。"""
        self.conn.execute(
            f"DELETE FROM {self.INGREDIENT_TABLE} WHERE recipe_id = ?", (recipe_id,)
        )
        for index, item in enumerate(ingredients):
            self.conn.execute(
                "INSERT INTO recipe_ingredients"
                "(recipe_id, name, quantity, allergen_flag, sort_order) "
                "VALUES (?, ?, ?, ?, ?)",
                (
                    recipe_id,
                    str(item.get("name", "")).strip(),
                    item.get("quantity"),
                    1 if item.get("allergen_flag") else 0,
                    int(item.get("sort_order", index)),
                ),
            )
