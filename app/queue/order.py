"""How a shuffled collection is put in order.

One function, so the queue decides *what* is mixed and this decides *how*. The
random source is the caller's, which is what lets a test fix the seed.
"""
from __future__ import annotations

from random import Random
from typing import Callable, Iterable, Optional, TypeVar

T = TypeVar("T")


def mix(
    items: Iterable[T], rng: Random, avoid_first: Optional[Callable[[T], bool]] = None
) -> list[T]:
    """Return *items* in a random order.

    ``avoid_first`` names items that must not come first, so a new pass does not
    open with the song that just ended the last one. If every item is one of
    those, there is nothing to choose between and the order stands.
    """
    mixed = list(items)
    rng.shuffle(mixed)
    if avoid_first is not None:
        for index, item in enumerate(mixed):
            if not avoid_first(item):
                mixed[0], mixed[index] = mixed[index], mixed[0]
                break
    return mixed
