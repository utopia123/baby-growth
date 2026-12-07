"""R-17 食谱 CRUD 与食材、R-18 月龄筛选与 ch05 深链提示。"""

from __future__ import annotations

from tests.conftest import create_child


def _recipe_payload(title="南瓜米糊", min_age=6, max_age=8, ingredient="南瓜", allergen=False):
    return {
        "title": title,
        "min_age_months": min_age,
        "max_age_months": max_age,
        "steps": ["南瓜蒸熟", "碾碎拌米糊"],
        "ingredients": [
            {"name": ingredient, "quantity": "50g", "allergen_flag": allergen},
            {"name": "大米", "quantity": "20g"},
        ],
        "notes": "低敏起步",
    }


def test_recipe_crud_happy_path(client):
    created = client.post("/api/recipes", json=_recipe_payload())
    assert created.status_code == 201
    recipe = created.json()["data"]
    assert recipe["title"] == "南瓜米糊"
    assert recipe["steps"] == ["南瓜蒸熟", "碾碎拌米糊"]
    assert len(recipe["ingredients"]) == 2
    assert recipe["ingredients"][0]["name"] == "南瓜"

    got = client.get(f"/api/recipes/{recipe['id']}").json()["data"]
    assert got["recipe"]["notes"] == "低敏起步"

    updated = client.put(
        f"/api/recipes/{recipe['id']}",
        json={"title": "南瓜小米糊", "ingredients": [{"name": "小米", "quantity": "30g"}]},
    )
    assert updated.status_code == 200
    data = updated.json()["data"]
    assert data["title"] == "南瓜小米糊"
    assert len(data["ingredients"]) == 1
    # DB 以 0/1 存储，接口原样返回；按布尔语义判断
    assert not data["ingredients"][0]["allergen_flag"]

    assert client.delete(f"/api/recipes/{recipe['id']}").status_code == 200
    assert client.get(f"/api/recipes/{recipe['id']}").status_code == 404


def test_recipe_age_and_ingredient_filters(client):
    """R-18：按 min_age/max_age 区间与食材名筛选。"""
    client.post("/api/recipes", json=_recipe_payload("6-8月南瓜米糊", 6, 8, "南瓜"))
    client.post("/api/recipes", json=_recipe_payload("9-12月菠菜泥", 9, 12, "菠菜", True))
    client.post("/api/recipes", json=_recipe_payload("4-6月苹果泥", 4, 6, "苹果"))

    at_7 = client.get("/api/recipes?min_age=7&max_age=7").json()["data"]
    assert [r["title"] for r in at_7] == ["6-8月南瓜米糊"]

    at_10 = client.get("/api/recipes?min_age=10&max_age=10").json()["data"]
    assert [r["title"] for r in at_10] == ["9-12月菠菜泥"]

    by_ingredient = client.get("/api/recipes?ingredient=菠菜").json()["data"]
    assert [r["title"] for r in by_ingredient] == ["9-12月菠菜泥"]
    assert bool(by_ingredient[0]["ingredients"][0]["allergen_flag"]) is True

    # child_id 仅用于算当前月龄，不隔离食谱：两个孩子看到的食谱集合一致
    a = create_child(client, name="A", birth_date="2025-04-01")
    b = create_child(client, name="B", birth_date="2024-04-01")
    ids_a = {r["id"] for r in client.get(f"/api/recipes?child_id={a['id']}").json()["data"]}
    ids_b = {r["id"] for r in client.get(f"/api/recipes?child_id={b['id']}").json()["data"]}
    assert ids_a == ids_b


def test_recipe_detail_returns_ch05_tips(client):
    """R-18/R-22：详情顶部提示含固定文案与 current.html#ch05 深链锚点。"""
    recipe_id = client.post("/api/recipes", json=_recipe_payload()).json()["data"]["id"]
    response = client.get(f"/api/recipes/{recipe_id}")
    assert response.status_code == 200
    detail = response.json()["data"]
    tips = detail["tips"]["recipe"]
    assert tips["anchor"] == "ch05"
    assert "满 6 月龄" in tips["text"]
    assert "富铁起步" in tips["text"]
    assert "单一引入观察 3~5 天" in tips["text"]

    all_tips = client.get("/api/encyclopedia/tips").json()["data"]
    assert all_tips["growth"]["anchor"] == "ch_growth"
    assert all_tips["milestone"]["anchor"] == "ch_milestone"


def test_invalid_recipe_payload(client):
    """异常路径：月龄区间倒置 / 空标题 → 40001。"""
    bad_range = client.post(
        "/api/recipes", json=_recipe_payload("坏区间", min_age=10, max_age=6)
    )
    assert bad_range.status_code == 400
    assert bad_range.json()["code"] == 40001

    empty_title = client.post("/api/recipes", json=_recipe_payload("   "))
    assert empty_title.status_code == 400
    assert empty_title.json()["code"] == 40001

    missing = client.get("/api/recipes/99999")
    assert missing.status_code == 404
    assert missing.json()["code"] == 40401


def test_recipe_export_and_import_roundtrip(client):
    """导出再导入：skip 模式不重复，overwrite 模式覆盖同名。"""
    payload = {
        "title": "南瓜米糊",
        "min_age_months": 6,
        "max_age_months": 9,
        "steps": ["南瓜蒸熟压泥", "拌入米糊"],
        "notes": "先试 3 天再加量",
        "ingredients": [{"name": "南瓜", "quantity": "50g", "allergen_flag": 0}],
    }
    assert client.post("/api/recipes", json=payload).status_code == 201

    exported = client.get("/api/recipes/export").json()["data"]
    assert exported["format"] == "baby-growth/recipes"
    assert exported["count"] >= 1
    target = next(item for item in exported["recipes"] if item["title"] == "南瓜米糊")
    assert target["ingredients"][0]["name"] == "南瓜"
    assert target["steps"] == ["南瓜蒸熟压泥", "拌入米糊"]

    skipped = client.post("/api/recipes/import?mode=skip", json=exported).json()["data"]
    assert skipped["skipped"] >= 1
    assert skipped["created"] == 0

    exported["recipes"] = [dict(target, notes="改过的备注")]
    overwritten = client.post("/api/recipes/import?mode=overwrite", json=exported).json()["data"]
    assert overwritten["updated"] >= 1

    listed = client.get("/api/recipes").json()["data"]
    match = next(item for item in listed if item["title"] == "南瓜米糊")
    assert match["notes"] == "改过的备注"


def test_starter_recipe_pack_imports_cleanly(client):
    """随仓库分发的食谱包必须能原样导入：结构、月龄区间、过敏原标记都对。"""
    import json
    from pathlib import Path

    pack = Path(__file__).resolve().parent.parent / "seeds" / "recipes" / "starter-6-36m.json"
    payload = json.loads(pack.read_text(encoding="utf-8"))

    assert payload["format"] == "baby-growth/recipes"
    assert len(payload["recipes"]) >= 40

    for item in payload["recipes"]:
        assert item["min_age_months"] >= 6, item["title"]
        assert item["max_age_months"] >= item["min_age_months"], item["title"]
        assert item["steps"], item["title"]
        assert item["ingredients"], item["title"]

    result = client.post("/api/recipes/import?mode=skip", json=payload).json()["data"]
    assert result["failed"] == []
    assert result["created"] == len(payload["recipes"])

    listed = client.get("/api/recipes").json()["data"]
    assert len(listed) >= 40
