"""主窗口：圆角氛围窗口 + 悬浮工具栏 + 悬浮播放坞。"""

from __future__ import annotations

import os
import time

from PySide6.QtCore import QEvent, QObject, QPoint, QSize, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QColor, QCursor
from PySide6.QtWidgets import (
    QApplication,
    QFileDialog,
    QLineEdit,
    QVBoxLayout,
    QWidget,
)

from .. import APP_NAME
from ..core.library import Library
from ..core.models import Track
from ..core.player import PlayerService
from ..core.store import Store
from .ambient import AmbientFrame
from .cover_cache import CoverCache, track_colors
from .dock import Dock
from .player_bar import PlayerBar
from .title_bar import TitleBar
from .views.library_view import LibraryView
from .widgets.toast import Toast

DEFAULT_PRIMARY = QColor("#38BDF8")
DEFAULT_SECONDARY = QColor("#818CF8")


class _DockWatcher(QObject):
    """鼠标靠近右边缘时把工具栏叫出来。"""

    def __init__(self, window: MainWindow) -> None:
        super().__init__(window)
        self.window = window

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.MouseMove:
            try:
                global_pos = event.globalPosition().toPoint()
            except AttributeError:
                return False
            self.window.consider_dock(global_pos)
        return False


class _ShortcutFilter(QObject):
    """窗口内快捷键；输入框聚焦时让出普通按键。"""

    def __init__(self, window: MainWindow) -> None:
        super().__init__(window)
        self.window = window

    def eventFilter(self, obj: QObject, event: QEvent) -> bool:
        if event.type() != QEvent.Type.KeyPress:
            return False
        if not isinstance(obj, QWidget) or obj.window() is not self.window:
            return False

        key = event.key()
        ctrl = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier)
        focus = QApplication.focusWidget()
        editing = isinstance(focus, QLineEdit) or isinstance(obj, QLineEdit)

        if key == Qt.Key.Key_F and ctrl:
            self.window.open_search()
            return True
        if key == Qt.Key.Key_Escape:
            return self.window.handle_escape()
        if editing:
            return False

        plain = not (
            event.modifiers()
            & (
                Qt.KeyboardModifier.ControlModifier
                | Qt.KeyboardModifier.AltModifier
                | Qt.KeyboardModifier.MetaModifier
            )
        )
        if plain:
            if key == Qt.Key.Key_W:
                self.window.adjust_volume(0.05)
                return True
            if key == Qt.Key.Key_S:
                self.window.adjust_volume(-0.05)
                return True
            if key == Qt.Key.Key_A:
                self.window.player.previous()
                return True
            if key == Qt.Key.Key_D:
                self.window.player.next()
                return True
            if key == Qt.Key.Key_F:
                self.window._toggle_favorite()
                return True
            if key == Qt.Key.Key_Q:
                self.window._cycle_playback_mode()
                return True

        if key == Qt.Key.Key_Space:
            self.window.player.toggle()
            return True
        if key == Qt.Key.Key_Left:
            self.window.seek_relative(-5000)
            return True
        if key == Qt.Key.Key_Right and ctrl:
            self.window.player.next()
            return True
        if key == Qt.Key.Key_Right:
            self.window.seek_relative(5000)
            return True
        if key == Qt.Key.Key_Up:
            self.window.adjust_volume(0.05)
            return True
        if key == Qt.Key.Key_Down:
            self.window.adjust_volume(-0.05)
            return True
        return False


