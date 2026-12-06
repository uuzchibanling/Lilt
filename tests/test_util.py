from lilt.core.util import format_time, is_audio_file, parse_filename, parse_time, primary_artist


def test_format_time_basic():
    assert format_time(0) == "0:00"
    assert format_time(59) == "0:59"
    assert format_time(61) == "1:01"
    assert format_time(3599) == "59:59"
    assert format_time(3600) == "1:00:00"
    assert format_time(3661.9) == "1:01:01"


def test_format_time_invalid():
    assert format_time(None) == "0:00"
    assert format_time(-5) == "0:00"


def test_parse_time():
    assert parse_time("1:23") == 83
    assert parse_time("01:02:03") == 3723
    assert parse_time(" 0:07 ") == 7
    assert parse_time("abc") is None
    assert parse_time("1:99") is None


def test_is_audio_file():
    assert is_audio_file("song.mp3")
    assert is_audio_file("D:/music/a.FLAC")
    assert not is_audio_file("cover.jpg")
    assert not is_audio_file("song")


def test_parse_filename_artist_title():
    assert parse_filename("Artist - Song") == ("Artist", "Song")
    assert parse_filename("01. Artist - Song") == ("Artist", "Song")
    assert parse_filename("01 - Hello") == ("", "Hello")
    assert parse_filename("Just A Song") == ("", "Just A Song")


def test_primary_artist():
    assert primary_artist("Amy/Other") == "Amy"
    assert primary_artist(" Amy / Other ") == "Amy"
    assert primary_artist("Amy／Other") == "Amy"
    assert primary_artist("") == ""
    assert primary_artist("Solo") == "Solo"
