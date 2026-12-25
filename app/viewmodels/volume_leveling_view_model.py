"""VolumeLevelingViewModel: every song at one loudness, whatever it was mastered at.

A song's loudness is measured once and kept in a :class:`LoudnessStore`. From then on
its level is a subtraction, which the player asks for as it loads the song. No audio
file is ever changed.

While leveling is on, songs that have not been measured are, a few at a time and at
low priority, with those the queue is coming to first. One that plays before its turn
plays as it was recorded.

An instrumental gets the level of its mix, so that switching between the two is no
more of a step than without leveling.
"""
from __future__ import annotations

import logging
import os
import sqlite3
import threading
from collections.abc import Callable, Iterable

from PySide6.QtCore import Property, QObject, QThreadPool, QTimer, Signal, Slot

from app.audio.gain import leveling_gain_db
from app.audio.loudness import integrated_loudness
from app.audio.loudness_store import LoudnessStore
from app.events.event_bus import EventBus
from app.services.audio_import_service import AudioImportService
from app.settings.playback import PlaybackSettings
from app.utils.binaries import ffmpeg_path

logger = logging.getLogger(__name__)

#: Songs measured at once: a few, and never more than half the processor.
JOBS = max(1, min(4, (os.cpu_count() or 2) // 2))

#: How long to wait for more changes, so that an import is one look at the library.
#: It also keeps the first look out of the way while the app starts.
SOON_MS = 2000

#: How many of the songs coming up go before the rest of the library.
AHEAD = 20


class VolumeLevelingViewModel(QObject):
    settingsChanged = Signal()
    remainingChanged = Signal()
    availableChanged = Signal()
    _library_changed = Signal()     # the event bus can be on any thread
    # From the workers to this object's thread.
    _surveyed = Signal(object)
    _measured = Signal(object, object, object)

    def __init__(self, settings: PlaybackSettings, store: LoudnessStore, event_bus: EventBus,
                 track_ids: Callable[[], Iterable[int]], upcoming: Callable[[], Iterable[int]],
                 parent: QObject | None = None) -> None:
        """*track_ids* is the whole library, *upcoming* the queue from the current song on."""
        super().__init__(parent)
        self._settings, self._store = settings, store
        self._track_ids, self._upcoming = track_ids, upcoming
        self._available = True
        # A file's size and time go with everything known about it: once they differ
        # it may be another song.
        self._known: dict[int, tuple[tuple[int, int], float]] | None = None
        self._failed: dict[int, tuple[int, int] | None] = {}
        self._waiting: dict[int, None] = {}     # in order, the next one first
        self._running: set[int] = set()
        self._surveys = 0
        self._cancelled = threading.Event()
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(JOBS)
        self._soon = QTimer(self)
        self._soon.setSingleShot(True)
        self._soon.setInterval(SOON_MS)
        self._soon.timeout.connect(self._survey)
        self._surveyed.connect(self._on_surveyed)
        self._measured.connect(self._on_measured)
        self._library_changed.connect(self._look_soon)
        for event in ("track.added", "track.updated", "track.deleted"):
            event_bus.subscribe(event, lambda *_what: self._library_changed.emit())
        if settings.leveling:
            self._begin()

    # -- for the settings ------------------------------------------------

    def _get_enabled(self) -> bool:
        return self._settings.leveling

    def _set_enabled(self, value: bool) -> None:
        if value == self._settings.leveling:
            return
        self._settings.leveling = value
        if value:
            self._begin()
        else:
            self._soon.stop()
            self._waiting.clear()
            self.remainingChanged.emit()
        self.settingsChanged.emit()

    enabled = Property(bool, _get_enabled, _set_enabled, notify=settingsChanged)

    def _get_target(self) -> float:
        return self._settings.leveling_target_lufs

    def _set_target(self, value: float) -> None:
        previous = self._settings.leveling_target_lufs
        self._settings.leveling_target_lufs = value
        if self._settings.leveling_target_lufs != previous:
            self.settingsChanged.emit()

    targetLufs = Property(float, _get_target, _set_target, notify=settingsChanged)

    @Property(int, notify=remainingChanged)
    def remaining(self) -> int:
        """How many songs are still to be measured."""
        return len(self._waiting) + len(self._running)

    @Property(bool, notify=availableChanged)
    def available(self) -> bool:
        """Whether songs can be measured, which takes ffmpeg. Known while leveling is on."""
        return self._available

    @property
    def busy(self) -> bool:
        return self._soon.isActive() or self._surveys > 0 or self.remaining > 0

    # -- for the player --------------------------------------------------

    def correction_db(self, track_id: int) -> float:
        """What to add to a track's gain, and nothing while its loudness is not known."""
        if not self._settings.leveling:
            return 0.0
        file, known = self._key(track_id), self._known.get(track_id)
        if known is None or known[0] != file:
            if file is not None and self._failed.get(track_id) != file:
                self._put_first([track_id])
            return 0.0
        return leveling_gain_db(known[1], self._settings.leveling_target_lufs)

    @Slot()
    def look_ahead(self) -> None:
        """Another song plays: what the queue comes to next is what to measure next."""
        if self._settings.leveling:
            self._put_first([track for track in list(self._upcoming())[:AHEAD]
                             if track not in self._known and track not in self._failed])

    # -- finding what to measure -----------------------------------------

    def _begin(self) -> None:
        if self._known is None:
            try:
                self._known = self._store.all_integrated()
            except (OSError, sqlite3.Error) as error:
                logger.warning("Could not read the kept loudness: %s", error)
                self._known = {}
            finally:
                self._store.close()
        self._look_soon()

    @Slot()
    def look_again(self) -> None:
        """ffmpeg may be here now, or gone."""
        self._look_soon()

    @Slot()
    def _look_soon(self) -> None:
        if self._settings.leveling and not self._cancelled.is_set():
            self._soon.start()

    def _can_measure(self) -> bool:
        if self._available != (ffmpeg_path() is not None):
            self._available = not self._available
            self.availableChanged.emit()
        return self._available

    @Slot()
    def _survey(self) -> None:
        """Ask a worker which files are new or have changed: it has to look at each one."""
        if not self._can_measure():
            return
        tracks, known, failed = list(self._track_ids()), dict(self._known), dict(self._failed)

        def look() -> None:
            wanted = []
            for track in tracks:
                if self._cancelled.is_set():
                    break
                file = self._key(track)
                if file is not None and failed.get(track) != file and known.get(track, (None,))[0] != file:
                    wanted.append(track)
            self._surveyed.emit(wanted)

        self._surveys += 1
        self._pool.start(look)

    @staticmethod
    def _key(track_id: int) -> tuple[int, int] | None:
        """The size and the time of a track's file, or None without one."""
        try:
            file = AudioImportService.get_track_path(track_id).stat()
        except (OSError, ValueError):
            return None
        return file.st_size, file.st_mtime_ns

    @Slot(object)
    def _on_surveyed(self, wanted: list[int]) -> None:
        self._surveys -= 1
        if not self._settings.leveling:
            return
        # What waits already keeps its place, so that the queue's songs stay in front.
        # What is no longer wanted leaves.
        missing = set(wanted)
        waiting = [track for track in self._waiting if track in missing]
        self._waiting = dict.fromkeys(waiting + wanted)
        self._go_on()

    def _put_first(self, tracks: list[int]) -> None:
        if tracks and self._can_measure():
            self._waiting = dict.fromkeys([*tracks, *self._waiting])
            self._go_on()

    # -- measuring -------------------------------------------------------

    def _go_on(self) -> None:
        for track in self._running:
            self._waiting.pop(track, None)
        while self._waiting and len(self._running) < JOBS and not self._cancelled.is_set():
            track = next(iter(self._waiting))
            del self._waiting[track]
            self._running.add(track)
            self._pool.start(lambda track=track: self._measure(track))
        self.remainingChanged.emit()

    def _measure(self, track_id: int) -> None:
        """On a worker thread."""
        file = lufs = None
        try:
            file = self._key(track_id)
            if file is not None:
                lufs = integrated_loudness(AudioImportService.get_track_path(track_id), self._cancelled)
            if lufs is not None:
                self._store.put_integrated(track_id, file, lufs)
        except (OSError, sqlite3.Error) as error:
            logger.warning("Could not keep the loudness of track %s: %s", track_id, error)
        except Exception:
            logger.exception("Could not measure the loudness of track %s", track_id)
        finally:
            # On Windows an open connection keeps the file from being removed.
            self._store.close()
            self._measured.emit(track_id, file, lufs)

    @Slot(object, object, object)
    def _on_measured(self, track_id: int, file: tuple[int, int] | None, lufs: float | None) -> None:
        self._running.discard(track_id)
        if lufs is None:
            self._failed[track_id] = file
        else:
            self._failed.pop(track_id, None)
            self._known[track_id] = file, lufs
        self._go_on()

    def shutdown(self) -> None:
        """End the ffmpegs that may be running, and wait for their threads."""
        self._cancelled.set()
        self._soon.stop()
        self._waiting.clear()
        self._pool.clear()
        self._pool.waitForDone()
