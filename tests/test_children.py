"""R-06 儿童档案 CRUD、R-07 矫正月龄公式、R-05 多孩数据隔离。"""

from __future__ import annotations

import pytest

from app.core.constants import (
    CORRECTED_AGE_CUTOFF_MONTHS,
    DAYS_PER_MONTH,
    FULL_TERM_WEEKS,
    WEEKS_PER_MONTH,
)
from app.core.dates import actual_age_months, corrected_age_months

from tests.conftest import create_child


# ---------- 矫正月龄：纯函数单元测试 ----------


def test_corrected_age_preterm_32_weeks():
    """32 周早产儿样例：矫正月龄 = 实际月龄 − (40−32)/4.345。"""
    birth = "2026-01-01"
    at = "2026-04-01"  # 90 天
    actual = actual_age_months(birth, at)
    expected = actual - (FULL_TERM_WEEKS - 32) / WEEKS_PER_MONTH

    assert actual == pytest.approx(90 / DAYS_PER_MONTH, abs=1e-9)
    got = corrected_age_months(birth, at, is_preterm=1, gestational_weeks=32)
    assert got == pytest.approx(expected, abs=1e-9)
    assert 0 < got < actual


def test_corrected_age_full_term_equals_actual():
    """足月儿不矫正：矫正月龄必须等于实际月龄。"""
    birth, at = "2025-03-15", "2025-09-15"
    actual = actual_age_months(birth, at)
    assert corrected_age_months(birth, at, is_preterm=0, gestational_weeks=40) == pytest.approx(
        actual, abs=1e-9
    )
    # 即便误填孕周，足月儿也不应被矫正
    assert corrected_age_months(birth, at, is_preterm=False, gestational_weeks=32) == pytest.approx(
        actual, abs=1e-9
    )


def test_corrected_age_cutoff_at_two_years():
    """2 岁边界：实际月龄 > 24 时停止矫正；边界内仍矫正。"""
    birth = "2024-01-01"
    # 2026-03-01 距出生 790 天 ≈ 25.96 月 > 24，早产儿也不再矫正
    beyond = "2026-03-01"
    actual_beyond = actual_age_months(birth, beyond)
    assert actual_beyond > CORRECTED_AGE_CUTOFF_MONTHS
    assert corrected_age_months(birth, beyond, 1, 32) == pytest.approx(actual_beyond)

    # 2025-12-20 距出生 719 天 ≈ 23.62 月 <= 24，仍应用矫正
    within = "2025-12-20"
    actual_within = actual_age_months(birth, within)
    assert actual_within <= CORRECTED_AGE_CUTOFF_MONTHS
    expected = actual_within - (FULL_TERM_WEEKS - 32) / WEEKS_PER_MONTH
    assert corrected_age_months(birth, within, 1, 32) == pytest.approx(expected, abs=1e-9)


def test_corrected_age_floor_at_zero():
    """出生后早期矫正月龄不得为负。"""
    got = corrected_age_months("2026-06-01", "2026-06-05", is_preterm=1, gestational_weeks=30)
    assert got == 0.0


def test_corrected_age_due_date_fallback():
    """未提供孕周时可由预产期反推孕周（预产期晚于出生日 → 早产）。"""
    got_explicit = corrected_age_months(
        "2025-01-01", "2025-07-01", 1, gestational_weeks=36
    )
    got_due_date = corrected_age_months(
        "2025-01-01", "2025-07-01", 1, due_date="2025-02-15"
    )
    # 预产期 2025-02-15 - 出生 2025-01-01 = 45 天 ≈ 6.4 周 → 约 33.6 周，比显式 36 周更早
    assert got_due_date <= got_explicit
    assert got_due_date < actual_age_months("2025-01-01", "2025-07-01")


def test_parse_date_rejects_bad_input():
    """边界路径：非法日期应抛 ValueError。"""
    from app.core.dates import parse_date

    with pytest.raises(ValueError):
        parse_date("2025/01/01")


# ---------- 档案 CRUD 与派生字段 ----------


def test_child_crud_happy_path(client):
    child = create_child(client, name="大宝", birth_date="2025-05-01", sex="F")
    assert child["name"] == "大宝"
    assert child["sex"] == "F"
    assert child["is_preterm"] is False
    assert "age_months" in child and "corrected_age_months" in child

    listed = client.get("/api/children").json()["data"]
    assert [c["name"] for c in listed] == ["大宝"]

    got = client.get(f"/api/children/{child['id']}")
    assert got.status_code == 200
    assert got.json()["data"]["id"] == child["id"]

    updated = client.put(
        f"/api/children/{child['id']}",
        json={"name": "大宝改名", "is_preterm": True, "gestational_weeks": 34},
    )
    assert updated.status_code == 200
    data = updated.json()["data"]
    assert data["name"] == "大宝改名"
    assert data["is_preterm"] is True
    assert data["corrected_age_months"] < data["age_months"]

    deleted = client.delete(f"/api/children/{child['id']}")
    assert deleted.status_code == 200
    assert deleted.json()["data"] == {"deleted": True}
    assert client.get("/api/children").json()["data"] == []


