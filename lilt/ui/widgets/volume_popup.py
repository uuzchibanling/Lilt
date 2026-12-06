"""音量弹层：点音量图标后从上方弹出的横向滑杆。"""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QSlider, QWidget

from ..ambient import GlowPanel


class VolumePopup(GlowPanel):
    value_changed = Signal(float)

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.setWindowFlags(
            Qt.WindowType.Popup
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.NoDropShadowWindowHint,
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setObjectName("volumePopup")
        self.set_glow_radius(8)
        self.setFixedSize(112, 30)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 5, 10, 5)
        layout.setSpacing(0)

        self.slider = QSlider(Qt.Orientation.Horizontal, self)
        self.slider.setObjectName("volume")
        self.slider.setRange(0, 100)
        self.slider.setFixedHeight(20)
        self.slider.valueChanged.connect(self._on_value_changed)
        layout.addWidget(self.slider)

    def set_value(self, value: float) -> None:
        self.slider.blockSignals(True)
        self.slider.setValue(int(round(max(0.0, min(1.0, value)) * 100)))
        self.slider.blockSignals(False)

    def show_above(self, anchor: QWidget) -> None:
        top_left = anchor.mapToGlobal(QPoint(0, 0))
        x = top_left.x() + anchor.width() // 2 - self.width() // 2
        y = top_left.y() - self.height() - 8
        self.move(x, y)
        self.show()
        self.raise_()

    def _on_value_changed(self, value: int) -> None:
        self.value_changed.emit(value / 100)
