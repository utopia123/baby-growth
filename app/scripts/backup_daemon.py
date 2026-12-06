"""备份容器入口：按日快照 + 素材备份 + 回收站清理。

BACKUP_CRON_ENABLED=true 时，每天 SNAPSHOT_HOUR 点执行一次：
1. 数据库一致性快照（sqlite .backup + integrity_check + manifest）
2. 照片原图 / 百科正文的硬链接快照（增量）
3. 回收站里超期的照片物理清理

false 时保持原行为：只确保目录就位并驻留，备份全部手动。
"""

from __future__ import annotations

import logging
import time
from app.config import BACKUP_CRON_ENABLED
from app.services.backup_service import BackupService
from app.services.scheduler import run_forever, run_once

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [backup] %(levelname)s %(message)s",
)
logger = logging.getLogger("baby-growth-backup")

__all__ = ["run", "run_once"]


def run() -> None:
    dirs = BackupService.ensure_dirs()
    logger.info("备份容器启动，目录就绪：%s", dirs)

    if not BACKUP_CRON_ENABLED:
        logger.info("BACKUP_CRON_ENABLED=false：仅驻留并保持目录就位，备份请手动触发")
        while True:
            time.sleep(3600)
            logger.info("备份容器驻留中…")

    run_forever()


if __name__ == "__main__":
    run()
