"""应用入口：QApplication、主题、主窗口、截图模式。"""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtWidgets import QApplication

from . import APP_NAME
from .media_logs import quiet_ffmpeg_logs
from .ui.main_window import MainWindow
from .ui.theme import RESOURCES, apply_theme


def _shot_path(args: list[str]) -> Path:
    if "--shot" in args:
        index = args.index("--shot")
        if index + 1 < len(args):
            return Path(args[index + 1])
    return Path("docs/assets/preview.png")


def _save_shot(window: MainWindow, path: Path, app: QApplication) -> None:
    """截图时把透明窗口垫上一层深色底，PNG 打开不会出现黑边/白边。"""
    grabbed = window.grab()
    canvas = QPixmap(grabbed.size())
    canvas.fill(QColor("#090A0B"))
    painter = QPainter(canvas)
    painter.drawPixmap(0, 0, grabbed)
    painter.end()

    path.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(str(path))
    app.quit()


def run(argv: list[str] | None = None) -> int:
    args = list(sys.argv if argv is None else argv)

    QGuiApplication.setHighDpiScaleFactorRoundingPolicy(
        Qt.HighDpiScaleFactorRoundingPolicy.PassThrough
    )
    app = QApplication(args)
    app.setApplicationName("Lilt")
    app.setApplicationDisplayName(APP_NAME)
    app.setWindowIcon(QIcon(str(RESOURCES / "lilt.ico")))
    app.setFont(QFont("Segoe UI", 9))

    quiet_ffmpeg_logs()

    apply_theme(app)

    window = MainWindow()
    window.show()

    if "--shot" in args:
        path = _shot_path(args)
        QTimer.singleShot(700, lambda: _save_shot(window, path, app))

    return app.exec()
