"""Putting the queue in the session, and getting it back.

Two forms are written. ``queue_state`` is the whole of it, the way
``app/queue/snapshot.py`` lays it out. Beside it go the flat lists every earlier
version wrote and reads, so opening the same vault in one of those still finds a
queue. They also say when that has happened: such a version leaves
``queue_state`` as it was but not the lists, so if the two disagree the lists
are the newer of the two.

History is only in the lists, because one version's history is any version's.
The songs Autoplay has lined up are only in ``queue_state``. A version without
Autoplay would take them for part of the album.
"""
from __future__ import annotations

import logging
from typing import Callable, Iterable

from app.queue.entries import saved_entries
from app.queue.queue_manager import QueueManager
from app.settings.playback import PlaybackSettings
from app.settings.store import SettingsStore

logger = logging.getLogger(__name__)

STATE_KEY = "queue_state"


def save_queue(store: SettingsStore, manager: QueueManager, settings: PlaybackSettings) -> None:
    """Put the queue and history where :func:`restore_queue` looks."""
    if settings.remember_queue:
        store.session_app_set(STATE_KEY, manager.snapshot())
    else:
        store.session_app_remove(STATE_KEY)

    # History goes in either way: it is the back-stack the Previous button pops
    # from, so without it a session would come back unable to step backwards.
    for name, entries, limit in (
        ("queue", _asked_for(manager), settings.persisted_queue_limit),
        ("history", manager.history_entries(), settings.max_history_size),
    ):
        listed = saved_entries(entries, limit)
        store.session_app_set(f"{name}_entries", listed)
        store.session_app_set(f"{name}_track_ids", [e["id"] for e in listed])


def restore_queue(
    store: SettingsStore,
    manager: QueueManager,
    settings: PlaybackSettings,
    existing_ids: Callable[[Iterable[int]], set[int]],
) -> None:
    """Fill *manager* from the session, without the tracks that have since gone.

    ``existing_ids`` answers which of some ids are still in the library.
    """
    queue = _listed(store, "queue", settings.persisted_queue_limit)
    history = _listed(store, "history", settings.max_history_size)

    if not (settings.remember_queue and _restore_state(store, manager, settings, queue, history)):
        _restore_lists(manager, queue, history)

    # The switches as the settings have them. Usually the queue already agrees,
    # and then this changes nothing.
    manager.set_shuffle(settings.shuffle)
    manager.set_autoplay(settings.autoplay)
    manager.set_repeat(settings.repeat_mode)

    known = manager.known_ids()
    gone = known - existing_ids(known)
    if gone:
        manager.remove_tracks(gone)
        manager.set_history([e for e in manager.history_entries() if e["id"] not in gone])


def _asked_for(manager: QueueManager) -> list[dict]:
    """The queue without what Autoplay has lined up behind it."""
    entries = manager.queue_entries()
    lined_up = 0 if manager.plays_similar else manager.part_sizes()[2]
    return entries[:len(entries) - lined_up]


def _restore_state(store, manager, settings, queue: list[dict], history: list[dict]) -> bool:
    state = store.session_app_get(STATE_KEY)
    if state is None:
        return False
    try:
        manager.restore(state, history)
    except ValueError as problem:
        logger.warning("The saved queue is damaged, so the plain list is used: %s", problem)
        return False
    shown = [e["id"] for e in _asked_for(manager)]
    return shown[:settings.persisted_queue_limit] == [e["id"] for e in queue]


def _restore_lists(manager: QueueManager, queue: list[dict], history: list[dict]) -> None:
    """A queue saved by a version that kept only a list.

    What was added by hand becomes up next, and the album or playlist around it
    the collection. With nothing in it that came from one, the whole list was
    put together by hand and stays exactly as it is.
    """
    if any(entry["via"] == "context" for entry in queue):
        added = [e for e in queue[1:] if e["via"] == "queued"]
        songs = queue[:1] + [e for e in queue[1:] if e["via"] != "queued"]
        manager.set_queue([])
        manager.play_collection(songs, start=0, shuffle=False)
        manager.insert_tracks(added)
    else:
        manager.set_queue(queue)
    manager.set_history(history)


def _listed(store: SettingsStore, name: str, limit: int) -> list[dict]:
    """The flat list under *name*, whichever of its two keys is the newer."""
    ids = store.session_app_get(f"{name}_track_ids")
    entries = store.session_app_get(f"{name}_entries")
    if not isinstance(entries, list):
        return saved_entries(ids, limit)
    listed = saved_entries(entries, limit)
    if isinstance(ids, list):
        by_id = saved_entries(ids, limit)
        if [e["id"] for e in listed] != [e["id"] for e in by_id]:
            # A version from before the entries updated only the ids.
            return by_id
    return listed