def test_child_preterm_api_derived_age_matches_formula(client):
    """接口返回的矫正月龄与 R-07 公式一致（读时计算，不落库）。"""
    from datetime import date

    child = create_child(
        client,
        name="早产宝",
        birth_date="2025-01-01",
        is_preterm=True,
        gestational_weeks=32,
    )
    got = client.get(f"/api/children/{child['id']}").json()["data"]
    today = date.today().isoformat()
    expected = round(
        corrected_age_months("2025-01-01", today, True, 32), 2
    )
    assert got["corrected_age_months"] == pytest.approx(expected, abs=0.01)
    assert got["corrected_age_months"] < got["age_months"]


def test_child_validation_and_not_found(client):
    """异常路径：非法性别 / 非法日期 / 不存在的档案。"""
    bad_sex = client.post(
        "/api/children",
        json={"name": "X", "birth_date": "2025-01-01", "sex": "X"},
    )
    assert bad_sex.status_code in (400, 422)
    assert bad_sex.json()["code"] == 40001

    bad_date = client.post(
        "/api/children",
        json={"name": "X", "birth_date": "2025/01/01", "sex": "M"},
    )
    assert bad_date.status_code == 400
    assert bad_date.json()["code"] == 40001

    missing = client.get("/api/children/99999")
    assert missing.status_code == 404
    assert missing.json()["code"] == 40401


def test_multi_child_growth_isolation(client):
    """R-05：孩子 A 的生长记录不得出现在孩子 B 的查询中。"""
    a = create_child(client, name="A宝")
    b = create_child(client, name="B宝")
    client.post(
        "/api/growth/records",
        json={"child_id": a["id"], "measured_at": "2025-06-01", "weight_kg": 7.5},
    )

    assert len(client.get(f"/api/growth/records?child_id={a['id']}").json()["data"]) == 1
    assert client.get(f"/api/growth/records?child_id={b['id']}").json()["data"] == []
    curve_b = client.get(f"/api/growth/curve?child_id={b['id']}&metric=weight").json()["data"]
    assert curve_b["points"] == []
    assert len(curve_b["reference"]) == 25  # 参考带仍按 B 的性别返回


def test_multi_child_milestone_and_photo_isolation(client):
    """R-05：大事记与相册按 child_id 隔离；经大事记关联的合影可被归属孩子看到。"""
    from tests.conftest import make_image_bytes, upload_photo

    a = create_child(client, name="A宝")
    b = create_child(client, name="B宝")

    client.post(
        "/api/milestones",
        json={"child_id": a["id"], "title": "A的里程碑", "occurred_at": "2025-06-01"},
    )
    assert len(client.get(f"/api/milestones?child_id={a['id']}").json()["data"]) == 1
    assert client.get(f"/api/milestones?child_id={b['id']}").json()["data"] == []

    photo_a = upload_photo(client, make_image_bytes(400, 300), a["id"])["photo"]
    photo_b = upload_photo(client, make_image_bytes(400, 300, (10, 20, 30)), b["id"])["photo"]
    assert {p["id"] for p in client.get(f"/api/photos?child_id={a['id']}").json()["data"]} == {
        photo_a["id"]
    }
    assert {p["id"] for p in client.get(f"/api/photos?child_id={b['id']}").json()["data"]} == {
        photo_b["id"]
    }

    # 未归属合影通过 A 的大事记关联，应出现在 A 的相册且不重复存放
    shared = upload_photo(client, make_image_bytes(400, 300, (50, 60, 70)))["photo"]
    milestone = client.post(
        "/api/milestones",
        json={
            "child_id": a["id"],
            "title": "A的合影",
            "occurred_at": "2025-06-03",
            "photo_ids": [shared["id"]],
            "cover_photo_id": shared["id"],
        },
    ).json()["data"]
    assert milestone["cover_photo_id"] == shared["id"]
    ids_a = {p["id"] for p in client.get(f"/api/photos?child_id={a['id']}").json()["data"]}
    ids_b = {p["id"] for p in client.get(f"/api/photos?child_id={b['id']}").json()["data"]}
    assert shared["id"] in ids_a
    assert shared["id"] not in ids_b
