from PySide6.QtCore import QSize
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QSignalSpy

from lilt.ui.cover_cache import CoverCache


def make_cover(path):
    image = QImage(300, 300, QImage.Format.Format_RGB32)
    image.fill(QColor("#A8E6CF"))
    image.save(str(path))


def test_cover_loads_in_background(app, tmp_path):
    make_cover(tmp_path / "cover.png")
    cache = CoverCache(tmp_path)

    spy = QSignalSpy(cache.cover_ready)
    assert cache.pixmap("cover.png", 100) is None
    assert spy.wait(3000)

    pixmap = cache.pixmap("cover.png", 100)
    assert pixmap is not None
    assert pixmap.size() == QSize(100, 100)


def test_rounded_cover_uses_cache(app, tmp_path):
    make_cover(tmp_path / "cover.png")
    cache = CoverCache(tmp_path)

    spy = QSignalSpy(cache.cover_ready)
    cache.pixmap("cover.png", 80)
    assert spy.wait(3000)

    rounded = cache.rounded("cover.png", 80, 8)
    assert rounded is not None
    assert rounded.size() == QSize(80, 80)


def test_missing_cover_returns_none(app, tmp_path):
    cache = CoverCache(tmp_path)
    assert cache.pixmap("missing.jpg", 100) is None
    assert cache.rounded("missing.jpg", 100, 8) is None
