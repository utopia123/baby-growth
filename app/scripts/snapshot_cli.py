"""调用 BackupService.create_snapshot() 的 CLI（手动 API 与备份容器共用同一逻辑）。"""

from __future__ import annotations

import argparse
import json

from app.services.backup_service import BackupService


def main() -> None:
    """命令行入口：默认创建快照，``--status`` 只查看状态。"""
    parser = argparse.ArgumentParser(description="孩子成长记录 · 一致性快照")
    parser.add_argument("--status", action="store_true", help="只输出当前备份状态")
    args = parser.parse_args()

    service = BackupService()
    if args.status:
        print(json.dumps(service.status(), ensure_ascii=False, indent=2))
        return
    snapshot = service.create_snapshot()
    print(json.dumps(snapshot, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
