"""What a saved queue looks like, and whether one can be trusted.

``QueueManager.snapshot()`` writes this and ``QueueManager.restore()`` reads it.
``songs`` is the collection in its own order, as persistable entries. Everything
else points into it by index, and a track from outside the collection is written
out where it stands:

    version       the shape below
    songs         [entry, …]
    source        [type, id] of the album or playlist the songs are from
    unshuffled    the order to return to when shuffle turns off
    resume        how far into that order playback has got
    heard         the songs finished in this pass
    handBuilt     whether this is a queue somebody put together, not an album
    shuffle       which kind of order ``rest`` is in
    current       an index or an entry; null when the queue is empty
    upNext        indexes and entries
    interrupted   the songs in ``upNext`` that are only there for that reason
    rest          indexes
    similar       indexes and entries: what Autoplay found to follow the songs
    like          the track ids it was found for, if ``songs`` is what it found;
                  else null
    refused       the track ids taken out by hand, for Autoplay not to offer again
    history       for each history row, newest first: its index, or null

Repeat is not here, because nothing in the queue depends on it. ``source`` only
names the collection, so one that is missing or damaged is worked out from the
songs instead. ``similar``, ``like`` and ``refused`` came with Autoplay, and a
queue saved before it has none of them.
"""
from __future__ import annotations

from app.queue.entries import saved_entry, shared_source

VERSION = 1

_LISTS = ("songs", "unshuffled", "heard", "upNext", "interrupted", "rest", "history")


def _need(holds: bool, problem: str) -> None:
    if not holds:
        raise ValueError(problem)


def _source(value, songs: list[dict]) -> tuple[str, int]:
    if (isinstance(value, list) and len(value) == 2
            and isinstance(value[0], str) and type(value[1]) is int):
        return value[0], value[1]
    return shared_source(songs)


def checked(snapshot) -> dict:
    """Return *snapshot* ready to use, or raise ValueError if it does not add up.

    It comes from a file, and half a queue is worse than none. So this looks at
    everything the queue relies on, before any of it has been applied.
    """
    _need(isinstance(snapshot, dict) and snapshot.get("version") == VERSION,
          "not a snapshot this version can read")
    for key in _LISTS:
        _need(isinstance(snapshot.get(key), list), f"{key} is not a list")

    songs = [saved_entry(value) for value in snapshot["songs"]]
    _need(None not in songs, "a song cannot be read")

    def is_song(value) -> bool:
        return type(value) is int and 0 <= value < len(songs)

    for key in ("unshuffled", "heard", "interrupted", "rest"):
        values = snapshot[key]
        _need(all(is_song(v) for v in values) and len(set(values)) == len(values),
              f"{key} does not point into the collection")

    def front(value):
        """A row that may be a song of the collection or a track from outside."""
        if is_song(value):
            return value
        entry = saved_entry(value) if isinstance(value, dict) else None
        _need(entry is not None, "a row of the queue cannot be read")
        return entry

    current = snapshot.get("current")
    up_next = [front(value) for value in snapshot["upNext"]]
    rest, heard = snapshot["rest"], set(snapshot["heard"])
    similar, like = snapshot.get("similar", []), snapshot.get("like")
    refused = snapshot.get("refused", [])
    _need(isinstance(similar, list), "similar is not a list")
    similar = [front(value) for value in similar]
    for ids in (refused, [] if like is None else like):
        _need(isinstance(ids, list) and all(type(v) is int for v in ids),
              "that is not a list of tracks")
    if like is not None:
        _need(not similar, "similar songs are waiting behind similar songs")
    if current is None:
        _need(not up_next and not rest and not similar,
              "tracks are waiting, but none is current")
    else:
        current = front(current)

    shown = [v for v in (current, *up_next, *rest, *similar) if type(v) is int]
    _need(len(set(shown)) == len(shown), "a song is in the queue twice")
    _need(not heard & set(shown), "a song is both finished and still to come")
    _need(set(snapshot["interrupted"]) <= {v for v in up_next if type(v) is int},
          "a song was interrupted, but is not waiting")
    _need(len(snapshot["unshuffled"]) == len(songs), "the unshuffled order is incomplete")
    past = [v if is_song(v) else -1 for v in snapshot["history"] if v is not None]
    _need(set(past) <= heard and len(set(past)) == len(past), "history does not match the pass")
    resume = snapshot.get("resume")
    _need(type(resume) is int and 0 <= resume <= len(songs), "resume is out of range")

    return {
        "songs": songs, "source": _source(snapshot.get("source"), songs),
        "unshuffled": list(snapshot["unshuffled"]), "resume": resume,
        "heard": heard, "handBuilt": bool(snapshot.get("handBuilt")),
        "shuffle": bool(snapshot.get("shuffle")),
        "current": current, "upNext": up_next, "rest": rest,
        "similar": similar, "like": None if like is None else frozenset(like),
        "refused": set(refused),
        "interrupted": set(snapshot["interrupted"]),
        "history": snapshot["history"],
    }
