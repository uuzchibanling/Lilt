"""主题：色板 + QSS 模板。"""

from __future__ import annotations

from pathlib import Path
from string import Template

from PySide6.QtWidgets import QApplication

RESOURCES = Path(__file__).resolve().parents[1] / "resources"

COLORS: dict[str, str] = {
    "bg": "#0B0D11",
    "window": "#0C0E13",
    "surface": "#101217",
    "surface2": "#161922",
    "line": "#20232B",
    "line_soft": "#1A1D24",
    "text": "#F3F4F6",
    "muted": "#7A7F8A",
    "muted2": "#9AA0AA",
    "accent": "#9AE6B4",
    "accent_hover": "#B2F5EA",
    "accent_soft": "#16261F",
    "accent_ink": "#062818",
    "rose": "#FB7185",
    "rose_soft": "#2A1720",
    "danger": "#FB7185",
}


def color(name: str) -> str:
    return COLORS[name]


def stylesheet() -> str:
    template = Template((RESOURCES / "theme.qss").read_text(encoding="utf-8"))
    return template.substitute(COLORS)


def apply_theme(app: QApplication) -> None:
    app.setStyleSheet(stylesheet())
