import math
import struct
import wave
from pathlib import Path

from lilt.core.scanner import find_audio_files, read_track, scan_dirs


def make_wav(path: Path, seconds: float = 0.2) -> None:
    rate = 8000
    frames = b"".join(
        struct.pack("<h", int(2000 * math.sin(2 * math.pi * 440 * i / rate)))
        for i in range(int(rate * seconds))
    )
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(1)
        wav.setsampwidth(2)
        wav.setframerate(rate)
        wav.writeframes(frames)


def test_read_track_falls_back_to_filename(tmp_path):
    path = tmp_path / "Artist - Song.wav"
    make_wav(path)

    track = read_track(str(path))

    assert track is not None
    assert track.fmt == "wav"
    assert track.artist == "Artist"
    assert track.title == "Song"
    assert track.duration > 0.1


def test_read_track_rejects_broken_file(tmp_path):
    broken = tmp_path / "broken.mp3"
    broken.write_bytes(b"not really an mp3")
    assert read_track(str(broken)) is None


def test_scan_dirs_skips_non_audio(tmp_path):
    make_wav(tmp_path / "a.wav")
    (tmp_path / "cover.jpg").write_bytes(b"x")
    (tmp_path / "notes.txt").write_text("hello")

    tracks, stats = scan_dirs([str(tmp_path)])

    assert len(tracks) == 1
    assert stats.files == 1
    assert stats.parsed == 1
    assert stats.failed == 0


def test_find_audio_files_dedupes_nested_dirs(tmp_path):
    nested = tmp_path / "sub"
    nested.mkdir()
    make_wav(nested / "a.wav")

    found = find_audio_files([str(tmp_path), str(nested)])

    assert len(found) == 1
