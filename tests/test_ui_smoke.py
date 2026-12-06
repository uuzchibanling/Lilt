"""界面冒烟测试：新布局、工具栏、视图/排序/收藏、快捷键。"""

from __future__ import annotations

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QSignalSpy, QTest
from PySide6.QtWidgets import QApplication, QPushButton

from lilt.core.models import Track
from lilt.core.store import Store
from lilt.ui.main_window import MainWindow
from lilt.ui.theme import stylesheet


@pytest.fixture()
def window(app, tmp_path):
    win = MainWindow(store=Store(base=tmp_path), auto_scan=False)
    yield win
    win.close()
    win.deleteLater()


def test_window_builds(window):
    assert window.width() == 1000
    assert window.height() == 700
    assert window.windowTitle() == "Lilt"
    assert window.minimumWidth() == window.maximumWidth() == 1000
    assert window.title_bar.height() == 40
    assert window.dock.isVisible() or not window.isVisible()


def test_stylesheet_fully_substituted():
    qss = stylesheet()
    assert "$" not in qss
    assert "#9AE6B4" in qss


def test_dock_and_popovers_are_opaque():
    qss = stylesheet()
    assert "background-color: #0E1015;" in qss
    assert "rgba(14, 16, 21, 82%)" not in qss
    assert "rgba(14, 16, 21, 88%)" not in qss


def test_view_toggle_updates_library_and_dock(window):
    window._view_mode = "grid"
    window._toggle_view()
    assert window.library_view.mode() == "list"

    window._toggle_view()
    assert window.library_view.mode() == "grid"


def test_favorites_filter(window):
    tracks = [
        Track(path="C:/m/1.mp3", title="Zed", artist="Z", favorite=True),
        Track(path="C:/m/2.mp3", title="Alpha", artist="A"),
    ]
    window.library.tracks = tracks
    window._refresh_library()

    window._toggle_favorites()
    assert window.library_view.favorites_only() is True
    assert [track.title for track in window.library_view.tracks()] == ["Zed"]

    window._toggle_favorites()
    assert window.library_view.favorites_only() is False
    assert len(window.library_view.tracks()) == 2


def test_sort_selection_reorders(window):
    tracks = [
        Track(path="C:/m/1.mp3", title="Zed Song", artist="Z"),
        Track(path="C:/m/2.mp3", title="Alpha Song", artist="A"),
        Track(path="C:/m/3.mp3", title="Amy Song", artist="A/B"),
    ]
    window.library.tracks = tracks
    window._refresh_library()

    window._on_sort_selected("name")
    assert [track.title for track in window.library_view.tracks()] == [
        "Alpha Song",
        "Amy Song",
        "Zed Song",
    ]

    window._on_sort_selected("artist")
    assert [track.title for track in window.library_view.tracks()] == [
        "Alpha Song",
        "Amy Song",
        "Zed Song",
    ]


def test_search_filters_library(window):
    tracks = [
        Track(path="C:/m/1.mp3", title="Alpha", artist="A"),
        Track(path="C:/m/2.mp3", title="Beta", artist="B"),
    ]
    window.library.tracks = tracks
    window._refresh_library()

    window.dock.search_input.setText("Beta")
    assert [track.title for track in window.library_view.tracks()] == ["Beta"]

    window.reset_filters()
    assert window.dock.search_input.text() == ""
    assert len(window.library_view.tracks()) == 2


def test_grid_single_click_bounces_and_double_click_plays(window, monkeypatch):
    window.show()
    tracks = [
        Track(path="C:/m/1.mp3", title="Alpha", artist="A"),
        Track(path="C:/m/2.mp3", title="Beta", artist="B"),
    ]
    window.library.tracks = tracks
    window._refresh_library()
    monkeypatch.setattr(window.player, "_load_current", lambda **kwargs: None)

    view = window.library_view.grid_view
    index = view.model().index(0, 0)
    rect = view.visualRect(index)
    assert not rect.isEmpty()
    center = rect.center()

    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=center)
    assert window.player.current_track is None
    assert view._bounce_row == 0

    bounce_calls: list[int] = []
    original_bounce = view.start_bounce
    view.start_bounce = lambda row: (bounce_calls.append(row), original_bounce(row))  # type: ignore[method-assign]
    QTest.mouseDClick(view.viewport(), Qt.MouseButton.LeftButton, pos=center)
    assert window.player.current_track is not None
    assert window.player.current_track.title == "Alpha"
    assert len(bounce_calls) <= 1


def test_list_single_click_does_not_play_and_double_click_plays(window, monkeypatch):
    window.show()
    tracks = [
        Track(path="C:/m/1.mp3", title="Alpha", artist="A"),
        Track(path="C:/m/2.mp3", title="Beta", artist="B"),
    ]
    window.library.tracks = tracks
    window._refresh_library()
    window.library_view.set_mode("list")
    QApplication.processEvents()
    monkeypatch.setattr(window.player, "_load_current", lambda **kwargs: None)

    view = window.library_view.list_view
    index = view.model().index(0, 0)
    rect = view.visualRect(index)
    assert not rect.isEmpty()
    center = rect.center()

    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=center)
    assert window.player.current_track is None

    QTest.mouseDClick(view.viewport(), Qt.MouseButton.LeftButton, pos=center)
    assert window.player.current_track is not None
    assert window.player.current_track.title == "Alpha"


