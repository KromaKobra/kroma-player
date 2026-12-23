"""Changing when lyrics are sung, and tapping along with the song.

The rules of the draft itself are in `tests/test_lyrics_timing_draft.py`. This is what
`lyricTimingVM` adds: which song it is, saving, and tapping, which drives playback.

What tapping has to be right about is one sentence: **the line that is lit at a moment
while tapping is the line that is lit at that moment when the song is played.**
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import QObject, Signal

from app.lyrics.parse import parse_document, parse_lrc
from app.models.track import Track, TrackLyrics
from app.repositories.lyrics_repository import LyricsRepository
from app.services.lyrics_service import SOURCE_MANUAL, SOURCE_SEARCH, LyricsService
from app.settings.lyrics import LyricsSettings
from app.settings.store import SettingsStore

SYNCED = "[ar:Someone]\n[00:10.00]one\n[00:16.00]two\n\n[00:24.00]three\n[00:30.00]four"
TIMES = [10.0, 16.0, -1.0, 24.0, 30.0]
PLAIN = "one\ntwo\n\nthree"


class Player(QObject):
    """PlayerViewModel as far as tapping uses it, writing down what it was told."""

    current_track_changed = Signal()
    is_playing_changed = Signal()
    position_changed = Signal()
    seeked = Signal(float)

    def __init__(self, track):
        super().__init__()
        self._current_track = track
        self.position = 0.0
        self.is_playing = False
        self.told = []

    @property
    def current_track_id(self):
        return int(self._current_track.id) if self._current_track else -1

    def _set(self, playing):
        self.told.append("play" if playing else "pause")
        self.is_playing = playing
        self.is_playing_changed.emit()

    def play(self):
        self._set(True)

    def pause(self):
        self._set(False)

    def seek(self, seconds):
        self.told.append(float(seconds))
        self.position = float(seconds)
        self.seeked.emit(self.position)
        self.position_changed.emit()

    def load(self, track):
        self._current_track = track
        self.position = 0.0
        self.current_track_changed.emit()


class Timing:
    def __init__(self, db, event_bus):
        from app.viewmodels.lyrics_timing_view_model import LyricsTimingViewModel

        self.db = db
        self.service = LyricsService(LyricsRepository(db.session), event_bus)
        self.track, self.other = db.session.query(Track).order_by(Track.id).limit(2).all()
        self.player = Player(self.track)
        self.vm = LyricsTimingViewModel(self.player, self.service)
        self.said = []
        self.vm.failed.connect(self.said.append)

    def open(self, document=SYNCED, **more):
        self.service.save(int(self.track.id), document, SOURCE_SEARCH, write_tag=False, **more)
        assert self.vm.open(int(self.track.id))
        return self.vm

    @property
    def stored(self):
        row = self.db.session.get(TrackLyrics, int(self.track.id))
        return row.content if row else None

    def tap(self, *moments):
        for moment in moments:
            self.player.position = moment
            self.vm.tap()


@pytest.fixture
def timing(qt_app, db, event_bus):
    return Timing(db, event_bus)


# ------------------------------------------------------------ opening and saving


def test_it_opens_the_lyrics_of_a_song(timing):
    assert not timing.vm.is_open and timing.vm.track_id == -1
    vm = timing.open()
    assert vm.is_open and vm.track_id == timing.track.id and vm.playing
    assert vm.times == TIMES and vm.lines == ["one", "two", "", "three", "four"] and vm.shown == [0, 1, 3, 4]
    assert vm.complete and not vm.changed
    vm.close()
    assert not vm.is_open and vm.times == [] and vm.track_id == -1


def test_a_song_without_lyrics_has_nothing_to_time(timing):
    assert not timing.vm.open(int(timing.track.id)) and not timing.vm.is_open
    assert len(timing.said) == 1


def test_saving_keeps_everything_but_the_timings(timing):
    vm = timing.open()
    vm.move(1, 14.5)
    assert vm.changed and vm.save() and not vm.is_open
    assert timing.stored == SYNCED.replace("00:16.00", "00:14.50")
    assert timing.db.session.get(TrackLyrics, int(timing.track.id)).source == SOURCE_MANUAL


def test_closing_saves_nothing(timing):
    vm = timing.open()
    vm.move(1, 14.5)
    vm.close()
    assert timing.stored == SYNCED


def test_it_saves_to_the_song_it_was_opened_on(timing):
    vm = timing.open()
    timing.player.load(timing.other)
    assert vm.is_open and not vm.playing
    vm.move(1, 14.5)
    assert vm.save()
    assert "[00:14.50]two" in timing.stored and timing.service.get(int(timing.other.id)) is None


def test_a_song_that_is_gone_is_refused_and_the_draft_stays(timing):
    vm = timing.open()
    timing.service.repository.has_track = lambda track_id: False
    assert not vm.save()
    assert vm.is_open and "library" in timing.said[0]


# ------------------------------------------------------------------- estimates


def test_guesses_are_marked_until_the_timings_are_saved(timing):
    vm = timing.open(estimated=[1, 3])
    assert vm.estimated == [1, 3]
    assert vm.save()
    assert timing.service.estimated(int(timing.track.id)) == []
    assert timing.vm.open(int(timing.track.id)) and vm.estimated == []


def test_a_line_that_has_no_time_yet_gets_a_guess(timing):
    """Nobody could take hold of it otherwise. That is not a change of theirs."""
    vm = timing.open("[00:10.00]one\nnew\n[00:20.00]two")
    assert vm.times == [10.0, 15.0, 20.0] and vm.estimated == [1] and not vm.changed


# ---------------------------------------------------------------- the draft's own


def test_dragging_is_one_step(timing):
    vm, changes = timing.open(), []
    vm.draft_changed.connect(lambda: changes.append(1))
    vm.beginDrag()
    vm.move(1, 14.0)
    vm.move(1, 13.0)
    vm.endDrag(True)
    assert vm.times[1] == 13.0 and vm.can_undo and changes
    vm.undo()
    assert vm.times == TIMES and vm.can_redo and not vm.changed
    vm.redo()
    vm.beginDrag()
    vm.shift(0, 50.0)
    vm.endDrag(False)
    assert vm.times[:2] == [10.0, 13.0]


@pytest.mark.parametrize("text, seconds", [("00:18.50", 18.5), ("0:18", 18.0), ("18,5", 18.5), ("[00:18.50]", 18.5)])
def test_a_time_can_be_typed(timing, text, seconds):
    vm = timing.open()
    assert vm.retype(0, text) == 1
    assert vm.times[1] == seconds and vm.lines[:2] == ["two", "one"]


@pytest.mark.parametrize("text", ["", "quarter past", "0:"])
def test_what_is_not_a_time_is_refused(timing, text):
    vm = timing.open()
    assert vm.retype(1, text) == -1
    assert vm.times == TIMES and len(timing.said) == 1 and not vm.can_undo


def test_nothing_happens_to_a_line_that_is_not_there(timing):
    vm = timing.open()
    vm.move(7, 3.0)
    vm.shift(-1, 3.0)
    assert vm.retype(9, "00:01.00") == -1 and vm.times == TIMES
    vm.close()
    for call in (vm.undo, vm.redo, vm.beginDrag, vm.tap, vm.untap, vm.endTap, vm.dropTap):
        call()
    vm.endDrag(True)
    vm.move(0, 1.0)
    assert not vm.save() and timing.stored == SYNCED


# --------------------------------------------------------------- tapping along


def test_a_pass_waits_three_seconds_before_its_line(timing):
    vm = timing.open()
    vm.beginTap(3)
    assert vm.tapping and vm.tap_next == 3 and vm.tap_index == 1, "the line before it is being sung"
    assert timing.player.told == ["pause", 21.0]


def test_a_pass_from_the_top_begins_with_nothing_lit(timing):
    vm = timing.open()
    vm.beginTap(-1)
    assert vm.tap_next == 0 and vm.tap_index == -1 and timing.player.told == ["pause", 7.0]
    vm.dropTap()
    vm.shift(0, 1.0)
    vm.beginTap(0)
    assert timing.player.told[-1] == 0.0


def test_space_plays_first_and_then_marks(timing):
    vm = timing.open()
    vm.beginTap(0)
    vm.tap()
    assert timing.player.told[-1] == "play" and vm.tap_index == -1 and vm.times == TIMES
    timing.tap(9.25)
    assert vm.tap_index == 0 and vm.times[0] == 9.25 and vm.tap_next == 1
    timing.player.pause()
    vm.tap()
    assert timing.player.is_playing and vm.tap_index == 0, "and again after a pause"


def test_the_line_lit_while_tapping_is_the_one_lit_when_it_is_played(timing):
    from app.viewmodels.lyrics_view_model import LyricsViewModel

    settings = LyricsSettings(SettingsStore({}, {}))
    settings.tag_sweep_done = True
    vm = timing.open()
    vm.beginTap(0)
    vm.tap()
    lit = []
    for moment in (9.0, 12.0, 21.0, 33.0):
        timing.tap(moment)
        lit.append((moment + 1, len(lit)))
    assert not vm.tapping, "the last line ends it"
    assert vm.save()
    reader = LyricsViewModel(timing.player, timing.service, settings)
    reader.active = True
    for moment, line in lit:
        timing.player.position = moment
        timing.player.position_changed.emit()
        assert reader.current_line_index == line
    assert parse_lrc(timing.stored)[0] == [9.0, 12.0, 21.0, 33.0]


def test_a_blank_line_is_not_tapped_and_a_break_is(timing):
    vm = timing.open("[00:01.00]one\n[00:05.00]\n\n[00:09.00]two")
    vm.beginTap(0)
    vm.tap()
    timing.tap(2.0, 6.0)
    assert vm.tap_index == 1 and vm.tap_next == 3
    timing.tap(10.0)
    assert vm.times == [2.0, 6.0, -1.0, 10.0]


def test_taking_one_back_lets_it_come_again(timing):
    vm = timing.open()
    vm.beginTap(0)
    vm.tap()
    timing.tap(9.0, 12.0)
    vm.untap()
    assert vm.tap_index == 0 and vm.times[:2] == [9.0, 16.0] and timing.player.told[-1] == 9.0
    vm.untap()
    assert vm.tap_index == -1 and vm.times == TIMES and timing.player.told[-1] == 7.0, "where the pass began"
    vm.untap()
    assert vm.tapping and timing.player.told[-1] == 7.0
    assert timing.player.is_playing


def test_a_pass_from_the_middle_leaves_the_lines_above_alone(timing):
    vm = timing.open()
    vm.beginTap(3)
    vm.tap()
    timing.tap(25.0, 31.0)
    assert not vm.tapping and vm.times == [10.0, 16.0, -1.0, 25.0, 31.0]


def test_stopping_early_keeps_the_lines_that_were_not_reached(timing):
    vm = timing.open()
    vm.beginTap(0)
    vm.tap()
    timing.tap(11.0, 27.0)
    vm.endTap()
    assert not vm.tapping and vm.is_open
    assert vm.times == [11.0, 27.0, -1.0, 28.5, 30.0] and vm.estimated == [3], "one had gone by already"
    assert timing.stored == SYNCED, "nothing is stored before Save"
    vm.undo()
    assert vm.times == TIMES and not vm.can_undo, "one undo takes back a whole pass"


def test_dropping_a_pass_puts_it_all_back(timing):
    vm = timing.open()
    vm.move(1, 14.0)
    vm.beginTap(0)
    vm.tap()
    timing.tap(9.0, 12.0)
    assert vm.changed
    vm.dropTap()
    assert not vm.tapping and vm.is_open and vm.times == [10.0, 14.0, -1.0, 24.0, 30.0]
    vm.undo()
    assert vm.times == TIMES


def test_stopping_before_the_first_tap_changes_nothing(timing):
    vm = timing.open()
    vm.beginTap(0)
    vm.endTap()
    assert not vm.tapping and not vm.changed and not vm.can_undo


def test_another_song_ends_the_pass_and_keeps_it(timing):
    vm = timing.open()
    vm.beginTap(0)
    vm.tap()
    timing.tap(9.0)
    timing.player.load(timing.other)
    assert not vm.tapping and vm.is_open and vm.times[0] == 9.0
    vm.beginTap(0)
    assert not vm.tapping and len(timing.said) == 1, "it is another song that can be heard"


def test_seeking_back_goes_on_from_there(timing):
    """Or the next line would come before the one that was just marked."""
    vm = timing.open()
    vm.beginTap(0)
    vm.tap()
    timing.tap(9.0, 12.0, 20.0)
    timing.player.seek(14.0)
    assert vm.tap_index == 1 and vm.tap_next == 3
    timing.tap(22.0)
    assert vm.times == [9.0, 12.0, -1.0, 22.0, 30.0] and vm.tap_next == 4
    timing.player.seek(28.0)
    assert vm.tap_index == 3, "forward is only waiting for less long"


def test_a_slip_on_the_seek_bar_loses_nothing(timing):
    vm = timing.open()
    vm.beginTap(0)
    vm.tap()
    timing.tap(9.0, 12.0, 20.0)
    timing.player.seek(1.0)
    assert vm.tap_index == -1 and vm.tap_next == 0 and vm.tapping
    timing.player.seek(21.0)
    assert vm.tap_index == 3 and vm.tap_next == 4, "going back to where it was is enough"
    timing.player.seek(1.0)
    vm.endTap()
    assert vm.times == [9.0, 12.0, -1.0, 20.0, 30.0]


def test_a_tap_replaces_the_ones_it_comes_after(timing):
    vm = timing.open()
    vm.beginTap(0)
    vm.tap()
    timing.tap(9.0, 12.0, 20.0)
    timing.player.seek(10.0)
    timing.tap(21.0)
    vm.endTap()
    assert vm.times == [9.0, 21.0, -1.0, 24.0, 30.0], "20 seconds would come before it"


def test_a_song_that_starts_over_ends_the_pass_and_keeps_it(timing):
    """With repeat on and the last line missed, the next tap would be for the first one."""
    vm = timing.open()
    vm.beginTap(0)
    vm.tap()
    timing.tap(9.0, 12.0)
    timing.player.load(timing.track)
    assert not vm.tapping and vm.is_open and vm.times == [9.0, 12.0, -1.0, 24.0, 30.0]
    vm.undo()
    assert vm.times == TIMES


def test_a_song_whose_details_change_goes_on(timing):
    """The player says that the track changed then too."""
    vm = timing.open()
    vm.beginTap(0)
    vm.tap()
    timing.tap(9.0, 12.0)
    timing.player.current_track_changed.emit()
    assert vm.tapping and vm.tap_index == 1


def test_tapping_before_the_line_above_the_pass(timing):
    vm = timing.open()
    vm.move(1, 23.0)
    vm.beginTap(3)
    vm.tap()
    timing.tap(22.0)
    vm.endTap()
    assert vm.times == [10.0, 16.0, -1.0, 22.0, 30.0] and vm.estimated == [1]


def test_a_tap_never_comes_before_the_line_that_is_lit(timing):
    """After a seek the player can say for a moment that it is a little earlier."""
    vm = timing.open()
    vm.beginTap(0)
    vm.tap()
    timing.tap(9.0, 12.0)
    vm.untap()
    timing.tap(8.98)
    assert vm.times[:2] == [9.0, 9.0]


def test_saving_while_tapping_ends_the_pass_first(timing):
    vm = timing.open()
    vm.beginTap(0)
    vm.tap()
    timing.tap(11.0, 27.0)
    assert vm.save() and not vm.tapping
    assert parse_document(timing.stored)[0] == [11.0, 27.0, None, 28.5, 30.0]


# ------------------------------------------------------ lyrics without timings


def test_lyrics_without_timings_wait_until_every_line_has_one(timing):
    vm = timing.open(PLAIN)
    assert vm.times == [-1.0] * 4 and vm.estimated == [] and not vm.complete
    assert not vm.save() and "3 lines" in timing.said[0] and vm.is_open
    vm.beginTap(-1)
    assert timing.player.told == ["pause", 0.0]
    vm.tap()
    timing.tap(4.0, 8.0)
    vm.endTap()
    assert vm.changed and not vm.complete and vm.times == [4.0, 8.0, -1.0, -1.0]
    vm.beginTap(-1)
    assert vm.tap_next == 3 and vm.tap_index == 1, "it goes on where the last pass stopped"
    assert timing.player.told[-1] == 8.0, "with the line before it, because this one has no time"
    vm.tap()
    timing.tap(13.0)
    assert vm.complete and vm.save()
    assert timing.stored == "[00:04.00]one\n[00:08.00]two\n\n[00:13.00]three"


def test_saving_too_early_does_not_stop_the_pass(timing):
    """Ctrl+S halfway through. The next press of Space would pause the song."""
    vm = timing.open(PLAIN)
    vm.beginTap(-1)
    vm.tap()
    timing.tap(4.0)
    assert not vm.save() and "2 lines" in timing.said[0]
    assert vm.tapping and vm.tap_index == 0
