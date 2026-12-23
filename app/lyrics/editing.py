"""What the lyrics editor does to a list of lines, as arithmetic.

Pure, like :mod:`app.lyrics.parse` beside it — no I/O, no Qt, no database. The
split is by subject rather than by convenience: ``parse`` owns the *document
format*, this owns the three questions an editor asks that the format has no
opinion about.

- **A line was inserted. What time does it get?** :func:`insertion_times`
- **A line was re-timed. Where does it belong now?** :func:`sorted_index`
- **The words were edited. Which line keeps which time?** :func:`carry_times`

They live here rather than in a view model, and certainly rather than in QML,
because they are the only genuinely non-obvious part of the editor and the only
part worth a test.

Times are seconds, and ``None`` means "this line has no time" — the same
vocabulary :func:`app.lyrics.parse.format_lrc` reads.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Iterable, List, Optional, Sequence

from app.lyrics.parse import spacing, split_document

# How far apart lines land when there is nothing below them to aim at. One
# second is short enough that a run of them stays adjacent in the document and
# long enough that they are individually clickable, and it is what "one second
# after the last entry" means when several arrive at once.
_TRAILING_GAP = 1.0


def insertion_times(
    before: Optional[float],
    after: Optional[float],
    count: int = 1,
) -> List[Optional[float]]:
    """The times for *count* lines inserted between two neighbours.

    Four cases, and the first and last are deliberately not symmetrical with
    the middle — the rule is the one that reads right at each end of a
    document rather than the one that is uniform:

    ================================  ==========================================
    Neither neighbour has a time      every new line has none either: an
                                      unsynced document stays unsynced, and
                                      reordering it is just reordering it
    Nothing timed above (the top)     start at ``0.0`` and spread up to
                                      *after*, so a single line inserted at the
                                      top lands at exactly 00:00.00
    Nothing timed below (the end)     one second after the last, then two, then
                                      three
    Between two timed lines           spread evenly across the gap — one line
                                      between 10s and 20s lands at 15s, three
                                      land at 12.5, 15 and 17.5. Between two that
                                      start together there is none, so they do too
    ================================  ==========================================

    Args:
        before: The nearest timed line above the insertion point, or ``None``.
        after: The nearest timed line below it, or ``None``.
        count: How many lines are going in.

    Returns:
        *count* times, ascending, or *count* ``None`` s.
    """
    if count <= 0:
        return []
    if before is None and after is None:
        return [None] * count

    if before is None:
        # The top. `0.0` first, because a line put above everything else starts
        # where the track does — there is nothing before it to come after.
        step = max(0.0, float(after)) / count  # type: ignore[arg-type]
        return [index * step for index in range(count)]

    if after is None or float(after) < float(before):
        # The end — or two neighbours in the wrong order, which is bad data and
        # gets the same answer rather than a descending run that would then
        # sort itself somewhere nobody asked for.
        return [float(before) + (index + 1) * _TRAILING_GAP for index in range(count)]

    step = (float(after) - float(before)) / (count + 1)
    return [float(before) + (index + 1) * step for index in range(count)]


def times_for_insert(
    times: Sequence[Optional[float]],
    index: int,
    count: int = 1,
) -> List[Optional[float]]:
    """:func:`insertion_times`, given the whole list and where the lines go.

    *index* is the position the new lines take in the list as it will look
    afterwards, so ``0`` puts them at the top and ``len(times)`` at the end.

    The neighbours are the nearest lines that actually *have* a time, not
    simply the adjacent ones. That matters as soon as a document is part-timed:
    dropping a line below an untimed one should still place it against the last
    real timestamp above, rather than deciding there is nothing up there and
    starting again from zero.

    A line being *moved* is its own neighbour unless something is done about
    it, so the caller blanks its time before asking.
    """
    before: Optional[float] = None
    for value in reversed(list(times[:index])):
        if value is not None:
            before = value
            break

    after: Optional[float] = None
    for value in list(times[index:]):
        if value is not None:
            after = value
            break

    return insertion_times(before, after, count)


def sorted_index(times: Sequence[Optional[float]], index: int) -> int:
    """Where the line at *index* belongs once its time has been changed.

    Only the one line moves. Nothing else is re-timed and nothing untimed is
    disturbed, because a typed timecode is a statement about a single line and
    treating it as a request to reflow the document would lose work the user
    did not offer up.

    Lines with no time are anchors: the moved line is placed relative to the
    timed lines only, and an untimed line keeps whichever timed lines it was
    already sitting between.

    Returns:
        The destination index, in the list as it will look *after* the move.
        Equal to *index* when the line is already where it belongs, which is
        the caller's signal to do nothing.
    """
    if index < 0 or index >= len(times):
        return index

    moved = times[index]
    if moved is None:
        # No time is no opinion about order.
        return index

    rest = list(times[:index]) + list(times[index + 1:])

    # The destination is after every timed line that is not later than this
    # one. `<=` rather than `<` keeps a line that was retyped to a time it
    # already had from jumping over its identical neighbour.
    destination = 0
    for position, other in enumerate(rest):
        if other is not None and float(other) <= float(moved):
            destination = position + 1
    return destination


# ---------------------------------------------------------------- carrying times

# How alike two lines have to be to be the same line, from 0 to 1. Lines of two
# songs that have nothing to do with each other pass 0.5 one time in five, and
# 0.6 one time in twenty.
_ALIKE = 0.6

# With less than this share of its lines still there, it is another song's sheet
# and the lines that look alike do so by accident.
_SAME_SHEET = 0.25

# Comparing every old line with every new one takes long for a whole sheet that
# was rewritten. Past this much, in letters of the one times letters of the other,
# they are estimated without looking. It is a verse of 50 ordinary lines.
_MOST_TO_COMPARE = 4_000_000

_NOT_WORDS_RE = re.compile(r'[^\w\s]')


@dataclass(frozen=True)
class Carried:
    """An edited sheet with its times. What :func:`carry_times` gives."""

    times: List[Optional[float]] = field(default_factory=list)
    lines: List[str] = field(default_factory=list)
    estimated: List[int] = field(default_factory=list)   # which times are a guess...
    fresh: int = 0                                       # ...and how many of those are new
    matched: int = 0                                     # how many lines kept theirs
    loses_timings: bool = False                          # it had times, and has none now


def carry_times(
    old_lines: Sequence[str],
    old_times: Sequence[Optional[float]],
    text: str,
    guessed: Iterable[int] = (),
) -> Carried:
    """Give the lines of an edited page of *text* the times they had.

    *guessed* are the old lines whose time was an estimate already. It still is one
    after another word in it was changed.

    A page of text has no times in it, so which line is which has to be found
    again from the words. In this order:

    1. A line pasted with a timecode has that time. Nothing is compared.
    2. A line that is still there keeps its time, also with other punctuation, a
       typing mistake put right or a few words more. Lines stay in order, so a
       chorus that comes three times is told apart by what is around it.
    3. A blank line belongs to the line above it. If there was a break there with
       a time, it keeps it. Any other blank line has none.
    4. As many other lines in the place of some have the times of those. That is
       likely right and still a guess, so they are listed in ``estimated``.
    5. What is left has words and no time. It gets one between its neighbours and
       is listed there too.

    A sheet without any times stays without. So does one whose words were
    replaced by others, and then ``loses_timings`` says so.
    """
    times, lines = split_document(text)
    pasted = [time is not None for time in times]
    old_words = [index for index, line in enumerate(old_lines) if line.strip()]
    new_words = [index for index, line in enumerate(lines) if line.strip() and not pasted[index]]

    same = {
        new_words[new]: old_words[old]
        for old, new in _pairs([_plain(old_lines[index]) for index in old_words],
                               [_plain(lines[index]) for index in new_words])
    }
    if len(same) < _SAME_SHEET * min(len(old_words), len(new_words)):
        same = {}

    matched = 0
    guesses, still = set(guessed), []
    estimated: List[int] = []
    instead = _in_place(same, old_words, new_words)
    for new, old in ({-1: -1} | same | instead).items() if same else ():
        if new >= 0 and old_times[old] is not None and _fits(old_times[old], new, times, pasted):
            times[new] = old_times[old]
            if new in instead:
                estimated.append(new)
            else:
                matched += 1
                if old in guesses:
                    still.append(new)
        for blank, time in _breaks(old_lines, old_times, old, lines, new):
            if not pasted[blank] and _fits(time, blank, times, pasted):
                times[blank] = time

    estimated += estimate_missing(times, lines)
    first, end = spacing(times, lines)
    return Carried(
        times=times[first:end],
        lines=[line.strip() for line in lines[first:end]],
        estimated=[index - first for index in sorted(estimated + still)],
        fresh=len(estimated),
        matched=matched,
        loses_timings=(any(time is not None for time in old_times)
                       and not any(time is not None for time in times)),
    )


def _in_place(same: dict[int, int], old_words: List[int], new_words: List[int]) -> dict[int, int]:
    """The lines that others were written in the place of, as new to old like *same*."""
    found: dict[int, int] = {}
    ends = [(-1, -1), *sorted(same.items()), (math.inf, math.inf)]
    for (new, old), (new_end, old_end) in zip(ends, ends[1:]):
        there = [index for index in new_words if new < index < new_end]
        gone = [index for index in old_words if old < index < old_end]
        if len(there) == len(gone):
            found |= zip(there, gone)
    return found


def _plain(line: str) -> str:
    """A line as it is compared: no case, no punctuation, no extra spaces."""
    bare = " ".join(_NOT_WORDS_RE.sub("", line.casefold()).split())
    return bare or line.strip()         # a line can be nothing but a note sign


def _pairs(old: List[str], new: List[str]) -> List[tuple[int, int]]:
    """Which old line is which new one, as indexes, in order."""
    found: List[tuple[int, int]] = []
    for kind, i, i_end, j, j_end in SequenceMatcher(None, old, new, autojunk=False).get_opcodes():
        if kind == "equal":
            found += zip(range(i, i_end), range(j, j_end))
        elif kind == "replace" and (sum(map(len, old[i:i_end])) * sum(map(len, new[j:j_end]))
                                    <= _MOST_TO_COMPARE):
            found += [(i + a, j + b) for a, b in _likest(old[i:i_end], new[j:j_end])]
    return found


def _likest(old: List[str], new: List[str]) -> List[tuple[int, int]]:
    """The pairs of lines that are alike, in order, for the greatest total likeness."""
    likeness = [[0.0] * len(new) for _ in old]
    for b, line in enumerate(new):
        # It remembers its second text, so that is the one that changes least.
        compare = SequenceMatcher(None, "", line, autojunk=False)
        for a, other in enumerate(old):
            compare.set_seq1(other)
            if compare.real_quick_ratio() >= _ALIKE and compare.quick_ratio() >= _ALIKE:
                likeness[a][b] = compare.ratio()

    # best[a][b] is the most there is to get from old[a:] and new[b:].
    best = [[0.0] * (len(new) + 1) for _ in range(len(old) + 1)]
    for a in reversed(range(len(old))):
        for b in reversed(range(len(new))):
            best[a][b] = max(best[a + 1][b], best[a][b + 1])
            if likeness[a][b] >= _ALIKE:
                best[a][b] = max(best[a][b], likeness[a][b] + best[a + 1][b + 1])

    pairs, a, b = [], 0, 0
    while a < len(old) and b < len(new):
        if likeness[a][b] >= _ALIKE and best[a][b] == likeness[a][b] + best[a + 1][b + 1]:
            pairs.append((a, b))
            a, b = a + 1, b + 1
        elif best[a][b] == best[a + 1][b]:
            a += 1
        else:
            b += 1
    return pairs


def _breaks(old_lines, old_times, old: int, lines, new: int) -> List[tuple[int, float]]:
    """The breaks after a line that is still there: where each is now, and its time."""
    were, are = _blanks_after(old_lines, old), _blanks_after(lines, new)
    if len(were) != len(are):
        # The ones with a time first, or taking out a blank line could lose one.
        were.sort(key=lambda index: old_times[index] is None)
    return [(at, float(old_times[was])) for was, at in zip(were, are) if old_times[was] is not None]


def _blanks_after(lines, index: int) -> List[int]:
    end = index + 1
    while end < len(lines) and not lines[end].strip():
        end += 1
    return list(range(index + 1, end))


def _fits(time, index: int, times, pasted: List[bool]) -> bool:
    """Whether a time can stay, with the pasted ones above and below it."""
    above = [times[i] for i in range(index) if pasted[i]]
    below = [times[i] for i in range(index + 1, len(times)) if pasted[i]]
    return (not above or time >= max(above)) and (not below or time <= min(below))


def estimate_missing(times: List[Optional[float]], lines: Sequence[str]) -> List[int]:
    """Fill in the lines that have words and no time, and say which those were.

    Nothing is filled in when nothing has a time: a sheet stays unsynced.
    """
    if all(time is None for time in times):
        return []
    missing = [index for index, time in enumerate(times) if time is None and lines[index].strip()]
    estimate(times, missing)
    return missing


def estimate(times: List[Optional[float]], missing: Sequence[int]) -> None:
    """Give these lines, which have no time, one between the lines around them that do."""
    settled, wanted = list(times), set(missing)
    run: List[int] = []
    for index in range(len(settled) + 1):
        if index < len(settled) and settled[index] is None:
            if index in wanted:
                run.append(index)
        elif run:
            for place, time in zip(run, times_for_insert(settled, run[0], len(run))):
                times[place] = time
            run = []
