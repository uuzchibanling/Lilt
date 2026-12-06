from lilt.core.models import AppState, Settings, Track, track_id_for


def test_track_id_is_stable_and_case_insensitive():
    a = track_id_for(r"D:\Music\Song.mp3")
    b = track_id_for(r"d:\music\song.mp3")
    assert a == b
    assert len(a) == 16


def test_track_roundtrip():
    track = Track(path=r"D:\Music\a.mp3", title="A", artist="B", duration=123.4, favorite=True)
    restored = Track.from_dict(track.to_dict())
    assert restored == track


def test_track_from_dict_ignores_unknown_keys():
    track = Track.from_dict({"path": "x.mp3", "unknown": 1, "title": "T"})
    assert track.path == "x.mp3"
    assert track.title == "T"


def test_track_display_fallbacks():
    track = Track(path=r"D:\Music\a.mp3")
    assert track.display_artist == "未知艺术家"
    assert track.display_title == "a.mp3"


def test_state_roundtrip():
    state = AppState(settings=Settings(music_dirs=[r"D:\Music"], volume=0.4))
    restored = AppState.from_dict(state.to_dict())
    assert restored == state


def test_removed_repeat_modes_fall_back_to_sequential():
    for mode in ("repeat_all", "repeat_one", "unknown"):
        restored = Settings.from_dict({"playback_mode": mode})
        assert restored.playback_mode == "sequential"
