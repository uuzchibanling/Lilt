"""氛围背景窗口：圆角、半透明、随封面变化的光晕。"""

from __future__ import annotations

import random

from PySide6.QtCore import QEasingCurve, QPointF, QRectF, Qt, QVariantAnimation
from PySide6.QtGui import (
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import QFrame, QWidget


def _mix_color(start: QColor, end: QColor, ratio: float) -> QColor:
    return QColor(
        round(start.red() + (end.red() - start.red()) * ratio),
        round(start.green() + (end.green() - start.green()) * ratio),
        round(start.blue() + (end.blue() - start.blue()) * ratio),
    )


def _noise_pixmap(size: int = 128) -> QPixmap:
    rng = random.Random(7)
    image = QImage(size, size, QImage.Format.Format_ARGB32)
    image.fill(Qt.GlobalColor.transparent)
    for y in range(size):
        for x in range(size):
            alpha = rng.randint(0, 10)
            image.setPixelColor(x, y, QColor(255, 255, 255, alpha))
    return QPixmap.fromImage(image)


class AmbientFrame(QWidget):
    """窗口的根背景：圆角裁切 + 两层径向光晕 + 细噪点。"""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._radius = 20
        self._primary = QColor("#38BDF8")
        self._secondary = QColor("#818CF8")
        self._noise = _noise_pixmap()
        self._from_primary = QColor(self._primary)
        self._from_secondary = QColor(self._secondary)
        self._to_primary = QColor(self._primary)
        self._to_secondary = QColor(self._secondary)
        self._color_anim = QVariantAnimation(self)
        self._color_anim.setDuration(700)
        self._color_anim.setStartValue(0.0)
        self._color_anim.setEndValue(1.0)
        self._color_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._color_anim.valueChanged.connect(self._on_color_anim)

    def _on_color_anim(self, value) -> None:
        ratio = float(value)
        self._primary = _mix_color(self._from_primary, self._to_primary, ratio)
        self._secondary = _mix_color(self._from_secondary, self._to_secondary, ratio)
        self.update()

    def set_ambient(self, primary: QColor, secondary: QColor) -> None:
        target_primary = QColor(primary)
        target_secondary = QColor(secondary)
        if (
            target_primary == self._to_primary
            and target_secondary == self._to_secondary
            and not self._color_anim.state() == QVariantAnimation.State.Running
        ):
            return
        self._from_primary = QColor(self._primary)
        self._from_secondary = QColor(self._secondary)
        self._to_primary = target_primary
        self._to_secondary = target_secondary
        self._color_anim.stop()
        self._color_anim.start()

    def set_corner_radius(self, radius: int) -> None:
        if radius == self._radius:
            return
        self._radius = radius
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        path = QPainterPath()
        path.addRoundedRect(QRectF(self.rect()), self._radius, self._radius)
        painter.setClipPath(path)

        painter.fillPath(path, QColor(12, 14, 19, 236))

        width = self.width()
        height = self.height()

        primary = QColor(self._primary)
        primary.setAlpha(120)
        glow1 = QRadialGradient(QPointF(width * 0.20, height * 0.10), max(width, height) * 0.50)
        glow1.setColorAt(0.0, primary)
        glow1.setColorAt(1.0, QColor(primary.red(), primary.green(), primary.blue(), 0))
        painter.fillRect(self.rect(), glow1)

        secondary = QColor(self._secondary)
        secondary.setAlpha(95)
        glow2 = QRadialGradient(QPointF(width * 0.80, height * 0.92), max(width, height) * 0.46)
        glow2.setColorAt(0.0, secondary)
        glow2.setColorAt(1.0, QColor(secondary.red(), secondary.green(), secondary.blue(), 0))
        painter.fillRect(self.rect(), glow2)

        painter.setOpacity(0.30)
        painter.drawTiledPixmap(self.rect(), self._noise)
        painter.setOpacity(1.0)

        if self._radius > 0:
            pen = painter.pen()
            pen.setColor(QColor(255, 255, 255, 20))
            pen.setWidthF(1.0)
            painter.setPen(pen)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawRoundedRect(
                QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5), self._radius, self._radius
            )


class GlowPanel(QFrame):
    """悬浮面板：半透明底色 + 比窗口更强的动态氛围光。"""

    def __init__(
        self,
        parent: QWidget | None = None,
        *,
        base_alpha: int = 228,
        primary_alpha: int = 160,
        secondary_alpha: int = 130,
    ) -> None:
        super().__init__(parent)
        self._glow_radius = 20
        self._base_alpha = base_alpha
        self._primary_alpha = primary_alpha
        self._secondary_alpha = secondary_alpha
        self._primary = QColor("#38BDF8")
        self._secondary = QColor("#818CF8")
        self._from_primary = QColor(self._primary)
        self._from_secondary = QColor(self._secondary)
        self._to_primary = QColor(self._primary)
        self._to_secondary = QColor(self._secondary)
        self._color_anim = QVariantAnimation(self)
        self._color_anim.setDuration(650)
        self._color_anim.setStartValue(0.0)
        self._color_anim.setEndValue(1.0)
        self._color_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._color_anim.valueChanged.connect(self._on_color_anim)

    def set_glow_radius(self, radius: int) -> None:
        self._glow_radius = radius
        self.update()

    def _on_color_anim(self, value) -> None:
        ratio = float(value)
        self._primary = _mix_color(self._from_primary, self._to_primary, ratio)
        self._secondary = _mix_color(self._from_secondary, self._to_secondary, ratio)
        self.update()

    def set_ambient(self, primary: QColor, secondary: QColor) -> None:
        target_primary = QColor(primary)
        target_secondary = QColor(secondary)
        if (
            target_primary == self._to_primary
            and target_secondary == self._to_secondary
            and not self._color_anim.state() == QVariantAnimation.State.Running
        ):
            return
        self._from_primary = QColor(self._primary)
        self._from_secondary = QColor(self._secondary)
        self._to_primary = target_primary
        self._to_secondary = target_secondary
        self._color_anim.stop()
        self._color_anim.start()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        path = QPainterPath()
        path.addRoundedRect(
            QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5),
            self._glow_radius,
            self._glow_radius,
        )
        painter.setClipPath(path)

        base = QColor(20, 23, 30)
        base.setAlpha(self._base_alpha)
        painter.fillPath(path, base)

        width = self.width()
        height = self.height()

        primary = QColor(self._primary)
        primary.setAlpha(self._primary_alpha)
        glow1 = QRadialGradient(QPointF(width * 0.08, 0.0), max(width, height) * 0.85)
        glow1.setColorAt(0.0, primary)
        glow1.setColorAt(1.0, QColor(primary.red(), primary.green(), primary.blue(), 0))
        painter.fillRect(self.rect(), glow1)

        secondary = QColor(self._secondary)
        secondary.setAlpha(self._secondary_alpha)
        glow2 = QRadialGradient(QPointF(width * 0.95, height), max(width, height) * 0.7)
        glow2.setColorAt(0.0, secondary)
        glow2.setColorAt(1.0, QColor(secondary.red(), secondary.green(), secondary.blue(), 0))
        painter.fillRect(self.rect(), glow2)

        highlight = QLinearGradient(0, 0, 0, height)
        highlight.setColorAt(0.0, QColor(255, 255, 255, 14))
        highlight.setColorAt(0.55, QColor(255, 255, 255, 0))
        painter.fillRect(self.rect(), highlight)

        painter.setClipping(False)
        pen = painter.pen()
        pen.setColor(QColor(255, 255, 255, 26))
        pen.setWidthF(1.0)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(
            QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5),
            self._glow_radius,
            self._glow_radius,
        )
