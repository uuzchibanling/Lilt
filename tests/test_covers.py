from lilt.core.covers import cover_filename, save_cover

PNG = b"\x89PNG\r\n\x1a\n" + b"fake-image-data"


def test_cover_filename_is_content_based():
    first = cover_filename(PNG, "image/png")
    second = cover_filename(PNG, "image/png")

    assert first == second
    assert first.endswith(".png")


def test_save_cover_writes_once(tmp_path):
    name = save_cover(PNG, "image/png", tmp_path)
    target = tmp_path / name

    assert target.read_bytes() == PNG

    again = save_cover(PNG, "image/png", tmp_path)
    assert again == name
