"""视图排序：按名称、按首位艺术家、随机。

纯函数，方便测试；随机排序的随机键由界面层维护，保证同一轮浏览里顺序稳定。
"""

from __future__ import annotations

from .models import Track
from .util import primary_artist

SORT_MODES = ("name", "artist", "random")

SORT_LABELS = {"name": "名称", "artist": "艺术家", "random": "随机"}


def sort_tracks(
    tracks: list[Track],
    mode: str,
    shuffle_keys: dict[str, float] | None = None,
) -> list[Track]:
    if mode == "random":
        keys = shuffle_keys or {}
        return sorted(tracks, key=lambda t: (keys.get(t.id, 0.0), t.id))
    if mode == "artist":
        return sorted(
            tracks,
            key=lambda t: (
                primary_artist(t.artist).casefold(),
                t.title.casefold(),
                t.path.casefold(),
            ),
        )
    return sorted(
        tracks,
        key=lambda t: (
            t.title.casefold(),
            t.artist.casefold(),
            t.path.casefold(),
        ),
    )
