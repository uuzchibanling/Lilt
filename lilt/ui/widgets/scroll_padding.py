"""给 QListView 增加底部滚动留白，让最后一行能滚到悬浮播放坞上方。

列表 / 网格本身铺满窗口，播放坞是真悬浮层；如果只去掉 viewport 底边距，
滚动到底时最后一排会被播放坞挡住。这里在滚动范围末尾补一段空白，
内容仍然可以画到窗口最底部。
"""

from __future__ import annotations

from PySide6.QtWidgets import QListView


def install_bottom_padding(view: QListView, padding: int = 132) -> None:
    bar = view.verticalScrollBar()
    state = {"target": -1}

    def apply(_minimum: int, maximum: int) -> None:
        if maximum <= 0:
            if state["target"] != 0:
                state["target"] = 0
                bar.setMaximum(0)
            return
        if maximum == state["target"]:
            return
        state["target"] = maximum + padding
        bar.setMaximum(state["target"])

    bar.rangeChanged.connect(apply)
