"""从 who_reference 表读取 P3/P50/P97 参考带（R-09）。"""

from __future__ import annotations

import sqlite3
from typing import Any

from app.core.constants import CODE_VALIDATION, METRIC_INDICATORS
from app.api.errors import ApiError


def get_reference(
    conn: sqlite3.Connection, sex: str, metric: str
) -> list[dict[str, Any]]:
    """按性别 + 指标读取 age 0..24 的参考带，供 ECharts 叠加。"""
    indicator = METRIC_INDICATORS.get(metric)
    if indicator is None:
        raise ApiError(
            CODE_VALIDATION,
            f"未知指标：{metric}（可选：{', '.join(METRIC_INDICATORS)}）",
        )
    rows = conn.execute(
        "SELECT age_months, p3, p50, p97 FROM who_reference "
        "WHERE sex = ? AND indicator = ? ORDER BY age_months ASC",
        (sex, indicator),
    ).fetchall()
    return [dict(row) for row in rows]
