"""把 seeds/who/who_reference.csv 幂等导入 who_reference 表（DESIGN §7.10）。"""

from __future__ import annotations

import csv
import sqlite3
from pathlib import Path

from app.config import WHO_CSV_PATH

EXPECTED_HEADER = ["sex", "age_months", "indicator", "p3", "p50", "p97"]


def import_who(
    conn: sqlite3.Connection, csv_path: str | Path | None = None
) -> int:
    """按 UNIQUE(sex, age_months, indicator) 幂等 INSERT OR REPLACE，返回处理行数。"""
    path = Path(csv_path) if csv_path is not None else WHO_CSV_PATH
    if not path.exists():
        raise FileNotFoundError(f"WHO 参考数据文件不存在：{path}")

    count = 0
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames != EXPECTED_HEADER:
            raise ValueError(
                f"WHO CSV 表头不符：期望 {EXPECTED_HEADER}，实际 {reader.fieldnames}"
            )
        for row in reader:
            conn.execute(
                "INSERT OR REPLACE INTO who_reference"
                "(sex, age_months, indicator, p3, p50, p97) VALUES (?, ?, ?, ?, ?, ?)",
                (
                    str(row["sex"]).strip(),
                    int(row["age_months"]),
                    str(row["indicator"]).strip(),
                    float(row["p3"]),
                    float(row["p50"]),
                    float(row["p97"]),
                ),
            )
            count += 1
    return count


def main() -> None:
    """CLI 入口：直接导入默认 seed 文件。"""
    from app.db.connection import db_connection

    with db_connection() as conn:
        rows = import_who(conn)
    print(f"WHO 参考数据导入完成：{rows} 行")


if __name__ == "__main__":
    main()
