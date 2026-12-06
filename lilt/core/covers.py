"""封面提取与缓存。

封面不写进 library.json，只存文件名；图片本体放在数据目录的 covers/ 下，
按内容哈希命名，同一张封面只存一份。
"""

from __future__ import annotations

import hashlib
from pathlib import Path

_MIME_TO_EXT = {
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/png": ".png",
    "image/webp": ".webp",
    "image/bmp": ".bmp",
}


def _guess_ext(data: bytes, mime: str) -> str:
    ext = _MIME_TO_EXT.get((mime or "").lower())
    if ext:
        return ext
    if data.startswith(b"\xff\xd8"):
        return ".jpg"
    if data.startswith(b"\x89PNG\x0d\x0a\x1a\x0a"):
        return ".png"
    return ".img"


def cover_filename(data: bytes, mime: str = "") -> str:
    digest = hashlib.sha1(data).hexdigest()[:20]
    return digest + _guess_ext(data, mime)


def save_cover(data: bytes, mime: str, covers_dir: Path) -> str:
    name = cover_filename(data, mime)
    target = covers_dir / name
    if not target.exists():
        target.write_bytes(data)
    return name


def extract_cover(audio) -> tuple[bytes, str] | None:
    """从 mutagen 对象里取第一张内嵌封面，返回 (数据, MIME)。"""
    pictures = getattr(audio, "pictures", None)
    if pictures:
        picture = pictures[0]
        return bytes(picture.data), picture.mime or ""

    tags = getattr(audio, "tags", None)
    if tags is None:
        return None

    getall = getattr(tags, "getall", None)
    if callable(getall):
        try:
            frames = getall("APIC")
        except (KeyError, TypeError):
            frames = []
        if frames:
            return bytes(frames[0].data), frames[0].mime or ""

    try:
        covers = tags.get("covr")
    except (AttributeError, TypeError):
        covers = None
    if covers:
        cover = covers[0] if isinstance(covers, (list, tuple)) else covers
        mime = "image/png" if getattr(cover, "imageformat", 13) == 14 else "image/jpeg"
        return bytes(cover), mime

    return None
