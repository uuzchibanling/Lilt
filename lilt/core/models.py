"""数据模型：曲目、歌单、设置。

只放数据结构与序列化，不放业务逻辑，方便单元测试。
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any

AUDIO_EXTENSIONS = frozenset(
    {".mp3", ".flac", ".m4a", ".aac", ".ogg", ".opus", ".wav", ".aiff", ".aif"}
)

PLAYBACK_MODES = ("sequential", "shuffle")


def track_id_for(path: str) -> str:
    """路径的稳定短哈希，用作曲目 id。"""
    return hashlib.sha1(path.lower().encode("utf-8")).hexdigest()[:16]


@dataclass(slots=True)
class Track:
    path: str
    title: str = ""
    artist: str = ""
    duration: float = 0.0
    year: int = 0
    genre: str = ""
    fmt: str = ""
    bitrate: int = 0
    sample_rate: int = 0
    cover: str = ""
    size: int = 0
    mtime: float = 0.0
    added_at: float = 0.0
    favorite: bool = False

    @property
    def id(self) -> str:
        return track_id_for(self.path)

    @property
    def display_title(self) -> str:
        return self.title or self.path.rsplit("\\", 1)[-1].rsplit("/", 1)[-1]

    @property
    def display_artist(self) -> str:
        return self.artist or "未知艺术家"

    def to_dict(self) -> dict[str, Any]:
        return {
            "path": self.path,
            "title": self.title,
            "artist": self.artist,
            "duration": self.duration,
            "year": self.year,
            "genre": self.genre,
            "fmt": self.fmt,
            "bitrate": self.bitrate,
            "sample_rate": self.sample_rate,
            "cover": self.cover,
            "size": self.size,
            "mtime": self.mtime,
            "added_at": self.added_at,
            "favorite": self.favorite,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Track:
        known = {f for f in cls.__dataclass_fields__}
        return cls(**{k: v for k, v in data.items() if k in known})


@dataclass(slots=True)
class Settings:
    music_dirs: list[str] = field(default_factory=list)
    theme: str = "dark"
    volume: float = 0.7
    playback_mode: str = "sequential"
    view_mode: str = "grid"
    sort_mode: str = "name"
    last_track_id: str = ""
    last_position: float = 0.0

    def to_dict(self) -> dict[str, Any]:
        return {
            "music_dirs": list(self.music_dirs),
            "theme": self.theme,
            "volume": self.volume,
            "playback_mode": self.playback_mode,
            "view_mode": self.view_mode,
            "sort_mode": self.sort_mode,
            "last_track_id": self.last_track_id,
            "last_position": self.last_position,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Settings:
        mode = str(data.get("playback_mode", "sequential"))
        if mode not in PLAYBACK_MODES:
            mode = "sequential"
        return cls(
            music_dirs=[str(d) for d in data.get("music_dirs", [])],
            theme=str(data.get("theme", "dark")),
            volume=float(data.get("volume", 0.7)),
            playback_mode=mode,
            view_mode=str(data.get("view_mode", "grid")),
            sort_mode=str(data.get("sort_mode", "name")),
            last_track_id=str(data.get("last_track_id", "")),
            last_position=float(data.get("last_position", 0.0)),
        )


@dataclass(slots=True)
class AppState:
    settings: Settings = field(default_factory=Settings)

    def to_dict(self) -> dict[str, Any]:
        return {"settings": self.settings.to_dict()}

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> AppState:
        return cls(settings=Settings.from_dict(data.get("settings", {})))
