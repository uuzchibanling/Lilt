"""播放队列算法：纯函数，方便单测。"""

from __future__ import annotations

import random
from typing import Protocol

MODES = ("sequential", "shuffle")


class RandomLike(Protocol):
    def shuffle(self, items: list[int]) -> None: ...


def shuffled_indices(
    length: int,
    *,
    first: int | None = None,
    avoid_first: int | None = None,
    rng: RandomLike | None = None,
) -> list[int]:
    """生成一份完整的随机顺序；可指定第一首或避开上一首。"""
    randomizer = rng or random
    order = list(range(max(0, length)))
    randomizer.shuffle(order)
    if first is not None and 0 <= first < length:
        order.remove(first)
        order.insert(0, first)
    elif avoid_first is not None and len(order) > 1 and order[0] == avoid_first:
        order[0], order[1] = order[1], order[0]
    return order


def next_index(current: int, length: int) -> int | None:
    """返回下一首的下标；顺序播放到结尾后回到第一首。"""
    if length <= 0:
        return None
    if current + 1 < length:
        return current + 1
    return 0


def previous_index(current: int, length: int) -> int:
    """返回上一首的下标；到开头就留在第一首。"""
    if length <= 0:
        return 0
    return max(0, current - 1)
