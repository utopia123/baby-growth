"""文件 sha256 流式计算（R-13）。"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import BinaryIO

CHUNK_SIZE = 1024 * 1024  # 1 MiB


def _rewind(stream: BinaryIO) -> None:
    """尽力复位流指针；不可回退的流保持原位，哈希仍按当前内容计算。"""
    try:
        stream.seek(0)
    except (OSError, ValueError):
        return


def sha256_stream(stream: BinaryIO) -> str:
    """流式计算哈希并复位指针，便于后续 Pillow 读取同一流。"""
    digest = hashlib.sha256()
    _rewind(stream)
    while True:
        chunk = stream.read(CHUNK_SIZE)
        if not chunk:
            break
        digest.update(chunk)
    _rewind(stream)
    return digest.hexdigest()


def sha256_file(path: str | Path) -> str:
    """计算磁盘文件哈希（用于快照 manifest 与百科版本）。"""
    digest = hashlib.sha256()
    with open(path, "rb") as handle:
        while True:
            chunk = handle.read(CHUNK_SIZE)
            if not chunk:
                break
            digest.update(chunk)
    return digest.hexdigest()
