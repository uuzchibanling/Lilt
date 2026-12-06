"""图标：用户提供的 Iconfont 字形 + 少量内嵌线性 SVG。

工具栏与播放控制使用 Iconfont 的矢量字形；窗口按钮、封面占位等保留
内嵌 SVG。所有图标都按目标颜色重新着色并缓存为 QIcon。
"""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QByteArray, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer

from .iconfont import FONT_ICONS

_HEAD = (
    '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" '
    'stroke="#000000" stroke-width="1.7" stroke-linecap="round" '
    'stroke-linejoin="round">'
)

SVG: dict[str, str] = {
    "music": (
        '<path d="M9.4 17.6V6.3l8.2-1.8v11"/>'
        '<circle cx="7" cy="18" r="2.4"/><circle cx="15.2" cy="16.2" r="2.4"/>'
    ),
    "folder": (
        '<path d="M3.6 7.6a2 2 0 0 1 2-2h2.9l2 2.2h7.9a2 2 0 0 1 2 2v7.6a2 2 0 0 1-2 2H5.6a2 2 0 0 1-2-2z"/>'
    ),
    "minimize": '<path d="M6.5 12h11"/>',
    "maximize": '<rect x="6.8" y="6.8" width="10.4" height="10.4" rx="1"/>',
    "restore": (
        '<rect x="5.8" y="8.2" width="9.4" height="9.4" rx="1"/>'
        '<path d="M8.8 8.2V6.4h9.4v9.4h-1.8"/>'
    ),
    "close": '<path d="M7.2 7.2 16.8 16.8M16.8 7.2 7.2 16.8"/>',
}


def _svg_markup(name: str) -> bytes:
    font_icon = FONT_ICONS.get(name)
    if font_icon is not None:
        view_box, body = font_icon
        return (
            '<svg xmlns="http://www.w3.org/2000/svg" '
            f'viewBox="{view_box}" fill="#000000">{body}</svg>'
        ).encode()
    body = SVG.get(name)
    if body is None:
        raise KeyError(f"未知图标: {name}")
    return (_HEAD + body + "</svg>").encode("utf-8")


@lru_cache(maxsize=512)
def icon(name: str, color: str, size: int = 20, dpr: float = 1.0) -> QIcon:
    """返回染成 color、尺寸为 size 的 QIcon。dpr 用于高分屏。"""
    renderer = QSvgRenderer(QByteArray(_svg_markup(name)))
    px = max(1, int(round(size * dpr)))
    pixmap = QPixmap(px, px)
    pixmap.fill(Qt.GlobalColor.transparent)

    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    renderer.render(painter, QRectF(0, 0, px, px))
    painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceIn)
    painter.fillRect(pixmap.rect(), QColor(color))
    painter.end()

    pixmap.setDevicePixelRatio(dpr)
    return QIcon(pixmap)
