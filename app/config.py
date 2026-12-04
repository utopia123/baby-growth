"""所有路径常量与运行参数（DESIGN §7.4）。

容器内数据根一律 /data（由 DATA_ROOT 环境变量覆盖，便于测试传入临时目录）；
宿主机实际路径由 docker-compose.yml 的 DATA_HOST_DIR 卷映射决定，代码中不感知。
"""

from __future__ import annotations

import os
from pathlib import Path

# 容器内数据根；环境变量覆盖以便 QA 在临时目录中建库
DATA_ROOT = Path(os.environ.get("DATA_ROOT", "/data")).resolve()

# 数据库
DB_PATH = DATA_ROOT / "db" / "growth.db"
DB_DIR = DATA_ROOT / "db"

# 照片
PHOTOS_DIR = DATA_ROOT / "photos"
ORIGINALS_DIR = PHOTOS_DIR / "originals"
THUMBS_DIR = PHOTOS_DIR / "thumbs"
RECYCLE_DIR = PHOTOS_DIR / "recycle"

# 百科
ENCYCLOPEDIA_DIR = DATA_ROOT / "encyclopedia"
CURRENT_HTML = ENCYCLOPEDIA_DIR / "current.html"
INCOMING_DIR = ENCYCLOPEDIA_DIR / "incoming"
VERSIONS_DIR = ENCYCLOPEDIA_DIR / "v"
VERSION_JSON = ENCYCLOPEDIA_DIR / "version.json"

# 备份 / 导出
BACKUPS_DIR = DATA_ROOT / "backups"
BACKUP_DB_DIR = BACKUPS_DIR / "db"
BACKUP_DAILY_DIR = BACKUP_DB_DIR / "daily"
BACKUP_WEEKLY_DIR = BACKUP_DB_DIR / "weekly"
BACKUP_MONTHLY_DIR = BACKUP_DB_DIR / "monthly"
BACKUP_ASSETS_DIR = BACKUPS_DIR / "assets"
MANIFEST_PATH = BACKUPS_DIR / "manifest.sha256"
BACKUP_STATUS_PATH = BACKUPS_DIR / "status.json"
EXPORTS_DIR = DATA_ROOT / "exports"

# 代码仓库内只读 seed（与 /data 分离，随镜像分发）
BASE_DIR = Path(__file__).resolve().parent.parent
WHO_CSV_PATH = BASE_DIR / "seeds" / "who" / "who_reference.csv"
TIPS_JSON_PATH = BASE_DIR / "seeds" / "encyclopedia" / "tips.json"

# 前端静态产物挂载点
STATIC_DIR = Path(__file__).resolve().parent / "static"

# 运行参数
APP_PASSWORD = os.environ.get("APP_PASSWORD", "")
APP_PORT = int(os.environ.get("APP_PORT", "8080"))
TZ = os.environ.get("TZ", "Asia/Shanghai")
BACKUP_CRON_ENABLED = os.environ.get("BACKUP_CRON_ENABLED", "false").lower() in (
    "1",
    "true",
    "yes",
)
RETENTION_DAILY = int(os.environ.get("RETENTION_DAILY", "7"))
RETENTION_WEEKLY = int(os.environ.get("RETENTION_WEEKLY", "4"))
RETENTION_MONTHLY = int(os.environ.get("RETENTION_MONTHLY", "12"))

# 目录模板：init_db 与备份容器据此幂等创建（R-24）
REQUIRED_DIRS = (
    DB_DIR,
    ORIGINALS_DIR,
    THUMBS_DIR,
    RECYCLE_DIR,
    VERSIONS_DIR,
    INCOMING_DIR,
    BACKUP_DAILY_DIR,
    BACKUP_WEEKLY_DIR,
    BACKUP_MONTHLY_DIR,
    BACKUP_ASSETS_DIR,
    EXPORTS_DIR,
    STATIC_DIR,
)


def ensure_dirs() -> None:
    """幂等创建全部运行时目录（R-24）。"""
    for directory in REQUIRED_DIRS:
        directory.mkdir(parents=True, exist_ok=True)
