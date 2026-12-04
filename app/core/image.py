"""Pillow 图片处理：读取 EXIF 拍摄时间、剥离 GPS、生成 WebP 缩略图（R-14/R-15）。"""

from __future__ import annotations

import io
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from PIL import Image, ImageOps

from app.core.constants import DATETIME_FORMAT, THUMB_MAX_EDGE, THUMB_QUALITY
from app.core.dates import now_datetime_str

# EXIF 顶层标签：34853=GPSInfo，36867=DateTimeOriginal，306=DateTime
GPS_IFD_TAG = 34853
DATETIME_ORIGINAL_TAG = 36867
DATETIME_TAG = 306

_EXT_BY_FORMAT = {
    "JPEG": ".jpg",
    "PNG": ".png",
    "WEBP": ".webp",
    "GIF": ".gif",
    "BMP": ".bmp",
    "TIFF": ".tiff",
}


@dataclass
class ProcessedImage:
    """处理后的图片产物。"""

    original_bytes: bytes
    thumb_bytes: bytes
    ext: str
    taken_at: str
    gps_found: bool
    gps_stripped: bool = True


def _read_taken_at(exif) -> str | None:
    """从 DateTimeOriginal / DateTime 读取拍摄时间，归一为 YYYY-MM-DD HH:MM:SS。"""
    candidates: list[object] = []
    exif_ifd: dict = {}
    try:
        exif_ifd = exif.get_ifd(0x8769)  # Exif IFD
    except (KeyError, TypeError, ValueError):
        exif_ifd = {}
    candidates.append(exif_ifd.get(DATETIME_ORIGINAL_TAG))
    candidates.append(exif.get(DATETIME_TAG))
    for raw in candidates:
        if not raw:
            continue
        text = raw.decode("ascii", "ignore") if isinstance(raw, bytes) else str(raw)
        try:
            taken = datetime.strptime(text.strip(), "%Y:%m:%d %H:%M:%S")
            return taken.strftime(DATETIME_FORMAT)
        except ValueError:
            continue
    return None


def _exif_without_gps(exif) -> Image.Exif:
    """从原 EXIF 字节载入新对象 → 删除 GPSInfo(34853) → 交调用方 tobytes() 写回。

    Pillow 10+ 的 ``Image.Exif`` 不再继承 dict、没有 ``copy()``；直接
    ``new.update(old)`` 会复制 IFD 指针但不带底层 fp，``tobytes()`` 会崩。
    因此用 ``Image.Exif().load(exif.tobytes())`` 从字节重建，再 pop 掉 GPS。
    """
    cleaned = Image.Exif()
    try:
        cleaned.load(exif.tobytes())
    except (AttributeError, TypeError, ValueError):
        # 兜底：极老版本 Pillow 没有 load() 时，逐 tag 复制并重建嵌套 IFD
        ifd_pointer_tags = (0x8769, 0xA005)
        for tag, value in exif.items():
            if tag == GPS_IFD_TAG or tag in ifd_pointer_tags:
                continue
            cleaned[tag] = value
        for ifd_tag in ifd_pointer_tags:
            nested: dict = {}
            try:
                nested = exif.get_ifd(ifd_tag)
            except (KeyError, TypeError, ValueError):
                nested = {}
            if nested:
                cleaned.get_ifd(ifd_tag).update(nested)
    cleaned.pop(GPS_IFD_TAG, None)
    return cleaned


def process_image(data: bytes, fallback_time: str | None = None) -> ProcessedImage:
    """剥离 GPS 并生成缩略图；无 GPS 时原图字节保持不变（避免无谓重编码）。"""
    with Image.open(io.BytesIO(data)) as img:
        image_format = (img.format or "JPEG").upper()
        ext = _EXT_BY_FORMAT.get(image_format, ".jpg")
        exif = img.getexif()
        taken_at = _read_taken_at(exif) or fallback_time or now_datetime_str()
        gps_found = GPS_IFD_TAG in exif

        if gps_found:
            cleaned_exif = _exif_without_gps(exif)
            buffer = io.BytesIO()
            if image_format in ("JPEG", "PNG", "WEBP", "TIFF"):
                img.save(buffer, format=image_format, exif=cleaned_exif.tobytes())
            else:
                img.save(buffer, format=image_format)
            original_bytes = buffer.getvalue()
        else:
            original_bytes = data

        # 缩略图：先按 EXIF 方向校正，再缩放长边到 800px，统一 WebP q=80
        thumb_img = ImageOps.exif_transpose(img).convert("RGB")
        thumb_img.thumbnail((THUMB_MAX_EDGE, THUMB_MAX_EDGE), Image.Resampling.LANCZOS)
        thumb_buffer = io.BytesIO()
        thumb_img.save(thumb_buffer, format="WEBP", quality=THUMB_QUALITY)
        thumb_bytes = thumb_buffer.getvalue()

    return ProcessedImage(
        original_bytes=original_bytes,
        thumb_bytes=thumb_bytes,
        ext=ext,
        taken_at=taken_at,
        gps_found=gps_found,
        gps_stripped=True,
    )


def strip_gps_in_file(path: str | Path) -> bool:
    """就地清除单张原图 GPS；返回是否真的改动过文件。"""
    file_path = Path(path)
    if not file_path.exists():
        return False
    result = process_image(file_path.read_bytes())
    if not result.gps_found:
        return False
    file_path.write_bytes(result.original_bytes)
    return True
