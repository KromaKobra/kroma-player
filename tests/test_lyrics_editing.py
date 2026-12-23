"""The lyrics editor's arithmetic: inserting, re-timing, and which line keeps its time.

`app/lyrics/editing.py` is a few pure functions with no I/O behind them, and
they exist as a module rather than as JavaScript in the editor for exactly this
reason — the rules are the only genuinely non-obvious part of the feature, and
they are cheap to be exhaustive about here.

The rule worth stating plainly, because two of the four cases look inconsistent
until you say it: **a line inserted at either end of a document is not
interpolated.** At the top it takes 00:00.00, because a line put above
everything else starts where the track does. At the bottom it takes one second
after the last, because there is nothing below to aim at and any other number
would be invented. Only a line landing *between* two timed lines is a midpoint.
"""
from __future__ import annotations

import random
import sys
import time
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.lyrics.editing import (  # noqa: E402
    carry_times,
    insertion_times,
    sorted_index,
    times_for_insert,
)
from app.lyrics.parse import format_lrc, parse_document  # noqa: E402


# ==================================================================
# insertion_times — the four cases
# ==================================================================


def test_one_line_between_two_lands_halfway():
    assert insertion_times(10.0, 20.0, 1) == [15.0]


def test_several_lines_between_two_spread_evenly_across_the_gap():
    """A pasted block must not stack every line on the same midpoint.

    Three lines pasted into a ten-second gap are three lines of lyrics, and
    giving them all 00:15 would make the highlight jump straight past two of
    them.
    """
    assert insertion_times(10.0, 20.0, 3) == [12.5, 15.0, 17.5]


def test_a_line_at_the_top_starts_where_the_track_does():
    """Not the midpoint of nothing and `after` — 00:00.00 exactly.

    A line put above everything else has nothing before it to come after, and
    the only honest answer is the start of the track.
    """
    assert insertion_times(None, 20.0, 1) == [0.0]


def test_several_lines_at_the_top_start_at_zero_and_spread_up():
    times = insertion_times(None, 30.0, 3)

    assert times[0] == 0.0
    assert times == pytest.approx([0.0, 10.0, 20.0])


def test_a_line_at_the_end_lands_one_second_after_the_last():
    assert insertion_times(10.0, None, 1) == [11.0]


def test_several_lines_at_the_end_march_one_second_apart():
    assert insertion_times(10.0, None, 3) == [11.0, 12.0, 13.0]


def test_a_document_with_no_timings_gains_none():
    """Reordering or extending an unsynced document must not quietly sync it.

    A line with an invented timecode is worse than one with none: `is_synced()`
    would start answering yes, and the pane would switch to a timed view built
    on numbers nobody chose.
    """
    assert insertion_times(None, None, 2) == [None, None]


def test_neighbours_in_the_wrong_order_do_not_produce_a_descending_run():
    """Bad data — a document whose timestamps go backwards — gets the same
    answer as the end of the list rather than times that would then sort
    themselves somewhere nobody asked for."""
    assert insertion_times(20.0, 10.0, 2) == [21.0, 22.0]


def test_there_is_no_time_between_two_lines_that_start_together():
    """After either of them it would come after lines that are below it."""
    assert insertion_times(10.0, 10.0, 2) == [10.0, 10.0]
    assert insertion_times(None, 0.0, 2) == [0.0, 0.0]


def test_asking_for_nothing_returns_nothing():
    assert insertion_times(10.0, 20.0, 0) == []


# ==================================================================
# times_for_insert — finding the neighbours
# ==================================================================


def test_the_neighbours_are_the_nearest_lines_that_actually_have_a_time():
    """Not simply the adjacent ones.

    A part-timed document is ordinary — a paste leaves untimed rows behind —
    and a line dropped below one of them should still place itself against the
    last real timestamp above rather than deciding there is nothing up there.
    """
    times = [10.0, None, None, 20.0]

    assert times_for_insert(times, 2, 1) == [15.0]


