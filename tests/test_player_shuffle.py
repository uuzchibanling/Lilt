from lilt.core.models import Track
from lilt.core.player import PlayerService


def _tracks(count: int = 6) -> list[Track]:
    return [Track(path=f"C:/music/{index}.mp3", title=str(index)) for index in range(count)]


def test_sequential_loops_to_first_track(app):
    player = PlayerService()
    player._load_current = lambda **kwargs: None  # type: ignore[method-assign]
    tracks = _tracks(4)
    player.play_queue(tracks, 3)

    player.next()

    assert player.current_index == 0
    assert player.current_track is not None
    assert player.current_track.title == "0"
    assert [track.title for track in player.queue] == [str(i) for i in range(4)]


def test_default_order_replaces_shuffled_base(app):
    player = PlayerService()
    player._load_current = lambda **kwargs: None  # type: ignore[method-assign]
    tracks = _tracks(6)
    default = list(reversed(tracks))
    player.play_queue(tracks, 2)
    player.set_mode("shuffle")

    player.set_default_order(default)
    player.set_mode("sequential")

    assert [track.title for track in player.queue] == ["5", "4", "3", "2", "1", "0"]
    assert player.current_track is not None
    assert player.current_track.title == "2"
    assert player.current_index == 3


def test_shuffle_reorders_queue_and_restores_default(app):
    player = PlayerService()
    player._load_current = lambda **kwargs: None  # type: ignore[method-assign]
    tracks = _tracks()
    player.play_queue(tracks, 2)

    player.set_mode("shuffle")

    shuffled = player.queue
    assert player.current_track is not None
    assert player.current_track.title == "2"
    assert player.current_index == 0
    assert sorted(track.title for track in shuffled) == [str(i) for i in range(6)]
    assert [track.title for track in shuffled] != [str(i) for i in range(6)]

    player.set_mode("sequential")

    assert [track.title for track in player.queue] == [str(i) for i in range(6)]
    assert player.current_track is not None
    assert player.current_track.title == "2"
    assert player.current_index == 2

    player.next()
    assert player.current_index == 3
    assert player.current_track is not None
    assert player.current_track.title == "3"


def test_shuffle_cycles_into_a_new_playlist(app):
    player = PlayerService()
    player._load_current = lambda **kwargs: None  # type: ignore[method-assign]
    player.play_queue(_tracks(6), 0)
    player.set_mode("shuffle")

    last_title = None
    for _ in range(6):
        last_title = player.current_track.title
        player.next()

    assert player.current_index == 0
    assert player.current_track is not None
    assert player.current_track.title != last_title
    assert sorted(track.title for track in player.queue) == [str(i) for i in range(6)]
