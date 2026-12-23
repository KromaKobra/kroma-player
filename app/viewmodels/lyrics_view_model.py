"""Lyrics ViewModel — the words to the playing track, and finding them.

Reads the ``lyrics`` table rather than the audio file. That is the whole change
from what this used to be: ``_read_lyrics_tag()`` opened the playing track's
Opus file with mutagen **on the UI thread** every time the track changed while
the tab was open, so a track on a slow drive stalled the interface and nothing
could ask which tracks had lyrics at all. The files still carry their
``LYRICS`` tag — the table is a faster copy of it, not a replacement. See
``docs/architecture/decisions/0008-lyrics-are-mirrored-into-the-database.md``.

Three paths put lyrics in front of the user, in the order they are tried:

1. **The table.** A primary-key lookup on the shared session. The normal path.
2. **The file's own tag, lazily.** A miss falls back to reading that one file —
   one track, only when it is actually being played — and copies what it finds
   into the table. This is what makes the table correct for a library whose
   walk never ran or was interrupted, and it is why the table can be deleted
   without losing anything.
3. **A search.** ``fetchLyrics()``, behind the mic button, for a track that
   simply never had any. Off the UI thread; see :mod:`app.lyrics.workers`.

And once per library, the walk: the first time the tab is opened, every track
with no lyrics row has its file read in the background and its tag copied in.
See :class:`app.settings.lyrics.LyricsSettings` for why that is remembered.

Someone can also write or correct the words. ``saveWordsFor()`` takes the whole page
back at once and gives every line the time it had, by the rules in
:mod:`app.lyrics.editing`. *When* a line is sung is changed in
:class:`~app.viewmodels.lyrics_timing_view_model.LyricsTimingViewModel`.

Nothing here writes a file. Everything a search finds goes through
:class:`~app.services.lyrics_service.LyricsService`, which writes the row and
then the tag, in that order.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from PySide6.QtCore import (
    Property,
    QObject,
    QStandardPaths,
    QThread,
    QUrl,
    Signal,
    Slot,
)

from app.exporter.naming import track_filename
from app.lyrics.editing import Carried, carry_times
from app.lyrics.parse import (
    format_lrc,
    is_synced,
    parse_document,
    parse_lrc,
    parse_lrc_header,
    plain_words,
)
from app.lyrics.tags import read_lyrics_tag
from app.lyrics.workers import LyricsFetchWorker, LyricsTagSweepWorker
from app.services.lyrics_service import (
    SOURCE_MANUAL,
    SOURCE_SEARCH,
    SOURCE_TAG,
    LyricsService,
)
from app.settings.lyrics import LyricsSettings
from app.viewmodels.worker_threads import own_worker

if TYPE_CHECKING:
    from app.viewmodels.player_view_model import PlayerViewModel

logger = logging.getLogger(__name__)


class LyricsViewModel(QObject):
    """Exposes the lyrics for the currently-playing track."""

    lyrics_changed = Signal()
    current_line_changed = Signal()
    active_changed = Signal()

    # The mic button's own state. Separate from `lyrics_changed` because it
    # moves while the lyrics do not: a search that finds nothing changes the
    # button back and leaves the pane exactly as it was.
    fetching_changed = Signal()
    fetch_failed = Signal(str)

    # A refused save. Distinct from `fetch_failed` because they are different
    # sentences about different things: one is "the internet had nothing", this
    # one is "what you wrote cannot be stored".
    edit_failed = Signal(str)

    # How an export ended: the path that was written, or why it was not.
    lyrics_exported = Signal(str)
    export_failed = Signal(str)

    def __init__(
        self,
        player_vm: PlayerViewModel,
        lyrics_service: Optional[LyricsService] = None,
        settings: Optional[LyricsSettings] = None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._player_vm = player_vm
        # Optional so a test — or a GUI harness — can build the view model with
        # nothing behind it. Without a service there is no table to read, which
        # reads as "this track has no lyrics" everywhere rather than as an error.
        self._service = lyrics_service
        self._settings = settings if settings is not None else LyricsSettings(None)

        self._active = False
        self._dirty = True
        self._loading = False

        self._has_lyrics = False
        self._is_synced = False
        self._edited_by_hand = False
        self._plain_text = ""
        self._synced_lines: list[str] = []
        self._synced_timestamps: list[float] = []
        self._current_line_index = -1

        # Whose lyrics are open in an editor, what they were, and which of their times
        # were estimates. None when none are.
        self._edited: Optional[tuple[int, str, list[int]]] = None

        # Where the last export went, so the next one starts there.
        self._export_folder: Optional[Path] = None

        # The search, and the lyrics there were when it was asked for.
        self._fetch_thread: Optional[QThread] = None
        self._fetch_worker: Optional[LyricsFetchWorker] = None
        self._fetch_saw: Optional[str] = None

        # The one-off walk that copies existing tags into the table.
        self._sweep_thread: Optional[QThread] = None
        self._sweep_worker: Optional[LyricsTagSweepWorker] = None

        player_vm.current_track_changed.connect(self._on_track_changed)
        player_vm.position_changed.connect(self._on_position_changed)

        if self._service is not None:
            self._service.event_bus.subscribe("lyrics.updated", self._on_lyrics_updated)

    # ------------------------------------------------------------------
    # Active / lazy-load control
    # ------------------------------------------------------------------

    @Property(bool, notify=active_changed)
    def active(self) -> bool:
        return self._active

    @active.setter
    def active(self, value: bool) -> None:
        value = bool(value)
        if value == self._active:
            return
        self._active = value
        self.active_changed.emit()
        if value:
            if self._dirty:
                self._load()
            # The highlight stood still while hidden, and a paused track will
            # not send the tick that would move it.
            self._on_position_changed()
            # The table exists for this tab, so this is the right moment to pay
            # for filling it — and a user who never opens Lyrics never does.
            self._maybe_start_sweep()

    # ------------------------------------------------------------------
    # Properties exposed to QML
    # ------------------------------------------------------------------

    @Property(bool, notify=lyrics_changed)
    def has_lyrics(self) -> bool:
        return self._has_lyrics

    @Property(bool, notify=lyrics_changed)
    def is_synced(self) -> bool:
        return self._is_synced

    @Property(bool, notify=lyrics_changed)
    def edited_by_hand(self) -> bool:
        """Whether someone wrote or changed these, so replacing them loses work."""
        return self._edited_by_hand

    @Property(str, notify=lyrics_changed)
    def plain_text(self) -> str:
        return self._plain_text

    @Property('QVariantList', notify=lyrics_changed) # type: ignore
    def synced_lines(self) -> list:
        return self._synced_lines

    @Property('QVariantList', notify=lyrics_changed)  # type: ignore
    def synced_timestamps(self) -> list:
        """When each line in ``synced_lines`` is sung, in seconds.

        Parallel to ``synced_lines`` and empty for an unsynced document. This
        is what a GUI needs to draw a timecode beside a line or to seed the
        editor — without it QML holds the words and no way back to a time.
        """
        return list(self._synced_timestamps)

    @Property(int, notify=current_line_changed)
    def current_line_index(self) -> int:
        return self._current_line_index

    @Property(bool, notify=fetching_changed)
    def is_fetching(self) -> bool:
        """Whether a lyric search is running. The mic button's disabled state."""
        return self._fetch_thread is not None

    # ------------------------------------------------------------------
    # Fetching — the mic button
    # ------------------------------------------------------------------

    @Slot()
    def fetchLyrics(self) -> None:  # noqa: N802 — a QML slot, camelCase by convention
        """Search for the playing track's lyrics and store what comes back.

        Deliberately **not** behind any plugin's consent: that gate guards
        obtaining a *recording*, not reading public text about one. This is also
        the same search the fetch path already makes unprompted.

        The identity is frozen here, on the UI thread, and the worker gets three
        plain values — the threading rule again.
        """
        if self._service is None or self._fetch_thread is not None:
            return

        track = self._current_track()
        if track is None:
            return

        track_id = int(track.id)
        title = str(track.title or "")
        artist = str(track.artist or "")

        thread = QThread(self)
        worker = LyricsFetchWorker(track_id, title, artist)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.found.connect(self._on_fetch_found)
        worker.not_found.connect(self._on_fetch_not_found)
        worker.failed.connect(self._on_fetch_failed)
        own_worker(thread, worker, self._on_fetch_stopped)
        self._fetch_thread = thread
        self._fetch_worker = worker
        self._fetch_saw = self._service.get(track_id) or ""
        thread.start()
        self.fetching_changed.emit()

    @Slot(int, str)
    def _on_fetch_found(self, track_id: int, content: str) -> None:
        """Write the result. Runs on the UI thread, which is why it may write.

        A search takes seconds, and someone can write lyrics in them. Those stay:
        nobody agreed to lose what was not there yet when they asked. So do ones that
        are open in an editor, which would otherwise be about other lyrics from here on.
        """
        if self._service is None:
            return
        if self._edited is not None and self._edited[0] == track_id:
            self.fetch_failed.emit("Found lyrics, but kept the ones you are editing")
            return
        if (self._fetch_saw is not None and self._service.source(track_id) == SOURCE_MANUAL
                and self._service.get(track_id) != self._fetch_saw):
            self.fetch_failed.emit("Kept the lyrics you wrote during the search")
            return
        try:
            self._service.save(track_id, content, SOURCE_SEARCH)
        except Exception as exc:  # noqa: BLE001 — a failed write must not kill the tab
            logger.exception("Saving fetched lyrics for track %s failed", track_id)
            self.fetch_failed.emit(str(exc))

    @Slot(int)
    def _on_fetch_not_found(self, track_id: int) -> None:
        # An ordinary outcome, not an error — plenty of tracks have no lyrics
        # anywhere. The view says so as a plain toast.
        self.fetch_failed.emit("No lyrics found for this track")

    @Slot(str)
    def _on_fetch_failed(self, message: str) -> None:
        self.fetch_failed.emit(message)

    @Slot()
    def _on_fetch_stopped(self) -> None:
        """Released on `finished`, not on `done` — see `own_worker`."""
        self._fetch_thread = None
        self._fetch_worker = None
        self._fetch_saw = None
        self.fetching_changed.emit()

    # ------------------------------------------------------------------
    # Exporting
    # ------------------------------------------------------------------

    @Slot(bool, result=str)
    def suggestedExportFile(self, synced: bool) -> str:  # noqa: N802 — a QML slot
        """Where a save dialog should start for the playing track, as a URL.

        ``Artist - Title``, ending in ``.lrc`` with *synced* and in ``.txt``
        without. Empty when there is nothing to export.
        """
        track = self._current_track()
        if track is None or not self._has_lyrics:
            return ""
        folder = self._export_folder
        if folder is None or not folder.is_dir():
            folder = Path(QStandardPaths.writableLocation(
                QStandardPaths.StandardLocation.DocumentsLocation))
        if not folder.is_dir():
            folder = Path.home()
        name = track_filename(track.title, track.artist, ".lrc" if synced else ".txt")
        # Encoded, or a "#" or "%" in a title would be read as part of the URL.
        return bytes(QUrl.fromLocalFile(str(folder / name)).toEncoded().data()).decode("ascii")

    @Slot(int, str, bool)
    def exportLyricsFor(self, track_id: int, destination: str, synced: bool) -> None:  # noqa: N802 — a QML slot
        """Write a track's stored lyrics to *destination*, a path or a file URL.

        With *synced* the document goes out as it is stored, with its timecodes
        and its ``[ar:]``/``[ti:]`` block. Without, only the words do.

        *track_id* is the track the save dialog was opened on. The queue can
        move on while it is open, and the file is already named after that one.
        """
        text = str(destination or "")
        path = QUrl(text).toLocalFile() if text.startswith("file:") else text
        if not path or self._service is None:
            return

        content = self._service.get(int(track_id)) or ""
        if not synced:
            content = plain_words(content)
        if not content.strip():
            self.export_failed.emit("There are no lyrics to export")
            return

        target = Path(path)
        try:
            # Bytes, so the document's own line endings survive on Windows.
            target.write_bytes((content.rstrip() + "\n").encode("utf-8"))
        except OSError as exc:
            logger.warning("Exporting lyrics to %s failed: %s", target, exc)
            self.export_failed.emit(
                f"Could not export the lyrics: {exc.strerror or exc}"
            )
            return
        self._export_folder = target.parent
        self.lyrics_exported.emit(str(target))

    # ------------------------------------------------------------------
    # Editing the words. Their timings are LyricsTimingViewModel's.
    # ------------------------------------------------------------------

    @Slot(int, result=str)
    def beginEdit(self, trackId) -> str:  # noqa: N802, N803 — a QML slot
        """An editor opens on a track, for its words or its timings. Returns its words.

        Those are every line without its time, blank ones too, synced or not. Until
        :meth:`endEdit` a page is compared with these lyrics, whatever else is stored
        meanwhile, and a search does not replace them.
        """
        track_id = int(trackId)
        stored = self._stored(track_id)
        guesses = self._service.estimated(track_id) if self._service is not None else []
        self._edited = (track_id, stored, guesses)
        return "\n".join(parse_document(stored)[1])

    @Slot()
    def endEdit(self) -> None:  # noqa: N802 — a QML slot
        """The editor closed, with or without saving."""
        self._edited = None

    @Slot(int, str, result='QVariantMap')
    def checkWords(self, trackId, text):  # noqa: N802, N803 — a QML slot
        """What :meth:`saveWordsFor` would do, to ask about it first.

        ``estimated`` is how many more lines would get a guessed time.
        ``losesTimings`` is whether synced lyrics would no longer be, because
        these are other words. ``deletes`` is whether lyrics would be removed.
        """
        stored, page = self._carry(int(trackId), text)
        return {
            "estimated": page.fresh,
            "losesTimings": page.loses_timings and bool(page.lines),
            "deletes": bool(stored.strip()) and not page.lines,
        }

    @Slot(int, str)
    def saveWordsFor(self, trackId, text):  # noqa: N802, N803 — a QML slot
        """Store a page of text as the words of a track, with the times that go with it.

        See :func:`app.lyrics.editing.carry_times` for which those are. The
        track is the one the page was opened on, which may not be playing by now.
        """
        if self._service is None:
            return
        if not self._service.has_track(int(trackId)):
            self.edit_failed.emit("This track is no longer in your library")
            return
        stored, page = self._carry(int(trackId), text)
        self._store(int(trackId), page.times, page.lines,
                    parse_lrc_header(str(text)) or parse_lrc_header(stored), page.estimated)

    def _stored(self, track_id: int) -> str:
        return (self._service.get(track_id) if self._service is not None else None) or ""

    def _carry(self, track_id: int, text) -> tuple[str, Carried]:
        """The lyrics that a page was made from, and the page with their times."""
        if self._edited is not None and self._edited[0] == track_id:
            _, stored, guesses = self._edited
        else:
            stored = self._stored(track_id)
            guesses = self._service.estimated(track_id) if self._service is not None else []
        times, lines = parse_document(stored)
        return stored, carry_times(lines, times, str(text or ""), guesses)

    def _store(self, track_id: int, stamps: list, texts: list[str], header: str, estimated=()) -> None:
        """Serialise and hand to the service. The end of every editing path."""
        if not any(text.strip() for text in texts):
            try:
                self._service.delete(track_id)  # type: ignore[union-attr]
            except Exception as exc:  # noqa: BLE001 — a failed write must not kill the tab
                logger.exception("Deleting lyrics for track %s failed", track_id)
                self.edit_failed.emit(str(exc))
            return

        document = format_lrc(stamps, texts, header=header)
        try:
            self._service.save(  # type: ignore[union-attr]
                track_id, document, SOURCE_MANUAL, estimated=estimated)
        except Exception as exc:  # noqa: BLE001 — a failed write must not kill the tab
            logger.exception("Saving edited lyrics for track %s failed", track_id)
            self.edit_failed.emit(str(exc))

    # ------------------------------------------------------------------
    # The one-off tag walk
    # ------------------------------------------------------------------

    def _maybe_start_sweep(self) -> None:
        """Copy every remaining embedded ``LYRICS`` tag into the table, once.

        The target list is built here, on the UI thread, from the repository and
        from ``Track.file_path`` — the worker receives frozen pairs and touches
        no session of its own.
        """
        if self._service is None or self._sweep_thread is not None:
            return
        if self._settings.tag_sweep_done:
            return

        try:
            track_ids = self._service.track_ids_without_lyrics()
        except Exception:  # noqa: BLE001 — a failed walk must not kill the tab
            logger.exception("Could not list tracks without lyrics")
            return

        if not track_ids:
            # Nothing to copy is a finished walk: a library that arrives with
            # every track already covered should not be asked again next launch.
            self._settings.tag_sweep_done = True
            return

        targets = self._sweep_targets(track_ids)

        thread = QThread(self)
        worker = LyricsTagSweepWorker(targets)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.batch.connect(self._on_sweep_batch)
        worker.finished.connect(self._on_sweep_finished)
        own_worker(thread, worker, self._on_sweep_stopped)
        self._sweep_thread = thread
        self._sweep_worker = worker
        thread.start()

    def _sweep_targets(self, track_ids: list[int]) -> list[tuple[int, str]]:
        """Freeze ``(track_id, file_path)`` for every id, on the UI thread.

        ``track_path()`` is pure id arithmetic, so this costs no queries and no
        file access — the worker does all of the opening.
        """
        from app.utils.library_paths import track_path

        return [(int(tid), str(track_path(int(tid)))) for tid in track_ids]

    @Slot(list)
    def _on_sweep_batch(self, entries: list) -> None:
        """Store one batch. On the UI thread, so this may write."""
        if self._service is None or not entries:
            return
        try:
            self._service.save_many(entries, SOURCE_TAG)
        except Exception:  # noqa: BLE001 — one bad batch must not stop the walk
            logger.exception("Storing a batch of copied lyrics failed")

    @Slot(int)
    def _on_sweep_finished(self, found: int) -> None:
        """Mark the walk done. Only on a run that reached the end.

        An interrupted walk leaves the flag clear on purpose: what it did write
        is already in the table and will not be looked at again, so the next run
        picks up exactly where this one stopped.
        """
        self._settings.tag_sweep_done = True
        logger.info("Copied embedded lyrics into the table for %d track(s)", found)

    @Slot()
    def _on_sweep_stopped(self) -> None:
        self._sweep_thread = None
        self._sweep_worker = None

    def shutdown(self) -> None:
        """Stop a running walk at the next file, and wait until it has.

        The walk is the one job here that can still be going when the window
        closes — a fetch is seconds, a first-run walk over a large library is
        not. It writes nothing itself, so stopping it mid-run loses only the
        batch in hand. Waited for, not only asked: Python tears the application
        down as soon as the window has closed, and a thread still running then
        aborts the process instead of letting it exit.
        """
        if self._sweep_worker is not None:
            self._sweep_worker.cancel()
        if self._sweep_thread is not None:
            self._sweep_thread.quit()
            self._sweep_thread.wait(5000)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _current_track(self):
        return getattr(self._player_vm, '_current_track', None)

    def _on_track_changed(self) -> None:
        if self._active:
            self._load()
        else:
            self._dirty = True

    def _on_lyrics_updated(self, track_id: int) -> None:
        """Reload when the track that changed is the one on screen.

        The walk writes a batch at a time and emits per track, so this fires
        often during a first-run copy and almost never after — hence the id
        test rather than an unconditional reload.
        """
        track = self._current_track()
        if track is None or int(track_id) != int(track.id):
            return
        if self._active:
            self._load()
        else:
            self._dirty = True

    def _on_position_changed(self) -> None:
        # Hidden, there is no highlight to move, and after a track change the
        # timings held here are still the previous track's. `active` catches up.
        if not self._active:
            return
        pos: float = self._player_vm.position  # type: ignore[assignment]
        # -1, not 0. A document whose first line is sung at 00:12 has *no*
        # current line before then, and starting the scan at 0 lit that line
        # from the top of the track — through the whole intro, on every song
        # that has one.
        idx = -1
        for i, ts in enumerate(self._synced_timestamps):
            if ts <= pos:
                idx = i
            else:
                break
        if idx != self._current_line_index:
            self._current_line_index = idx
            self.current_line_changed.emit()

    def _load(self) -> None:
        # Re-entrant by construction: the lazy tag copy below writes through
        # the service, which emits `lyrics.updated` synchronously, which lands
        # back here for the same track. Guarding is cheaper than making that
        # write silent — it genuinely is worth announcing to everyone else.
        if self._loading:
            return
        self._loading = True
        try:
            self._load_now()
        finally:
            self._loading = False

    def _load_now(self) -> None:
        self._dirty = False
        raw = self._read_lyrics()
        if not raw or not raw.strip():
            self._has_lyrics = False
            self._is_synced = False
            self._edited_by_hand = False
            self._plain_text = ""
            self._synced_lines = []
            self._synced_timestamps = []
            self.lyrics_changed.emit()
            self._on_position_changed()
            return

        self._has_lyrics = True
        self._edited_by_hand = (
            self._service.source(int(self._current_track().id)) == SOURCE_MANUAL)  # type: ignore[union-attr]
        if is_synced(raw):
            self._is_synced = True
            self._synced_timestamps, self._synced_lines = parse_lrc(raw)
            self._plain_text = ""
        else:
            self._is_synced = False
            # Without its header, which would otherwise be shown as the first
            # lyric. An LRC document's never gets that far.
            self._plain_text = plain_words(raw)
            self._synced_lines = []
            self._synced_timestamps = []

        self.lyrics_changed.emit()
        # Paused, no position arrives that would say which line it is now.
        self._on_position_changed()

    def _read_lyrics(self) -> Optional[str]:
        """The table, then this one track's file tag as a fallback."""
        track = self._current_track()
        if track is None or self._service is None:
            return None

        track_id = int(track.id)
        stored = self._service.get(track_id)
        if stored:
            return stored

        return self._port_tag(track_id, track)

    def _port_tag(self, track_id: int, track) -> Optional[str]:
        """Read this track's ``LYRICS`` tag, copy it into the table, return it.

        The lazy half of the walk. One file open, for a track the user is
        listening to right now, and only until the walk or this has covered it —
        after which the row exists and this is never reached again.

        The service is told not to write the tag back: this text came out of
        that exact file a line ago, so there is nothing to mirror.
        """
        raw = read_lyrics_tag(track.file_path)
        if not raw or not raw.strip():
            return None
        try:
            self._service.save(track_id, raw, SOURCE_TAG)  # type: ignore[union-attr]
        except Exception:  # noqa: BLE001 — showing the lyrics matters more
            logger.exception("Copying the LYRICS tag of track %s failed", track_id)
        return raw