def test_inserting_at_the_very_top_and_the_very_end():
    times = [10.0, 20.0]

    assert times_for_insert(times, 0, 1) == [0.0]
    assert times_for_insert(times, 2, 1) == [21.0]


def test_a_moved_line_is_not_its_own_neighbour():
    """Which is why the caller blanks its time first. With the blank in place
    the answer comes from the lines around it; without one it would come from
    where the line used to be."""
    moved_to_the_middle = [10.0, None, 20.0]

    assert times_for_insert(moved_to_the_middle, 1, 1) == [15.0]


# ==================================================================
# sorted_index
# ==================================================================


def test_a_line_already_in_order_does_not_move():
    """The caller's signal to leave the list alone."""
    assert sorted_index([1.0, 5.0, 9.0, 13.0], 3) == 3


def test_a_line_retyped_to_an_earlier_time_moves_up():
    assert sorted_index([1.0, 5.0, 9.0, 3.0], 3) == 1


def test_a_line_retyped_to_a_later_time_moves_down():
    assert sorted_index([20.0, 5.0, 9.0, 13.0], 0) == 3


def test_a_line_with_no_time_has_no_opinion_about_order():
    """An untimed row is an anchor, not a thing to be sorted. Moving it would
    reorder words the user never gave a position to."""
    assert sorted_index([1.0, 5.0, None, 13.0], 2) == 2


def test_untimed_lines_do_not_displace_the_one_being_sorted():
    assert sorted_index([1.0, None, 9.0, 3.0], 3) == 1


def test_a_time_equal_to_its_neighbour_stays_after_it():
    """Retyping a time a line already had must not make it hop over an
    identical neighbour — nothing changed, so nothing should move."""
    assert sorted_index([1.0, 5.0, 5.0], 2) == 2


def test_an_index_off_the_end_is_returned_untouched():
    assert sorted_index([1.0, 2.0], 7) == 7


# ==================================================================
# carry_times: which line keeps which time once the words were edited
# ==================================================================

# The same line three times over, as a chorus is, with a break after the first.
SHEET = """[00:10.00]Paint the garden gate
[00:14.00]Carry the water home
[00:18.00]Turn the lantern low
[00:22.00]

[00:30.00]Walk along the paper river
[00:34.00]Carry the water home
[00:38.00]Turn the lantern low

[00:50.00]Leave a letter by the window
[00:54.00]Carry the water home
[00:58.00]Turn the lantern low"""


def words(document=SHEET):
    return "\n".join(parse_document(document)[1])


def carry(text, document=SHEET):
    times, lines = parse_document(document)
    return carry_times(lines, times, text)


def rows(carried):
    """What a person reads: each line with its time, and * for an estimate."""
    return [(time, line + ("*" if index in carried.estimated else ""))
            for index, (time, line) in enumerate(zip(carried.times, carried.lines))]


def test_a_sheet_nobody_changed_keeps_every_time():
    kept = carry(words())
    assert (kept.times, kept.lines) == parse_document(SHEET)
    assert kept.estimated == [] and kept.matched == 9


@pytest.mark.parametrize("was, now", [
    ("Walk along the paper river", "walk along the paper river!"),      # case and punctuation
    ("Walk along the paper river", "  Walk  along the paper river "),   # spaces
    ("Walk along the paper river", "Walk allong teh paper rivver"),     # typing mistakes
    ("Walk along the paper river", "Walk along the river"),             # a word less
    ("Walk along the paper river", "We walk along a paper river"),      # and some others
])
def test_a_line_that_is_still_the_same_one_keeps_its_time(was, now):
    kept = carry(words().replace(was, now))
    assert kept.times == parse_document(SHEET)[0] and kept.estimated == []
    assert kept.lines[5] == now.strip()


def test_a_new_line_gets_a_time_between_its_neighbours():
    kept = carry(words().replace("paper river\n", "paper river\nSomething else entirely\nAnd one more of those\n"))
    assert rows(kept)[5:9] == [
        (30.0, "Walk along the paper river"), (pytest.approx(31.333, abs=0.01), "Something else entirely*"),
        (pytest.approx(32.667, abs=0.01), "And one more of those*"), (34.0, "Carry the water home")]