def test_search_result_double_click_plays_without_closing_search(window, monkeypatch):
    window.show()
    tracks = [
        Track(path="C:/m/1.mp3", title="Alpha", artist="A"),
        Track(path="C:/m/2.mp3", title="Beta", artist="B"),
    ]
    window.library.tracks = tracks
    window._refresh_library()
    monkeypatch.setattr(window.player, "_load_current", lambda **kwargs: None)

    window.open_search()
    window.dock.search_input.setText("Beta")
    QApplication.processEvents()
    view = window.library_view.grid_view
    index = view.model().index(0, 0)
    rect = view.visualRect(index)
    assert not rect.isEmpty()

    QTest.mouseDClick(view.viewport(), Qt.MouseButton.LeftButton, pos=rect.center())

    assert window.player.current_track is not None
    assert window.player.current_track.title == "Beta"
    assert window.dock.search_panel.isVisible() is True


def test_empty_library_and_no_results_states(window):
    window.library.tracks = []
    window._refresh_library()
    assert window.library_view.stack.currentWidget() is window.library_view.empty_library

    window.library.tracks = [Track(path="C:/m/1.mp3", title="Alpha", artist="A")]
    window._refresh_library()
    window.dock.search_input.setText("zzz")
    assert window.library_view.stack.currentWidget() is window.library_view.empty_results


def test_dock_folders_and_actions(window):
    dock = window.dock
    dock.set_folders([r"D:\Music", r"E:\Songs"])
    assert dock.folder_layout.count() == 2

    remove = dock.folder_layout.itemAt(0).widget().findChild(QPushButton, "removeFolder")
    spy = QSignalSpy(dock.remove_folder_requested)
    QTest.mouseClick(remove, Qt.MouseButton.LeftButton)
    assert spy.count() == 1

    scan_spy = QSignalSpy(dock.rescan_requested)
    dock.scan_chip.click()
    assert scan_spy.count() == 1


def test_popover_auto_closes_when_cursor_moves_far(window, monkeypatch):
    window.show()
    window.dock._toggle_settings()
    assert window.dock.settings_panel.isVisible()

    class FarCursor:
        @staticmethod
        def pos():
            return QPoint(-1000, -1000)

    monkeypatch.setattr("lilt.ui.dock.QCursor", FarCursor)
    window.dock._check_auto_close()

    assert window.dock.settings_panel.isVisible() is False


def test_submenu_switches_closes_previous(window):
    window.show()
    window.dock._toggle_queue()
    assert window.dock.queue_panel.isVisible()

    window.dock.settings_btn.click()

    assert window.dock.queue_panel.isVisible() is False
    assert window.dock.settings_panel.isVisible() is True


def test_no_submenu_button_closes_open_popover(window):
    window.show()
    window.dock._toggle_queue()
    assert window.dock.queue_panel.isVisible()

    window.dock.locate_btn.click()

    assert window.dock.queue_panel.isVisible() is False


def test_dock_hides_after_leaving_edge_zone(window, monkeypatch):
    window.show()
    monkeypatch.setattr(window.dock, "underMouse", lambda: False)
    window._dock_grace_until = 0
    window._show_dock()

    window.update_dock_for_pointer(QPoint(window.width() - 20, 300))
    assert window.dock.isVisible() is True

    window.update_dock_for_pointer(QPoint(120, 300))
    assert window.dock._dock_anim is not None
    window.dock.finish_conceal()
    assert window.dock.isVisible() is False


def test_dock_reveals_near_right_edge(window):
    window.show()
    window.dock.hide()

    window.consider_dock(window.mapToGlobal(QPoint(window.width() - 30, 300)))
    assert window.dock.isVisible() is True


def test_locate_track_works_in_grid_and_list(window):
    tracks = [
        Track(path=f"C:/m/{index}.mp3", title=f"Song {index}", artist="A") for index in range(8)
    ]
    window.library.tracks = tracks
    window._refresh_library()
    view = window.library_view

    view.set_mode("grid")
    assert view.locate(tracks[6].id) is True
    assert view.grid_view.currentIndex().row() == 6

    view.set_mode("list")
    assert view.locate(tracks[3].id) is True
    assert view.list_view.currentIndex().row() == 3


def test_volume_shortcuts(window):
    window.player.set_volume(0.5)

    QTest.keyClick(window, Qt.Key.Key_Up)
    assert abs(window.player.volume - 0.55) < 0.01

    QTest.keyClick(window, Qt.Key.Key_Down)
    assert abs(window.player.volume - 0.5) < 0.01


def test_letter_shortcuts_control_player(window, monkeypatch):
    window.show()
    tracks = [
        Track(path=f"C:/m/{index}.mp3", title=f"Song {index}", artist="A") for index in range(4)
    ]
    window.library.tracks = tracks
    window._refresh_library()
    monkeypatch.setattr(window.player, "_load_current", lambda **kwargs: None)
    window.player.play_queue(tracks, 0)
    window.player.set_volume(0.5)

    QTest.keyClick(window, Qt.Key.Key_W)
    assert abs(window.player.volume - 0.55) < 0.01
    QTest.keyClick(window, Qt.Key.Key_S)
    assert abs(window.player.volume - 0.5) < 0.01

    QTest.keyClick(window, Qt.Key.Key_D)
    assert window.player.current_index == 1
    QTest.keyClick(window, Qt.Key.Key_A)
    assert window.player.current_index == 0

    window.player.set_mode("sequential")
    QTest.keyClick(window, Qt.Key.Key_Q)
    assert window.player.mode == "shuffle"

    QTest.keyClick(window, Qt.Key.Key_F)
    assert window.library.get(tracks[0].id).favorite is True


def test_shortcut_ignored_while_typing_in_search(window):
    window.show()
    window.activateWindow()
    search = window.dock.search_input
    window.open_search()
    QApplication.processEvents()
    if QApplication.focusWidget() is not search:
        pytest.skip("offscreen 平台无法把焦点交给输入框")

    window.player.set_volume(0.5)
    QTest.keyClick(search, Qt.Key.Key_Up)
    assert abs(window.player.volume - 0.5) < 0.01
