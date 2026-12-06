"""曲目列表：序号、封面、标题/艺术家、喜欢、时长。"""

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
from ...core.util import format_time
from ..cover_cache import CoverCache, track_colors
from ..icons import icon
from ..theme import COLORS
from .scroll_padding import install_bottom_padding

TRACK_ROLE = int(Qt.ItemDataRole.UserRole) + 1
COVER_SIZE = 70
ROW_HEIGHT = COVER_SIZE + 16
LIKE_SIZE = 34
WHEEL_ROWS = 3.5
HOVER_SCALE = 1.03
CONTENT_RIGHT_INSET = 64


class TrackListModel(QAbstractListModel):
    def __init__(self, tracks: list[Track] | None = None, parent=None) -> None:
        super().__init__(parent)
        self._tracks: list[Track] = list(tracks or [])
        self._playing_id = ""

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

    @property
    def playing_id(self) -> str:
        return self._playing_id

    def set_playing(self, track_id: str) -> None:
        if track_id == self._playing_id:
            return
        old = self._playing_id
        self._playing_id = track_id
        for row, track in enumerate(self._tracks):
            if track.id in (old, track_id):
                index = self.index(row, 0)
                self.dataChanged.emit(index, index, [])


class TrackDelegate(QStyledItemDelegate):
    def __init__(self, view: TrackListView) -> None:
        super().__init__(view)
        self._view = view
        self._placeholder_icon = icon("music", "#FFFFFF", 18, 2.0).pixmap(18, 18)

    @staticmethod
    def content_rect(item_rect: QRect) -> QRect:
        return item_rect.adjusted(0, 0, -CONTENT_RIGHT_INSET, 0)

    @staticmethod
    def like_rect(item_rect: QRect, scale: float = 1.0) -> QRect:
        content = TrackDelegate.content_rect(item_rect)
        base = QRect(
            content.right() - 126,
            content.center().y() - 17,
            LIKE_SIZE,
            LIKE_SIZE,
        )
        if scale == 1.0:
            return base
        center = content.center()
        width = round(base.width() * scale)
        height = round(base.height() * scale)
        x = round(center.x() + (base.center().x() - center.x()) * scale - width / 2)
        y = round(center.y() + (base.center().y() - center.y()) * scale - height / 2)
        return QRect(x, y, width, height)

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex) -> QSize:  # noqa: N802
        return QSize(0, ROW_HEIGHT)

    def paint(self, painter: QPainter, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        track: Track | None = index.data(TRACK_ROLE)
        if track is None:
            return

        rect = option.rect
        playing = track.id == self._view.playing_id
        hovered = index.row() == self._view.hover_row
        scale = self._view.hover_scale(index.row())

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        if playing or hovered:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(255, 255, 255, 20 if playing else 10))
            grow = 0.0
            if hovered and HOVER_SCALE > 1.0:
                grow = 2.0 * (scale - 1.0) / (HOVER_SCALE - 1.0)
            painter.drawRoundedRect(QRectF(rect).adjusted(0, 2 - grow, 0, -2 + grow), 12, 12)

        if scale != 1.0:
            center = QPointF(TrackDelegate.content_rect(rect).center())
            painter.translate(center)
            painter.scale(scale, scale)
            painter.translate(-center)

        left = rect.left() + 10
        if playing:
            heights = self._view.eq_heights(index.row())
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(COLORS["accent"] if self._view.is_playing else "#7A7F8A"))
            base = rect.center().y()
            for bar in range(3):
                bar_x = left + 3 + bar * 5
                height = heights[bar]
                painter.drawRoundedRect(QRectF(bar_x, base - height / 2, 2.5, height), 1.2, 1.2)
        else:
            painter.setFont(QFont(option.font))
            painter.setPen(QColor(255, 255, 255, 75))
            painter.drawText(
                left,
                rect.top(),
                18,
                rect.height(),
                int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
                str(index.row() + 1),
            )

        cover_x = left + 28
        cover = QRect(cover_x, rect.y() + (rect.height() - COVER_SIZE) // 2, COVER_SIZE, COVER_SIZE)
        pixmap = None
        if self._view.cover_cache is not None and track.cover:
            pixmap = self._view.cover_cache.rounded(track.cover, COVER_SIZE, 10)
        if pixmap is not None:
            painter.drawPixmap(cover, pixmap)
        else:
            primary, secondary = track_colors(track.id)
            gradient = QLinearGradient(cover.topLeft(), cover.bottomRight())
            gradient.setColorAt(0.0, primary)
            gradient.setColorAt(1.0, secondary)
            path = QPainterPath()
            path.addRoundedRect(QRectF(cover), 10, 10)
            painter.fillPath(path, gradient)
            painter.drawPixmap(
                cover.center().x() - 9, cover.center().y() - 9, self._placeholder_icon
            )

        painter.setBrush(Qt.BrushStyle.NoBrush)
        pen = painter.pen()
        pen.setColor(QColor(255, 255, 255, 24))
        pen.setWidth(1)
        painter.setPen(pen)
        painter.drawRoundedRect(QRectF(cover).adjusted(0.5, 0.5, -0.5, -0.5), 10, 10)

        text_x = cover.right() + 12
        text_width = self.like_rect(rect).left() - text_x - 16
        text_top = rect.top() + max(8, (rect.height() - 35) // 2)

        title_font = QFont(option.font)
        title_font.setPixelSize(13)
        title_font.setWeight(QFont.Weight.Medium)
        painter.setFont(title_font)
        painter.setPen(QColor(COLORS["accent"] if playing else "#F3F4F6"))
        title = painter.fontMetrics().elidedText(
            track.display_title, Qt.TextElideMode.ElideRight, text_width
        )
        painter.drawText(
            text_x,
            text_top,
            text_width,
            18,
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            title,
        )

        artist_font = QFont(option.font)
        artist_font.setPixelSize(11)
        painter.setFont(artist_font)
        painter.setPen(QColor(255, 255, 255, 105))
        artist = painter.fontMetrics().elidedText(
            track.display_artist, Qt.TextElideMode.ElideRight, text_width
        )
        painter.drawText(
            text_x,
            text_top + 19,
            text_width,
            16,
            int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
            artist,
        )

        like = self.like_rect(rect)
        heart = icon(
            "heart_filled" if track.favorite else "heart",
            COLORS["rose"] if track.favorite else "#FFFFFF",
            20,
            2.0,
        ).pixmap(20, 20)
        pop = self._view.heart_pop_scale(track.id)
        size = max(1, round(20 * pop))
        target = QRectF(
            like.center().x() - size / 2,
            like.center().y() - size / 2,
            size,
            size,
        )
        painter.setOpacity(1.0 if track.favorite or hovered else 0.35)
        painter.drawPixmap(target, heart, QRectF(heart.rect()))
        painter.setOpacity(1.0)

        time_font = QFont(option.font)
        time_font.setPixelSize(14)
        painter.setFont(time_font)
        painter.setPen(QColor(255, 255, 255, 90))
        time_height = painter.fontMetrics().height()
        content_right = rect.right() - CONTENT_RIGHT_INSET
        painter.drawText(
            content_right - 82,
            rect.center().y() - time_height // 2,
            68,
            time_height,
            int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter),
            format_time(track.duration),
        )

        painter.restore()


class TrackListView(QListView):
    activated_row = Signal(int)
    favorite_toggled = Signal(str)

    def __init__(
        self, cover_cache: CoverCache | None = None, parent: QWidget | None = None
    ) -> None:
        super().__init__(parent)
        self.setObjectName("trackList")
        self.cover_cache = cover_cache
        self.hover_row = -1
        self.is_playing = False
        self._scales: dict[int, float] = {}
        self._scale_target = -1

        self._model = TrackListModel(parent=self)
        self.setModel(self._model)
        self.setItemDelegate(TrackDelegate(self))

        self._scale_timer = QTimer(self)
        self._scale_timer.setInterval(16)
        self._scale_timer.timeout.connect(self._tick_scale)

        self._eq_timer = QTimer(self)
        self._eq_timer.setInterval(140)
        self._eq_timer.timeout.connect(self._tick_eq)
        self._eq_phase = 0
        self._pop_track = ""
        self._pop_elapsed = QElapsedTimer()
        self._pop_timer = QTimer(self)
        self._pop_timer.setInterval(16)
        self._pop_timer.timeout.connect(self._tick_heart_pop)

        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setViewportMargins(24, 20, 0, 0)
        self.setUniformItemSizes(True)
        install_bottom_padding(self, 132)

        self.entered.connect(self._on_entered)
        if cover_cache is not None:
            cover_cache.cover_ready.connect(self.viewport().update)

    @property
    def playing_id(self) -> str:
        return self._model.playing_id

    def set_tracks(self, tracks: list[Track]) -> None:
        self._model.set_tracks(tracks)
        self.hover_row = -1
        self._scales.clear()
        self._scale_target = -1
        self._scale_timer.stop()

    def tracks(self) -> list[Track]:
        return self._model.tracks()

    def set_playing(self, track_id: str, playing: bool = True) -> None:
        self.is_playing = playing and bool(track_id)
        self._model.set_playing(track_id)
        if self.is_playing:
            if not self._eq_timer.isActive():
                self._eq_timer.start()
        else:
            self._eq_timer.stop()
        self.viewport().update()

    def eq_heights(self, row: int) -> list[float]:
        base = [3.0, 3.0, 3.0]
        if not self.is_playing:
            return base
        for index in range(3):
            phase = self._eq_phase * 0.55 + row * 0.7 + index * 1.9
            base[index] = 4.0 + (math.sin(phase) + 1.0) * 4.0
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

    def _on_entered(self, index: QModelIndex) -> None:
        row = index.row() if index.isValid() else -1
        if row == self.hover_row:
            return
        old = self.hover_row
        self.hover_row = row
        self._set_scale_target(row)
        for value in (old, row):
            if value >= 0:
                rect = self.visualRect(self._model.index(value, 0))
                if rect.isValid():
                    self.viewport().update(rect)

    def hover_scale(self, row: int) -> float:
        return self._scales.get(row, 1.0)

    def _set_scale_target(self, row: int) -> None:
        if row == self._scale_target:
            return
        self._scale_target = row
        if not self._scale_timer.isActive():
            self._scale_timer.start()

    def _tick_scale(self) -> None:
        target = self._scale_target
        rows = set(self._scales)
        if target >= 0:
            rows.add(target)
        moving = False
        for row in rows:
            current = self._scales.get(row, 1.0)
            goal = HOVER_SCALE if row == target else 1.0
            value = current + (goal - current) * 0.35
            if abs(goal - value) < 0.001:
                value = goal
            if abs(value - current) > 0.0005:
                moving = True
            if abs(value - 1.0) < 0.0005:
                self._scales.pop(row, None)
            else:
                self._scales[row] = value
        self.viewport().update()
        if not moving:
            self._scale_timer.stop()

    def leaveEvent(self, event) -> None:
        self.hover_row = -1
        self._set_scale_target(-1)
        self.viewport().update()
        super().leaveEvent(event)

    def hideEvent(self, event) -> None:
        self.hover_row = -1
        self._scales.clear()
        self._scale_target = -1
        self._scale_timer.stop()
        super().hideEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            index = self.indexAt(event.position().toPoint())
            if index.isValid():
                track = self._model.track(index.row())
                if track is not None:
                    rect = self.visualRect(index)
                    scale = self.hover_scale(index.row())
                    if TrackDelegate.like_rect(rect, scale).contains(event.position().toPoint()):
                        self.start_heart_pop(track.id)
                        self.favorite_toggled.emit(track.id)
                        event.accept()
                        return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            index = self.indexAt(event.position().toPoint())
            if index.isValid():
                track = self._model.track(index.row())
                if track is not None:
                    rect = self.visualRect(index)
                    scale = self.hover_scale(index.row())
                    if not TrackDelegate.like_rect(rect, scale).contains(
                        event.position().toPoint()
                    ):
                        self.activated_row.emit(index.row())
                    event.accept()
                    return
        super().mouseDoubleClickEvent(event)

    def wheelEvent(self, event) -> None:
        angle = event.angleDelta().y()
        if angle:
            steps = angle / 120.0
            bar = self.verticalScrollBar()
            bar.setValue(bar.value() - round(steps * WHEEL_ROWS * ROW_HEIGHT))
            event.accept()
            return
        pixel = event.pixelDelta().y()
        if pixel:
            bar = self.verticalScrollBar()
            bar.setValue(bar.value() - pixel)
            event.accept()
            return
        super().wheelEvent(event)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            index = self.currentIndex()
            if index.isValid():
                self.activated_row.emit(index.row())
                return
        super().keyPressEvent(event)
