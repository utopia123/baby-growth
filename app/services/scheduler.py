"""每日定时任务：数据库+素材快照、回收站清理。

被两处复用：
- ``app.main`` 启动时按 BACKUP_CRON_ENABLED 起一个守护线程；
- ``app.scripts.backup_daemon``（独立备份容器）主循环。
这样不额外挂容器也能有定时备份。
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import date, datetime

from app.config import BACKUP_CRON_ENABLED
from app.scripts.maintenance import clean_recycle
from app.services.backup_service import BackupService

logger = logging.getLogger("baby-growth-scheduler")

# 每天几点跑（容器时区由 TZ 决定）
SNAPSHOT_HOUR = 3
# 巡检间隔：每分钟看一次时间，跨天只触发一次
TICK_SECONDS = 60


def run_once() -> None:
    """执行一次完整流程；任何一步失败都不影响后续步骤。"""
    service = BackupService()
    try:
        result = service.create_snapshot()
        assets = result.get("assets", {})
        logger.info(
            "快照完成：%s（%s），素材新增 %s / 跳过 %s",
            result["file"],
            result["integrity"],
            assets.get("linked", 0) + assets.get("copied", 0),
            assets.get("skipped", 0),
        )
    except Exception as exc:  # noqa: BLE001 —— 定时任务不能因一次失败退出
        logger.error("快照失败：%s", exc)

    try:
        removed = clean_recycle()
        logger.info("回收站清理完成：移除 %s 张", removed)
    except Exception as exc:  # noqa: BLE001
        logger.error("回收站清理失败：%s", exc)


def run_forever(stop_event: threading.Event | None = None) -> None:
    """每到 SNAPSHOT_HOUR 点执行一次；可由 stop_event 停止。"""
    state = stop_event or threading.Event()
    logger.info("定时任务已启动：每天 %02d:00 执行快照与回收站清理", SNAPSHOT_HOUR)
    last_run: date | None = None
    while not state.is_set():
        now = datetime.now()
        if now.hour == SNAPSHOT_HOUR and last_run != now.date():
            last_run = now.date()
            logger.info("触发每日任务：%s", now.strftime("%Y-%m-%d %H:%M"))
            run_once()
        state.wait(TICK_SECONDS)


def start_background() -> threading.Thread | None:
    """按配置启动后台线程；未开启定时任务时返回 None。"""
    if not BACKUP_CRON_ENABLED:
        logger.info("BACKUP_CRON_ENABLED=false：不启动定时任务，备份请手动触发")
        return None
    thread = threading.Thread(target=run_forever, name="backup-scheduler", daemon=True)
    thread.start()
    return thread
