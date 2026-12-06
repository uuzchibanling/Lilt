"""单曲网格：封面卡片、悬浮喜欢、播放音律指示。"""

from __future__ import annotations

import math

from PySide6.QtCore import (
    QAbstractListModel,
    QElapsedTimer,
    QModelIndex,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    QTimer,
    Signal,
)
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPainterPath
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFrame,
    QListView,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QWidget,
)

from ...core.models import Track
from ..cover_cache import CoverCache, track_colors
from ..icons import icon
from ..theme import COLORS
from .scroll_padding import install_bottom_padding

TRACK_ROLE = int(Qt.ItemDataRole.UserRole) + 1
ITEM_WIDTH = 170
ITEM_HEIGHT = 232
COVER_SIZE = 154
LIKE_SIZE = 40
COVER_RADIUS = 12
WHEEL_ROWS = 1.5
HOVER_LIFT = 4
BOUNCE_MS = 430
_BOUNCE_KEYS = ((0.0, 1.0), (0.26, 0.0), (0.58, 1.3), (0.82, 0.85), (1.0, 1.0))


class TrackGridModel(QAbstractListModel):
    def __init__(self, tracks: list[Track] | None = None, parent=None) -> None:
        super().__init__(parent)
        self._tracks: list[Track] = list(tracks or [])
        self.playing_id = ""

    def rowCount(self, parent=None) -> int:
        if parent is not None and parent.isValid():
            return 0
        return len(self._tracks)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or not (0 <= index.row() < len(self._tracks)):
            return None
        track = self._tracks[index.row()]
        if role == TRACK_ROLE:
            return track
        if role == Qt.ItemDataRole.DisplayRole:
            return track.display_title
        return None

    def set_tracks(self, tracks: list[Track]) -> None:
        self.beginResetModel()
        self._tracks = list(tracks)
        self.endResetModel()

    def tracks(self) -> list[Track]:
        return list(self._tracks)

    def track(self, row: int) -> Track | None:
        if 0 <= row < len(self._tracks):
            return self._tracks[row]
        return None

    def set_playing(self, track_id: str) -> None:
        if track_id == self.playing_id:
            return
        old = self.playing_id
        self.playing_id = track_id
        for row, track in enumerate(self._tracks):
            if track.id in (old, track_id):
                index = self.index(row, 0)
                self.dataChanged.emit(index, index, [])


