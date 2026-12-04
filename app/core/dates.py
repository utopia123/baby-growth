"""日期解析、月龄与矫正月龄计算（R-07，DESIGN §7.6）。

派生字段不落库：所有月龄在读取时按当前孩子档案计算。
"""

from __future__ import annotations

from datetime import date, datetime

from app.core.constants import (
    CORRECTED_AGE_CUTOFF_MONTHS,
    DATE_FORMAT,
    DATETIME_FORMAT,
    DAYS_PER_MONTH,
    FULL_TERM_WEEKS,
    WEEKS_PER_MONTH,
)


def parse_date(value: str | date | datetime) -> date:
    """解析 ISO ``YYYY-MM-DD``；已为 date/datetime 时直接取日期部分。"""
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = str(value).strip()[:10]
    return datetime.strptime(text, DATE_FORMAT).date()


def format_date(value: date) -> str:
    """格式化为 ISO 日期字符串。"""
    return value.strftime(DATE_FORMAT)


def now_datetime_str() -> str:
    """当前本地时间（家庭时区由 TZ 环境变量统一）。"""
    return datetime.now().strftime(DATETIME_FORMAT)


def actual_age_months(
    birth_date: str | date | datetime,
    at_date: str | date | datetime,
) -> float:
    """实际月龄 = (测量日 - 出生日) / 30.4375，最小为 0。"""
    days = (parse_date(at_date) - parse_date(birth_date)).days
    return max(0.0, days / DAYS_PER_MONTH)


def _gestational_weeks(
    gestational_weeks: int | float | None,
    due_date: str | date | datetime | None,
    birth_date: str | date | datetime,
) -> float:
    """确定出生孕周：优先显式值，否则由预产期反推，最后回退足月 40 周。"""
    if gestational_weeks is not None:
        return float(gestational_weeks)
    if due_date:
        # 预产期 = 受精孕龄 40 周；差值天数对应提前出生周数
        weeks = FULL_TERM_WEEKS - (parse_date(due_date) - parse_date(birth_date)).days / 7.0
        return min(45.0, max(20.0, weeks))
    return float(FULL_TERM_WEEKS)


def corrected_age_months(
    birth_date: str | date | datetime,
    at_date: str | date | datetime,
    is_preterm: bool | int,
    gestational_weeks: int | float | None = None,
    due_date: str | date | datetime | None = None,
) -> float:
    """矫正月龄 = max(0, 实际月龄 - (40 - 出生孕周)/4.345)。

    仅当 ``is_preterm`` 为真且测量时实际月龄 ≤ 24 时应用；足月儿直接返回实际月龄。
    """
    actual = actual_age_months(birth_date, at_date)
    if not is_preterm or actual > CORRECTED_AGE_CUTOFF_MONTHS:
        return actual
    weeks = _gestational_weeks(gestational_weeks, due_date, birth_date)
    correction = max(0.0, (FULL_TERM_WEEKS - weeks) / WEEKS_PER_MONTH)
    return max(0.0, actual - correction)


def month_key(value: str | date | datetime) -> str:
    """返回 ``YYYY-MM``，用于相册按月筛选与文件目录。"""
    return parse_date(value).strftime("%Y-%m")
