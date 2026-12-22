"""Finding songs for Autoplay in time, without holding anything up.

``QueueManager`` knows when it wants songs and where they go, and
``app/activity/similar.py`` knows which are similar. This runs the one for the
other on a thread of its own, one search at a time.

A search takes a moment, and a queue can be about something else by the time it
ends. What it found is then dropped and the question asked again.
"""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QObject, QThread, QTimer, Slot

from app.activity.workers import SimilarWorker
from app.queue.entries import AUTOPLAY
from app.queue.queue_manager import QueueManager
from app.viewmodels.player_view_model import PlayerViewModel
from app.viewmodels.queue_view_model import QueueViewModel
from app.viewmodels.worker_threads import own_worker


class Autoplay(QObject):
    """Keeps the queue in similar songs, while it asks for them."""

    def __init__(self, paths, queue_manager: QueueManager, queue_vm: QueueViewModel,
                 player: PlayerViewModel, may_read_history: Callable[[], bool],
                 parent=None) -> None:
        """``may_read_history`` is asked before each search and after it."""
        super().__init__(parent)
        self._paths = paths
        self._mgr, self._queue_vm, self._player = queue_manager, queue_vm, player
        self._may_read_history = may_read_history
        self._thread: Optional[QThread] = None
        self._worker: Optional[SimilarWorker] = None
        self._closing = False
        # What there was nothing more to be found for, so as not to ask again
        # until the next song.
        self._nothing_like: Optional[frozenset[int]] = None

        # One look for everything that happens at once, after all of it has.
        self._soon = QTimer(self)
        self._soon.setSingleShot(True)
        self._soon.setInterval(0)
        self._soon.timeout.connect(self._look)
        queue_vm.countChanged.connect(self._soon.start)
        player.repeat_mode_changed.connect(self._soon.start)
        player.current_track_changed.connect(self._look_afresh)
        player.autoplay_changed.connect(self._look_afresh)
        player.backing_track_changed.connect(self._drop_what_would_be_skipped)
        self._soon.start()

    @property
    def busy(self) -> bool:
        """Whether a search is running."""
        return self._thread is not None

    @Slot()
    def _look_afresh(self) -> None:
        """Look even if there was nothing before. There may be new songs."""
        self._nothing_like = None
        self._soon.start()

    @Slot()
    def _look(self) -> None:
        if self._closing or self._thread is not None:
            return      # it looks again when that one ends
        wanted = self._mgr.similar_wanted()
        if wanted is None or wanted.like == self._nothing_like:
            return
        worker = SimilarWorker(
            self._paths, wanted, self._may_read_history(), self._player.adaptive,
            self._player.playable_ids())
        thread = QThread(self)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(self._on_found)
        worker.failed.connect(self._on_failed)
        own_worker(thread, worker, self._on_stopped)
        self._thread, self._worker = thread, worker
        thread.start()

    @Slot()
    def _on_found(self) -> None:
        worker = self._worker
        if self._closing or worker is None:
            return
        if (worker.use_history != self._may_read_history()
                or worker.adapt != self._player.adaptive
                or worker.only != self._player.playable_ids()):
            return      # found by rules that no longer hold
        self._answer(worker, *worker.found)

    @Slot()
    def _on_failed(self) -> None:
        if not self._closing and self._worker is not None:
            self._answer(self._worker, [], False)

    def _answer(self, worker: SimilarWorker, track_ids: list[int], more: bool) -> None:
        if not more:
            self._nothing_like = worker.wanted.like
        self._queue_vm.add_similar(worker.wanted, track_ids, more)

    @Slot()
    def _on_stopped(self) -> None:
        self._thread = self._worker = None
        self._soon.start()

    @Slot()
    def _drop_what_would_be_skipped(self) -> None:
        """Songs without an instrumental, now that those are skipped.

        All of them would go by at once, and the music would stop with
        Autoplay on.
        """
        playable = self._player.playable_ids()
        if playable is None:
            return
        rows = [row for row, entry in enumerate(self._mgr.queue_entries())
                if row and entry.get("sourceType") == AUTOPLAY and entry["id"] not in playable]
        if rows:
            self._queue_vm.removeAtRows(rows)
            self._look_afresh()

    def shutdown(self) -> None:
        if self._closing:
            return
        self._closing = True
        self._soon.stop()
        if self._worker is not None:
            self._worker.cancel()
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait()
            self._thread = self._worker = None