class TrackCardDelegate(QStyledItemDelegate):
    def __init__(self, view: TrackGridView) -> None:
        super().__init__(view)
        self._view = view
        self._placeholder_icon = icon("music", "#FFFFFF", 30, 2.0).pixmap(30, 30)

    @staticmethod
    def like_rect(item_rect: QRect, cover: QRect) -> QRect:
        return QRect(
            cover.right() - LIKE_SIZE - 8,
            cover.bottom() - LIKE_SIZE - 8,
            LIKE_SIZE,
            LIKE_SIZE,
        )

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex) -> QSize:  # noqa: N802
        return QSize(self._view.item_width, self._view.item_height)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        track: Track | None = index.data(TRACK_ROLE)
        if track is None:
            return

        rect = option.rect
        track_id = track.id
        playing = track_id == self._view.playing_id
        hovered = index.row() == self._view.hover_row
        lift = self._view.hover_lift(index.row())
        offset = self._view.card_offset(index.row())
        if offset:
            rect = rect.translated(0, -offset)

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        if playing or hovered:
            painter.setPen(Qt.PenStyle.NoPen)
            alpha = 15 if playing else 9 + int(8 * lift)
            painter.setBrush(QColor(255, 255, 255, alpha))
            painter.drawRoundedRect(QRectF(rect).adjusted(0, 0, 0, -2), 14, 14)

        cover_size = self._view.cover_size
        cover = QRect(
            rect.x() + (rect.width() - cover_size) // 2,
            rect.y() + 8,
            cover_size,
            cover_size,
        )

        pixmap = None
        if self._view.cover_cache is not None and track.cover:
            pixmap = self._view.cover_cache.rounded(track.cover, cover_size, COVER_RADIUS)

        if pixmap is not None:
            painter.drawPixmap(cover, pixmap)
        else:
            primary, secondary = track_colors(track.id)
            gradient = QLinearGradient(cover.topLeft(), cover.bottomRight())
            gradient.setColorAt(0.0, primary)
            gradient.setColorAt(1.0, secondary)
            path = QPainterPath()
            path.addRoundedRect(QRectF(cover), COVER_RADIUS, COVER_RADIUS)
            painter.fillPath(path, gradient)
            painter.drawPixmap(
                cover.center().x() - 15, cover.center().y() - 15, self._placeholder_icon
            )

        painter.setBrush(Qt.BrushStyle.NoBrush)
        pen = painter.pen()
        pen.setColor(QColor(255, 255, 255, 24 + int(30 * lift)))
        pen.setWidth(1)
        painter.setPen(pen)
        painter.drawRoundedRect(
            QRectF(cover).adjusted(0.5, 0.5, -0.5, -0.5), COVER_RADIUS, COVER_RADIUS
        )

        if lift > 0:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, int(8 * lift)))
            painter.drawRoundedRect(QRectF(cover), COVER_RADIUS, COVER_RADIUS)

            shadow = QLinearGradient(
                QPointF(cover.center().x(), cover.bottom()),
                QPointF(cover.center().x(), cover.center().y()),
            )
            shadow.setColorAt(0.0, QColor(0, 0, 0, int(125 * lift)))
            shadow.setColorAt(1.0, QColor(0, 0, 0, 0))
            shadow_path = QPainterPath()
            shadow_path.addRoundedRect(QRectF(cover), COVER_RADIUS, COVER_RADIUS)
            painter.fillPath(shadow_path, shadow)

        if hovered:
            heart = icon(
                "heart_filled" if track.favorite else "heart",
                COLORS["rose"] if track.favorite else "#FFFFFF",
                25,
                2.0,
            ).pixmap(25, 25)
            like = self.like_rect(rect, cover)
            pop = self._view.heart_pop_scale(track.id)
            size = max(1, round(25 * pop))
            target = QRectF(
                like.center().x() - size / 2,
                like.center().y() - size / 2,
                size,
                size,
            )
            painter.drawPixmap(target, heart, QRectF(heart.rect()))

        if playing:
            pill = QRect(cover.right() - 42, cover.top() + 10, 32, 24)
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(0, 0, 0, 165))
            painter.drawRoundedRect(pill, 12, 12)
            bar_w = 3
            base = pill.center().y()
            heights = self._view.eq_heights(index.row())
            for bar in range(3):
                bar_x = pill.left() + 9 + bar * 6
                height = heights[bar]
                painter.setBrush(QColor(COLORS["accent"]))
                painter.drawRoundedRect(QRectF(bar_x, base - height / 2, bar_w, height), 1.5, 1.5)

        title_font = QFont(option.font)
        title_font.setPixelSize(13)
        title_font.setWeight(QFont.Weight.Medium)
        painter.setFont(title_font)
        painter.setPen(QColor(COLORS["accent"] if playing else "#F3F4F6"))
        title = painter.fontMetrics().elidedText(
            track.display_title, Qt.TextElideMode.ElideRight, cover.width()
        )
        painter.drawText(
            cover.x(),
            cover.bottom() + 12,
            cover.width(),
            18,
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            title,
        )

        artist_font = QFont(option.font)
        artist_font.setPixelSize(12)
        painter.setFont(artist_font)
        painter.setPen(QColor(255, 255, 255, 115))
        artist = painter.fontMetrics().elidedText(
            track.display_artist, Qt.TextElideMode.ElideRight, cover.width()
        )
        painter.drawText(
            cover.x(),
            cover.bottom() + 30,
            cover.width(),
            16,
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            artist,
        )

        painter.restore()


