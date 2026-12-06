"""播放列表面板：当前队列、播放动效、时长。"""

from __future__ import annotations

import math

from PySide6.QtCore import QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ...core.models import Track
from ...core.util import format_time
from ..theme import COLORS
from .elided_label import ElidedLabel


class PlayingBars(QWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setFixedSize(18, 14)
        self._playing = False
        self._phase = 0.0
        self._timer = QTimer(self)
        self._timer.setInterval(120)
        self._timer.timeout.connect(self._tick)

    def set_playing(self, playing: bool) -> None:
        self._playing = playing
        if playing:
            self._timer.start()
        else:
            self._timer.stop()
            self.update()

    def _tick(self) -> None:
        self._phase = (self._phase + 0.8) % (math.pi * 2)
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(COLORS["accent"] if self._playing else "#7A7F8A"))
        for index in range(3):
            if self._playing:
                height = 4 + (math.sin(self._phase + index * 1.7) + 1) * 4
            else:
                height = 3
            x = 2 + index * 6
            painter.drawRoundedRect(QRectF(x, 7 - height / 2, 2.5, height), 1.2, 1.2)


class QueueRow(QFrame):
    clicked = Signal(int)

    def __init__(
        self,
        index: int,
        track: Track,
        current: bool,
        playing: bool,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._index = index
        self.setObjectName("queueRow")
        self.setProperty("active", current)
        self.setFixedHeight(36)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(8, 0, 8, 0)
        layout.setSpacing(8)

        title = ElidedLabel(track.display_title, self)
        title.setObjectName("queueTitle")
        title.setProperty("active", current)
        layout.addWidget(title, 1)

        indicator_box = QWidget(self)
        indicator_box.setFixedSize(18, 14)
        indicator = PlayingBars(indicator_box)
        indicator.setVisible(current)
        indicator.set_playing(playing and current)
        layout.addWidget(indicator_box)

        duration = QLabel(format_time(track.duration), self)
        duration.setObjectName("queueTime")
        duration.setFixedWidth(40)
        duration.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout.addWidget(duration)

    def mouseReleaseEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self._index)
            event.accept()
            return
        super().mouseReleaseEvent(event)


class QueuePanel(QFrame):
    track_clicked = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("popover")
        self.setFixedWidth(300)

        self._tracks: list[Track] = []
        self._current = -1
        self._playing = False
        self._dirty = True

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(4)

        self.scroll = QScrollArea(self)
        self.scroll.setObjectName("queueScroll")
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setFixedHeight(40)
        self.rows = QWidget(self.scroll)
        self.rows.setObjectName("queueRows")
        self.rows_layout = QVBoxLayout(self.rows)
        self.rows_layout.setContentsMargins(0, 0, 0, 0)
        self.rows_layout.setSpacing(2)
        self.scroll.setWidget(self.rows)
        layout.addWidget(self.scroll)

        self.hide()

    def set_queue(self, tracks: list[Track], current: int, playing: bool) -> None:
        self._tracks = list(tracks)
        self._current = current
        self._playing = playing
        self._dirty = True
        if self.isVisible():
            self.rebuild()
            QTimer.singleShot(0, self.scroll_to_current)

    def rebuild(self) -> None:
        while self.rows_layout.count():
            item = self.rows_layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()

        if not self._tracks:
            empty = QLabel("播放列表是空的", self.rows)
            empty.setObjectName("settingsStat")
            empty.setContentsMargins(8, 8, 8, 8)
            self.rows_layout.addWidget(empty)
        else:
            for index, track in enumerate(self._tracks):
                row = QueueRow(
                    index,
                    track,
                    index == self._current,
                    self._playing,
                    self.rows,
                )
                row.clicked.connect(self.track_clicked)
                self.rows_layout.addWidget(row)
            self.rows_layout.addStretch(1)

        visible_rows = min(max(len(self._tracks), 1), 9)
        self.scroll.setFixedHeight(min(visible_rows * 38, 360))
        self._dirty = False
        self.adjustSize()

    def ensure_built(self) -> None:
        if self._dirty:
            self.rebuild()

    def scroll_to_current(self) -> None:
        if not (0 <= self._current < len(self._tracks)):
            return
        item = self.rows_layout.itemAt(self._current)
        if item is None:
            return
        widget = item.widget()
        if widget is not None:
            self.scroll.ensureWidgetVisible(widget)
