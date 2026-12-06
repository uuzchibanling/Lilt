from lilt.core.models import AppState, Settings, Track
from lilt.core.store import Store


def test_frozen_candidates_prefer_folder_beside_exe(monkeypatch, tmp_path):
    import lilt.core.store as store_module

    class FakeStandardPaths:
        class StandardLocation:
            AppDataLocation = object()

        @staticmethod
        def writableLocation(_location):
            return str(tmp_path / "appdata")

    monkeypatch.delenv("LILT_DATA_DIR", raising=False)
    monkeypatch.setattr(store_module.sys, "frozen", True, raising=False)
    monkeypatch.setattr(store_module.sys, "executable", str(tmp_path / "Lilt.exe"))
    monkeypatch.setattr(store_module, "QStandardPaths", FakeStandardPaths)

    candidates = store_module._candidates()

    assert candidates[0] == tmp_path / "data"
    assert candidates[1] == tmp_path / "appdata"


def test_library_roundtrip(tmp_path):
    store = Store(base=tmp_path)
    tracks = [Track(path="C:/a.mp3", title="A", favorite=True), Track(path="C:/b.flac", title="B")]

    store.save_library(tracks)
    loaded = store.load_library()

    assert len(loaded) == 2
    assert loaded[0].title == "A"
    assert loaded[0].favorite is True


def test_state_roundtrip(tmp_path):
    store = Store(base=tmp_path)
    state = AppState(
        settings=Settings(
            music_dirs=["C:/Music"],
            volume=0.25,
            playback_mode="shuffle",
            view_mode="grid",
            sort_mode="artist",
        )
    )

    store.save_state(state)
    loaded = store.load_state()

    assert loaded.settings.music_dirs == ["C:/Music"]
    assert loaded.settings.playback_mode == "shuffle"
    assert loaded.settings.view_mode == "grid"
    assert loaded.settings.sort_mode == "artist"
    assert abs(loaded.settings.volume - 0.25) < 1e-9


def test_corrupt_json_returns_defaults(tmp_path):
    store = Store(base=tmp_path)
    store.library_path.write_text("{ not json", encoding="utf-8")
    store.state_path.write_text("[1, 2, 3]", encoding="utf-8")

    assert store.load_library() == []
    assert store.load_state() == AppState()
