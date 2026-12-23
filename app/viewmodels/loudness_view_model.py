"""LoudnessViewModel: the playing song's loudness, for the bars on the seek bar.

Only while the panel wants it. A song is measured the first time it plays then,
on one worker thread, and its levels are kept in a :class:`LoudnessStore`.
"""
from __future__ import annotations

import logging
import sqlite3
import threading

from PySide6.QtCore import Property, QObject, QThreadPool, Signal, Slot

from app.audio.loudness import measure
from app.audio.loudness_store import LoudnessStore
from app.services.audio_import_service import AudioImportService
from app.utils.binaries import ffmpeg_path

logger = logging.getLogger(__name__)


class LoudnessViewModel(QObject):
    wantedChanged = Signal()
    levelsChanged = Signal()
    availableChanged = Signal()
    # From the worker to this object's thread.
    _measured = Signal(object, object)

    def __init__(self, player, store: LoudnessStore, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._player, self._store = player, store
        self._wanted = False
        self._available = True
        self._levels: list[float] = []
        self._song: tuple[int, str] | None = None   # whose levels are shown, or on their way
        self._cancelled = threading.Event()
        # One at a time: skipping through songs must not start an ffmpeg for each.
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._measured.connect(self._show)
        player.current_track_changed.connect(self._follow)
        player.backing_track_changed.connect(self._follow)

    @Property("QVariantList", notify=levelsChanged)
    def levels(self) -> list[float]:
        """`BARS` numbers from 0 to 1, or none: not wanted, not known yet, or nothing to show."""
        return self._levels

    @Property(bool, notify=availableChanged)
    def available(self) -> bool:
        """Whether songs can be measured. Asked with every song, and by :meth:`look_again`."""
        return self._available

    def _get_wanted(self) -> bool:
        return self._wanted

    def _set_wanted(self, wanted: bool) -> None:
        if wanted == self._wanted:
            return
        self._wanted = wanted
        self.wantedChanged.emit()
        self._follow()

    wanted = Property(bool, _get_wanted, _set_wanted, notify=wantedChanged)

    @Slot()
    def _follow(self) -> None:
        """Another song, its other version, or neither: this is told of both for other reasons too."""
        if self._wanted and self._available != (ffmpeg_path() is not None):
            self._available = not self._available
            self.availableChanged.emit()
            if self._available:
                self._song = None   # The one that plays could not be measured before.
        song = self._player.current_audio() if self._wanted else None
        if song == self._song:
            return
        self._song = song
        self._set_levels([])
        if song is not None:
            self._pool.start(lambda: self._read(song))

    @Slot()
    def look_again(self) -> None:
        """ffmpeg may be here now, or gone."""
        self._follow()

    def _set_levels(self, levels: list[float]) -> None:
        if levels != self._levels:
            self._levels = levels
            self.levelsChanged.emit()

    def _read(self, song: tuple[int, str]) -> None:
        """On the worker thread. A song that was skipped before its turn is not read."""
        if self._cancelled.is_set() or song != self._song:
            return
        levels = None
        try:
            path = AudioImportService.get_track_path(*song)
            levels = self._kept(song, path)
            if levels is None:
                levels = measure(path, self._cancelled)
                if levels:
                    self._keep(song, path, levels)
        except Exception:
            # The seek bar is a plain line then. Nothing here may reach the player.
            logger.exception("Could not measure the loudness of track %s", song)
        finally:
            # On Windows an open connection keeps the file from being removed.
            self._store.close()
        self._measured.emit(song, levels or b"")

    def _kept(self, song, path) -> bytes | None:
        try:
            return self._store.get(*song, path)
        except (OSError, sqlite3.Error) as error:
            logger.debug("No kept loudness for track %s: %s", song, error)
            return None

    def _keep(self, song, path, levels: bytes) -> None:
        try:
            self._store.put(*song, path, levels)
        except (OSError, sqlite3.Error) as error:
            logger.warning("Could not keep the loudness of track %s: %s", song, error)

    @Slot(object, object)
    def _show(self, song: tuple[int, str], levels: bytes) -> None:
        if song == self._song:
            self._set_levels([level / 255 for level in levels])

    def shutdown(self) -> None:
        """End the ffmpeg that may be running, and wait for its thread."""
        self._song = None
        self._cancelled.set()
        self._pool.clear()
        self._pool.waitForDone()
