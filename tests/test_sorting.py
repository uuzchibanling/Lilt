from lilt.core.models import Track
from lilt.core.sorting import sort_tracks


def make(path: str, title: str, artist: str) -> Track:
    return Track(path=path, title=title, artist=artist)


def test_sort_by_name():
    tracks = [make("c", "Beta", "A"), make("a", "alpha", "B"), make("b", "Gamma", "C")]

    ordered = sort_tracks(tracks, "name")

    assert [track.title for track in ordered] == ["alpha", "Beta", "Gamma"]


def test_sort_by_artist_uses_first_artist():
    tracks = [
        make("1", "B", "Zed"),
        make("2", "A", "Amy/Other"),
        make("3", "C", "Amy"),
    ]

    ordered = sort_tracks(tracks, "artist")

    assert [track.title for track in ordered] == ["A", "C", "B"]


def test_sort_random_uses_shuffle_keys():
    tracks = [make("1", "A", "X"), make("2", "B", "Y"), make("3", "C", "Z")]
    keys = {tracks[0].id: 0.1, tracks[1].id: 0.9, tracks[2].id: 0.5}

    ordered = sort_tracks(tracks, "random", keys)

    assert [track.title for track in ordered] == ["A", "C", "B"]