class TrackGridView(QListView):
    activated_row = Signal(int)
    favorite_toggled = Signal(str)

    def __init__(
        self, cover_cache: CoverCache | None = None, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setObjectName("trackGrid")
        self.cover_cache = cover_cache
        self.hover_row = -1
        self.hover_cover = False
        self.playing_id = ""
        self.is_playing = False
        self.item_width = ITEM_WIDTH
        self.item_height = ITEM_HEIGHT
        self.cover_size = COVER_SIZE
        self._metrics: tuple[int, int, int, int] | None = None

        self._model = TrackGridModel(parent=self)
        self.setModel(self._model)
        self.setItemDelegate(TrackCardDelegate(self))
        self._lifts: dict[int, float] = {}
        self._lift_target = -1
        self._lift_timer = QTimer(self)
        self._lift_timer.setInterval(16)
        self._lift_timer.timeout.connect(self._tick_lift)

        self.setViewMode(QListView.ViewMode.IconMode)
        self.setResizeMode(QListView.ResizeMode.Adjust)
        self.setMovement(QListView.Movement.Static)
        self.setWrapping(True)
        self.setGridSize(QSize(180, 240))
        self.setUniformItemSizes(True)
        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setViewportMargins(8, 8, 4, 0)
        self.setLayoutMode(QListView.LayoutMode.Batched)
        self.setBatchSize(80)
        install_bottom_padding(self, 132)

        self._eq_timer = QTimer(self)
        self._eq_timer.setInterval(140)
        self._eq_timer.timeout.connect(self._tick_eq)
        self._eq_phase = 0
        self._pop_track = ""
        self._pop_elapsed = QElapsedTimer()
        self._pop_timer = QTimer(self)
        self._pop_timer.setInterval(16)
        self._pop_timer.timeout.connect(self._tick_heart_pop)

        self._bounce_row = -1
        self._bounce_elapsed = QElapsedTimer()
        self._bounce_timer = QTimer(self)
        self._bounce_timer.setInterval(16)
        self._bounce_timer.timeout.connect(self._tick_bounce)
        self._suppress_release = False

        self.entered.connect(self._on_entered)
        if cover_cache is not None:
            cover_cache.cover_ready.connect(self.viewport().update)

    # ── 数据 ──────────────────────────────────────────

    def set_tracks(self, tracks: list[Track]) -> None:
        self._model.set_tracks(tracks)
        self.hover_row = -1
        self.hover_cover = False
        self._lifts.clear()
        self._lift_target = -1
        self._lift_timer.stop()
        self._stop_bounce()

    def tracks(self) -> list[Track]:
        return self._model.tracks()

    def set_playing_state(self, track_id: str, playing: bool) -> None:
        self.playing_id = track_id
        self.is_playing = playing and bool(track_id)
        self._model.set_playing(track_id)
        if self.is_playing:
            if not self._eq_timer.isActive():
                self._eq_timer.start()
        else:
            self._eq_timer.stop()
            self.viewport().update()

    def eq_heights(self, row: int) -> list[float]:
        base = [4.0, 4.0, 4.0]
        if not self.is_playing:
            return base
        for index in range(3):
            phase = self._eq_phase * 0.55 + row * 0.7 + index * 1.9
            base[index] = 5.0 + (math.sin(phase) + 1.0) * 5.0
        return base

    def _tick_eq(self) -> None:
        self._eq_phase = (self._eq_phase + 1) % 24
        self.viewport().update()

    def start_heart_pop(self, track_id: str) -> None:
        self._pop_track = track_id
        self._pop_elapsed.start()
        if not self._pop_timer.isActive():
            self._pop_timer.start()
        self.viewport().update()

    def heart_pop_scale(self, track_id: str) -> float:
        if track_id != self._pop_track:
            return 1.0
        progress = min(1.0, self._pop_elapsed.elapsed() / 180.0)
        if progress < 0.35:
            return 1.0 - 0.2 * (progress / 0.35)
        return 0.8 + 0.2 * ((progress - 0.35) / 0.65)

    def _tick_heart_pop(self) -> None:
        self.viewport().update()
        if self._pop_elapsed.elapsed() >= 180:
            self._pop_timer.stop()
            self._pop_track = ""

    # ── 交互 ──────────────────────────────────────────

    def _on_entered(self, index: QModelIndex) -> None:
        row = index.row() if index.isValid() else -1
        if row == self.hover_row:
            return
        old = self.hover_row
        self.hover_row = row
        self.hover_cover = row >= 0
        self._set_lift_target(row)
        for value in (old, row):
            if value >= 0:
                rect = self.visualRect(self._model.index(value, 0))
                if rect.isValid():
                    self.viewport().update(rect)

    def hover_lift(self, row: int) -> float:
        return self._lifts.get(row, 0.0)

    def card_offset(self, row: int) -> int:
        lift = self.hover_lift(row)
        if lift <= 0:
            return 0
        return round(HOVER_LIFT * lift * self._bounce_factor(row))

    def _bounce_factor(self, row: int) -> float:
        if row != self._bounce_row:
            return 1.0
        progress = min(1.0, self._bounce_elapsed.elapsed() / BOUNCE_MS)
        for (start, begin), (end, finish) in zip(_BOUNCE_KEYS, _BOUNCE_KEYS[1:], strict=False):
            if progress <= end:
                span = max(1e-9, end - start)
                ratio = (progress - start) / span
                smooth = ratio * ratio * (3.0 - 2.0 * ratio)
                return begin + (finish - begin) * smooth
        return 1.0

    def start_bounce(self, row: int) -> None:
        if row < 0:
            return
        self._bounce_row = row
        self._bounce_elapsed.restart()
        if not self._bounce_timer.isActive():
            self._bounce_timer.start()
        rect = self.visualRect(self._model.index(row, 0))
        if rect.isValid():
            self.viewport().update(rect)

    def _tick_bounce(self) -> None:
        if self._bounce_row < 0 or self._bounce_elapsed.elapsed() >= BOUNCE_MS:
            self._bounce_timer.stop()
            self._bounce_row = -1
        self.viewport().update()

    def _stop_bounce(self) -> None:
        self._bounce_timer.stop()
        self._bounce_row = -1

    def _set_lift_target(self, row: int) -> None:
        if row == self._lift_target:
            return
        self._lift_target = row
        if not self._lift_timer.isActive():
            self._lift_timer.start()

    def _tick_lift(self) -> None:
        target = self._lift_target
        rows = set(self._lifts)
        if target >= 0:
            rows.add(target)
        moving = False
        for row in rows:
            current = self._lifts.get(row, 0.0)
            goal = 1.0 if row == target else 0.0
            value = current + (goal - current) * 0.35
            if abs(goal - value) < 0.01:
                value = goal
            if abs(value - current) > 0.001:
                moving = True
            if value <= 0.001:
                self._lifts.pop(row, None)
            else:
                self._lifts[row] = value
        self.viewport().update()
        if not moving:
            self._lift_timer.stop()

    def _base_cover_rect(self, index: QModelIndex) -> QRect:
        rect = self.visualRect(index)
        size = self.cover_size
        return QRect(
            rect.x() + (rect.width() - size) // 2,
            rect.y() + 8,
            size,
            size,
        )

    def _cover_rect(self, index: QModelIndex) -> QRect:
        cover = self._base_cover_rect(index)
        return cover.translated(0, -self.card_offset(index.row()))

    def _update_metrics(self) -> None:
        available = self.viewport().width()
        if available < 100:
            return
        columns = max(5, int(round(available / 190)))
        cell_width = max(1, (available - 8) // columns)
        item_width = max(160, int(cell_width) - 4)
        cover = item_width - 16
        item_height = cover + 78
        cell_height = item_height + 8
        signature = (item_width, item_height, int(cell_width), cell_height)
        if signature == self._metrics:
            return
        self._metrics = signature
        self.item_width = item_width
        self.item_height = item_height
        self.cover_size = cover
        self.setGridSize(QSize(int(cell_width), cell_height))
        self.scheduleDelayedItemsLayout()
        self.viewport().update()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._update_metrics()

    def mouseMoveEvent(self, event) -> None:
        pos = event.position().toPoint()
        index = self.indexAt(pos)
        row = index.row() if index.isValid() else -1
        over_card = row >= 0
        if row != self.hover_row or over_card != self.hover_cover:
            self.hover_row = row
            self.hover_cover = over_card
            self.viewport().update()
        self._set_lift_target(row if over_card else -1)
        super().mouseMoveEvent(event)

    def wheelEvent(self, event) -> None:
        angle = event.angleDelta().y()
        if angle:
            steps = angle / 120.0
            step = self.gridSize().height() or 240
            bar = self.verticalScrollBar()
            bar.setValue(bar.value() - round(steps * WHEEL_ROWS * step))
            event.accept()
            return
        pixel = event.pixelDelta().y()
        if pixel:
            bar = self.verticalScrollBar()
            bar.setValue(bar.value() - pixel)
            event.accept()
            return
        super().wheelEvent(event)

    def leaveEvent(self, event) -> None:
        old = self.hover_row
        self.hover_row = -1
        self.hover_cover = False
        self._set_lift_target(-1)
        self._stop_bounce()
        if old >= 0:
            self.viewport().update()
        super().leaveEvent(event)

    def hideEvent(self, event) -> None:
        self.hover_row = -1
        self.hover_cover = False
        self._lifts.clear()
        self._lift_target = -1
        self._lift_timer.stop()
        self._stop_bounce()
        super().hideEvent(event)

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._suppress_release = False
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._suppress_release:
            # 双击的第二次 release：播放已经由 doubleClick 处理，不再叠加一次弹跳
            self._suppress_release = False
            event.accept()
            return
        if event.button() == Qt.MouseButton.LeftButton:
            index = self.indexAt(event.position().toPoint())
            if index.isValid():
                track = self._model.track(index.row())
                if track is not None:
                    rect = self.visualRect(index)
                    cover = self._cover_rect(index)
                    if TrackCardDelegate.like_rect(rect, cover).contains(
                        event.position().toPoint()
                    ):
                        self.start_heart_pop(track.id)
                        self.favorite_toggled.emit(track.id)
                        event.accept()
                        return
                    self.start_bounce(index.row())
                    event.accept()
                    return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            index = self.indexAt(event.position().toPoint())
            if index.isValid():
                track = self._model.track(index.row())
                if track is not None:
                    self._suppress_release = True
                    rect = self.visualRect(index)
                    cover = self._cover_rect(index)
                    if not TrackCardDelegate.like_rect(rect, cover).contains(
                        event.position().toPoint()
                    ):
                        self.activated_row.emit(index.row())
                    event.accept()
                    return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            index = self.currentIndex()
            if index.isValid():
                self.activated_row.emit(index.row())
                return
        super().keyPressEvent(event)