def test_a_line_rewritten_past_recognition_is_estimated():
    """At the time of the line whose place it has, which is likely right but has to be heard."""
    kept = carry(words().replace("Walk along the paper river", "Zzz"))
    assert rows(kept)[5] == (30.0, "Zzz*")
    assert kept.matched == 8


def test_lines_rewritten_in_place_are_not_moved():
    kept = carry(words().replace("Paint the garden gate\nCarry the water home", "Zzz\nXxx xxx"))
    assert rows(kept)[:3] == [(10.0, "Zzz*"), (14.0, "Xxx xxx*"), (18.0, "Turn the lantern low")]
    # One line for two could be either of them.
    kept = carry(words().replace("Carry the water home\nTurn the lantern low\n\nLeave", "Zzz\n\nLeave"))
    assert rows(kept)[6] == (40.0, "Zzz*"), "between 30 and 50 seconds"


def test_splitting_a_line_keeps_its_time_on_one_half():
    kept = carry(words().replace("Leave a letter by the window", "Leave a letter\nby the window"))
    timed = rows(kept)
    assert (50.0, "Leave a letter") in timed or (50.0, "by the window") in timed
    assert len(kept.estimated) == 1
    assert [time for time, _ in timed if time] == sorted(time for time, _ in timed if time)


def test_joining_two_lines_keeps_the_time_of_one_of_them():
    kept = carry(words().replace("Paint the garden gate\nCarry the water home", "Paint the garden gate, carry the water home", 1))
    assert kept.times[0] in (10.0, 14.0) and kept.estimated == []
    assert kept.times[1] == 18.0


def test_removing_a_line_moves_no_other():
    kept = carry(words().replace("Walk along the paper river\n", ""))
    times, _ = parse_document(SHEET)
    assert kept.times == [time for time in times if time != 30.0] and kept.estimated == []


def test_a_chorus_with_its_second_time_taken_out():
    """The same words are there three times, and it has to be the right two that stay."""
    verse, chorus, last = words().replace("\n\n\n", "\n\n").split("\n\n")
    kept = carry("\n\n".join([verse, "Walk along the paper river", last]))
    assert [time for time in kept.times if time] == [10.0, 14.0, 18.0, 22.0, 30.0, 50.0, 54.0, 58.0]


def test_a_rewritten_verse_leaves_the_others_alone():
    lines = words().split("\n")
    lines[5:8] = ["Aa bb", "Cc dd ee", "Ff"]
    kept = carry("\n".join(lines))
    assert kept.times[:5] == [10.0, 14.0, 18.0, 22.0, None] and kept.times[-3:] == [50.0, 54.0, 58.0]
    assert kept.estimated == [5, 6, 7] and kept.times[5:8] == [30.0, 34.0, 38.0]


def test_a_verse_moved_elsewhere_is_not_out_of_order():
    first, *_, last = words().split("\n\n")
    kept = carry(words().removeprefix(first + "\n\n") + "\n\n" + first)
    timed = [time for time in kept.times if time is not None]
    assert timed == sorted(timed) and kept.estimated


# ---------------------------------------------------------------- blank lines


def test_a_break_keeps_its_time_and_a_blank_line_gets_none():
    kept = carry(words().replace("Turn the lantern low\n", "Turn the lantern low\n\n\n", 1))
    assert kept.times[3] == 22.0 and kept.times[4:7] == [None] * 3


def test_a_break_goes_with_the_line_before_it():
    kept = carry(words().replace("Turn the lantern low\n", "", 1))
    assert rows(kept)[1:4] == [(14.0, "Carry the water home"), (None, ""), (None, "")]
    kept = carry(words().replace("Turn the lantern low\n", "Aa\n", 1))
    assert rows(kept)[2:4] == [(18.0, "Aa*"), (22.0, "")], "which is still there with other words"


