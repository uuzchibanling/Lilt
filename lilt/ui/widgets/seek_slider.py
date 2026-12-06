"""进度条：支持「点哪儿跳哪儿」和任意位置起拖。"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QSlider, QWidget


class SeekSlider(QSlider):
    seek_requested = Signal(int)
    scrub_started = Signal()
    scrub_finished = Signal()
    scrub_position = Signal(int)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(Qt.Orientation.Horizontal, parent)
        self.setObjectName("seek")
        self.setRange(0, 0)
        self.setFixedHeight(18)
        self._scrubbing = False

    def value_at(self, x: float) -> int:
        """把鼠标 x 坐标换算成进度值（两端各留半个手柄）。"""
        if self.maximum() <= self.minimum():
            return self.minimum()
        padding = 5.0
        usable = max(1.0, self.width() - padding * 2)
        ratio = (x - padding) / usable
        ratio = min(1.0, max(0.0, ratio))
        span = self.maximum() - self.minimum()
        return int(round(self.minimum() + ratio * span))

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton and self.isEnabled():
            self._scrubbing = True
            value = self.value_at(event.position().x())
            self.setValue(value)
            self.scrub_started.emit()
            self.scrub_position.emit(value)
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._scrubbing:
            value = self.value_at(event.position().x())
            self.setValue(value)
            self.scrub_position.emit(value)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._scrubbing and event.button() == Qt.MouseButton.LeftButton:
            self._scrubbing = False
            value = self.value_at(event.position().x())
            self.setValue(value)
            self.seek_requested.emit(value)
            self.scrub_finished.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)
