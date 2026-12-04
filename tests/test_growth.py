"""R-08 生长记录 CRUD / 唯一约束、R-09 WHO 参考带与矫正月龄曲线。"""

from __future__ import annotations

from threading import Thread

from app.db.connection import db_connection
from app.services.growth_service import GrowthService

from tests.conftest import create_child


def test_growth_record_crud_happy_path(client):
    child = create_child(client, birth_date="2025-01-01")
    created = client.post(
        "/api/growth/records",
        json={
            "child_id": child["id"],
            "measured_at": "2025-07-01",
            "weight_kg": 8.2,
            "length_cm": 68.5,
            "head_circumference_cm": 43.0,
            "notes": "体检记录",
        },
    )
    assert created.status_code == 201
    record = created.json()["data"]
    assert record["weight_kg"] == 8.2
    assert record["age_months"] > 0
    assert "corrected_age_months" in record

    listed = client.get(f"/api/growth/records?child_id={child['id']}").json()["data"]
    assert [r["id"] for r in listed] == [record["id"]]

    updated = client.put(
        f"/api/growth/records/{record['id']}", json={"weight_kg": 8.5}
    )
    assert updated.status_code == 200
    assert updated.json()["data"]["weight_kg"] == 8.5

    deleted = client.delete(f"/api/growth/records/{record['id']}")
    assert deleted.status_code == 200
    assert client.get(f"/api/growth/records?child_id={child['id']}").json()["data"] == []


def test_duplicate_child_date_returns_40901(client):
    """R-08：同 (child_id, measured_at) 第二次 POST 必须 HTTP 409 + code 40901。"""
    child = create_child(client)
    payload = {"child_id": child["id"], "measured_at": "2025-08-08", "weight_kg": 9.0}
    first = client.post("/api/growth/records", json=payload)
    assert first.status_code == 201

    duplicate = client.post("/api/growth/records", json=payload)
    assert duplicate.status_code == 409
    body = duplicate.json()
    assert body["code"] == 40901
    assert body["data"] is None
    assert "该日期已有记录" in body["message"]

    # 唯一约束是 (child_id, measured_at)：不同孩子同日期允许
    other = create_child(client, name="另一个孩子")
    payload_other = dict(payload, child_id=other["id"])
    assert client.post("/api/growth/records", json=payload_other).status_code == 201


def test_update_to_existing_date_returns_40901(client):
    """边界路径：编辑记录把日期改成同孩子已有日期时同样冲突。"""
    child = create_child(client)
    for day in ("2025-09-01", "2025-09-02"):
        assert (
            client.post(
                "/api/growth/records",
                json={"child_id": child["id"], "measured_at": day, "weight_kg": 9.5},
            ).status_code
            == 201
        )
    rows = client.get(f"/api/growth/records?child_id={child['id']}").json()["data"]
    first_id = rows[0]["id"]
    conflict = client.put(
        f"/api/growth/records/{first_id}", json={"measured_at": "2025-09-02"}
    )
    assert conflict.status_code == 409
    assert conflict.json()["code"] == 40901


def test_curve_reference_band_and_corrected_x_axis(client):
    """R-09：25 个 WHO 参考点 P3<P50<P97；早产儿 X 轴按矫正月龄。"""
    child = create_child(
        client,
        birth_date="2025-01-01",
        sex="F",
        is_preterm=True,
        gestational_weeks=32,
    )
    for day, weight in (("2025-05-01", 6.2), ("2025-07-01", 7.4), ("2025-09-01", 8.1)):
        assert (
            client.post(
                "/api/growth/records",
                json={"child_id": child["id"], "measured_at": day, "weight_kg": weight},
            ).status_code
            == 201
        )

    response = client.get(f"/api/growth/curve?child_id={child['id']}&metric=weight")
    assert response.status_code == 200
    data = response.json()["data"]
    assert data["sex"] == "F"
    assert data["cutoff_months"] == 24
    assert len(data["reference"]) == 25
    assert [r["age_months"] for r in data["reference"]] == list(range(25))
    assert all(r["p3"] < r["p50"] < r["p97"] for r in data["reference"])

    assert len(data["points"]) == 3
    assert [p["value"] for p in data["points"]] == [6.2, 7.4, 8.1]
    ages = [p["age_months_corrected"] for p in data["points"]]
    assert ages == sorted(ages)
    # 32 周早产矫正量 ≈ 1.84 月，故 X 轴应明显小于实际月龄
    actual_months = 243 / 30.4375  # 2025-01-01 → 2025-09-01
    assert ages[-1] < actual_months - 1.0

    # 其他指标同样应返回参考带
    for metric, field, day in (
        ("length", "length_cm", "2025-10-01"),
        ("head", "head_circumference_cm", "2025-11-01"),
    ):
        assert client.post(
            "/api/growth/records",
            json={
                "child_id": child["id"],
                "measured_at": day,
                field: 70 if metric == "length" else 44,
            },
        ).status_code == 201
        result = client.get(f"/api/growth/curve?child_id={child['id']}&metric={metric}")
        assert result.status_code == 200
        assert len(result.json()["data"]["reference"]) == 25


def test_curve_bad_metric_and_missing_child(client):
    """异常路径：非法指标 40001；不存在的孩子 40401。"""
    child = create_child(client)
    bad_metric = client.get(f"/api/growth/curve?child_id={child['id']}&metric=bmi")
    assert bad_metric.status_code in (400, 422)
    assert bad_metric.json()["code"] == 40001

    missing = client.get("/api/growth/curve?child_id=99999&metric=weight")
    assert missing.status_code == 404
    assert missing.json()["code"] == 40401


def test_date_range_filter(client):
    """边界路径：from/to 闭区间筛选。"""
    child = create_child(client)
    for day in ("2025-01-10", "2025-02-10", "2025-03-10"):
        client.post(
            "/api/growth/records",
            json={"child_id": child["id"], "measured_at": day, "weight_kg": 5.0},
        )
    data = client.get(
        f"/api/growth/records?child_id={child['id']}&from=2025-02-01&to=2025-02-28"
    ).json()["data"]
    assert [r["measured_at"] for r in data] == ["2025-02-10"]


def test_concurrent_writes_are_serialized(client):
    """WAL + 单写者锁：多线程并发写不应产生 SQLITE_BUSY 或丢记录。"""
    child = create_child(client)
    child_id = child["id"]
    errors: list[Exception] = []

    def worker(index: int) -> None:
        try:
            with db_connection() as conn:
                GrowthService(conn).create(
                    {
                        "child_id": child_id,
                        "measured_at": f"2025-11-{index + 1:02d}",
                        "weight_kg": 8.0 + index,
                    }
                )
        except Exception as exc:  # noqa: BLE001 —— 并发用例需要收集所有异常
            errors.append(exc)

    threads = [Thread(target=worker, args=(i,)) for i in range(8)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert not errors, f"并发写出现异常：{errors}"
    records = client.get(f"/api/growth/records?child_id={child_id}").json()["data"]
    assert len(records) == 8
