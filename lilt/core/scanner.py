"""扫描音乐目录，用 mutagen 读取标签，并顺带抽取封面。

只做「给一个目录，返回 Track 列表」这一件事，不依赖 Qt，方便测试。
支持增量：已知曲目的路径、修改时间、大小都没变时直接复用，不再解析。
"""

from __future__ import annotations

import os
import re
import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path

from mutagen import File as MutagenFile

from .covers import extract_cover, save_cover
from .models import AUDIO_EXTENSIONS, Track
from .util import parse_filename

# 这些目录没必要进去，浪费时间
SKIP_DIRS = {"$RECYCLE.BIN", "System Volume Information", "node_modules", ".git"}

ProgressCallback = Callable[[int, int], None]
CancelCallback = Callable[[], bool]


@dataclass(slots=True)
class ScanStats:
    files: int = 0
    parsed: int = 0
    reused: int = 0
    failed: int = 0
    elapsed: float = 0.0


def _first(value) -> str:
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return str(value[0]).strip() if value else ""
    return str(value).strip()


def _first_year(value) -> int:
    text = _first(value)
    match = re.search(r"(\d{4})", text)
    return int(match.group(1)) if match else 0


def find_audio_files(dirs: Iterable[str]) -> list[str]:
    """递归找出所有音频文件，去重（路径不区分大小写）。"""
    found: dict[str, str] = {}
    for root_dir in dirs:
        root_path = Path(root_dir)
        if not root_path.is_dir():
            continue
        for current, dirnames, filenames in os.walk(root_path):
            dirnames[:] = [
                name for name in dirnames if not name.startswith(".") and name not in SKIP_DIRS
            ]
            for filename in filenames:
                if filename.startswith("."):
                    continue
                if Path(filename).suffix.lower() not in AUDIO_EXTENSIONS:
                    continue
                full = os.path.join(current, filename)
                found.setdefault(full.lower(), full)
    return list(found.values())


def _track_cover(path: str, audio, covers_dir: Path | None) -> str:
    if covers_dir is None:
        return ""
    data = extract_cover(audio)
    if data is None and Path(path).suffix.lower() in {".mp3", ".m4a", ".mp4"}:
        try:
            raw = MutagenFile(path)
        except Exception:  # noqa: BLE001
            raw = None
        if raw is not None:
            data = extract_cover(raw)
    if data is None:
        return ""
    try:
        return save_cover(data[0], data[1], covers_dir)
    except OSError:
        return ""


def read_track(path: str, covers_dir: Path | None = None) -> Track | None:
    """读一个文件的标签；文件损坏或不支持时返回 None。"""
    try:
        stat = os.stat(path)
    except OSError:
        return None

    try:
        audio = MutagenFile(path, easy=True)
    except Exception:  # noqa: BLE001 - mutagen 对坏文件会抛各种异常
        return None
    if audio is None:
        return None

    tags = audio.tags or {}
    stem = Path(path).stem
    guessed_artist, guessed_title = parse_filename(stem)

    title = _first(tags.get("title")) or guessed_title
    artist = _first(tags.get("artist")) or guessed_artist

    info = getattr(audio, "info", None)
    duration = float(getattr(info, "length", 0.0) or 0.0)
    bitrate = int(getattr(info, "bitrate", 0) or 0) // 1000
    sample_rate = int(getattr(info, "sample_rate", 0) or 0)

    return Track(
        path=path,
        title=title,
        artist=artist,
        duration=duration,
        year=_first_year(tags.get("date") or tags.get("year")),
        genre=_first(tags.get("genre")),
        fmt=Path(path).suffix.lower().lstrip("."),
        bitrate=bitrate,
        sample_rate=sample_rate,
        cover=_track_cover(path, audio, covers_dir),
        size=stat.st_size,
        mtime=stat.st_mtime,
        added_at=time.time(),
    )


def _can_reuse(cached: Track, stat: os.stat_result, covers_dir: Path | None) -> bool:
    if cached.mtime != stat.st_mtime or cached.size != stat.st_size:
        return False
    if not cached.cover or covers_dir is None:
        return True
    return (covers_dir / cached.cover).exists()


def scan_dirs(
    dirs: Iterable[str],
    *,
    known: dict[str, Track] | None = None,
    covers_dir: Path | None = None,
    progress: ProgressCallback | None = None,
    cancelled: CancelCallback | None = None,
) -> tuple[list[Track], ScanStats]:
    """扫描多个目录，返回排序后的曲目和统计信息。"""
    started = time.perf_counter()
    stats = ScanStats()
    cached_tracks = known or {}

    files = find_audio_files(dirs)
    stats.files = len(files)
    total = len(files)

    tracks: list[Track] = []
    for index, path in enumerate(files, start=1):
        if cancelled is not None and cancelled():
            break

        reused = False
        cached = cached_tracks.get(path.lower())
        if cached is not None:
            try:
                stat = os.stat(path)
            except OSError:
                stat = None
            if stat is not None and _can_reuse(cached, stat, covers_dir):
                tracks.append(cached)
                stats.reused += 1
                reused = True

        if not reused:
            track = read_track(path, covers_dir)
            if track is None:
                stats.failed += 1
            else:
                tracks.append(track)
                stats.parsed += 1

        if progress is not None and (index % 20 == 0 or index == total):
            progress(index, total)

    tracks.sort(
        key=lambda t: (
            t.artist.casefold(),
            t.title.casefold(),
            t.path.casefold(),
        )
    )
    stats.elapsed = time.perf_counter() - started
    return tracks, stats
