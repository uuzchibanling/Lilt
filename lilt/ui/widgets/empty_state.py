"""空状态：圆角图标 + 一句说明 + 按钮。"""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..icons import icon
from ..theme import COLORS


class EmptyState(QWidget):
    action = Signal()

    def __init__(
        self,
        icon_name: str,
        title: str,
        text: str,
        action_text: str = "",
        primary: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        box = QFrame(self)
        box.setObjectName("emptyIconBox")
        box.setFixedSize(48, 48)
        box_layout = QHBoxLayout(box)
        box_layout.setContentsMargins(0, 0, 0, 0)
        box_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        art = QLabel(box)
        art.setPixmap(icon(icon_name, COLORS["muted"], 20, 2.0).pixmap(20, 20))
        box_layout.addWidget(art)
        self.art = art
        layout.addWidget(box, 0, Qt.AlignmentFlag.AlignHCenter)
        layout.addSpacing(14)

        self.heading = QLabel(title, self)
        self.heading.setObjectName("emptyTitle")
        self.heading.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.heading)
        layout.addSpacing(6)

        self.body = QLabel(text, self)
        self.body.setObjectName("emptyText")
        self.body.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.body.setWordWrap(True)
        self.body.setFixedWidth(360)
        layout.addWidget(self.body, 0, Qt.AlignmentFlag.AlignHCenter)

        self.button = QPushButton(action_text, self)
        self.button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        if action_text:
            self.button.setObjectName("primary" if primary else "ghost")
            self.button.setCursor(Qt.CursorShape.PointingHandCursor)
            self.button.clicked.connect(self.action.emit)
            layout.addSpacing(16)
            layout.addWidget(self.button, 0, Qt.AlignmentFlag.AlignHCenter)

    def set_content(self, title: str, text: str) -> None:
        self.heading.setText(title)
        self.body.setText(text)

    def set_icon(self, icon_name: str) -> None:
        self.art.setPixmap(icon(icon_name, COLORS["muted"], 20, 2.0).pixmap(20, 20))
