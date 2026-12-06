"""曲库服务：持有曲目、后台扫描、搜索、收藏。"""

from __future__ import annotations

from PySide6.QtCore import QObject, QThread, Signal

from .models import Track
from .scanner import ScanStats, scan_dirs
from .store import Store


class _ScanThread(QThread):
    progress = Signal(int, int)
    done = Signal(object, float)
    failed = Signal(str)

    def __init__(self, dirs: list[str], known: dict[str, Track], covers_dir) -> None:
        super().__init__()
        self._dirs = list(dirs)
        self._known = known
        self._covers_dir = covers_dir
        self._cancelled = False

    def cancel(self) -> None:
        self._cancelled = True

    def run(self) -> None:  # noqa: D401 - QThread 入口
        try:
            result: tuple[list[Track], ScanStats] = scan_dirs(
                self._dirs,
                known=self._known,
                covers_dir=self._covers_dir,
                progress=self.progress.emit,
                cancelled=lambda: self._cancelled,
            )
            tracks, stats = result
            self.done.emit(tracks, stats.elapsed)
        except Exception as exc:  # noqa: BLE001 - 线程里不能把异常抛给主线程
            self.failed.emit(str(exc))


class Library(QObject):
    changed = Signal()
    favorite_changed = Signal(object)
    scan_started = Signal()
    scan_progress = Signal(int, int)
    scan_finished = Signal(int, float)
    scan_failed = Signal(str)

    def __init__(self, store: Store) -> None:
        super().__init__()
        self._store = store
        self.tracks: list[Track] = store.load_library()
        self._thread: _ScanThread | None = None

    # ── 查询 ──────────────────────────────────────────

    def count(self) -> int:
        return len(self.tracks)

    def search(self, query: str) -> list[Track]:
        text = query.strip().casefold()
        if not text:
            return list(self.tracks)
        return [
            track
            for track in self.tracks
            if text in track.title.casefold() or text in track.artist.casefold()
        ]

    def get(self, track_id: str) -> Track | None:
        for track in self.tracks:
            if track.id == track_id:
                return track
        return None

    @property
    def scanning(self) -> bool:
        return self._thread is not None and self._thread.isRunning()

    # ── 修改 ──────────────────────────────────────────

    def toggle_favorite(self, track_id: str) -> bool:
        track = self.get(track_id)
        if track is None:
            return False
        track.favorite = not track.favorite
        self._store.save_library(self.tracks)
        self.favorite_changed.emit(track)
        return track.favorite

    # ── 扫描 ──────────────────────────────────────────

    def start_scan(self, dirs: list[str]) -> bool:
        if self.scanning:
            return False
        targets = [d for d in dirs if d]
        if not targets:
            self.scan_failed.emit("还没有设置音乐文件夹")
            return False

        self.scan_started.emit()
        known = {track.path.lower(): track for track in self.tracks}
        thread = _ScanThread(targets, known, self._store.covers_dir)
        thread.progress.connect(lambda done, total: self.scan_progress.emit(done, total))
        thread.done.connect(self._on_scan_done)
        thread.failed.connect(self._on_scan_failed)
        thread.finished.connect(self._on_thread_finished)
        self._thread = thread
        thread.start()
        return True

    def stop_scan(self) -> None:
        if self._thread is not None and self._thread.isRunning():
            self._thread.cancel()
            self._thread.wait(1500)

    def clear(self) -> None:
        """清空曲库（比如移除了最后一个音乐文件夹）。"""
        self.stop_scan()
        self.tracks = []
        self._store.save_library([])
        self._cleanup_covers()
        self.changed.emit()

    def _cleanup_covers(self) -> None:
        used = {track.cover for track in self.tracks if track.cover}
        try:
            files = list(self._store.covers_dir.iterdir())
        except OSError:
            return
        for path in files:
            if path.is_file() and path.name not in used:
                try:
                    path.unlink()
                except OSError:
                    pass

    def _on_scan_done(self, tracks: list[Track], elapsed: float) -> None:
        self.tracks = self._merge(tracks)
        self._store.save_library(self.tracks)
        self._cleanup_covers()
        self.scan_finished.emit(len(self.tracks), elapsed)
        self.changed.emit()

    def _on_scan_failed(self, message: str) -> None:
        self.scan_failed.emit(message)

    def _on_thread_finished(self) -> None:
        if self._thread is not None:
            self._thread.deleteLater()
            self._thread = None

    def _merge(self, scanned: list[Track]) -> list[Track]:
        """重新扫描后保留收藏与添加时间。"""
        previous = {track.path.lower(): track for track in self.tracks}
        for track in scanned:
            old = previous.get(track.path.lower())
            if old is None:
                continue
            track.favorite = old.favorite
            track.added_at = old.added_at or track.added_at
        return scanned
