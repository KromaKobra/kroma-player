"""Keeping what a shuffle leans toward ready, so that the button never waits for it.

``app/activity/leaning.py`` works it out from both databases. This runs that on a
thread of its own whenever something it depends on has changed, and keeps the answer.
``QueueManager`` asks for it each time it mixes.

There is none in a private session, with listening history off, while history is
being cleared, or with the setting off. Shuffle then treats every song alike.
"""
from __future__ import annotations

import time
from functools import partial
from typing import Optional

from PySide6.QtCore import QObject, QTimer, Signal, Slot

from app.activity.leaning import Leaning, read_leaning
from app.queue.queue_manager import Leaning as Lean
from app.viewmodels.reader import Reader

#: How long to wait for more changes, so that an import is one reading.
SOON_MS = 1000


class ShuffleLeaning(QObject):
    _library_changed = Signal()     # the event bus can be on any thread

    def __init__(self, paths, event_bus, activity, player, parent=None) -> None:
        super().__init__(parent)
        self._paths, self._activity, self._player = paths, activity, player
        self._leaning: Optional[Leaning] = None
        self._reader = Reader(self)
        self._reader.answered.connect(self._on_answered)
        self._soon = QTimer(self)
        self._soon.setSingleShot(True)
        self._soon.setInterval(SOON_MS)
        self._soon.timeout.connect(self._read)
        self._closing = False

        self._allowed = self._is_allowed()
        activity.changed.connect(self._on_switched)
        player.adaptive_changed.connect(self._on_switched)
        activity.history_changed.connect(self.invalidate)
        self._library_changed.connect(self.invalidate)
        for event in ("track.opinion_changed", "track.added", "track.updated", "track.deleted",
                      "artist.updated", "artist.deleted"):
            event_bus.subscribe(event, lambda *_what: self._library_changed.emit())
        self.invalidate()

    @property
    def busy(self) -> bool:
        """Whether there will be a newer answer in a moment."""
        return self._soon.isActive() or self._reader.busy

    def current(self) -> Lean:
        """What to lean toward now, or None to treat every song alike."""
        if self._leaning is None or not self._is_allowed():
            return None
        return self._leaning.at(time.time())

    def _is_allowed(self) -> bool:
        activity = self._activity
        return (self._player.adaptive and activity.enabled and not activity.privateSession
                and not activity.busy)

    @Slot()
    def _on_switched(self) -> None:
        if self._is_allowed() == self._allowed:
            return
        self._allowed = not self._allowed
        if self._allowed:
            self.invalidate()
        else:
            self._leaning = None
            self._soon.stop()
            self._reader.stop()

    @Slot()
    def invalidate(self) -> None:
        if self._is_allowed() and not self._closing:
            self._soon.start()

    @Slot()
    def _read(self) -> None:
        self._reader.ask(partial(read_leaning, self._paths))

    @Slot(object)
    def _on_answered(self, leaning: Leaning) -> None:
        if self._is_allowed():
            self._leaning = leaning

    def shutdown(self) -> None:
        if self._closing:
            return
        self._closing = True
        self._soon.stop()
        self._reader.shutdown()


__all__ = ["ShuffleLeaning"]
