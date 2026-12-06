from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtTest import QSignalSpy, QTest

from lilt.core.models import Track
from lilt.ui.player_bar import PlayerBar
from lilt.ui.widgets.seek_slider import SeekSlider


def test_seek_slider_maps_click(app):
    slider = SeekSlider()
    slider.setRange(0, 100)
    slider.resize(380, 16)

    assert slider.value_at(0) == 0
    assert 45 <= slider.value_at(190) <= 55
    assert slider.value_at(380) == 100


def test_seek_slider_jumps_on_click(app):
    slider = SeekSlider()
    slider.setRange(0, 1000)
    slider.resize(380, 16)
    slider.show()

    spy = QSignalSpy(slider.seek_requested)
    QTest.mouseClick(slider, Qt.MouseButton.LeftButton, pos=QPoint(285, 8))

    assert spy.count() == 1
    assert 700 <= spy.at(0)[0] <= 820


def test_player_bar_track_state(app):
    bar = PlayerBar()
    track = Track(path="C:/m/1.mp3", title="Song", artist="Artist", duration=120)

    bar.set_track(track)

    assert bar.play_button.isEnabled()
    assert bar.seek.isEnabled()
    assert bar.time_label.text() == "0:00/2:00"
    assert bar.cover_label.size() == QSize(72, 72)

    bar.set_track(None)
    assert not bar.seek.isEnabled()
    assert bar.play_button.isEnabled() is False
