"""跨文件硬约定常量（DESIGN §7.1/7.2/7.6/7.8）。禁止在业务代码中重复硬编码。"""

from __future__ import annotations

# ===== 医疗免责与来源（R-22，禁止改写） =====
DISCLAIMER = "本文档为家庭育儿参考，不能替代医生面诊；如有异常请及时就医"
SOURCE_TEXT = "来源：美国儿科学会(AAP) + 崔玉涛 综合"

# ===== 错误码（§7.2） =====
CODE_OK = 0
CODE_VALIDATION = 40001
CODE_UNAUTHORIZED = 40101
CODE_NOT_FOUND = 40401
CODE_CONFLICT = 40901
CODE_INTERNAL = 50001

# 错误码 -> 默认 HTTP 状态码
ERROR_HTTP_STATUS = {
    CODE_VALIDATION: 400,
    CODE_UNAUTHORIZED: 401,
    CODE_NOT_FOUND: 404,
    CODE_CONFLICT: 409,
    CODE_INTERNAL: 500,
}

# ===== 日期与月龄（§7.6 / R-07） =====
DATE_FORMAT = "%Y-%m-%d"
DATETIME_FORMAT = "%Y-%m-%d %H:%M:%S"
DAYS_PER_MONTH = 30.4375
FULL_TERM_WEEKS = 40
WEEKS_PER_MONTH = 4.345
CORRECTED_AGE_CUTOFF_MONTHS = 24

# ===== WHO 曲线指标映射（§7.10） =====
METRIC_INDICATORS = {
    "weight": "weight",
    "length": "length",
    "head": "head_circumference",
}
CURVE_CUTOFF_MONTHS = 24
WHO_MIN_AGE_MONTHS = 0
WHO_MAX_AGE_MONTHS = 24

# ===== 多态关联（§7.7） =====
ENTITY_MILESTONE = "milestone"
ENTITY_GROWTH = "growth"
ENTITY_RECIPE = "recipe"
ENTITY_TYPES = (ENTITY_MILESTONE, ENTITY_GROWTH, ENTITY_RECIPE)

# ===== 照片（§7.9） =====
THUMB_MAX_EDGE = 800
THUMB_QUALITY = 80
RECYCLE_RETENTION_DAYS = 30
MEDIA_PREFIX = "/media"
ENCYCLOPEDIA_PREFIX = "/encyclopedia"

# ===== 百科深链锚点（业务固定，导入脚本用 ANCHOR_MAP 映射实际 HTML 锚点） =====
ANCHOR_GROWTH = "ch_growth"
ANCHOR_RECIPE = "ch05"
ANCHOR_MILESTONE = "ch_milestone"

# ===== 备份命名（§7.12） =====
SNAPSHOT_DATE_FORMAT = "%Y%m%d"
SNAPSHOT_WEEK_FORMAT = "%Y%W"
SNAPSHOT_MONTH_FORMAT = "%Y%m"
