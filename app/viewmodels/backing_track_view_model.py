"""Backing tracks, made by a plugin — the model behind Nocturne's hidden tab.

A batch queue of tracks waiting for an instrumental, run strictly one at a
time. Sequential is not a simplification here: making an instrumental is heavy
work for whatever does it, so a second concurrent job would make both slower
and could starve the machine outright.

Who makes them is an enabled plugin that offers ``instrumentals`` — the core
does not do it itself and knows nothing about how it is done. With no such
plugin the queue still exists, and says so (:attr:`available`); the
instrumentals already in the library play either way.

The list is a ``QAbstractListModel`` of jobs rather than of library tracks,
because what the tab shows is per-job state — queued, running, done, failed —
which no track list has a place for.
"""
from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from PySide6.QtCore import (
    QAbstractListModel,
    QModelIndex,
    QObject,
    QThread,
    Property,
    Qt,
    Signal,
    Slot,
)

from app.importer.import_workers import InstrumentalMakeWorker, InstrumentalStatusWorker
from app.services.track_service import TrackService
from app.viewmodels.worker_threads import own_worker

logger = logging.getLogger(__name__)

NO_MAKER = (
    "No enabled plugin makes backing tracks — install or turn one on in "
    "Settings → Plugins"
)

# Job states, as strings because they go straight to QML.
STATE_QUEUED = "queued"
STATE_RUNNING = "running"
STATE_DONE = "done"
STATE_FAILED = "failed"
STATE_CANCELLED = "cancelled"

_ROLE_BASE = int(Qt.ItemDataRole.UserRole) + 1
ROLE_TRACK_ID = _ROLE_BASE
ROLE_TITLE = _ROLE_BASE + 1
ROLE_ARTIST = _ROLE_BASE + 2
ROLE_STATE = _ROLE_BASE + 3
ROLE_PROGRESS = _ROLE_BASE + 4
ROLE_MESSAGE = _ROLE_BASE + 5

_ROLE_NAMES = {
    ROLE_TRACK_ID: b"trackId",
    ROLE_TITLE: b"title",
    ROLE_ARTIST: b"artist",
    ROLE_STATE: b"state",
    ROLE_PROGRESS: b"progress",
    ROLE_MESSAGE: b"message",
}


