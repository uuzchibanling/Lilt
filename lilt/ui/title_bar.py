"""极简标题栏：随机颜文字品牌 + 窗口按钮 + 拖动 / 双击最大化。"""

from __future__ import annotations

import random

from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton

from .icons import icon
from .theme import COLORS

BRAND_KAOMOJI = (
    "(*´Д`)つ))´∀`)",
    "σ ﾟ∀ ﾟ) ﾟ∀ﾟ)σ",
    "(　ﾟ∀ﾟ)つ≡≡≡♡♡♡)`ν゜)ｸﾞｼｬ",
    ": ♡｡ﾟ.(*♡´◡` 人´◡` ♡*)ﾟ♡ °・",
    "( ‘д‘⊂彡☆))Д´)",
    "ε=ε=ヾ(;ﾟдﾟ)/",
    "✧*｡٩(ˊᗜˋ*)و✧*｡",
    "⁽⁽٩(๑˃̶͈̀ ᗨ ˂̶͈́)۶⁾⁾",
    "*ଘ(੭*ˊᵕˋ)੭* ੈ✩‧₊˚",
    "(´▽`ʃ♡ƪ)",
    "｜д•´)？",
    "(⁄ ⁄>⁄ ▽ ⁄<⁄ ⁄)",
    "(❁´◡`❁)",
    "（╯‵□′）╯︵┴─┴",
    "Σ(っ °Д °;)っ",
    "(。＿　＿)。ZZzzzz…",
    "✧(≖ ◡ ≖✿)",
    "( *・ω・)✄╰ひ╯",
)

WINDOW_BUTTON = 32
WINDOW_ICON = 28


def _dpr() -> float:
    screen = QGuiApplication.primaryScreen()
    return screen.devicePixelRatio() if screen else 1.0


class TitleBar(QFrame):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setObjectName("titleBar")
        self.setFixedHeight(40)
        self._drag_offset: QPoint | None = None

        row = QHBoxLayout(self)
        row.setContentsMargins(16, 0, 8, 0)
        row.setSpacing(2)

        brand = QLabel(random.choice(BRAND_KAOMOJI), self)
        brand.setObjectName("appTitle")
        row.addWidget(brand)
        row.addStretch(1)

        self._minimize = self._make_button(row, "minimize")
        self._maximize = self._make_button(row, "maximize")
        self._close = self._make_button(row, "close", close=True)

        self._minimize.clicked.connect(self.window().showMinimized)
        self._maximize.clicked.connect(self._toggle_maximize)
        self._close.clicked.connect(self.window().close)

    def _make_button(self, row: QHBoxLayout, name: str, close: bool = False) -> QPushButton:
        button = QPushButton(self)
        button.setObjectName("winBtnClose" if close else "winBtn")
        button.setFixedSize(WINDOW_BUTTON, WINDOW_BUTTON)
        button.setIconSize(QSize(WINDOW_ICON, WINDOW_ICON))
        button.setIcon(icon(name, COLORS["muted"], WINDOW_ICON, _dpr()))
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        row.addWidget(button)
        return button

    # ── 窗口操作 ──────────────────────────────────────

    def set_maximized(self, maximized: bool) -> None:
        name = "restore" if maximized else "maximize"
        self._maximize.setIcon(icon(name, COLORS["muted"], WINDOW_ICON, _dpr()))

    def _toggle_maximize(self) -> None:
        window = self.window()
        toggle = getattr(window, "toggle_maximize", None)
        if callable(toggle):
            toggle()
        elif window.isMaximized():
            window.showNormal()
        else:
            window.showMaximized()

    # ── 拖动 ──────────────────────────────────────────

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_offset = (
                event.globalPosition().toPoint() - self.window().frameGeometry().topLeft()
            )
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._drag_offset is not None and event.buttons() & Qt.MouseButton.LeftButton:
            window = self.window()
            if not window.isMaximized():
                window.move(event.globalPosition().toPoint() - self._drag_offset)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self._toggle_maximize()
        super().mouseDoubleClickEvent(event)
