"""与界面无关的小工具函数。"""

from __future__ import annotations

import re
from pathlib import Path

from .models import AUDIO_EXTENSIONS

_TIME_RE = re.compile(r"^\s*(\d{1,3}):([0-5]\d)(?::([0-5]\d))?\s*$")


def format_time(seconds: float | int | None) -> str:
    """秒 → m:ss 或 h:mm:ss。负数与 None 都显示 0:00。"""
    if not seconds or seconds < 0:
        return "0:00"
    total = int(seconds)
    hours, rem = divmod(total, 3600)
    minutes, secs = divmod(rem, 60)
    if hours:
        return f"{hours}:{minutes:02d}:{secs:02d}"
    return f"{minutes}:{secs:02d}"


def parse_time(text: str) -> int | None:
    """m:ss / h:mm:ss → 秒；格式不对返回 None。"""
    match = _TIME_RE.match(text)
    if not match:
        return None
    first, second, third = match.groups()
    if third is None:
        return int(first) * 60 + int(second)
    return int(first) * 3600 + int(second) * 60 + int(third)


def is_audio_file(path: str | Path) -> bool:
    return Path(path).suffix.lower() in AUDIO_EXTENSIONS


def primary_artist(value: str) -> str:
    """多个艺术家通常用 / 分隔，取第一个作为排序依据。"""
    text = (value or "").strip().replace("／", "/")
    if not text:
        return ""
    first = text.split("/")[0].strip()
    return first or text


def parse_filename(stem: str) -> tuple[str, str]:
    """从文件名猜「艺术家 - 歌名」，猜不出就只返回歌名。

    支持 `01. 歌名`、`01 - 歌名`、`艺术家 - 歌名` 几种常见格式。
    """
    text = stem.strip()
    if not text:
        return "", ""

    # 去掉开头的音轨号：01 / 01. / 01 - / [01]
    match = re.match(r"^\s*(?:\[?(\d{1,2})\]?[\s._-]+)(.*)$", text)
    if match:
        text = match.group(2).strip()

    for sep in (" - ", " – ", " — ", "-"):
        if sep in text:
            artist, title = text.split(sep, 1)
            artist, title = artist.strip(), title.strip()
            if artist and title:
                return artist, title
    return "", text