class BackingTrackViewModel(QAbstractListModel):
    """Queue, run and report on jobs that make a track's instrumental."""

    queue_changed = Signal()
    running_changed = Signal()
    availability_changed = Signal()
    status_changed = Signal()
    error_occurred = Signal(str)
    batch_finished = Signal()

    def __init__(
        self,
        track_service: TrackService,
        backing_service,
        provider_registry: Any = None,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._track_service = track_service
        self._backing = backing_service
        self._registry = provider_registry
        if provider_registry is not None:
            provider_registry.changed.connect(self._on_providers_changed)

        self._jobs: List[Dict[str, Any]] = []
        self._active_track_id: Optional[int] = None

        self._thread: Optional[QThread] = None
        self._worker: Optional[InstrumentalMakeWorker] = None
        self._status_thread: Optional[QThread] = None
        self._status_worker: Optional[InstrumentalStatusWorker] = None

        self._status: str = ""
        self._status_ready: bool = False
        self._checking: bool = False
        # Whether the status on screen may no longer be true. Starts that way —
        # nothing has been asked — and goes back to it whenever the plugins do
        # anything at all, which includes their settings changing.
        self._status_stale: bool = True
        # Bumped by every change, so an answer that was asked for before one
        # can tell it no longer settles the question.
        self._generation: int = 0
        self._asked_generation: int = 0

    # ==================================================================
    # Model
    # ==================================================================

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return len(self._jobs)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= len(self._jobs):
            return None
        job = self._jobs[index.row()]
        return {
            ROLE_TRACK_ID: job["track_id"],
            ROLE_TITLE: job["title"],
            ROLE_ARTIST: job["artist"],
            ROLE_STATE: job["state"],
            ROLE_PROGRESS: job["progress"],
            ROLE_MESSAGE: job["message"],
        }.get(int(role))

    def roleNames(self) -> dict[int, bytes]:
        return _ROLE_NAMES

    # ==================================================================
    # Properties
    # ==================================================================

    @Property(int, notify=queue_changed)
    def jobCount(self) -> int:
        return len(self._jobs)

    @Property(int, notify=queue_changed)
    def completedCount(self) -> int:
        """Jobs that will not run again — done, failed or cancelled."""
        return sum(
            1 for j in self._jobs
            if j["state"] in (STATE_DONE, STATE_FAILED, STATE_CANCELLED)
        )

    @Property(int, notify=queue_changed)
    def succeededCount(self) -> int:
        return sum(1 for j in self._jobs if j["state"] == STATE_DONE)

    @Property(int, notify=queue_changed)
    def failedCount(self) -> int:
        return sum(1 for j in self._jobs if j["state"] == STATE_FAILED)

    @Property(bool, notify=running_changed)
    def isRunning(self) -> bool:
        return self._active_track_id is not None

    @Property(int, notify=running_changed)
    def activeProgress(self) -> int:
        """0-100 within the track currently being worked on."""
        job = self._job_for(self._active_track_id) if self._active_track_id else None
        return int(job["progress"]) if job else 0

    @Property(str, notify=running_changed)
    def activeStage(self) -> str:
        job = self._job_for(self._active_track_id) if self._active_track_id else None
        return str(job["message"]) if job else ""

    @Property(str, notify=running_changed)
    def activeTitle(self) -> str:
        job = self._job_for(self._active_track_id) if self._active_track_id else None
        return str(job["title"]) if job else ""

    # ---- who makes them ------------------------------------------------

    @Property(bool, notify=availability_changed)
    def available(self) -> bool:
        """Whether an enabled plugin makes backing tracks — what Generate needs."""
        return self._maker() is not None

    @Property(str, notify=availability_changed)
    def makerName(self) -> str:
        """The plugin that would make them, by its own name. ``""`` when none would."""
        maker = self._maker()
        return maker.name if maker is not None else ""

    @Property(str, notify=status_changed)
    def status(self) -> str:
        """What the plugin last said about whether it is ready, in its own words.

        Kept when the plugins change, until it is asked again: an answer that
        might be out of date is still more use on screen than a blank.
        """
        return self._status

    @Property(bool, notify=status_changed)
    def statusReady(self) -> bool:
        return self._status_ready

    @Property(bool, notify=status_changed)
    def isCheckingStatus(self) -> bool:
        return self._checking

    # ==================================================================
    # Status
    # ==================================================================

    @Slot()
    def checkStatusIfNeeded(self) -> None:
        """Ask when a page that shows the answer opens, unless it is known.

        Asking may cost the plugin seconds of work, which is far too much to
        spend at startup for a feature most sessions never touch, and pointless
        to repeat once it has answered. A "not ready" does count as no answer:
        whatever was wrong may well have just been fixed, which is generally
        why someone is back on this page.
        """
        if self._checking or (self._status_ready and not self._status_stale):
            return
        self.checkStatus()

    @Slot()
    def checkStatus(self) -> None:
        """Ask the plugin that makes backing tracks whether it is ready."""
        if self._checking:
            return
        maker = self._maker()
        if maker is None:
            self._status = ""
            self._status_ready = False
            self.status_changed.emit()
            return

        self._checking = True
        self._asked_generation = self._generation
        self.status_changed.emit()

        thread = QThread(self)
        worker = InstrumentalStatusWorker(maker)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(self._on_status)
        own_worker(thread, worker, self._on_status_stopped)
        self._status_thread = thread
        self._status_worker = worker
        thread.start()

    @Slot(bool, str)
    def _on_status(self, ready: bool, message: str) -> None:
        self._status_ready = bool(ready)
        self._status = str(message or "")
        # Something moved while this was being asked, so it answers for what
        # was there before. Shown all the same, and asked again next time.
        self._status_stale = self._asked_generation != self._generation

    @Slot()
    def _on_status_stopped(self) -> None:
        self._status_thread = None
        self._status_worker = None
        self._checking = False
        self.status_changed.emit()

    @Slot()
    def _on_providers_changed(self) -> None:
        """A plugin was turned on or off, installed, removed or reconfigured."""
        self._generation += 1
        self._status_stale = True
        self.availability_changed.emit()

    def _maker(self) -> Any:
        if self._registry is None:
            return None
        return self._registry.instrumental_maker()

    # ==================================================================
    # Queue
    # ==================================================================

    @Slot("QVariantList")
    def enqueue(self, track_ids: list) -> None:
        """Add tracks to the batch, skipping ones already queued or covered.

        Does not start anything — the user presses Generate. Opening the tab
        with work already running should not silently add to it.
        """
        existing = {j["track_id"] for j in self._jobs
                    if j["state"] in (STATE_QUEUED, STATE_RUNNING)}
        additions: List[Dict[str, Any]] = []

        for raw in track_ids:
            try:
                track_id = int(raw)
            except (TypeError, ValueError):
                continue
            # 0xFFFF is the vault's ceiling: an id past it cannot name a file,
            # so let it fail here rather than deep inside a worker.
            if track_id <= 0 or track_id > 0xFFFF or track_id in existing:
                continue
            if self._backing.has(track_id):
                continue

            track = self._track_service.get_track_by_id(track_id)
            if track is None:
                continue

            existing.add(track_id)
            additions.append({
                "track_id": track_id,
                "title": track.title,
                "artist": track.artist,
                "state": STATE_QUEUED,
                "progress": 0,
                "message": "",
            })

        if not additions:
            return

        start = len(self._jobs)
        self.beginInsertRows(QModelIndex(), start, start + len(additions) - 1)
        self._jobs.extend(additions)
        self.endInsertRows()
        self.queue_changed.emit()

    @Slot(int)
    def removeJob(self, track_id: int) -> None:
        """Drop a job from the list. The running one cannot be removed, only cancelled."""
        row = self._row_for(track_id)
        if row is None or self._jobs[row]["state"] == STATE_RUNNING:
            return
        self.beginRemoveRows(QModelIndex(), row, row)
        self._jobs.pop(row)
        self.endRemoveRows()
        self.queue_changed.emit()

    @Slot()
    def clearFinished(self) -> None:
        """Remove every job that will not run again."""
        keep = [j for j in self._jobs
                if j["state"] in (STATE_QUEUED, STATE_RUNNING)]
        if len(keep) == len(self._jobs):
            return
        self.beginResetModel()
        self._jobs = keep
        self.endResetModel()
        self.queue_changed.emit()

    @Slot()
    def clearAll(self) -> None:
        """Empty the list, cancelling anything in flight."""
        self.cancel()
        self.beginResetModel()
        self._jobs = []
        self.endResetModel()
        self.queue_changed.emit()

    # ==================================================================
    # Running
    # ==================================================================

    @Slot()
    def generate(self) -> None:
        """Start working through the queue."""
        if self._active_track_id is not None:
            return
        if self._maker() is None:
            self.error_occurred.emit(NO_MAKER)
            return
        self._pump()

    @Slot()
    def cancel(self) -> None:
        """Stop after the current track, and abandon it if it can be interrupted.

        Everything still queued is marked cancelled immediately, so the list
        stops claiming work that will never happen.
        """
        for row, job in enumerate(self._jobs):
            if job["state"] == STATE_QUEUED:
                self._set_job(row, state=STATE_CANCELLED, message="Cancelled")

        if self._worker is not None:
            self._worker.cancel()
        self.queue_changed.emit()

    def _pump(self) -> None:
        """Start the next queued job, if nothing is running."""
        if self._active_track_id is not None:
            return

        row = next(
            (i for i, j in enumerate(self._jobs) if j["state"] == STATE_QUEUED),
            None,
        )
        if row is None:
            self.batch_finished.emit()
            return

        maker = self._maker()
        if maker is None:
            # Turned off mid-batch. What is left stays queued for when it is back.
            self.error_occurred.emit(NO_MAKER)
            return

        job = self._jobs[row]
        track_id = int(job["track_id"])
        self._active_track_id = track_id
        self._set_job(row, state=STATE_RUNNING, progress=0, message="Starting")

        thread = QThread(self)
        worker = InstrumentalMakeWorker(
            track_id, str(job["title"] or ""), str(job["artist"] or ""),
            self._backing, maker,
        )
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.stage.connect(self._on_stage)
        worker.progress.connect(self._on_progress)
        worker.finished.connect(self._on_finished)
        worker.failed.connect(self._on_failed)
        worker.cancelled.connect(self._on_cancelled)
        own_worker(thread, worker, self._on_stopped)
        self._thread = thread
        self._worker = worker
        thread.start()
        self.running_changed.emit()

    # ---- worker callbacks --------------------------------------------

    @Slot(int, str)
    def _on_stage(self, track_id: int, text: str) -> None:
        row = self._row_for(track_id)
        if row is not None:
            self._set_job(row, message=text)
            self.running_changed.emit()

    @Slot(int, int)
    def _on_progress(self, track_id: int, percent: int) -> None:
        row = self._row_for(track_id)
        if row is not None:
            self._set_job(row, progress=percent)
            self.running_changed.emit()

    @Slot(int)
    def _on_finished(self, track_id: int) -> None:
        row = self._row_for(track_id)
        if row is not None:
            self._set_job(row, state=STATE_DONE, progress=100, message="Done")

    @Slot(int, str)
    def _on_failed(self, track_id: int, message: str) -> None:
        row = self._row_for(track_id)
        if row is not None:
            self._set_job(row, state=STATE_FAILED, message=message)
        logger.warning("Making a backing track failed for track %s: %s", track_id, message)

    @Slot(int)
    def _on_cancelled(self, track_id: int) -> None:
        row = self._row_for(track_id)
        if row is not None:
            self._set_job(row, state=STATE_CANCELLED, message="Cancelled")

    @Slot()
    def _on_stopped(self) -> None:
        """The job's thread has gone. Release it, then take the next job.

        Pumping from here rather than from the worker's `done` is what keeps
        "one job at a time" true: the next one is not sent to the plugin until
        the previous thread has actually stopped, instead of merely having been
        asked to. The track id `done` carries is not needed — every per-job
        state change already happened in the handlers above.
        """
        self._thread = None
        self._worker = None
        self._active_track_id = None
        self.running_changed.emit()
        self.queue_changed.emit()
        self._pump()

    def shutdown(self) -> None:
        """Stop everything before the app exits.

        Called from ``bootstrap.persist_app_state`` after the plugin host has
        shut down, which fails every call still waiting on a plugin — so a
        thread blocked in one wakes, and can be joined here.
        """
        self.cancel()
        stopped = True
        for thread in (self._thread, self._status_thread):
            if thread is None:
                continue
            thread.quit()
            # Brief: the call it was waiting on has already failed, and a hang
            # here would keep the window on screen after the user closed it.
            stopped = thread.wait(3000) and stopped

        # Only if every thread really stopped. Releasing a worker while its
        # thread still runs is the one thing that turns a slow shutdown into a
        # crashed one — see `app.viewmodels.worker_threads`. Holding them costs
        # nothing here; the process is on its way out either way.
        if stopped:
            self._thread = None
            self._status_thread = None
            self._worker = None
            self._status_worker = None
        self._active_track_id = None

    # ==================================================================
    # Helpers
    # ==================================================================

    def _row_for(self, track_id: int) -> Optional[int]:
        for row, job in enumerate(self._jobs):
            if job["track_id"] == track_id:
                return row
        return None

    def _job_for(self, track_id: int) -> Optional[Dict[str, Any]]:
        row = self._row_for(track_id)
        return self._jobs[row] if row is not None else None

    def _set_job(self, row: int, **changes: Any) -> None:
        job = self._jobs[row]
        roles = []
        for key, value in changes.items():
            if job.get(key) == value:
                continue
            job[key] = value
            roles.append({
                "state": ROLE_STATE,
                "progress": ROLE_PROGRESS,
                "message": ROLE_MESSAGE,
            }.get(key, ROLE_STATE))
        if roles:
            idx = self.index(row)
            self.dataChanged.emit(idx, idx, roles)
