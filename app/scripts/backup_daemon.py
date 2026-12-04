"""备份容器入口：确保目录结构就位 + 驻留（定时/NAS 为 P1 预留骨架）。"""

from __future__ import annotations

import logging
import time

from app.config import BACKUP_CRON_ENABLED
from app.services.backup_service import BackupService

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [backup] %(levelname)s %(message)s",
)
logger = logging.getLogger("baby-growth-backup")


def run() -> None:
    """初始化备份目录并驻留；P0 不自动触发快照，业务侧手动 API 可随时调用。"""
    dirs = BackupService.ensure_dirs()
    logger.info("备份容器启动，目录就绪：%s", dirs)
    if BACKUP_CRON_ENABLED:
        logger.info(
            "定时调度为 P1 预留骨架：当前版本不自动触发；"
            "可手动调用 POST /api/backup/snapshot"
        )
    else:
        logger.info(
            "BACKUP_CRON_ENABLED=false：仅驻留并保持目录就位；"
            "定时快照与 NAS 单向推送为 P1 预留"
        )
    while True:
        # 驻留心跳：容器存活即保证备份目录与挂载卷处于就绪状态
        time.sleep(3600)
        logger.info("备份容器驻留中…")


if __name__ == "__main__":
    run()
