"""右侧悬浮工具栏：搜索、排序、视图、收藏筛选、设置。"""

from __future__ import annotations

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QParallelAnimationGroup,
    QPoint,
    QPropertyAnimation,
    QRect,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..core.sorting import SORT_MODES
from .icons import icon
from .theme import COLORS
from .widgets.elided_label import ElidedLabel
from .widgets.queue_panel import QueuePanel

SORT_TITLES = {"name": "名称 (A–Z)", "artist": "艺术家 (A–Z)", "random": "随机"}


def _dpr() -> float:
    screen = QApplication.primaryScreen()
    return screen.devicePixelRatio() if screen else 1.0


class Dock(QFrame):
    search_changed = Signal(str)
    sort_selected = Signal(str)
    view_clicked = Signal()
    favorites_clicked = Signal()
    locate_clicked = Signal()
    popover_changed = Signal(bool)
    queue_index_selected = Signal(int)
    add_folder_requested = Signal()
    remove_folder_requested = Signal(str)
    rescan_requested = Signal()

    def __init__(self, root: QWidget, parent: QWidget | None = None) -> None:
        super().__init__(parent or root)
        self.setObjectName("dock")
        self._root = root
        self._sort_mode = "name"
        self._view_mode = "grid"
        self._favorites = False
        self._panel_anims: dict[QWidget, QParallelAnimationGroup] = {}
        self._home: QPoint | None = None
        self._dock_anim: QParallelAnimationGroup | None = None
        self._dock_anim_mode: str | None = None
        self._popovers_open = False
        self._hover_close_timer = QTimer(self)
        self._hover_close_timer.setInterval(120)
        self._hover_close_timer.timeout.connect(self._check_auto_close)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(4)

        self.search_btn = self._button("search")
        self.sort_btn = self._button("sort")
        self.view_btn = self._button("library")
        self.queue_btn = self._button("playlist")

        separator = QFrame(self)
        separator.setFixedSize(24, 1)
        separator.setStyleSheet("background: rgba(255,255,255,10%); border: none;")

        self.fav_btn = self._button("heart", favorite=True)
        self.locate_btn = self._button("locate")
        self.settings_btn = self._button("gear")

        for widget in (
            self.search_btn,
            self.sort_btn,
            self.queue_btn,
            self.settings_btn,
        ):
            layout.addWidget(widget, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(separator, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self.view_btn, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self.fav_btn, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addWidget(self.locate_btn, 0, Qt.AlignmentFlag.AlignHCenter)

        # 浮层（挂在根窗口上，能超出工具栏范围）
        self.search_panel = QFrame(root)
        self.search_panel.setObjectName("searchPanel")
        self.search_panel.setFixedSize(158, 32)
        search_layout = QHBoxLayout(self.search_panel)
        search_layout.setContentsMargins(0, 0, 0, 0)
        self.search_input = QLineEdit(self.search_panel)
        self.search_input.setObjectName("dockSearch")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.setFixedHeight(32)
        self.search_input.textChanged.connect(self.search_changed)
        search_layout.addWidget(self.search_input)
        self.search_panel.hide()

        self.sort_panel = QFrame(root)
        self.sort_panel.setObjectName("popover")
        self.sort_panel.setFixedWidth(152)
        sort_layout = QVBoxLayout(self.sort_panel)
        sort_layout.setContentsMargins(4, 4, 4, 4)
        sort_layout.setSpacing(2)
        self._sort_buttons: dict[str, QPushButton] = {}
        for mode in SORT_MODES:
            button = QPushButton(SORT_TITLES[mode], self.sort_panel)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setObjectName("sortOption")
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, value=mode: self._choose_sort(value))
            self._sort_buttons[mode] = button
            sort_layout.addWidget(button)
        self.sort_panel.adjustSize()
        self.sort_panel.hide()

        self.settings_panel = QFrame(root)
        self.settings_panel.setObjectName("popover")
        self.settings_panel.setFixedWidth(264)
        settings_layout = QVBoxLayout(self.settings_panel)
        settings_layout.setContentsMargins(6, 6, 6, 6)
        settings_layout.setSpacing(6)

        header = QHBoxLayout()
        header.setSpacing(4)
        folder_icon = QLabel(self.settings_panel)
        folder_icon.setPixmap(icon("folder", "#E8C47C", 13, _dpr()).pixmap(13, 13))
        title = QLabel("音乐文件夹", self.settings_panel)
        title.setObjectName("panelTitle")
        self.scan_chip = QPushButton("扫描", self.settings_panel)
        self.scan_chip.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.scan_chip.setObjectName("menuChip")
        self.scan_chip.setCursor(Qt.CursorShape.PointingHandCursor)
        self.scan_chip.clicked.connect(self.rescan_requested)
        self.add_chip = QPushButton("添加", self.settings_panel)
        self.add_chip.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.add_chip.setObjectName("menuChip")
        self.add_chip.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_chip.clicked.connect(self.add_folder_requested)
        self.collapse_btn = QPushButton("▾", self.settings_panel)
        self.collapse_btn.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.collapse_btn.setFixedSize(20, 20)
        self.collapse_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.collapse_btn.setStyleSheet(
            "background: transparent; border: none; color: rgba(255,255,255,45%);font-size: 10px;"
        )
        self.collapse_btn.clicked.connect(self._toggle_folders)

        header.addWidget(folder_icon)
        header.addWidget(title, 1)
        header.addWidget(self.scan_chip)
        header.addWidget(self.add_chip)
        header.addWidget(self.collapse_btn)
        settings_layout.addLayout(header)

        self.folder_container = QWidget(self.settings_panel)
        self.folder_layout = QVBoxLayout(self.folder_container)
        self.folder_layout.setContentsMargins(16, 0, 4, 0)
        self.folder_layout.setSpacing(4)
        settings_layout.addWidget(self.folder_container)

        self.stat_label = QLabel("已检索 0 首曲目 · 0.0 GB", self.settings_panel)
        self.stat_label.setObjectName("settingsStat")
        separator2 = QFrame(self.settings_panel)
        separator2.setFixedHeight(1)
        separator2.setStyleSheet("background: rgba(255,255,255,6%); border: none;")
        settings_layout.addWidget(separator2)
        settings_layout.addWidget(self.stat_label)
        self.settings_panel.hide()

        self.queue_panel = QueuePanel(root)
        self.queue_panel.track_clicked.connect(self.queue_index_selected)
        self.queue_panel.hide()

        self.search_btn.clicked.connect(self._toggle_search)
        self.sort_btn.clicked.connect(self._toggle_sort)
        self.view_btn.clicked.connect(self._toggle_view_action)
        self.queue_btn.clicked.connect(self._toggle_queue)
        self.fav_btn.clicked.connect(self._toggle_favorites_action)
        self.locate_btn.clicked.connect(self._locate_current)
        self.settings_btn.clicked.connect(self._toggle_settings)

        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    # ── 状态 ──────────────────────────────────────────

    def anchor_to(self, x: int, y: int, width: int, height: int) -> None:
        self._home = QPoint(x, y)
        self.setFixedWidth(width)
        if self._dock_anim is None:
            self.setGeometry(x, y, width, height)

    @property
    def is_concealing(self) -> bool:
        return self._dock_anim_mode == "conceal"

    def reveal(self) -> None:
        if self._dock_anim_mode == "reveal" and self.isVisible():
            return
        if self._home is None:
            self._home = QPoint(self.pos())
        self._stop_dock_anim()
        was_visible = self.isVisible()
        if not was_visible:
            self.show()
        self.raise_()
        if was_visible and self.pos() == self._home and self.graphicsEffect() is None:
            return

        effect = QGraphicsOpacityEffect(self)
        effect.setOpacity(0.0)
        self.setGraphicsEffect(effect)
        self.move(self._home.x() + 8, self._home.y())
        group = QParallelAnimationGroup(self)

        fade = QPropertyAnimation(effect, b"opacity", self)
        fade.setDuration(160)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        group.addAnimation(fade)

        slide = QPropertyAnimation(self, b"pos", self)
        slide.setDuration(160)
        slide.setStartValue(QPoint(self._home.x() + 8, self._home.y()))
        slide.setEndValue(self._home)
        slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        group.addAnimation(slide)

        def finished() -> None:
            self.setGraphicsEffect(None)
            self.move(self._home)
            self._dock_anim = None
            self._dock_anim_mode = None
            group.deleteLater()

        group.finished.connect(finished)
        self._dock_anim = group
        self._dock_anim_mode = "reveal"
        group.start()

    def conceal(self) -> None:
        if not self.isVisible() or self._dock_anim_mode == "conceal":
            return
        if self._home is None:
            self._home = QPoint(self.pos())
        self._stop_dock_anim()
        effect = QGraphicsOpacityEffect(self)
        effect.setOpacity(1.0)
        self.setGraphicsEffect(effect)
        group = QParallelAnimationGroup(self)

        fade = QPropertyAnimation(effect, b"opacity", self)
        fade.setDuration(160)
        fade.setStartValue(1.0)
        fade.setEndValue(0.0)
        fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        group.addAnimation(fade)

        slide = QPropertyAnimation(self, b"pos", self)
        slide.setDuration(160)
        slide.setStartValue(self.pos())
        slide.setEndValue(QPoint(self._home.x() + 8, self._home.y()))
        slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        group.addAnimation(slide)

        def finished() -> None:
            self.setGraphicsEffect(None)
            self.hide()
            self.move(self._home)
            self._dock_anim = None
            self._dock_anim_mode = None
            group.deleteLater()

        group.finished.connect(finished)
        self._dock_anim = group
        self._dock_anim_mode = "conceal"
        group.start()

    def _stop_dock_anim(self) -> None:
        if self._dock_anim is not None:
            self._dock_anim.stop()
            self._dock_anim.deleteLater()
            self._dock_anim = None
        self._dock_anim_mode = None
        self.setGraphicsEffect(None)

    def finish_conceal(self) -> None:
        if self._dock_anim is None:
            return
        self._dock_anim.stop()
        self._dock_anim.deleteLater()
        self._dock_anim = None
        self._dock_anim_mode = None
        self.setGraphicsEffect(None)
        self.hide()
        if self._home is not None:
            self.move(self._home)

    def set_view_mode(self, mode: str) -> None:
        self._view_mode = mode
        name = "list" if mode == "grid" else "library"
        self.view_btn.setIcon(icon(name, COLORS["muted"], 20, _dpr()))

    def set_sort_mode(self, mode: str) -> None:
        self._sort_mode = mode
        for key, button in self._sort_buttons.items():
            button.setProperty("active", key == mode)
            button.style().unpolish(button)
            button.style().polish(button)

    def set_favorites(self, active: bool) -> None:
        self._favorites = active
        self.fav_btn.setIcon(
            icon(
                "heart_filled" if active else "heart",
                COLORS["rose"] if active else COLORS["muted"],
                20,
                _dpr(),
            )
        )
        self.fav_btn.setProperty("active", active)
        self.fav_btn.style().unpolish(self.fav_btn)
        self.fav_btn.style().polish(self.fav_btn)

    def set_folders(self, folders: list[str]) -> None:
        while self.folder_layout.count():
            item = self.folder_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        if not folders:
            empty = QLabel("尚未添加音乐文件夹", self.folder_container)
            empty.setObjectName("settingsStat")
            empty.setContentsMargins(4, 4, 4, 4)
            self.folder_layout.addWidget(empty)
        else:
            for path in folders:
                self.folder_layout.addWidget(self._folder_row(path))
        self.settings_panel.adjustSize()

    def _folder_row(self, path: str) -> QWidget:
        row = QFrame(self.folder_container)
        row.setObjectName("folderRow")
        layout = QHBoxLayout(row)
        layout.setContentsMargins(10, 6, 4, 6)
        layout.setSpacing(4)
        label = ElidedLabel(path, row)
        label.setObjectName("folderPath")
        remove = QPushButton("移除", row)
        remove.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        remove.setObjectName("removeFolder")
        remove.setCursor(Qt.CursorShape.PointingHandCursor)
        remove.clicked.connect(
            lambda _checked=False, value=path: self.remove_folder_requested.emit(value)
        )
        layout.addWidget(label, 1)
        layout.addWidget(remove)
        return row

    def set_indexed(self, count: int, total_bytes: int) -> None:
        gigabytes = total_bytes / (1024**3)
        self.stat_label.setText(f"已检索 {count} 首曲目 · {gigabytes:.1f} GB")

    def set_queue(self, tracks, current: int, playing: bool) -> None:
        self.queue_panel.set_queue(tracks, current, playing)

    def set_search_text(self, text: str) -> None:
        self.search_input.blockSignals(True)
        self.search_input.setText(text)
        self.search_input.blockSignals(False)

    def open_search(self) -> None:
        self.close_popovers(except_widget=self.search_panel)
        self._place(self.search_panel, self.search_btn, center=True)
        self._reveal_panel(self.search_panel, self.search_panel.x(), self.search_panel.y())
        self.search_input.setFocus(Qt.FocusReason.ShortcutFocusReason)
        self.search_input.selectAll()

    def _reveal_panel(self, panel: QWidget, x: int, y: int) -> None:
        previous = self._panel_anims.pop(panel, None)
        if previous is not None:
            previous.stop()
            previous.deleteLater()
        panel.setGraphicsEffect(None)

        effect = QGraphicsOpacityEffect(panel)
        effect.setOpacity(0.0)
        panel.setGraphicsEffect(effect)
        panel.move(x + 6, y)
        panel.show()
        panel.raise_()
        self._notify_popover_state()

        group = QParallelAnimationGroup(panel)
        fade = QPropertyAnimation(effect, b"opacity", panel)
        fade.setDuration(120)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        group.addAnimation(fade)

        slide = QPropertyAnimation(panel, b"pos", panel)
        slide.setDuration(120)
        slide.setStartValue(QPoint(x + 6, y))
        slide.setEndValue(QPoint(x, y))
        slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        group.addAnimation(slide)

        def finished() -> None:
            panel.setGraphicsEffect(None)
            panel.move(x, y)
            self._panel_anims.pop(panel, None)
            group.deleteLater()

        group.finished.connect(finished)
        self._panel_anims[panel] = group
        group.start()

    def _hide_panel(self, panel: QWidget) -> None:
        group = self._panel_anims.pop(panel, None)
        if group is not None:
            group.stop()
            group.deleteLater()
        panel.setGraphicsEffect(None)
        panel.hide()
        self._notify_popover_state()

    def close_popovers(self, except_widget: QWidget | None = None) -> None:
        for panel in (
            self.search_panel,
            self.sort_panel,
            self.settings_panel,
            self.queue_panel,
        ):
            if panel is not except_widget:
                self._hide_panel(panel)
        if except_widget is not self.search_panel:
            self.search_input.clear()

    # ── 交互 ──────────────────────────────────────────

    def _button(self, name: str, favorite: bool = False) -> QPushButton:
        button = QPushButton(self)
        button.setObjectName("dockBtnFav" if favorite else "dockBtn")
        button.setFixedSize(40, 40)
        button.setIconSize(QSize(20, 20))
        button.setIcon(icon(name, COLORS["muted"], 20, _dpr()))
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return button

    def _toggle_search(self) -> None:
        if self.search_panel.isVisible():
            self._hide_panel(self.search_panel)
            self.search_input.clear()
        else:
            self.open_search()

    def _toggle_sort(self) -> None:
        if self.sort_panel.isVisible():
            self._hide_panel(self.sort_panel)
            return
        self.close_popovers(except_widget=self.sort_panel)
        self._place(self.sort_panel, self.sort_btn, center=True)
        self._reveal_panel(self.sort_panel, self.sort_panel.x(), self.sort_panel.y())

    def _toggle_queue(self) -> None:
        if self.queue_panel.isVisible():
            self._hide_panel(self.queue_panel)
            return
        self.close_popovers(except_widget=self.queue_panel)
        self.queue_panel.ensure_built()
        self.queue_panel.adjustSize()
        top = self.y() + (self.height() - self.queue_panel.height()) // 2
        x = self.x() - self.queue_panel.width() - 8
        self._root_geometry(self.queue_panel, x, top)
        self._reveal_panel(self.queue_panel, self.queue_panel.x(), self.queue_panel.y())
        self.queue_panel.scroll_to_current()

    def _toggle_settings(self) -> None:
        if self.settings_panel.isVisible():
            self._hide_panel(self.settings_panel)
            return
        self.close_popovers(except_widget=self.settings_panel)
        self.settings_panel.adjustSize()
        top = self.y() + (self.height() - self.settings_panel.height()) // 2
        x = self.x() - self.settings_panel.width() - 8
        self._root_geometry(self.settings_panel, x, top)
        self._reveal_panel(self.settings_panel, self.settings_panel.x(), self.settings_panel.y())

    def _choose_sort(self, mode: str) -> None:
        self.sort_selected.emit(mode)
        self._hide_panel(self.sort_panel)

    def _toggle_view_action(self) -> None:
        self.close_popovers()
        self.view_clicked.emit()

    def _toggle_favorites_action(self) -> None:
        self.close_popovers()
        self.favorites_clicked.emit()

    def _locate_current(self) -> None:
        self.close_popovers()
        self.locate_clicked.emit()

    def _notify_popover_state(self) -> None:
        open_ = any(
            panel.isVisible()
            for panel in (
                self.search_panel,
                self.sort_panel,
                self.settings_panel,
                self.queue_panel,
            )
        )
        if open_ == self._popovers_open:
            return
        self._popovers_open = open_
        if open_:
            self._hover_close_timer.start()
        else:
            self._hover_close_timer.stop()
        self.popover_changed.emit(open_)

    def raise_popovers(self) -> None:
        for panel in (
            self.search_panel,
            self.sort_panel,
            self.settings_panel,
            self.queue_panel,
        ):
            if panel.isVisible():
                panel.raise_()

    def _within_keep_zone(self, global_pos: QPoint) -> bool:
        margin = 80
        for widget in (
            self,
            self.search_panel,
            self.sort_panel,
            self.settings_panel,
            self.queue_panel,
        ):
            if not widget.isVisible():
                continue
            rect = QRect(widget.mapToGlobal(QPoint(0, 0)), widget.size())
            if rect.adjusted(-margin, -margin, margin, margin).contains(global_pos):
                return True
        return False

    def _check_auto_close(self) -> None:
        if not self._popovers_open:
            self._hover_close_timer.stop()
            return
        if QApplication.mouseButtons() != Qt.MouseButton.NoButton:
            return
        if QApplication.activeModalWidget() is not None:
            return
        if self.search_panel.isVisible() and (
            self.search_input.hasFocus() or bool(self.search_input.text())
        ):
            return
        if not self._within_keep_zone(QCursor.pos()):
            self.close_popovers()

    def _toggle_folders(self) -> None:
        visible = not self.folder_container.isVisible()
        self.folder_container.setVisible(visible)
        self.collapse_btn.setText("▾" if visible else "▸")
        self.settings_panel.adjustSize()

    def _place(self, panel: QWidget, anchor: QWidget, center: bool = False) -> None:
        origin = anchor.mapTo(self._root, QPoint(0, 0))
        x = self.x() - panel.width() - 8
        y = origin.y() + anchor.height() // 2 - panel.height() // 2
        self._root_geometry(panel, x, y)

    def _root_geometry(self, panel: QWidget, x: int, y: int) -> None:
        x = max(8, min(x, self._root.width() - panel.width() - 8))
        y = max(8, min(y, self._root.height() - panel.height() - 8))
        panel.move(x, y)

    def eventFilter(self, obj, event) -> bool:
        if event.type() != QEvent.Type.MouseButtonPress:
            return False
        if not (
            self.sort_panel.isVisible()
            or self.settings_panel.isVisible()
            or self.queue_panel.isVisible()
            or self.search_panel.isVisible()
        ):
            return False
        try:
            global_pos = event.globalPosition().toPoint()
        except AttributeError:
            return False
        for panel in (
            self.sort_panel,
            self.settings_panel,
            self.search_panel,
            self.queue_panel,
        ):
            if panel.isVisible() and panel.rect().contains(panel.mapFromGlobal(global_pos)):
                return False
        if self.rect().contains(self.mapFromGlobal(global_pos)):
            return False
        if self.search_panel.isVisible():
            # 搜索时保留结果视图，让单击选中、双击播放都能落到歌曲上
            self._hide_panel(self.sort_panel)
            self._hide_panel(self.settings_panel)
            self._hide_panel(self.queue_panel)
            return False
        self._hide_panel(self.sort_panel)
        self._hide_panel(self.settings_panel)
        self._hide_panel(self.queue_panel)
        self._hide_panel(self.search_panel)
        self.search_input.clear()
        return False