class MainWindow(QWidget):
    NORMAL_SIZE = QSize(1000, 700)

    def __init__(self, store: Store | None = None, *, auto_scan: bool = True) -> None:
        super().__init__(None, Qt.WindowType.FramelessWindowHint | Qt.WindowType.Window)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowTitle(APP_NAME)
        self.setFixedSize(self.NORMAL_SIZE)

        self.store = store or Store()
        self.state = self.store.load_state()
        self.library = Library(self.store)
        self.player = PlayerService()
        self.cover_cache = CoverCache(self.store.covers_dir)

        self._search = ""
        self._favorites = False
        self._view_mode = self.state.settings.view_mode
        self._sort_mode = self.state.settings.sort_mode
        self._restore_pending = bool(self.state.settings.last_track_id)
        self._auto_located = False

        self.root = AmbientFrame(self)
        self.root.setMouseTracking(True)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self.root)

        root_layout = QVBoxLayout(self.root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        self.title_bar = TitleBar(self.root)
        root_layout.addWidget(self.title_bar)

        self.library_view = LibraryView(self.cover_cache, self.root)
        self.library_view.setMouseTracking(True)
        root_layout.addWidget(self.library_view, 1)

        self.player_bar = PlayerBar(self.root)
        self.player_bar.set_cover_cache(self.cover_cache)
        self.dock = Dock(self.root)
        self.dock.setFixedWidth(56)
        self.toast = Toast(self.root)

        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(self._save_state_now)

        self._dock_grace_until = time.monotonic() + 3.0
        self._dock_timer = QTimer(self)
        self._dock_timer.setInterval(60)
        self._dock_timer.timeout.connect(self._watch_dock)
        self._dock_timer.start()

        self._connect()
        self._apply_saved_settings()
        self._refresh_library()
        self.root.set_ambient(DEFAULT_PRIMARY, DEFAULT_SECONDARY)
        self._restore_last_playback()
        self._sync_queue_panel()

        self._shortcuts = _ShortcutFilter(self)
        self._dock_watcher = _DockWatcher(self)
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self._shortcuts)
            app.installEventFilter(self._dock_watcher)

        if auto_scan and not self.library.tracks and self.state.settings.music_dirs:
            QTimer.singleShot(300, self._scan_saved_dirs)

    # ── 装配 ──────────────────────────────────────────

    def _connect(self) -> None:
        self.library_view.request_add_folder.connect(self._choose_folder)
        self.library_view.reset_filters_requested.connect(self.reset_filters)
        self.library_view.track_activated.connect(self._play_row)
        self.library_view.favorite_toggled.connect(self._toggle_favorite_by_id)
        self.library_view.view_mode_changed.connect(self._on_view_mode_changed)
        self.library_view.sort_mode_changed.connect(self._on_sort_mode_changed)

        self.dock.search_changed.connect(self._on_search_changed)
        self.dock.sort_selected.connect(self._on_sort_selected)
        self.dock.view_clicked.connect(self._toggle_view)
        self.dock.queue_index_selected.connect(self._play_queue_index)
        self.dock.locate_clicked.connect(self._locate_current)
        self.dock.popover_changed.connect(self._on_popovers_changed)
        self.dock.favorites_clicked.connect(self._toggle_favorites)
        self.dock.add_folder_requested.connect(self._choose_folder)
        self.dock.remove_folder_requested.connect(self._remove_folder)
        self.dock.rescan_requested.connect(self._rescan_library)

        self.library.changed.connect(self._refresh_library)
        self.library.favorite_changed.connect(self._on_favorite_changed)
        self.library.scan_started.connect(self._on_scan_started)
        self.library.scan_finished.connect(self._on_scan_finished)
        self.library.scan_failed.connect(self._on_scan_failed)

        self.player.track_changed.connect(self._on_track_changed)
        self.player.position_changed.connect(self.player_bar.set_position)
        self.player.duration_changed.connect(self.player_bar.set_duration)
        self.player.playing_changed.connect(self._on_playing_changed)
        self.player.mode_changed.connect(self._on_mode_changed)
        self.player.queue_changed.connect(self._sync_queue_panel)
        self.player.volume_changed.connect(self._on_volume_changed)
        self.player.error.connect(self._on_player_error)

        self.player_bar.play_clicked.connect(self.player.toggle)
        self.player_bar.previous_clicked.connect(self.player.previous)
        self.player_bar.next_clicked.connect(self.player.next)
        self.player_bar.seek_requested.connect(self.player.seek)
        self.player_bar.volume_changed.connect(self.player.set_volume)
        self.player_bar.mode_change_requested.connect(self._cycle_playback_mode)
        self.player_bar.favorite_clicked.connect(self._toggle_favorite)

    def _apply_saved_settings(self) -> None:
        settings = self.state.settings
        self.player.set_volume(settings.volume)
        self.player.set_mode(settings.playback_mode)
        self.player_bar.set_volume(settings.volume)
        self.player_bar.set_mode(settings.playback_mode)
        self.dock.set_view_mode(self._view_mode)
        self.dock.set_sort_mode(self._sort_mode)
        self.dock.set_favorites(False)

    # ── 布局 ──────────────────────────────────────────

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._place_overlays()
        if self.toast.isVisible():
            self.toast._reposition()

    def _place_overlays(self) -> None:
        width = self.root.width()
        height = self.root.height()

        player_width = min(460, width - 40)
        player_height = self.player_bar.height()
        self.player_bar.setGeometry(
            (width - player_width) // 2,
            height - 16 - player_height,
            player_width,
            player_height,
        )

        dock_width = 56
        dock_height = self.dock.sizeHint().height()
        self.dock.anchor_to(
            width - 12 - dock_width,
            (height - dock_height) // 2,
            dock_width,
            dock_height,
        )

        self.player_bar.raise_()
        self.dock.raise_()
        self.toast.raise_()

    # ── 工具栏自动收起 ────────────────────────────────

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._place_overlays()
        self._dock_grace_until = time.monotonic() + 3.0
        self._show_dock()
        if not self._auto_located:
            QTimer.singleShot(0, self._locate_playing_song)

    def _show_dock(self) -> None:
        self.dock.reveal()
        self.dock.raise_()

    def consider_dock(self, global_pos) -> None:
        if not self.isVisible():
            return
        local = self.root.mapFromGlobal(global_pos)
        if self.root.rect().contains(local) and local.x() >= self.root.width() - 180:
            self._show_dock()

    def _watch_dock(self) -> None:
        if not self.isVisible():
            return
        self.update_dock_for_pointer(self.root.mapFromGlobal(QCursor.pos()))

    def update_dock_for_pointer(self, local: QPoint) -> None:
        popovers_open = (
            self.dock.search_panel.isVisible()
            or self.dock.sort_panel.isVisible()
            or self.dock.settings_panel.isVisible()
            or self.dock.queue_panel.isVisible()
        )
        inside = self.root.rect().contains(local)
        near_edge = inside and local.x() >= self.root.width() - 180

        if near_edge or popovers_open or self.dock.underMouse():
            self._show_dock()
            return

        if not self.dock.isVisible():
            return

        now = time.monotonic()
        if now < self._dock_grace_until:
            return
        if self.dock.is_concealing:
            return
        self.dock.close_popovers()
        self.dock.conceal()

    # ── 曲库 ──────────────────────────────────────────

    def _refresh_library(self) -> None:
        self.library_view.set_library_empty(not self.library.tracks)
        self.library_view.set_tracks(self.library.search(self._search))
        self.library_view.set_favorites_only(self._favorites)
        self.library_view.set_mode(self._view_mode)
        self.library_view.set_sort_mode(self._sort_mode)
        self.dock.set_folders(self.state.settings.music_dirs)
        total_bytes = sum(track.size for track in self.library.tracks)
        self.dock.set_indexed(len(self.library.tracks), total_bytes)
        self._sync_playing()

    def _sync_playing(self) -> None:
        current = self.player.current_track
        track_id = current.id if current is not None else ""
        self.library_view.set_playing_state(track_id, self.player.is_playing)

    def _play_queue_index(self, index: int) -> None:
        self._restore_pending = False
        self.player.play_index(index)

    def _locate_current(self) -> None:
        track = self.player.current_track
        if track is None:
            self.toast.show_message("还没有正在播放的歌曲")
            return
        if not any(item.id == track.id for item in self.library_view.tracks()):
            self._search = ""
            self._favorites = False
            self.dock.set_search_text("")
            self.dock.set_favorites(False)
            self.library_view.set_tracks(self.library.search(""))
            self.library_view.set_favorites_only(False)
        if not self.library_view.locate(track.id):
            self.toast.show_message("当前歌曲不在曲库里")

    def _locate_playing_song(self) -> None:
        if self._auto_located:
            return
        track = self.player.current_track
        if track is None:
            if not self._restore_pending:
                self._auto_located = True
            return
        if self.library_view.locate(track.id):
            self._auto_located = True

    def _sync_queue_panel(self) -> None:
        self.dock.set_queue(
            self.player.queue,
            self.player.current_index,
            self.player.is_playing,
        )

    def _play_row(self, row: int) -> None:
        tracks = self.library_view.tracks()
        if not (0 <= row < len(tracks)):
            return
        self._restore_pending = False
        track = tracks[row]
        current = self.player.current_track
        if current is not None and current.id == track.id:
            self.player.toggle()
            return
        self.player.play_queue(tracks, row)

    def _on_search_changed(self, text: str) -> None:
        if text == self._search:
            return
        self._search = text
        self.library_view.set_tracks(self.library.search(text))
        self.library_view.set_favorites_only(self._favorites)
        self.library_view.set_mode(self._view_mode)
        self.library_view.set_sort_mode(self._sort_mode)

    def reset_filters(self) -> None:
        self._search = ""
        self._favorites = False
        self._sort_mode = "name"
        self.dock.set_search_text("")
        self.dock.set_favorites(False)
        self.dock.set_sort_mode("name")
        self.library_view.set_tracks(self.library.search(""))
        self.library_view.set_favorites_only(False)
        self.library_view.set_sort_mode("name")
        self._schedule_save()

    # ── 视图 / 排序 / 收藏 ────────────────────────────

    def _toggle_view(self) -> None:
        self._view_mode = "list" if self._view_mode == "grid" else "grid"
        self.library_view.set_mode(self._view_mode)
        self.dock.set_view_mode(self._view_mode)
        self.state.settings.view_mode = self._view_mode
        self._schedule_save()

    def _on_view_mode_changed(self, mode: str) -> None:
        self._view_mode = mode
        self.dock.set_view_mode(mode)
        self.state.settings.view_mode = mode
        self._schedule_save()

    def _on_sort_selected(self, mode: str) -> None:
        self._sort_mode = mode
        self.library_view.set_sort_mode(mode, reshuffle=True)
        self.dock.set_sort_mode(mode)
        self.state.settings.sort_mode = mode
        self._schedule_save()

    def _on_sort_mode_changed(self, mode: str) -> None:
        self._sort_mode = mode
        self.dock.set_sort_mode(mode)
        self.state.settings.sort_mode = mode
        self._schedule_save()

    def _toggle_favorites(self) -> None:
        self._favorites = not self._favorites
        self.dock.set_favorites(self._favorites)
        self.library_view.set_favorites_only(self._favorites)

    def _toggle_favorite(self) -> None:
        track = self.player.current_track
        if track is None:
            return
        favorite = self.library.toggle_favorite(track.id)
        self.player_bar.set_favorite(favorite)

    def _toggle_favorite_by_id(self, track_id: str) -> None:
        track = self.library.get(track_id)
        if track is None:
            return
        favorite = self.library.toggle_favorite(track_id)
        current = self.player.current_track
        if current is not None and current.id == track_id:
            self.player_bar.set_favorite(favorite)

    def _on_favorite_changed(self, track: Track) -> None:
        current = self.player.current_track
        if current is not None and track.id == current.id:
            self.player_bar.set_favorite(track.favorite)
        if self._favorites:
            self.library_view.set_tracks(self.library.search(self._search))
            self.library_view.set_favorites_only(True)
        else:
            self.library_view.grid_view.viewport().update()
            self.library_view.list_view.viewport().update()

    # ── 播放 ──────────────────────────────────────────

    def _on_track_changed(self, track: Track | None) -> None:
        self.player_bar.set_track(track)
        if track is not None:
            self.state.settings.last_track_id = track.id
            self._schedule_save()
        self._update_ambient(track)
        self._sync_playing()
        self._sync_queue_panel()

    def _on_playing_changed(self, playing: bool) -> None:
        self.player_bar.set_playing(playing)
        self._sync_playing()
        self._sync_queue_panel()

    def _update_ambient(self, track: Track | None) -> None:
        if track is None:
            primary, secondary = DEFAULT_PRIMARY, DEFAULT_SECONDARY
        elif track.cover:
            primary, secondary = self.cover_cache.dominant_colors(track.cover)
        else:
            primary, secondary = track_colors(track.id)
        self.root.set_ambient(primary, secondary)
        self.player_bar.set_ambient(primary, secondary)

    def _on_mode_changed(self, mode: str) -> None:
        self.player_bar.set_mode(mode)
        self.state.settings.playback_mode = mode
        self._sync_queue_panel()
        self._schedule_save()

    def _on_popovers_changed(self, open_: bool) -> None:
        if open_:
            self.dock.raise_popovers()

    def _cycle_playback_mode(self) -> None:
        self.player.set_default_order(self.library_view.tracks())
        self.player.cycle_mode()

    def _on_volume_changed(self, volume: float) -> None:
        self.player_bar.set_volume(volume)
        self.state.settings.volume = volume
        self._schedule_save()

    def _on_player_error(self, message: str) -> None:
        self.toast.show_message(message)

    # ── 扫描 / 文件夹 ─────────────────────────────────

    def _scan_saved_dirs(self) -> None:
        if self.state.settings.music_dirs:
            self.library.start_scan(self.state.settings.music_dirs)

    def _choose_folder(self) -> None:
        start = (
            self.state.settings.music_dirs[0]
            if self.state.settings.music_dirs
            else QStandardPaths.writableLocation(QStandardPaths.StandardLocation.MusicLocation)
        )
        directory = QFileDialog.getExistingDirectory(self, "选择音乐文件夹", start or "")
        if not directory:
            return
        dirs = self.state.settings.music_dirs
        if not any(d.lower() == directory.lower() for d in dirs):
            dirs.append(directory)
            self._save_state_now()
        self.dock.set_folders(dirs)
        self.library.start_scan(dirs)

    def _remove_folder(self, directory: str) -> None:
        dirs = [d for d in self.state.settings.music_dirs if d.casefold() != directory.casefold()]
        if len(dirs) == len(self.state.settings.music_dirs):
            return
        self.state.settings.music_dirs = dirs
        self.dock.set_folders(dirs)
        self._save_state_now()

        current = self.player.current_track
        if current is not None:
            prefix = directory.rstrip("\\/").casefold() + os.sep
            if current.path.casefold().startswith(prefix):
                self.player.clear()

        self.library.stop_scan()
        if dirs:
            self.library.start_scan(dirs)
        else:
            self.library.clear()
            self.player.clear()
            self.toast.show_message("已移除所有音乐文件夹，曲库已清空")

    def _rescan_library(self) -> None:
        dirs = self.state.settings.music_dirs
        if not dirs:
            self.toast.show_message("还没有音乐文件夹，先添加一个")
            return
        if self.library.scanning:
            self.toast.show_message("正在扫描中…")
            return
        self.library.start_scan(dirs)

    def _on_scan_started(self) -> None:
        self.dock.scan_chip.setEnabled(False)
        self.dock.scan_chip.setText("扫描中")
        self.toast.show_message("开始扫描音乐文件夹…")

    def _on_scan_finished(self, count: int, elapsed: float) -> None:
        self.dock.scan_chip.setEnabled(True)
        self.dock.scan_chip.setText("扫描")
        self._restore_last_playback()
        self.toast.show_message(f"扫描完成：共 {count} 首，用时 {elapsed:.1f} 秒")

    def _on_scan_failed(self, message: str) -> None:
        self.dock.scan_chip.setEnabled(True)
        self.dock.scan_chip.setText("扫描")
        self.toast.show_message(message)

    # ── 快捷键 ────────────────────────────────────────

    def open_search(self) -> None:
        self._show_dock()
        self.dock.open_search()

    def handle_escape(self) -> bool:
        if (
            self.dock.search_panel.isVisible()
            or self.dock.sort_panel.isVisible()
            or self.dock.settings_panel.isVisible()
            or self.dock.queue_panel.isVisible()
        ):
            self.dock.close_popovers()
            return True
        return False

    def seek_relative(self, milliseconds: int) -> None:
        if self.player.current_track is None:
            return
        self.player.seek(max(0, self.player.position() + milliseconds))

    def adjust_volume(self, delta: float) -> None:
        self.player.set_volume(self.player.volume + delta)

    # ── 持久化 / 窗口 ─────────────────────────────────

    def _schedule_save(self) -> None:
        self._save_timer.start(400)

    def _restore_last_playback(self) -> None:
        if not self._restore_pending:
            return
        last_id = self.state.settings.last_track_id
        if not last_id:
            self._restore_pending = False
            return
        if not self.library.tracks:
            if not self.state.settings.music_dirs:
                self._restore_pending = False
            return
        track = self.library.get(last_id)
        if track is None:
            self.state.settings.last_track_id = ""
            self._restore_pending = False
            self._schedule_save()
            return
        tracks = self.library_view.tracks() or self.library.tracks
        index = next((i for i, item in enumerate(tracks) if item.id == last_id), -1)
        if index < 0:
            self._restore_pending = False
            return
        position = max(0, int(self.state.settings.last_position * 1000))
        self.player.play_queue(tracks, index, start_position_ms=position)
        self._restore_pending = False
        if self.isVisible():
            QTimer.singleShot(0, self._locate_playing_song)

    def _save_state_now(self) -> None:
        self.state.settings.last_position = self.player.position() / 1000
        self.store.save_state(self.state)

    def closeEvent(self, event) -> None:
        self._save_timer.stop()
        self.library.stop_scan()
        self._save_state_now()
        super().closeEvent(event)

    def toggle_maximize(self) -> None:
        if self.isMaximized():
            self.showNormal()
        else:
            self.setMinimumSize(0, 0)
            self.setMaximumSize(16777215, 16777215)
            self.showMaximized()

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.WindowStateChange:
            maximized = self.isMaximized() or self.isFullScreen()
            self.title_bar.set_maximized(maximized)
            self.root.set_corner_radius(0 if maximized else 20)
            if maximized:
                self.setMinimumSize(0, 0)
                self.setMaximumSize(16777215, 16777215)
            else:
                self.setFixedSize(self.NORMAL_SIZE)
        super().changeEvent(event)
