"""The timings of a song while they are being changed: `app/lyrics/timing_draft.py`.

What a drag may do and what one undo takes back are rules, and are tried here without
a window. How the timeline looks is in `tests/test_lyrics_timeline_qml.py`.
"""
import pytest

from app.lyrics.timing_draft import TimingDraft

TIMES = [10.0, 16.0, None, 24.0]
LINES = ["one", "two", "", "three"]


@pytest.fixture
def draft():
    return TimingDraft(TIMES, LINES)


def test_a_draft_begins_unchanged(draft):
    assert (draft.times, draft.lines, draft.estimated) == (TIMES, LINES, [])
    assert draft.complete and not (draft.changed or draft.can_undo or draft.can_redo)


# --------------------------------------------------------------------- moving


def test_moving_a_line_moves_no_other(draft):
    draft.move(1, 13.5)
    assert draft.times == [10.0, 13.5, None, 24.0] and draft.changed


@pytest.mark.parametrize("index, asked, given", [
    (1, 2.0, 10.05), (1, 100.0, 23.95),         # a drag never puts lines in another order
    (3, 0.0, 16.05),                            # past a blank line, which has no time
    (0, -30.0, 0.0), (3, 1000.0, 1000.0),       # and stops at nothing where there is no line
])
def test_a_line_stays_between_its_neighbours(draft, index, asked, given):
    draft.move(index, asked)
    assert draft.times[index] == given


def test_shifting_brings_every_later_line_along(draft):
    draft.shift(1, 14.0)
    assert draft.times == [10.0, 14.0, None, 22.0]
    draft.shift(0, 500.0)
    assert draft.times == [500.0, 504.0, None, 512.0], "there is no line below to run into"
    draft.shift(1, 2.0)
    assert draft.times == [500.0, 500.05, None, 508.05], "but there is one above"


def test_lines_that_start_together_are_dragged_together():
    """The words and their translation, say. Only one of them can be taken hold of."""
    draft = TimingDraft([4.0, 4.0, None, 8.0, 8.0, 12.0], ["one", "uno", "", "two", "dos", "three"])
    for line in (3, 4):
        draft.move(line, 9.0)
        assert draft.times == [4.0, 4.0, None, 9.0, 9.0, 12.0]
        draft.undo()
    draft.move(4, 30.0)
    assert draft.times[3:] == [11.95, 11.95, 12.0]
    draft.shift(1, 6.0)
    assert draft.times == [6.0, 6.0, None, 13.95, 13.95, 14.0], "with everything after them"
    draft.shift(4, 0.0)
    assert draft.times[3:] == [6.05, 6.05, 6.1]


def test_a_typed_time_is_for_one_line_of_them():
    draft = TimingDraft([4.0, 4.0, 8.0], ["one", "uno", "two"])
    assert draft.retype(0, 5.0) == 1
    assert (draft.times, draft.lines) == ([4.0, 5.0, 8.0], ["uno", "one", "two"])


def test_a_drag_does_not_pick_up_the_lines_it_comes_close_to():
    """There is no room to move in, so the line stays where it is."""
    draft = TimingDraft([10.0, 10.03, 10.06, 20.0], ["one", "two", "three", "four"])
    draft.begin()
    for to in (9.0, 15.0, 10.05):
        draft.move(1, to)
        assert draft.times == [10.0, 10.03, 10.06, 20.0]


def test_times_are_in_hundredths_as_they_are_saved(draft):
    draft.move(1, 13.51678)
    assert draft.times[1] == 13.52
    for step in range(1, 100):
        draft.shift(1, 13.52 + step / 300)
    assert draft.times[3] - draft.times[1] == pytest.approx(10.48, abs=0.001), "the gaps do not drift"


# --------------------------------------------------------------------- typing


def test_a_typed_time_moves_its_line(draft):
    assert draft.retype(0, 20.0) == 1
    assert draft.lines == ["two", "one", "", "three"] and draft.times == [16.0, 20.0, None, 24.0]
    assert draft.retype(1, 21.0) == 1


# ----------------------------------------------------------------- estimates


def test_a_line_someone_timed_is_no_longer_a_guess():
    draft = TimingDraft(TIMES, LINES, [1, 3])
    assert draft.estimated == [1, 3]
    draft.move(1, 14.0)
    assert draft.estimated == [3]
    draft.undo()
    assert draft.estimated == [1, 3]


def test_a_shift_leaves_the_guesses_below_guesses():
    """They came along. Nobody has said that they are right."""
    draft = TimingDraft(TIMES, LINES, [0, 1, 3])
    draft.shift(1, 17.0)
    assert draft.estimated == [0, 3]


