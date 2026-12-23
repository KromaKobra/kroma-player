"""Lyrics timing ViewModel — *Edit timings* and *Tap along*.

Holds a :class:`~app.lyrics.timing_draft.TimingDraft` of one song's lyrics while its
timings are open. Nothing is stored until :meth:`~LyricsTimingViewModel.save`. The draft
belongs to the song it was opened on, which can stop playing meanwhile.

Tapping along is the one part that drives playback. A pass begins paused, a little before
its first line. From there every tap means "the next line starts now", so that::

    the line that is lit at a moment while tapping
    is the line that is lit at that moment when the song is played

Going back in the song is to do a part over: the next tap is for the line that comes next
there. The times of later lines stay until they are tapped again, so that a slip on the seek
bar costs nothing.

What was tapped is one step in the draft, to undo or to save like any other change.
"""
from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Optional

from PySide6.QtCore import Property, QObject, Signal, Slot

from app.lyrics.editing import estimate_missing
from app.lyrics.parse import format_lrc, parse_document, parse_lrc_header, parse_timecode
from app.lyrics.timing_draft import TimingDraft
from app.services.lyrics_service import SOURCE_MANUAL, LyricsService

if TYPE_CHECKING:
    from app.viewmodels.player_view_model import PlayerViewModel

logger = logging.getLogger(__name__)

# How long before its first line a pass begins, in seconds, to hear it coming.
LEAD_IN = 3.0


