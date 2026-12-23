"""The timings of a song while someone changes them, with undo. No Qt, no files.

Which line comes when, and what a drag, a typed time and tapping along do to that.
:class:`app.viewmodels.lyrics_timing_view_model.LyricsTimingViewModel` holds one while
the timings are open, and saves what comes out.

Times are seconds, and ``None`` means that a line has no time. A blank line without one
is only spacing: it stays in its place and is never shown.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Iterable, List, Optional, Sequence

from app.lyrics.editing import sorted_index, times_for_insert

# How close a line can be dragged to the one before or after it, in seconds.
CLOSEST = 0.05


@dataclass(frozen=True)
class _Row:
    time: Optional[float]
    words: str
    guess: bool = False         # the time was estimated, and nobody has heard it yet

    @property
    def shown(self) -> bool:
        return self.time is not None or bool(self.words.strip())


def _hundredths(seconds: float) -> float:
    """As a document has them, or a save would move every line a little."""
    return round(max(0.0, float(seconds)), 2)


class TimingDraft:
    """The lines of one song and when each of them starts."""

    def __init__(self, times: Sequence[Optional[float]], lines: Sequence[str],
                 estimated: Iterable[int] = ()) -> None:
        guesses = set(estimated)
        self._rows = tuple(
            _Row(None if time is None else _hundredths(time), words, index in guesses)
            for index, (time, words) in enumerate(zip(times, lines)))
        self._first = self._rows
        self._held: Optional[tuple] = None      # what there was when a drag began
        self._undo: List[tuple] = []
        self._redo: List[tuple] = []

    # -- reading ---------------------------------------------------------

    @property
    def times(self) -> List[Optional[float]]:
        return [row.time for row in self._rows]

    @property
    def lines(self) -> List[str]:
        return [row.words for row in self._rows]

    @property
    def estimated(self) -> List[int]:
        return [index for index, row in enumerate(self._rows) if row.guess]

    @property
    def shown(self) -> List[int]:
        """The lines there are to see and to tap. Blank ones only if they have a time."""
        return [index for index, row in enumerate(self._rows) if row.shown]

    @property
    def changed(self) -> bool:
        return self._rows != self._first

    @property
    def complete(self) -> bool:
        """Whether every line with words has a time."""
        return all(row.time is not None for row in self._rows if row.shown)

    # -- one step at a time ----------------------------------------------

    @property
    def can_undo(self) -> bool:
        return self._held is None and bool(self._undo)

    @property
    def can_redo(self) -> bool:
        return self._held is None and bool(self._redo)

    def begin(self) -> None:
        """What follows is one step to undo, until :meth:`end`."""
        if self._held is None:
            self._held = self._rows

    def end(self, keep: bool) -> None:
        """Keep what was done since :meth:`begin`, or put everything back."""
        held, self._held = self._held, None
        if held is None:
            return
        rows, self._rows = self._rows, held
        if keep:
            self._put(rows)

    def undo(self) -> None:
        if self.can_undo:
            self._redo.append(self._rows)
            self._rows = self._undo.pop()

    def redo(self) -> None:
        if self.can_redo:
            self._undo.append(self._rows)
            self._rows = self._redo.pop()

    def _put(self, rows: Iterable[_Row]) -> None:
        rows = tuple(rows)
        if rows == self._rows:
            return
        if self._held is None:
            self._undo.append(self._rows)
            self._redo.clear()
        self._rows = rows

    # -- changing a time -------------------------------------------------

    def move(self, index: int, seconds: float) -> None:
        """Start a line at *seconds*, and no nearer to its neighbours than allowed."""
        after = next((time for time in self.times[index + 1:] if time is not None), None)
        if after is not None:
            seconds = min(seconds, after - CLOSEST)
        self._put(self._with(index, max(seconds, self._floor(index))))

    def shift(self, index: int, seconds: float) -> None:
        """Start a line at *seconds* and bring every later one along."""
        was = self._rows[index].time
        if was is None:
            return
        by = _hundredths(max(seconds, self._floor(index))) - was
        rows = list(self._with(index, was + by))
        for later in range(index + 1, len(rows)):
            if rows[later].time is not None:
                rows[later] = replace(rows[later], time=_hundredths(rows[later].time + by))
        self._put(rows)

    def retype(self, index: int, seconds: float) -> int:
        """Start a line at exactly *seconds*, wherever that is. Returns where it went."""
        rows = list(self._with(index, seconds))
        to = sorted_index([row.time for row in rows], index)
        rows.insert(to, rows.pop(index))
        self._put(rows)
        return to

    def _floor(self, index: int) -> float:
        """The earliest a line can be dragged to."""
        before = [time for time in self.times[:index] if time is not None]
        return before[-1] + CLOSEST if before else 0.0

    def _with(self, index: int, seconds: float) -> tuple:
        """The rows with one of them timed by hand, so its time is not a guess."""
        rows = list(self._rows)
        rows[index] = replace(rows[index], time=_hundredths(seconds), guess=False)
        return tuple(rows)

    # -- tapping along ---------------------------------------------------

    def mark(self, index: int, seconds: float) -> None:
        """A line starts at *seconds*. The lines after it are seen to in :meth:`settle`."""
        self._put(self._with(index, seconds))

    def unmark(self, index: int) -> None:
        """Give a line back what it had when this step began."""
        rows = list(self._rows)
        rows[index] = (self._held or self._first)[index]
        self._put(rows)

    def settle(self, last: int) -> None:
        """Tapping stopped at a line. Later lines that now come before it move after it.

        They get an estimate. Ones without a time keep none: they are still to be tapped.
        """
        now = self._rows[last].time
        if now is None:
            return
        late = [index for index in range(last + 1, len(self._rows))
                if self._rows[index].time is not None and self._rows[index].time <= now]
        times = [None if index in late else time for index, time in enumerate(self.times)]
        rows = list(self._rows)
        for index, time in zip(late, times_for_insert(times, last + 1, len(late))):
            rows[index] = replace(rows[index], time=_hundredths(time), guess=True)
        self._put(rows)
