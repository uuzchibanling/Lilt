"""悬浮播放坞：封面、曲目、喜欢、控制、进度。"""

from __future__ import annotations

from PySide6.QtCore import (
    QEasingCurve,
    QParallelAnimationGroup,
    QPoint,
    QPropertyAnimation,
    QSize,
    Qt,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from ..core.models import Track
from ..core.util import format_time
from .ambient import GlowPanel
from .icons import icon
from .theme import COLORS
from .widgets.seek_slider import SeekSlider
from .widgets.volume_popup import VolumePopup

MODE_ICONS = {
    "sequential": "sequential",
    "shuffle": "shuffle",
}

PLAYER_BUTTON = 32
PLAYER_ICON = 18
PLAY_BUTTON = 32
PLAY_ICON = 18
FAVORITE_BUTTON = 32


def _dpr() -> float:
    screen = QGuiApplication.primaryScreen()
    return screen.devicePixelRatio() if screen else 1.0


class VolumeButton(QPushButton):
    wheel_step = Signal(int)

    def wheelEvent(self, event) -> None:
        delta = event.angleDelta().y()
        if delta:
            self.wheel_step.emit(1 if delta > 0 else -1)
            event.accept()
            return
        super().wheelEvent(event)


class PlayerBar(GlowPanel):
    play_clicked = Signal()
    previous_clicked = Signal()
    next_clicked = Signal()
    seek_requested = Signal(int)
    volume_changed = Signal(float)
    mode_change_requested = Signal()
    favorite_clicked = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("playerDock")
        self.setFixedHeight(88)

        self._track: Track | None = None
        self._title_text = "未播放"
        self._artist_text = "选择一首歌开始"
        self._duration_ms = 0
        self._position_ms = 0
        self._dragging = False
        self._volume = 0.7
        self._mode = "sequential"
        self._cover_cache = None
        self._cover_connected = False
        self._last_playing: bool | None = None
        self._last_favorite: bool | None = None
        self._icon_anims: dict[QPushButton, QVariantAnimation] = {}
        self._track_group: QParallelAnimationGroup | None = None
        self._info_base_pos: QPoint | None = None

        row = QHBoxLayout(self)
        row.setContentsMargins(14, 8, 14, 8)
        row.setSpacing(16)
        # ── 左：封面 + 曲目 + 喜欢 ────────────────────
        left = QWidget(self)
        left.setFixedWidth(240)
        left_row = QHBoxLayout(left)
        left_row.setContentsMargins(0, 0, 0, 0)
        left_row.setSpacing(12)

        self.cover_label = QLabel(left)
        self.cover_label.setObjectName("coverArt")
        self.cover_label.setFixedSize(72, 72)
        self.cover_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cover_label.setPixmap(icon("music", COLORS["muted"], 24, _dpr()).pixmap(24, 24))
        left_row.addWidget(self.cover_label)

        self.cover_old = QLabel(left)
        self.cover_old.setObjectName("coverArt")
        self.cover_old.setFixedSize(72, 72)
        self.cover_old.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cover_old.hide()

        self.info_widget = QWidget(left)
        info = QVBoxLayout(self.info_widget)
        info.setContentsMargins(0, 5, 0, 0)
        info.setSpacing(8)
        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(6)
        self.title_label = QLabel(self._title_text, self.info_widget)
        self.title_label.setObjectName("trackTitle")
        self.title_label.setFixedWidth(118)
        self.favorite_button = QPushButton(self.info_widget)
        self.favorite_button.setObjectName("playerIcon")
        self.favorite_button.setFixedSize(FAVORITE_BUTTON, FAVORITE_BUTTON)
        self.favorite_button.setIconSize(QSize(PLAYER_ICON, PLAYER_ICON))
        self.favorite_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.favorite_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.favorite_button.setEnabled(False)
        title_row.addWidget(self.title_label, 0, Qt.AlignmentFlag.AlignVCenter)
        title_row.addWidget(self.favorite_button, 0, Qt.AlignmentFlag.AlignVCenter)
        title_row.addStretch(1)
        self.artist_label = QLabel(self._artist_text, self.info_widget)
        self.artist_label.setObjectName("trackArtist")
        info.addLayout(title_row)
        info.addWidget(self.artist_label)
        info.addStretch(1)
        left_row.addWidget(self.info_widget, 1)
        row.addWidget(left)

        # ── 右：控制在上，进度条在下 ─────────────────
        right = QVBoxLayout()
        right.setContentsMargins(0, 5, 0, 0)
        right.setSpacing(2)

        controls = QHBoxLayout()
        controls.setContentsMargins(0, 0, 0, 0)
        controls.setSpacing(6)
        controls.addStretch(1)

        self.mode_button = self._icon_button("sequential", PLAYER_BUTTON, PLAYER_ICON)
        self.previous_button = self._icon_button("prev", PLAYER_BUTTON, PLAYER_ICON)
        self.play_button = QPushButton(self)
        self.play_button.setObjectName("playBtn")
        self.play_button.setFixedSize(PLAY_BUTTON, PLAY_BUTTON)
        self.play_button.setIcon(icon("play", COLORS["accent_ink"], PLAY_ICON, _dpr()))
        self.play_button.setIconSize(QSize(PLAY_ICON, PLAY_ICON))
        self.play_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.play_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.next_button = self._icon_button("next", PLAYER_BUTTON, PLAYER_ICON)
        self.volume_button = VolumeButton(self)
        self.volume_button.setObjectName("playerIcon")
        self.volume_button.setFixedSize(PLAYER_BUTTON, PLAYER_BUTTON)
        self.volume_button.setIconSize(QSize(PLAYER_ICON, PLAYER_ICON))
        self.volume_button.setIcon(icon("volume", COLORS["muted"], PLAYER_ICON, _dpr()))
        self.volume_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.volume_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)

        for widget in (
            self.mode_button,
            self.previous_button,
            self.play_button,
            self.next_button,
            self.volume_button,
        ):
            controls.addWidget(widget)
        controls.addStretch(1)
        right.addLayout(controls)

        self.time_label = QLabel("0:00/0:00", self)
        self.time_label.setObjectName("timeLabel")
        self.time_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        self.time_label.setFixedHeight(12)
        right.addWidget(self.time_label)

        self.seek = SeekSlider(self)
        self.seek.setFixedHeight(16)
        right.addWidget(self.seek)
        row.addLayout(right, 1)

        self.volume_popup = VolumePopup(self)
        self.volume_popup.set_value(self._volume)

        # ── 连接 ─────────────────────────────────────
        self.play_button.clicked.connect(lambda: self.play_clicked.emit())
        self.previous_button.clicked.connect(lambda: self.previous_clicked.emit())
        self.next_button.clicked.connect(lambda: self.next_clicked.emit())
        self.mode_button.clicked.connect(lambda: self.mode_change_requested.emit())
        self.favorite_button.clicked.connect(lambda: self.favorite_clicked.emit())
        self.volume_button.clicked.connect(self._toggle_volume_popup)
        self.volume_button.wheel_step.connect(self._on_volume_wheel)
        self.volume_popup.value_changed.connect(lambda v: self.volume_changed.emit(v))

        self.seek.scrub_started.connect(self._on_scrub_started)
        self.seek.scrub_position.connect(self._on_scrub_position)
        self.seek.scrub_finished.connect(self._on_scrub_finished)
        self.seek.seek_requested.connect(lambda ms: self.seek_requested.emit(ms))

        self.set_track(None)

    # ── 外部更新 ──────────────────────────────────────

    def set_track(self, track: Track | None) -> None:
        previous = self._track
        old_pixmap = self.cover_label.pixmap() if previous is not None else None
        self._track = track
        if track is None:
            self._stop_track_animation()
        self._position_ms = 0
        if track is None:
            self._title_text = "未播放"
            self._artist_text = "选择一首歌开始"
            self._duration_ms = 0
            self.seek.setRange(0, 0)
            self.seek.setEnabled(False)
            self._set_seek_empty(True)
            self.favorite_button.setEnabled(False)
            for widget in (self.previous_button, self.play_button, self.next_button):
                widget.setEnabled(False)
            self._set_play_icon(False)
            self._last_playing = False
            self.set_favorite(False, animate=False)
        else:
            self._title_text = track.display_title
            self._artist_text = track.display_artist
            self._duration_ms = int(track.duration * 1000)
            self.seek.setRange(0, max(0, self._duration_ms))
            self.seek.setValue(0)
            self.seek.setEnabled(True)
            self._set_seek_empty(False)
            self.favorite_button.setEnabled(True)
            for widget in (self.previous_button, self.play_button, self.next_button):
                widget.setEnabled(True)
            self._set_play_icon(False)
            self._last_playing = False
            self.set_favorite(track.favorite, animate=False)
        self._update_time()
        self._elide_titles()
        self._update_cover()
        if track is not None and (previous is None or previous.id != track.id):
            self._animate_track_change(old_pixmap)

    def set_cover_cache(self, cache) -> None:
        self._cover_cache = cache
        if cache is not None and not self._cover_connected:
            cache.cover_ready.connect(self._on_cover_ready)
            self._cover_connected = True
        self._update_cover()

    def set_ambient(self, primary, secondary) -> None:
        super().set_ambient(primary, secondary)
        self.volume_popup.set_ambient(primary, secondary)

    def _set_play_icon(self, playing: bool) -> None:
        self.play_button.setIcon(
            icon("pause" if playing else "play", COLORS["accent_ink"], PLAY_ICON, _dpr())
        )

    def set_playing(self, playing: bool) -> None:
        previous = self._last_playing
        self._last_playing = playing
        self._set_play_icon(playing)
        if (
            previous is not None
            and previous != playing
            and self._track is not None
            and self.isVisible()
        ):
            self._pop_icon(self.play_button, PLAY_ICON)

    def set_position(self, milliseconds: int) -> None:
        self._position_ms = max(0, milliseconds)
        if not self._dragging:
            self.seek.setValue(self._position_ms)
            self._update_time()

    def set_duration(self, milliseconds: int) -> None:
        self._duration_ms = max(0, milliseconds)
        self.seek.setRange(0, self._duration_ms)
        self._update_time()

    def set_volume(self, value: float) -> None:
        self._volume = max(0.0, min(1.0, value))
        if self._volume <= 0.001:
            name = "mute"
        elif self._volume < 0.5:
            name = "volume_low"
        else:
            name = "volume"
        self.volume_button.setIcon(icon(name, COLORS["muted"], PLAYER_ICON, _dpr()))
        self.volume_popup.set_value(self._volume)

    def set_mode(self, mode: str) -> None:
        self._mode = mode
        name = MODE_ICONS.get(mode, "sequential")
        color = COLORS["muted"] if mode == "sequential" else COLORS["accent"]
        self.mode_button.setIcon(icon(name, color, PLAYER_ICON, _dpr()))

    def set_favorite(self, favorite: bool, *, animate: bool = True) -> None:
        previous = self._last_favorite
        self._last_favorite = favorite
        name = "heart_filled" if favorite else "heart"
        color = COLORS["rose"] if favorite else COLORS["muted"]
        self.favorite_button.setIcon(icon(name, color, PLAYER_ICON, _dpr()))
        if (
            animate
            and previous is not None
            and previous != favorite
            and self._track is not None
            and self.isVisible()
        ):
            self._pop_icon(self.favorite_button, PLAYER_ICON)

    # ── 内部 ──────────────────────────────────────────

    def _icon_button(self, name: str, size: int, icon_size: int) -> QPushButton:
        button = QPushButton(self)
        button.setObjectName("playerIcon")
        button.setFixedSize(size, size)
        button.setIconSize(QSize(icon_size, icon_size))
        button.setIcon(icon(name, COLORS["muted"], icon_size, _dpr()))
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        return button

    def _pop_icon(self, button: QPushButton, base: int) -> None:
        previous = self._icon_anims.pop(button, None)
        if previous is not None:
            previous.stop()
            previous.deleteLater()
        button.setIconSize(QSize(base, base))
        animation = QVariantAnimation(self)
        animation.setDuration(180)
        animation.setStartValue(1.0)
        animation.setKeyValueAt(0.35, 0.8)
        animation.setEndValue(1.0)
        animation.setEasingCurve(QEasingCurve.Type.OutCubic)

        def apply(value) -> None:
            size = max(1, round(base * float(value)))
            button.setIconSize(QSize(size, size))

        def finished() -> None:
            button.setIconSize(QSize(base, base))
            if self._icon_anims.get(button) is animation:
                self._icon_anims.pop(button, None)

        animation.valueChanged.connect(apply)
        animation.finished.connect(finished)
        self._icon_anims[button] = animation
        animation.start()

    def _stop_track_animation(self) -> None:
        if self._track_group is not None:
            self._track_group.stop()
            self._track_group.deleteLater()
            self._track_group = None
        self.info_widget.setGraphicsEffect(None)
        self.cover_label.setGraphicsEffect(None)
        self.cover_old.setGraphicsEffect(None)
        self.cover_old.hide()
        if self._info_base_pos is not None:
            self.info_widget.move(self._info_base_pos)
            self._info_base_pos = None

    def _animate_track_change(self, old_pixmap) -> None:
        if not self.isVisible():
            return
        self._stop_track_animation()
        self.info_widget.layout().activate()
        base_pos = QPoint(self.info_widget.pos())
        self._info_base_pos = base_pos

        info_effect = QGraphicsOpacityEffect(self.info_widget)
        info_effect.setOpacity(0.0)
        self.info_widget.setGraphicsEffect(info_effect)
        group = QParallelAnimationGroup(self)

        fade = QPropertyAnimation(info_effect, b"opacity", self)
        fade.setDuration(160)
        fade.setStartValue(0.0)
        fade.setEndValue(1.0)
        fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        group.addAnimation(fade)

        slide = QPropertyAnimation(self.info_widget, b"pos", self)
        slide.setDuration(160)
        slide.setStartValue(base_pos + QPoint(0, 4))
        slide.setEndValue(base_pos)
        slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.info_widget.move(base_pos + QPoint(0, 4))
        group.addAnimation(slide)

        if old_pixmap is not None and not old_pixmap.isNull():
            self.cover_old.setPixmap(old_pixmap)
            self.cover_old.setGeometry(self.cover_label.geometry())
            self.cover_old.show()
            self.cover_old.raise_()
            old_effect = QGraphicsOpacityEffect(self.cover_old)
            old_effect.setOpacity(1.0)
            self.cover_old.setGraphicsEffect(old_effect)
            old_fade = QPropertyAnimation(old_effect, b"opacity", self)
            old_fade.setDuration(140)
            old_fade.setStartValue(1.0)
            old_fade.setEndValue(0.0)
            group.addAnimation(old_fade)

            cover_effect = QGraphicsOpacityEffect(self.cover_label)
            cover_effect.setOpacity(0.0)
            self.cover_label.setGraphicsEffect(cover_effect)
            cover_fade = QPropertyAnimation(cover_effect, b"opacity", self)
            cover_fade.setDuration(140)
            cover_fade.setStartValue(0.0)
            cover_fade.setEndValue(1.0)
            group.addAnimation(cover_fade)
        else:
            cover_effect = QGraphicsOpacityEffect(self.cover_label)
            cover_effect.setOpacity(0.0)
            self.cover_label.setGraphicsEffect(cover_effect)
            cover_fade = QPropertyAnimation(cover_effect, b"opacity", self)
            cover_fade.setDuration(140)
            cover_fade.setStartValue(0.0)
            cover_fade.setEndValue(1.0)
            group.addAnimation(cover_fade)

        def finished() -> None:
            self.info_widget.setGraphicsEffect(None)
            self.cover_label.setGraphicsEffect(None)
            self.cover_old.setGraphicsEffect(None)
            self.cover_old.hide()
            self.info_widget.move(base_pos)
            self._info_base_pos = None
            self._track_group = None
            group.deleteLater()

        group.finished.connect(finished)
        self._track_group = group
        group.start()

    def _update_time(self) -> None:
        current = format_time(self._position_ms / 1000)
        total = format_time(self._duration_ms / 1000)
        self.time_label.setText(f"{current}/{total}")

    def _elide_titles(self) -> None:
        metrics = self.title_label.fontMetrics()
        self.title_label.setText(
            metrics.elidedText(self._title_text, Qt.TextElideMode.ElideRight, 118)
        )
        self.artist_label.setText(
            metrics.elidedText(self._artist_text, Qt.TextElideMode.ElideRight, 150)
        )

    def _update_cover(self) -> None:
        pixmap = None
        if self._track is not None and self._track.cover and self._cover_cache is not None:
            pixmap = self._cover_cache.rounded(self._track.cover, 72, 14)
        if pixmap is None:
            pixmap = icon("music", COLORS["muted"], 24, _dpr()).pixmap(24, 24)
        self.cover_label.setPixmap(pixmap)

    def _on_cover_ready(self) -> None:
        if self._track is not None and self._track.cover:
            self._update_cover()

    def _set_seek_empty(self, empty: bool) -> None:
        if empty:
            self.seek.setStyleSheet(
                "QSlider::groove:horizontal {"
                " height: 3px; background: rgba(255,255,255,10%); border-radius: 2px; }"
                "QSlider::sub-page:horizontal { background: transparent; }"
                "QSlider::handle:horizontal {"
                " width: 0px; height: 0px; margin: 0px; background: transparent; }"
            )
        else:
            self.seek.setStyleSheet("")

    def _on_scrub_started(self) -> None:
        self._dragging = True

    def _on_scrub_position(self, value: int) -> None:
        current = format_time(value / 1000)
        total = format_time(self._duration_ms / 1000)
        self.time_label.setText(f"{current}/{total}")

    def _on_scrub_finished(self) -> None:
        self._dragging = False

    def _toggle_volume_popup(self) -> None:
        if self.volume_popup.isVisible():
            self.volume_popup.hide()
        else:
            self.volume_popup.show_above(self.volume_button)

    def _on_volume_wheel(self, direction: int) -> None:
        self.volume_changed.emit(max(0.0, min(1.0, self._volume + direction * 0.05)))

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._elide_titles()