class LyricsTimingViewModel(QObject):
    """The timings of one song's lyrics, while someone changes them."""

    draft_changed = Signal()    # Anything below may have changed
    failed = Signal(str)

    def __init__(self, player_vm: PlayerViewModel, lyrics_service: LyricsService, parent=None) -> None:
        super().__init__(parent)
        self._player_vm = player_vm
        self._service = lyrics_service

        self._draft: Optional[TimingDraft] = None
        self._track_id = -1
        self._header = ""

        self._tapping = False
        self._tap_from = 0          # the first line of the pass...
        self._tap_start = 0.0       # ...and where the song was when it began
        self._tapped: set[int] = set()  # the lines it has given a time...
        self._lit = -1                  # ...and which of them is being sung, or -1

        player_vm.current_track_changed.connect(self._on_track_changed)
        player_vm.seeked.connect(self._on_seeked)

    # -- what is open ----------------------------------------------------

    @Property(bool, notify=draft_changed)
    def is_open(self) -> bool:
        return self._draft is not None

    @Property(int, notify=draft_changed)
    def track_id(self) -> int:
        return self._track_id

    @Property(bool, notify=draft_changed)
    def playing(self) -> bool:
        """Whether this is the song in the player, playing or paused."""
        return self._draft is not None and self._player_vm.current_track_id == self._track_id

    @Property('QVariantList', notify=draft_changed)
    def times(self) -> list[float]:
        """When each line starts, in seconds. -1 for a line without a time."""
        return [-1.0 if time is None else time for time in self._draft.times] if self._draft else []

    @Property('QStringList', notify=draft_changed)
    def lines(self) -> list[str]:
        return self._draft.lines if self._draft else []

    @Property('QVariantList', notify=draft_changed)
    def estimated(self) -> list[int]:
        """The lines whose time is a guess that nobody has listened to yet."""
        return self._draft.estimated if self._draft else []

    @Property('QVariantList', notify=draft_changed)
    def shown(self) -> list[int]:
        """The lines to draw and to tap: not the blank ones that are only spacing."""
        return self._draft.shown if self._draft else []

    @Property(bool, notify=draft_changed)
    def changed(self) -> bool:
        return self._draft is not None and self._draft.changed

    @Property(bool, notify=draft_changed)
    def complete(self) -> bool:
        """Whether every line has a time, so that this can be saved."""
        return self._draft is not None and self._draft.complete

    @Property(bool, notify=draft_changed)
    def can_undo(self) -> bool:
        return self._draft is not None and self._draft.can_undo

    @Property(bool, notify=draft_changed)
    def can_redo(self) -> bool:
        return self._draft is not None and self._draft.can_redo

    # -- opening, saving, closing ----------------------------------------

    @Slot(int, result=bool)
    def open(self, trackId) -> bool:  # noqa: N803 — a QML slot
        """Open the lyrics of a track. Whatever was open is dropped."""
        self.close()
        stored = self._service.get(int(trackId)) or ""
        times, lines = parse_document(stored)
        if not any(line.strip() for line in lines):
            self.failed.emit("There are no lyrics to time")
            return False
        guesses = self._service.estimated(int(trackId)) + estimate_missing(times, lines)
        self._draft = TimingDraft(times, lines, guesses)
        self._track_id = int(trackId)
        self._header = parse_lrc_header(stored)
        self.draft_changed.emit()
        return True

    @Slot(result=bool)
    def save(self) -> bool:
        """Store the draft and close it. Stays open, and says why, if it could not be."""
        if self._draft is None:
            return False
        missing = sum(1 for index in self._draft.shown if self._draft.times[index] is None)
        if missing:
            self.failed.emit("1 line still has no time" if missing == 1 else f"{missing} lines still have no time")
            return False
        if not self._service.has_track(self._track_id):
            self.failed.emit("This track is no longer in your library")
            return False
        self.endTap()
        document = format_lrc(self._draft.times, self._draft.lines, header=self._header)
        try:
            self._service.save(self._track_id, document, SOURCE_MANUAL)
        except Exception as exc:  # noqa: BLE001 — a failed write must not lose the draft
            logger.exception("Saving the timings of track %s failed", self._track_id)
            self.failed.emit(str(exc))
            return False
        self.close()
        return True

    @Slot()
    def close(self) -> None:
        """Drop the draft. Nothing is stored."""
        if self._draft is None:
            return
        self._draft = None
        self._track_id = -1
        self._tapping = False
        self.draft_changed.emit()

    # -- changing a time -------------------------------------------------

    @Slot()
    def beginDrag(self) -> None:  # noqa: N802 — a QML slot
        if self._draft is not None and not self._tapping:
            self._draft.begin()
            self.draft_changed.emit()

    @Slot(bool)
    def endDrag(self, keep) -> None:  # noqa: N802 — a QML slot
        if self._draft is not None and not self._tapping:
            self._draft.end(keep)
            self.draft_changed.emit()

    @Slot(int, float)
    def move(self, index, seconds) -> None:
        """Start one line at another moment, between the ones around it."""
        if self._has(index):
            self._draft.move(index, seconds)
            self.draft_changed.emit()

    @Slot(int, float)
    def shift(self, index, seconds) -> None:
        """The same, and every later line moves along."""
        if self._has(index):
            self._draft.shift(index, seconds)
            self.draft_changed.emit()

    @Slot(int, str, result=int)
    def retype(self, index, text) -> int:
        """Start a line at a time that was typed. Returns where the line went, or -1."""
        if not self._has(index):
            return -1
        seconds = parse_timecode(text)
        if seconds is None:
            self.failed.emit("Write a time as minutes and seconds, like 01:23.45")
            return -1
        to = self._draft.retype(index, seconds)
        self.draft_changed.emit()
        return to

    @Slot()
    def undo(self) -> None:
        if self._draft is not None and not self._tapping:
            self._draft.undo()
            self.draft_changed.emit()

    @Slot()
    def redo(self) -> None:
        if self._draft is not None and not self._tapping:
            self._draft.redo()
            self.draft_changed.emit()

    def _has(self, index) -> bool:
        return self._draft is not None and not self._tapping and 0 <= index < len(self._draft.lines)

    # -- tapping along ---------------------------------------------------

    @Property(bool, notify=draft_changed)
    def tapping(self) -> bool:
        return self._tapping

    @Property(int, notify=draft_changed)
    def tap_next(self) -> int:
        """The line that the next tap starts, or -1."""
        if not self._tapping:
            return -1
        after = self._lit + 1 if self._lit >= 0 else self._tap_from
        return next((index for index in self._draft.shown if index >= after), -1)

    @Property(int, notify=draft_changed)
    def tap_index(self) -> int:
        """The line that is lit: the last one tapped, or the one before the pass. -1 for none."""
        if not self._tapping:
            return -1
        if self._lit >= 0:
            return self._lit
        return max((index for index in self._draft.shown if index < self._tap_from), default=-1)

    @Slot(int)
    def beginTap(self, index) -> None:  # noqa: N802 — a QML slot
        """Begin a pass at a line, paused. -1 for the first one that needs a time."""
        if self._draft is None or self._tapping:
            return
        if not self.playing:
            self.failed.emit("Play this song to tap along with it")
            return
        shown, times = self._draft.shown, self._draft.times
        if index < 0:
            index = next((line for line in shown if times[line] is None), 0)
        self._tap_from = next((line for line in shown if line >= index), shown[-1])
        if times[self._tap_from] is not None:
            self._tap_start = max(0.0, times[self._tap_from] - LEAD_IN)
        else:
            # It is somewhere after the line before it, so that one is heard again.
            self._tap_start = next((time for time in reversed(times[:self._tap_from]) if time is not None), 0.0)
        self._tapped, self._lit = set(), -1
        self._draft.begin()
        self._player_vm.pause()
        self._player_vm.seek(self._tap_start)
        self._tapping = True
        self.draft_changed.emit()

    @Slot()
    def tap(self) -> None:
        """Play, if the song is paused. If it plays, the next line starts now."""
        if not self._tapping:
            return
        if not self._player_vm.is_playing:
            self._player_vm.play()
            return
        index, times = self.tap_next, self._draft.times
        position = float(self._player_vm.position)
        if self._lit >= 0:
            position = max(position, times[self._lit])
        for later in [line for line in self._tapped if line > index and times[line] <= position]:
            self._forget(later)
        self._draft.mark(index, position)
        self._tapped.add(index)
        self._lit = index
        if self.tap_next < 0:
            self.endTap()
        else:
            self.draft_changed.emit()

    @Slot()
    def untap(self) -> None:
        """Take the last tap back, and go back to hear that line come again."""
        if not self._tapping:
            return
        if self._lit >= 0:
            self._forget(self._lit)
            self._lit = max((line for line in self._tapped if line < self._lit), default=-1)
        self._player_vm.seek(self._draft.times[self._lit] if self._lit >= 0 else self._tap_start)
        self.draft_changed.emit()

    def _forget(self, line: int) -> None:
        self._draft.unmark(line)
        self._tapped.discard(line)

    @Slot()
    def endTap(self) -> None:  # noqa: N802 — a QML slot
        """Stop tapping and keep what was tapped, as one step in the draft."""
        if self._tapping and self._tapped:
            self._draft.settle(self._tapped)
        self._stop_tapping(True)

    @Slot()
    def dropTap(self) -> None:  # noqa: N802 — a QML slot
        """Stop tapping and put the times back that were there before."""
        self._stop_tapping(False)

    def _stop_tapping(self, keep: bool) -> None:
        if not self._tapping:
            return
        self._draft.end(keep)
        self._tapping = False
        self.draft_changed.emit()

    def _on_seeked(self, seconds: float) -> None:
        """The line that is lit is the last one tapped that comes before this."""
        if not self._tapping:
            return
        times, lit = self._draft.times, -1
        for line in self._draft.shown:
            if line < self._tap_from:
                continue
            if line not in self._tapped or times[line] > seconds:
                break
            lit = line
        if lit != self._lit:
            self._lit = lit
            self.draft_changed.emit()

    def _on_track_changed(self) -> None:
        # The next song would be tapped onto these words. So would this one when it starts
        # over, from its first line again. It also says that it changed when its title did.
        over = self._tapping and self._lit >= 0 and self._player_vm.position < self._draft.times[self._lit]
        if self._tapping and (over or not self.playing):
            self.endTap()
        elif self._draft is not None:
            self.draft_changed.emit()
