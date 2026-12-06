"""播放服务：封装 QMediaPlayer，维护队列与播放模式。"""

from __future__ import annotations

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtMultimedia import QAudioOutput, QMediaPlayer

from .models import Track
from .queue import MODES, next_index, previous_index, shuffled_indices


class PlayerService(QObject):
    track_changed = Signal(object)  # Track | None
    position_changed = Signal(int)  # 毫秒
    duration_changed = Signal(int)  # 毫秒
    playing_changed = Signal(bool)
    mode_changed = Signal(str)
    queue_changed = Signal()
    volume_changed = Signal(float)
    error = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self._audio = QAudioOutput()
        self._audio.setVolume(0.7)
        self._player = QMediaPlayer()
        self._player.setAudioOutput(self._audio)

        self._queue: list[Track] = []
        self._base_queue: list[Track] = []
        self._index = -1
        self._mode = "sequential"
        self._pending_seek_ms = 0
        self._last_volume = 0.7
        self._generation = 0
        self._advance_pending = False
        self._error_streak = 0

        self._player.positionChanged.connect(lambda ms: self.position_changed.emit(ms))
        self._player.durationChanged.connect(self._on_duration_changed)
        self._player.playbackStateChanged.connect(self._on_state_changed)
        self._player.mediaStatusChanged.connect(self._on_media_status)
        self._player.errorOccurred.connect(self._on_error)
        self._audio.volumeChanged.connect(lambda v: self.volume_changed.emit(v))

    # ── 状态 ──────────────────────────────────────────

    @property
    def current_track(self) -> Track | None:
        if 0 <= self._index < len(self._queue):
            return self._queue[self._index]
        return None

    @property
    def mode(self) -> str:
        return self._mode

    @property
    def queue(self) -> list[Track]:
        return list(self._queue)

    @property
    def current_index(self) -> int:
        return self._index

    @property
    def volume(self) -> float:
        return self._audio.volume()

    @property
    def is_playing(self) -> bool:
        return self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    def position(self) -> int:
        return self._player.position()

    def duration(self) -> int:
        return self._player.duration()

    # ── 队列 ──────────────────────────────────────────

    def play_queue(
        self,
        tracks: list[Track],
        index: int = 0,
        *,
        autoplay: bool = True,
        start_position_ms: int = 0,
    ) -> None:
        base = list(tracks)
        if not base:
            self.stop()
            return
        index = max(0, min(index, len(base) - 1))
        self._base_queue = base
        if self._mode == "shuffle":
            order = shuffled_indices(len(base), first=index)
            self._queue = [base[i] for i in order]
            self._index = 0
        else:
            self._queue = base
            self._index = index
        self.queue_changed.emit()
        self._load_current(autoplay=autoplay, start_ms=start_position_ms)

    def play_index(self, index: int) -> None:
        if not (0 <= index < len(self._queue)):
            return
        self._index = index
        self._load_current(autoplay=True)

    def set_default_order(self, tracks: list[Track]) -> None:
        """用当前库的默认顺序重置基准队列，保留正在播放的曲目。"""
        ordered = list(tracks)
        if not ordered:
            return
        current = self.current_track
        self._base_queue = ordered
        if self._mode == "shuffle":
            return
        self._queue = list(ordered)
        if current is not None:
            self._index = next(
                (i for i, track in enumerate(self._queue) if track.id == current.id),
                0,
            )
        else:
            self._index = -1
        self.queue_changed.emit()

    def _load_current(self, *, autoplay: bool, start_ms: int = 0) -> None:
        track = self.current_track
        if track is None:
            return
        self._pending_seek_ms = max(0, start_ms)
        self._generation += 1
        self._player.setSource(QUrl.fromLocalFile(track.path))
        self.track_changed.emit(track)
        self.position_changed.emit(0)
        if autoplay:
            self._player.play()

    # ── 播放控制 ──────────────────────────────────────

    def toggle(self) -> None:
        state = self._player.playbackState()
        if state == QMediaPlayer.PlaybackState.PlayingState:
            self._player.pause()
        elif self.current_track is not None:
            self._player.play()
        elif self._queue:
            self._load_current(autoplay=True)

    def play(self) -> None:
        if self.current_track is None and self._queue:
            self._load_current(autoplay=True)
        else:
            self._player.play()

    def pause(self) -> None:
        self._player.pause()

    def stop(self) -> None:
        self._generation += 1
        self._player.stop()

    def clear(self) -> None:
        """清空队列并回到「未播放」。"""
        self._generation += 1
        self._player.stop()
        self._player.setSource(QUrl())
        self._queue = []
        self._base_queue = []
        self._index = -1
        self.track_changed.emit(None)
        self.position_changed.emit(0)
        self.duration_changed.emit(0)
        self.playing_changed.emit(False)

    def next(self) -> None:
        if self._mode == "shuffle" and self._queue:
            if self._index + 1 < len(self._queue):
                self._index += 1
                self._load_current(autoplay=True)
                return
            # 一轮结束：把整份列表重新洗成下一轮的播放列表
            order = shuffled_indices(len(self._queue), avoid_first=self._index)
            self._queue = [self._queue[i] for i in order]
            self._index = 0
            self.queue_changed.emit()
            self._load_current(autoplay=True)
            return

        self._ensure_sequential_queue()
        index = next_index(self._index, len(self._queue))
        if index is None:
            self._player.stop()
            self.position_changed.emit(0)
            return
        self._index = index
        self._load_current(autoplay=True)

    def _ensure_sequential_queue(self) -> None:
        if self._mode == "shuffle" or not self._base_queue:
            return
        current = self.current_track
        self._queue = list(self._base_queue)
        if current is not None:
            self._index = next(
                (i for i, track in enumerate(self._queue) if track.id == current.id),
                0,
            )

    def previous(self) -> None:
        if self._player.position() > 3000:
            self.seek(0)
            return
        if self._mode == "shuffle" and self._queue:
            if self._index > 0:
                self._index -= 1
                self._load_current(autoplay=True)
            return
        self._ensure_sequential_queue()
        index = previous_index(self._index, len(self._queue))
        if index is None:
            return
        self._index = index
        self._load_current(autoplay=True)

    def seek(self, milliseconds: int) -> None:
        self._player.setPosition(max(0, milliseconds))

    # ── 音量 / 模式 ───────────────────────────────────

    def set_volume(self, value: float) -> None:
        volume = max(0.0, min(1.0, value))
        if volume > 0:
            self._last_volume = volume
        self._audio.setVolume(volume)

    def toggle_mute(self) -> None:
        if self._audio.volume() > 0:
            self._last_volume = self._audio.volume()
            self._audio.setVolume(0.0)
        else:
            self._audio.setVolume(self._last_volume or 0.7)

    def set_mode(self, mode: str) -> None:
        if mode not in MODES or mode == self._mode:
            return
        old = self._mode
        current = self.current_track
        if mode == "shuffle":
            if old != "shuffle":
                self._base_queue = list(self._queue)
            if self._queue:
                start = max(0, self._index) if current is not None else 0
                order = shuffled_indices(len(self._queue), first=start)
                self._queue = [self._queue[i] for i in order]
                self._index = 0
        elif old == "shuffle" and self._base_queue:
            self._queue = list(self._base_queue)
            if current is not None:
                self._index = next(
                    (i for i, track in enumerate(self._queue) if track.id == current.id),
                    0,
                )
            else:
                self._index = -1
        self._mode = mode
        self.queue_changed.emit()
        self.mode_changed.emit(mode)

    def cycle_mode(self) -> None:
        index = MODES.index(self._mode)
        self.set_mode(MODES[(index + 1) % len(MODES)])

    # ── Qt 回调 ───────────────────────────────────────

    def _on_state_changed(self, state: QMediaPlayer.PlaybackState) -> None:
        self.playing_changed.emit(state == QMediaPlayer.PlaybackState.PlayingState)

    def _on_duration_changed(self, duration: int) -> None:
        self.duration_changed.emit(duration)
        self._apply_pending_seek()

    def _apply_pending_seek(self) -> None:
        if self._pending_seek_ms <= 0:
            return
        position = self._pending_seek_ms
        duration = self._player.duration()
        if duration > 0:
            if position >= duration - 1000:
                position = 0
            position = min(position, max(0, duration - 500))
        self._pending_seek_ms = 0
        if position > 0:
            self._player.setPosition(position)
            self.position_changed.emit(position)

    def _on_media_status(self, status: QMediaPlayer.MediaStatus) -> None:
        if status == QMediaPlayer.MediaStatus.LoadedMedia:
            self._error_streak = 0
            self._apply_pending_seek()
        elif status == QMediaPlayer.MediaStatus.EndOfMedia:
            self._schedule_auto_advance()
        elif status == QMediaPlayer.MediaStatus.InvalidMedia:
            if self._error_streak < 3:
                self._error_streak += 1
                self._schedule_auto_advance()
            else:
                self._error_streak = 0
                track = self.current_track
                name = track.display_title if track else "文件"
                self.error.emit(f"无法播放：{name}")
                self._player.stop()

    def _schedule_auto_advance(self) -> None:
        """不要在 mediaStatusChanged 回调里直接换 source。

        FFmpeg 后端在 EndOfMedia 回调中同步 setSource 时，可能对旧管线报
        “Invalid data found when processing input”。推迟到事件循环下一轮再切。
        """
        if self._advance_pending:
            return
        self._advance_pending = True
        generation = self._generation
        QTimer.singleShot(0, lambda: self._auto_advance(generation))

    def _auto_advance(self, generation: int) -> None:
        self._advance_pending = False
        if generation != self._generation:
            return
        self.next()

    def _on_error(self, _error: QMediaPlayer.Error, message: str) -> None:
        if not message:
            return

        # FFmpeg 后端在部分带内嵌封面的 FLAC 接近结尾时会报这个，
        # 但播放通常还能走到 EndOfMedia；此时不打扰用户。
        if "Invalid data found when processing input" in message:
            if self._player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
                return
            if self._is_near_end():
                self._schedule_auto_advance()
                return

        if self._is_near_end(1500) and self._error_streak < 3:
            self._error_streak += 1
            self._schedule_auto_advance()
            return

        self.error.emit(message)

    def _is_near_end(self, tolerance_ms: int = 3000) -> bool:
        duration = self._player.duration()
        if duration <= 0:
            return False
        return self._player.position() >= duration - tolerance_ms
