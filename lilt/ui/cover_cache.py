"""封面缓存：后台解码 + 缩放，界面线程只取现成的 QPixmap。

大图（比如 FLAC 内嵌的 1359×1359）如果直接在 paint 里解码，滚动会一卡一卡；
这里改成 QThreadPool 后台读图，解码完通过队列交回界面线程转成 QPixmap，
加载期间网格显示占位图，不会阻塞滚动。
"""

from __future__ import annotations

import hashlib
import queue
from collections import OrderedDict
from pathlib import Path

from PySide6.QtCore import QObject, QRectF, QRunnable, QSize, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QColor, QImageReader, QPainter, QPainterPath, QPixmap


def track_colors(seed: str) -> tuple[QColor, QColor]:
    """没有封面时，用曲目 id 生成一组稳定的渐变色。"""
    digest = hashlib.sha1(seed.encode("utf-8")).hexdigest()
    hue = int(digest[:6], 16) % 360
    primary = QColor.fromHsv(hue, 150, 200)
    secondary = QColor.fromHsv((hue + 44) % 360, 165, 130)
    return primary, secondary


class _CoverLoader(QRunnable):
    def __init__(
        self,
        path: Path,
        size: int,
        key: tuple[str, int],
        out: queue.Queue,
    ) -> None:
        super().__init__()
        self._path = path
        self._size = size
        self._key = key
        self._out = out

    def run(self) -> None:
        reader = QImageReader(str(self._path))
        reader.setAutoTransform(True)
        image = reader.read()
        if image.isNull():
            self._out.put((self._key, None))
            return

        size = self._size
        scaled = image.scaled(
            size,
            size,
            Qt.AspectRatioMode.KeepAspectRatioByExpanding,
            Qt.TransformationMode.SmoothTransformation,
        )
        x = max(0, (scaled.width() - size) // 2)
        y = max(0, (scaled.height() - size) // 2)
        self._out.put((self._key, scaled.copy(x, y, size, size)))


class CoverCache(QObject):
    cover_ready = Signal()

    def __init__(
        self, covers_dir: Path, capacity: int = 160, parent: QObject | None = None
    ) -> None:
        super().__init__(parent)
        self._dir = Path(covers_dir)
        self._capacity = capacity
        self._cache: OrderedDict[tuple[str, int], QPixmap] = OrderedDict()
        self._rounded: OrderedDict[tuple[str, int, int], QPixmap] = OrderedDict()
        self._pending: set[tuple[str, int]] = set()
        self._results: queue.Queue = queue.Queue()
        self._pool = QThreadPool.globalInstance()
        self._colors: dict[str, tuple[QColor, QColor]] = {}

        self._drain_timer = QTimer(self)
        self._drain_timer.setInterval(30)
        self._drain_timer.timeout.connect(self._drain)
        self._drain_timer.start()

    # ── 对外接口 ──────────────────────────────────────

    def pixmap(self, name: str, size: int) -> QPixmap | None:
        """有缓存就返回；没有就发起后台加载并返回 None。"""
        if not name:
            return None
        key = (name, size)
        cached = self._cache.get(key)
        if cached is not None:
            self._cache.move_to_end(key)
            return cached
        self._request(name, size, key)
        return None

    def rounded(self, name: str, size: int, radius: int) -> QPixmap | None:
        key = (name, size, radius)
        cached = self._rounded.get(key)
        if cached is not None:
            self._rounded.move_to_end(key)
            return cached

        source = self.pixmap(name, size)
        if source is None:
            return None

        target = QPixmap(size, size)
        target.fill(Qt.GlobalColor.transparent)
        painter = QPainter(target)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        path = QPainterPath()
        path.addRoundedRect(QRectF(0, 0, size, size), radius, radius)
        painter.setClipPath(path)
        painter.drawPixmap(0, 0, source)
        painter.end()

        self._rounded[key] = target
        while len(self._rounded) > self._capacity:
            self._rounded.popitem(last=False)
        return target

    # ── 主色调 ────────────────────────────────────────

    def dominant_colors(self, name: str) -> tuple[QColor, QColor]:
        """取封面平均色，用于窗口氛围光。"""
        cached = self._colors.get(name)
        if cached is not None:
            return cached

        reader = QImageReader(str(self._dir / name))
        reader.setScaledSize(QSize(24, 24))
        image = reader.read()
        if image.isNull():
            fallback = (QColor("#38BDF8"), QColor("#818CF8"))
            self._colors[name] = fallback
            return fallback

        red = green = blue = count = 0
        for y in range(image.height()):
            for x in range(image.width()):
                pixel = image.pixelColor(x, y)
                if pixel.alpha() < 32:
                    continue
                red += pixel.red()
                green += pixel.green()
                blue += pixel.blue()
                count += 1

        if count == 0:
            primary = QColor("#38BDF8")
        else:
            primary = QColor(red // count, green // count, blue // count)
            if primary.value() < 80:
                primary = primary.lighter(160)

        hue = primary.hue()
        if hue < 0:
            secondary = QColor("#818CF8")
        else:
            secondary = QColor.fromHsv(
                (hue + 42) % 360,
                min(255, max(120, primary.saturation())),
                min(230, max(90, primary.value())),
            )

        colors = (primary, secondary)
        self._colors[name] = colors
        return colors

    # ── 后台加载 ──────────────────────────────────────

    def _request(self, name: str, size: int, key: tuple[str, int]) -> None:
        if key in self._pending:
            return
        path = self._dir / name
        if not path.exists():
            return
        self._pending.add(key)
        self._pool.start(_CoverLoader(path, size, key, self._results))

    def _drain(self) -> None:
        changed = False
        while True:
            try:
                key, image = self._results.get_nowait()
            except queue.Empty:
                break

            self._pending.discard(key)
            if image is None:
                continue

            self._cache[key] = QPixmap.fromImage(image)
            while len(self._cache) > self._capacity:
                self._cache.popitem(last=False)
            changed = True

        if changed:
            self.cover_ready.emit()
