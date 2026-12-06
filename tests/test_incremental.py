import os

from test_scanner import make_wav

from lilt.core.library import Library
from lilt.core.models import Track
from lilt.core.scanner import scan_dirs
from lilt.core.store import Store


def test_scan_reuses_unchanged_files(tmp_path):
    make_wav(tmp_path / "a.wav")
    tracks, _ = scan_dirs([str(tmp_path)])
    known = {track.path.lower(): track for track in tracks}

    second, stats = scan_dirs([str(tmp_path)], known=known)

    assert stats.reused == 1
    assert stats.parsed == 0
    assert second[0] is tracks[0]


def test_scan_reparses_changed_files(tmp_path):
    path = tmp_path / "a.wav"
    make_wav(path)
    tracks, _ = scan_dirs([str(tmp_path)])
    known = {track.path.lower(): track for track in tracks}

    stat = path.stat()
    os.utime(path, (stat.st_atime + 60, stat.st_mtime + 60))

    _, stats = scan_dirs([str(tmp_path)], known=known)

    assert stats.parsed == 1
    assert stats.reused == 0


def test_library_merge_preserves_favorite_and_added_at(tmp_path):
    library = Library(Store(base=tmp_path))
    old = Track(path="C:/m/a.mp3", favorite=True, added_at=123.0)
    fresh = Track(path="C:/m/a.mp3")
    library.tracks = [old]

    merged = library._merge([fresh])

    assert merged == [fresh]
    assert fresh.favorite is True
    assert fresh.added_at == 123.0