def test_a_break_at_either_end_survives():
    """The last one is what puts the last line out when it has been sung."""
    document = "[00:00.00]\n[00:12.00]Aa bb\n[00:16.00]Cc dd\n[00:20.00]"
    assert words(document) == "\nAa bb\nCc dd\n"
    kept = carry("\nAa bb\nCc de\n", document)
    assert (kept.times, kept.lines) == ([0.0, 12.0, 16.0, 20.0], ["", "Aa bb", "Cc de", ""])


def test_blank_lines_around_a_sheet_are_only_spacing():
    kept = carry("\n\n" + words().replace("Leave a letter by the window", "Zzz") + "\n\n\n")
    assert kept.lines[0] == "Paint the garden gate" and kept.lines[-1] == "Turn the lantern low"
    assert [kept.lines[index] for index in kept.estimated] == ["Zzz"], "and the estimates are counted without them"


# ------------------------------------------------- what is known of the sheet


def test_a_line_that_is_sung_twice_keeps_both_times():
    document = "[00:10.00][00:50.00]Red boats\n[00:14.00]Blue boats\n[00:20.00]Green boats\n[00:30.00]No boots"
    kept = carry(words(document).replace("No boots", "No boats"), document)
    assert rows(kept) == [(10.0, "Red boats"), (14.0, "Blue boats"), (20.0, "Green boats"), (30.0, "No boats"),
                          (50.0, "Red boats")]


def test_a_time_that_was_a_guess_still_is_one():
    """Fixing a typing mistake is not listening to the line. `fresh` counts only the new ones."""
    times, lines = parse_document(SHEET)
    kept = carry_times(lines, times, words().replace("river\n", "river\nZzz\n"), guessed=[1, 5, 7])
    assert [kept.lines[index] for index in kept.estimated] == [
        "Carry the water home", "Walk along the paper river", "Zzz", "Turn the lantern low"]
    assert kept.fresh == 1


def test_lines_above_one_at_the_very_beginning_stay_above_it():
    kept = carry("Aa\nBb\nPaint the garden gate\nZz zz", "[00:00.00]Paint the garden gate\n[00:04.00]Zz zz")
    assert rows(kept) == [(0.0, "Aa*"), (0.0, "Bb*"), (0.0, "Paint the garden gate"), (4.0, "Zz zz")]


# --------------------------------------------------------------- pasted times


def test_a_pasted_time_is_that_time_and_not_words():
    kept = carry(words().replace("Walk along the paper river", "[00:31.50]Zzz"))
    assert rows(kept)[5] == (31.5, "Zzz") and kept.estimated == []


def test_a_pasted_time_wins_from_the_ones_around_it():
    """Later than the line after it was, which can no longer be right."""
    kept = carry(words().replace("Walk along the paper river", "[00:36.00]Walk along the paper river"))
    assert rows(kept)[5:8] == [(36.0, "Walk along the paper river"), (37.0, "Carry the water home*"),
                              (38.0, "Turn the lantern low")]


def test_pasting_a_synced_sheet_over_plain_words_syncs_it():
    kept = carry("[ar:Nobody]\n[00:01.00]Aa\n[00:05.00]Bb\n\n[00:09.00]Cc", "Zz\nYy")
    assert (kept.times, kept.lines) == ([1.0, 5.0, None, 9.0], ["Aa", "Bb", "", "Cc"])


def test_windows_line_ends_are_line_ends():
    assert carry("Aa\r\nBb\rCc", "Zz").lines == ["Aa", "Bb", "Cc"]


# ---------------------------------------------------------------- other words


def test_words_without_times_get_none():
    kept = carry("Aa\nBb\nNew", "Aa\nBb")
    assert kept.times == [None] * 3 and kept.estimated == [] and not kept.loses_timings


