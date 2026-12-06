import random

from lilt.core.queue import MODES, next_index, previous_index, shuffled_indices


def test_sequential_next_wraps():
    assert next_index(0, 3) == 1
    assert next_index(2, 3) == 0


def test_empty_queue():
    assert next_index(0, 0) is None
    assert previous_index(0, 0) == 0


def test_previous():
    assert previous_index(2, 3) == 1
    assert previous_index(0, 3) == 0


def test_only_sequential_and_shuffle_modes():
    assert MODES == ("sequential", "shuffle")


def test_shuffled_indices_is_a_permutation():
    order = shuffled_indices(10, rng=random.Random(7))
    assert sorted(order) == list(range(10))


def test_shuffled_indices_can_put_current_first():
    order = shuffled_indices(8, first=3, rng=random.Random(2))
    assert order[0] == 3
    assert sorted(order) == list(range(8))


def test_shuffled_indices_avoids_previous_track_first():
    for seed in range(20):
        order = shuffled_indices(6, avoid_first=4, rng=random.Random(seed))
        assert sorted(order) == list(range(6))
        assert order[0] != 4


def test_shuffled_indices_handles_empty_and_single():
    assert shuffled_indices(0) == []
    assert shuffled_indices(1, avoid_first=0) == [0]
