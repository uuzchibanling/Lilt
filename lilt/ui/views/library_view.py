"""音乐库内容区：封面网格 / 列表 / 空状态。"""

from __future__ import annotations

import random

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QSequentialAnimationGroup, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QGraphicsOpacityEffect,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from ...core.models import Track
from ...core.sorting import SORT_MODES, sort_tracks
from ..cover_cache import CoverCache
from ..widgets.empty_state import EmptyState
from ..widgets.track_grid import TrackGridView
from ..widgets.track_list import TrackListView


class LibraryView(QWidget):
    request_add_folder = Signal()
    reset_filters_requested = Signal()
    track_activated = Signal(int)
    favorite_toggled = Signal(str)
    view_mode_changed = Signal(str)
    sort_mode_changed = Signal(str)

    def __init__(
        self, cover_cache: CoverCache | None = None, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self._all_tracks: list[Track] = []
        self._tracks: list[Track] = []
        self._ordered: list[Track] = []
        self._mode = "grid"
        self._sort_mode = "name"
        self._favorites_only = False
        self._library_empty = True
        self._shuffle_keys: dict[str, float] = {}
        self._view_fade_group: QSequentialAnimationGroup | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.stack = QStackedWidget(self)
        self.grid_view = TrackGridView(cover_cache, self)
        self.list_view = TrackListView(cover_cache, self)

        self.empty_library = EmptyState(
            "music",
            "还没有音乐",
            "选择一个音乐文件夹，Lilt 会把里面的歌收进来。",
            "选择音乐文件夹",
            primary=True,
            parent=self,
        )
        self.empty_library.action.connect(self.request_add_folder)

        self.empty_results = EmptyState(
            "search",
            "未找到匹配的曲目",
            "换个关键词，或者重置筛选条件。",
            "重置筛选条件",
            parent=self,
        )
        self.empty_results.action.connect(self.reset_filters_requested)

        self.stack.addWidget(self.grid_view)
        self.stack.addWidget(self.list_view)
        self.stack.addWidget(self.empty_library)
        self.stack.addWidget(self.empty_results)
        layout.addWidget(self.stack)

        self.grid_view.activated_row.connect(self.track_activated)
        self.list_view.activated_row.connect(self.track_activated)
        self.grid_view.favorite_toggled.connect(self.favorite_toggled)
        self.list_view.favorite_toggled.connect(self.favorite_toggled)

    # ── 数据 ──────────────────────────────────────────

    def set_library_empty(self, empty: bool) -> None:
        if empty == self._library_empty:
            return
        self._library_empty = empty
        self._refresh()

    def set_tracks(self, tracks: list[Track]) -> None:
        self._all_tracks = list(tracks)
        self._refresh()

    def tracks(self) -> list[Track]:
        return list(self._ordered)

    def set_playing_state(self, track_id: str, playing: bool) -> None:
        self.grid_view.set_playing_state(track_id, playing)
        self.list_view.set_playing(track_id, playing)

    def locate(self, track_id: str) -> bool:
        row = next((i for i, track in enumerate(self._ordered) if track.id == track_id), -1)
        if row < 0:
            return False
        view = self.list_view if self._mode == "list" else self.grid_view
        index = view.model().index(row, 0)
        view.setCurrentIndex(index)
        view.scrollTo(index, QAbstractItemView.ScrollHint.PositionAtCenter)
        view.setFocus()
        return True

    # ── 筛选与排序 ────────────────────────────────────

    def set_favorites_only(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if enabled == self._favorites_only:
            return
        self._favorites_only = enabled
        self._refresh()

    def favorites_only(self) -> bool:
        return self._favorites_only

    def set_sort_mode(self, mode: str, *, reshuffle: bool = False) -> None:
        mode = mode if mode in SORT_MODES else "name"
        changed = mode != self._sort_mode
        if not changed and not reshuffle:
            return
        self._sort_mode = mode
        if mode == "random" and (changed or reshuffle):
            self._shuffle_keys.clear()
        self._refresh()
        if changed:
            self.sort_mode_changed.emit(mode)

    def sort_mode(self) -> str:
        return self._sort_mode

    def set_mode(self, mode: str) -> None:
        mode = "list" if mode == "list" else "grid"
        if mode == self._mode:
            return
        self._mode = mode
        if self._view_fade_group is not None:
            self._view_fade_group.stop()
            self._view_fade_group.deleteLater()
            self._view_fade_group = None
            self.stack.setGraphicsEffect(None)
        if self.isVisible() and self.stack.currentWidget() in (self.grid_view, self.list_view):
            self._fade_mode_switch()
        else:
            self._refresh()
        self.view_mode_changed.emit(mode)

    def _fade_mode_switch(self) -> None:
        effect = QGraphicsOpacityEffect(self.stack)
        effect.setOpacity(1.0)
        self.stack.setGraphicsEffect(effect)

        fade_out = QPropertyAnimation(effect, b"opacity", self)
        fade_out.setDuration(70)
        fade_out.setStartValue(1.0)
        fade_out.setEndValue(0.0)
        fade_out.setEasingCurve(QEasingCurve.Type.OutCubic)

        fade_in = QPropertyAnimation(effect, b"opacity", self)
        fade_in.setDuration(70)
        fade_in.setStartValue(0.0)
        fade_in.setEndValue(1.0)
        fade_in.setEasingCurve(QEasingCurve.Type.OutCubic)

        group = QSequentialAnimationGroup(self)
        group.addAnimation(fade_out)
        group.addAnimation(fade_in)
        fade_out.finished.connect(self._refresh)

        def finished() -> None:
            self.stack.setGraphicsEffect(None)
            self._view_fade_group = None
            group.deleteLater()

        group.finished.connect(finished)
        self._view_fade_group = group
        group.start()

    def mode(self) -> str:
        return self._mode

    # ── 内部 ──────────────────────────────────────────

    def _ensure_shuffle_keys(self) -> None:
        ids = {track.id for track in self._all_tracks}
        self._shuffle_keys = {key: value for key, value in self._shuffle_keys.items() if key in ids}
        for track in self._all_tracks:
            if track.id not in self._shuffle_keys:
                self._shuffle_keys[track.id] = random.random()

    def _refresh(self) -> None:
        base = self._all_tracks
        if self._favorites_only:
            base = [track for track in base if track.favorite]
        self._tracks = list(base)

        if self._sort_mode == "random":
            self._ensure_shuffle_keys()
        self._ordered = sort_tracks(self._tracks, self._sort_mode, self._shuffle_keys)

        self.grid_view.set_tracks(self._ordered)
        self.list_view.set_tracks(self._ordered)

        if not self._ordered:
            if self._library_empty and not self._favorites_only:
                self.stack.setCurrentWidget(self.empty_library)
            elif self._favorites_only:
                self.empty_results.set_icon("heart")
                self.empty_results.set_content(
                    "还没有收藏",
                    "在悬浮播放坞点一下 ♥，喜欢的歌就会出现在这里。",
                )
                self.empty_results.button.setText("显示全部歌曲")
                self.stack.setCurrentWidget(self.empty_results)
            else:
                self.empty_results.set_icon("search")
                self.empty_results.set_content(
                    "未找到匹配的曲目",
                    "换个关键词，或者重置筛选条件。",
                )
                self.empty_results.button.setText("重置筛选条件")
                self.stack.setCurrentWidget(self.empty_results)
            return

        self.stack.setCurrentWidget(self.list_view if self._mode == "list" else self.grid_view)