def test_a_guess_goes_with_its_line():
    draft = TimingDraft(TIMES, LINES, [1])
    draft.retype(0, 20.0)
    assert [draft.lines[index] for index in draft.estimated] == ["two"]


# ----------------------------------------------------------------------- undo


def test_a_drag_is_one_step(draft):
    draft.begin()
    for seconds in (15.0, 14.0, 13.0):
        draft.move(1, seconds)
    assert draft.times[1] == 13.0 and not draft.can_undo, "not while it is held"
    draft.end(True)
    draft.move(3, 30.0)
    draft.undo()
    assert draft.times == [10.0, 13.0, None, 24.0]
    draft.undo()
    assert draft.times == TIMES and not draft.can_undo
    draft.redo()
    draft.redo()
    assert draft.times == [10.0, 13.0, None, 30.0] and not draft.can_redo


@pytest.mark.parametrize("way", ["cancelled", "back where it was"])
def test_a_drag_that_changed_nothing_is_no_step(draft, way):
    draft.begin()
    draft.shift(0, 40.0)
    if way != "cancelled":
        draft.shift(0, 10.0)
    draft.end(way != "cancelled")
    assert draft.times == TIMES and not draft.can_undo and not draft.changed


def test_undoing_everything_is_no_change(draft):
    draft.move(1, 13.0)
    draft.undo()
    assert not draft.changed and draft.can_redo
    draft.move(1, 14.0)
    assert not draft.can_redo, "that is another way to go on"
    draft.move(1, 16.0)
    assert not draft.changed, "nor is putting it back by hand"


def test_undo_waits_for_the_drag_to_end(draft):
    draft.move(1, 13.0)
    draft.begin()
    draft.move(3, 30.0)
    draft.undo()
    draft.redo()
    assert draft.times == [10.0, 13.0, None, 30.0]


# ------------------------------------------------------------- tapping along


def test_tapping_is_one_step_too(draft):
    draft.begin()
    draft.mark(0, 9.0)
    draft.mark(1, 15.0)
    draft.unmark(1)
    assert draft.times == [9.0, 16.0, None, 24.0], "it has the time it had"
    draft.mark(1, 15.5)
    draft.settle([0, 1])
    draft.end(True)
    assert draft.times == [9.0, 15.5, None, 24.0]
    draft.undo()
    assert draft.times == TIMES


def test_a_line_that_was_not_reached_comes_after_the_last_one_tapped():
    draft = TimingDraft([10.0, 16.0, 20.0, None, 24.0, 40.0], ["one", "two", "three", "", "four", "five"])
    draft.mark(0, 9.0)
    draft.mark(1, 30.0)
    draft.settle([0, 1])
    assert draft.times == [9.0, 30.0, 33.33, None, 36.67, 40.0]
    assert [draft.lines[index] for index in draft.estimated] == ["three", "four"]


def test_tapping_past_everything_puts_the_rest_a_second_apart():
    draft = TimingDraft([10.0, 16.0, 20.0], ["one", "two", "three"])
    draft.mark(0, 90.0)
    draft.settle([0])
    assert draft.times == [90.0, 91.0, 92.0] and draft.estimated == [1, 2]


def test_a_line_before_the_pass_makes_room_for_it():
    """A pass begins some seconds before its line, so it can be tapped before the ones above."""
    draft = TimingDraft([10.0, 12.0, 14.0, 16.0], ["one", "two", "three", "four"])
    draft.mark(2, 11.5)
    draft.settle([2])
    assert draft.times == [10.0, 10.75, 11.5, 16.0] and draft.estimated == [1]


def test_lines_between_ones_that_were_tapped_come_between_them():
    draft = TimingDraft([10.0, 26.0, 28.0, 30.0], ["one", "two", "three", "four"])
    draft.mark(0, 9.0)
    draft.mark(2, 20.0)
    draft.settle([0, 2])
    assert draft.times == [9.0, 14.5, 20.0, 30.0] and draft.estimated == [1]


def test_lines_without_any_time_are_left_to_be_tapped():
    draft = TimingDraft([None] * 4, ["one", "two", "", "three"])
    assert not draft.complete
    draft.mark(0, 3.0)
    draft.settle([0])
    assert draft.times == [3.0, None, None, None] and draft.estimated == [] and not draft.complete
    draft.mark(1, 5.0)
    draft.mark(3, 8.0)
    assert draft.complete, "a blank line needs none"


def test_what_there_is_to_tap():
    """Not a blank line, but a break that has a time is a moment in the song."""
    draft = TimingDraft([1.0, 5.0, None, 9.0], ["one", "", "", "two"])
    assert draft.shown == [0, 1, 3]