def test_every_line_of_a_synced_sheet_gets_a_time():
    """One that had none could never be the line being sung."""
    kept = carry("Aa bb\nCc dd\nEe ff", "[00:10.00]Aa bb\nCc dd\n[00:20.00]Ee ff")
    assert rows(kept) == [(10.0, "Aa bb"), (15.0, "Cc dd*"), (20.0, "Ee ff")]


def unrelated(seed, lines=36):
    pick = random.Random(seed)
    some = ("the a we you my to in on of is and it with for so but at when time day way light water road house table"
            " window garden stone green paper morning winter kitchen letter walk open carry follow listen turn build"
            " little quiet yellow early under over between before again always because").split()
    return [" ".join(pick.choice(some) for _ in range(pick.randint(3, 8))) for _ in range(lines)]


@pytest.mark.parametrize("seed", range(6))
def test_other_words_do_not_get_the_old_times(seed):
    """Some lines of any two sheets look alike. That does not make it the same song."""
    document = format_lrc([4.0 * i for i in range(36)], unrelated(seed))
    kept = carry("\n".join(unrelated(seed + 100)), document)
    assert kept.loses_timings and kept.times == [None] * 36 and kept.estimated == []


@pytest.mark.parametrize("seed", range(6))
def test_most_of_a_sheet_can_be_rewritten(seed):
    old = unrelated(seed)
    kept = carry("\n".join(old[:12] + unrelated(seed + 100)[12:]), format_lrc([4.0 * i for i in range(36)], old))
    assert not kept.loses_timings and kept.times[:12] == [4.0 * i for i in range(12)]
    assert kept.times == sorted(kept.times)


def test_keeping_a_few_lines_of_many_is_no_loss():
    kept = carry("Walk along the paper river\nCarry the water home")
    assert kept.times == [30.0, 34.0] and not kept.loses_timings


def test_an_empty_page_has_no_lines():
    kept = carry(" \n\n  ")
    assert kept.lines == [] and kept.times == []


@pytest.mark.speed
def test_rewriting_a_very_long_sheet_does_not_hold_up_the_window():
    old = unrelated(1, 400)
    document = format_lrc([2.0 * i for i in range(400)], old)
    new = "\n".join(old[:140] + unrelated(2, 400)[140:])
    began = time.perf_counter()
    carry(new, document)
    assert time.perf_counter() - began < 0.3


@pytest.mark.speed
def test_very_long_lines_do_not_either():
    old, new = ([" ".join(unrelated(seed + line, 11)) for line in range(50)] for seed in (0, 1000))
    document = format_lrc([2.0 * i for i in range(51)], [*old, "Aa"])
    began = time.perf_counter()
    carry("\n".join([*new, "Aa"]), document)
    assert time.perf_counter() - began < 0.5


@pytest.mark.parametrize("seed", range(40))
def test_no_edit_puts_times_out_of_order(seed):
    """Whatever is done to a page, and also with lines that start together."""
    pick = random.Random(seed)
    lines = unrelated(seed, 24)
    times = sorted(float(pick.choice(range(0, 60, 2))) for _ in lines)
    page = list(lines)
    for _ in range(pick.randint(1, 10)):
        at = pick.randrange(len(page))
        change = pick.choice(["add", "remove", "rewrite", "move", "blank", "paste"])
        if change == "add":
            page[at:at] = unrelated(pick.random(), pick.randint(1, 3))
        elif change == "remove" and len(page) > 8:
            del page[at]
        elif change == "rewrite":
            page[at] = unrelated(pick.random(), 1)[0]
        elif change == "move":
            page.insert(pick.randrange(len(page)), page.pop(at))
        elif change == "blank":
            page.insert(at, "")
        elif change == "paste":
            page[at] = f"[00:{pick.randrange(60):02}.00]{page[at].split(']')[-1]}"
    kept = carry("\n".join(page), format_lrc(times, lines))
    known = [time for time in kept.times if time is not None]
    assert known == sorted(known)
    assert parse_document(format_lrc(kept.times, kept.lines)) == (
        [pytest.approx(time, abs=0.006) for time in kept.times], kept.lines), "and it is read as it was saved"
