"""Editing the words of a song, and which line of them is lit.

What an edit does to the timings is in `tests/test_lyrics_editing.py`, and changing
those is in `tests/test_lyrics_timing.py`. Here a page of text is saved: nothing of it
may be lost, and an empty one has to delete, because `LyricsService.save()` leaves
lyrics alone when it is given none.
"""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.lyrics.parse import is_synced  # noqa: E402
from app.models.track import Track, TrackLyrics  # noqa: E402
from app.repositories.lyrics_repository import LyricsRepository  # noqa: E402
from app.services.lyrics_service import (  # noqa: E402
    SOURCE_MANUAL,
    SOURCE_SEARCH,
    LyricsService,
)
from app.settings.lyrics import LyricsSettings  # noqa: E402

SYNCED = "[00:01.00]one\n[00:05.00]two\n[00:09.00]three"
PLAIN = "one\ntwo\nthree"


@pytest.fixture
def service(db, event_bus):
    return LyricsService(LyricsRepository(db.session), event_bus)


@pytest.fixture
def track(db):
    return db.session.query(Track).order_by(Track.id).first()


class _Player:
    """As much of PlayerViewModel as LyricsViewModel uses: a song and a position."""

    def __new__(cls, track):
        from PySide6.QtCore import QObject, Signal

        class Player(QObject):
            current_track_changed = Signal()
            position_changed = Signal()

            def __init__(self):
                QObject.__init__(self)
                self._current_track = track
                self.position = 0.0

        return Player()


def _vm(qt_app, track, service, stored=None):
    """A view model on a visible tab, over a library whose tag port has run.

    ``tag_sweep_done`` is set for the reason `tests/test_lyrics_fetch.py` gives:
    becoming active with the walk outstanding starts one, which is a different
    test's subject.
    """
    from app.settings.store import SettingsStore
    from app.viewmodels.lyrics_view_model import LyricsViewModel

    if stored is not None:
        service.save(int(track.id), stored, SOURCE_SEARCH, write_tag=False)

    settings = LyricsSettings(SettingsStore({}, {}))
    settings.tag_sweep_done = True

    player = _Player(track)
    vm = LyricsViewModel(player, service, settings)
    # Held so the player is not collected while the view model is connected to it.
    vm._test_player = player
    vm.active = True
    return vm


def _stored(db, track) -> str | None:
    row = db.session.get(TrackLyrics, int(track.id))
    return row.content if row is not None else None


# ==================================================================
# Edit words: a page of text
# ==================================================================

BREAK = "[ar:Someone]\n[00:01.00]one\n[00:05.00]\n[00:08.00]two\n\n[00:12.00]three"


def test_the_page_has_every_line_and_no_times(qt_app, track, service):
    mine = int(track.id)
    assert _vm(qt_app, track, service, stored=BREAK).beginEdit(mine) == "one\n\ntwo\n\nthree"
    assert _vm(qt_app, track, service, stored=PLAIN).beginEdit(mine) == PLAIN
    service.delete(mine)
    assert _vm(qt_app, track, service).beginEdit(mine) == ""


def test_saved_words_keep_their_times_and_the_header(qt_app, track, service, db):
    vm = _vm(qt_app, track, service, stored=BREAK)
    page = "one!\n\ntwo\nbrand new line\n\nthree"
    assert vm.checkWords(int(track.id), page) == dict(estimated=1, losesTimings=False, deletes=False)
    assert _stored(db, track) == BREAK, "asking changes nothing"
    vm.saveWordsFor(int(track.id), page)
    assert _stored(db, track) == (
        "[ar:Someone]\n[00:01.00]one!\n[00:05.00]\n[00:08.00]two\n[00:10.00]brand new line\n\n[00:12.00]three")
    assert db.session.get(TrackLyrics, int(track.id)).source == SOURCE_MANUAL
    assert service.estimated(int(track.id)) == [3], "counted as parse_document counts them"


def test_estimates_are_forgotten_with_the_lyrics_they_were_in(qt_app, track, service):
    vm, mine = _vm(qt_app, track, service, stored=SYNCED), int(track.id)

    def estimate():
        service.save(mine, SYNCED, SOURCE_SEARCH, write_tag=False)
        assert service.estimated(mine) == []
        vm.saveWordsFor(mine, "one\nZzz\ntwo\nthree")
        assert service.estimated(mine) == [1]

    estimate()
    vm.saveWordsFor(mine, "one\ntwo\nthree")
    assert service.estimated(mine) == []
    estimate()
    service.save_many([(mine, SYNCED)], SOURCE_SEARCH, write_tag=False)
    assert service.estimated(mine) == []
    estimate()
    service.delete(mine)
    assert service.estimated(mine) == [] and service.estimated(999_999) == []


def test_an_estimate_is_one_until_someone_listens(qt_app, track, service):
    """A typing mistake put right in another line tells nothing about it."""
    vm, mine = _vm(qt_app, track, service, stored=SYNCED), int(track.id)
    vm.saveWordsFor(mine, "one\nZzz\ntwo\nthree")
    page = "one\nZzz\ntwo\nthree!"
    assert vm.checkWords(mine, page)["estimated"] == 0, "none that were not told of before"
    vm.saveWordsFor(mine, page)
    assert service.estimated(mine) == [1]


def test_the_page_is_compared_with_what_it_was_opened_on(qt_app, track, service, db):
    """The track editor can put other lyrics in their place in the meantime."""
    vm, mine = _vm(qt_app, track, service, stored=SYNCED), int(track.id)
    page = vm.beginEdit(mine)
    service.save(mine, "other words\nwithout times", SOURCE_SEARCH, write_tag=False)
    vm.saveWordsFor(mine, page + " more")
    assert _stored(db, track) == SYNCED + " more"
    vm.endEdit()
    service.save(mine, PLAIN, SOURCE_SEARCH, write_tag=False)
    vm.saveWordsFor(mine, page)
    assert _stored(db, track) == PLAIN, "closed, it is what there is now"


def test_words_that_match_nothing_ask_first(qt_app, track, service, db):
    vm = _vm(qt_app, track, service, stored="[ar:Someone]\n" + SYNCED)
    page = "aaaa bbbb\ncccc\ndddd eeee"
    assert vm.checkWords(int(track.id), page) == dict(estimated=0, losesTimings=True, deletes=False)
    vm.saveWordsFor(int(track.id), page)
    assert _stored(db, track) == "[ar:Someone]\n" + page


def test_an_empty_page_asks_first(qt_app, track, service, db):
    vm = _vm(qt_app, track, service, stored=SYNCED)
    assert vm.checkWords(int(track.id), " \n ") == dict(estimated=0, losesTimings=False, deletes=True)
    vm.saveWordsFor(int(track.id), " \n ")
    assert _stored(db, track) is None
    assert vm.checkWords(int(track.id), "")["deletes"] is False, "there is nothing left to delete"


def test_words_without_timings_stay_without(qt_app, track, service, db):
    vm = _vm(qt_app, track, service, stored=PLAIN)
    page = "one\n\ntwo and more\nsomething else"
    assert vm.checkWords(int(track.id), page) == dict(estimated=0, losesTimings=False, deletes=False)
    vm.saveWordsFor(int(track.id), page)
    assert _stored(db, track) == page and not is_synced(_stored(db, track))


def test_a_pasted_lrc_makes_a_sheet_synced(qt_app, track, service, db):
    vm = _vm(qt_app, track, service, stored="[ar:Someone]\n" + PLAIN)
    vm.saveWordsFor(int(track.id), SYNCED)
    assert _stored(db, track) == "[ar:Someone]\n" + SYNCED
    # And one with a header of its own brings that along.
    vm.saveWordsFor(int(track.id), "[ar:Nobody]\n[ti:Nothing]\n[00:01.00]one")
    assert _stored(db, track) == "[ar:Nobody]\n[ti:Nothing]\n[00:01.00]one"


def test_a_section_heading_is_a_line_like_any_other(qt_app, track, service, db):
    """It looks like `[ar:Someone]`, which nobody gets to see."""
    vm = _vm(qt_app, track, service, stored=PLAIN)
    vm.saveWordsFor(int(track.id), "[Intro: Someone]\none\ntwo")
    assert vm.beginEdit(int(track.id)) == vm.plain_text == "[Intro: Someone]\none\ntwo"


def test_words_are_saved_to_the_track_they_were_opened_on(qt_app, track, service, db):
    vm = _vm(qt_app, track, service, stored=SYNCED)
    other = db.session.query(Track).order_by(Track.id).offset(1).first()
    service.save(int(other.id), "[00:03.00]theirs", SOURCE_SEARCH, write_tag=False)
    vm._test_player._current_track = other
    vm._test_player.current_track_changed.emit()
    vm.saveWordsFor(int(track.id), "one\ntwo\nthree more")
    assert _stored(db, track).endswith("[00:09.00]three more")
    assert _stored(db, other) == "[00:03.00]theirs" and list(vm.synced_lines) == ["theirs"]


def test_words_for_a_track_that_is_gone_are_refused(qt_app, track, service, db):
    vm = _vm(qt_app, track, service, stored=SYNCED)
    refused = []
    vm.edit_failed.connect(refused.append)
    vm.saveWordsFor(999_999, "one")
    assert len(refused) == 1 and db.session.get(TrackLyrics, 999_999) is None


# ==================================================================
# Which line is lit
# ==================================================================


def test_the_highlight_rests_while_hidden_and_catches_up(qt_app, track, service):
    """Paused, no position tick arrives to correct it, so `active` has to."""
    vm = _vm(qt_app, track, service, stored=SYNCED)
    moved = []
    vm.current_line_changed.connect(lambda: moved.append(vm.current_line_index))
    vm.active = False
    for moment in (1.5, 5.5, 9.5):
        vm._test_player.position = moment
        vm._test_player.position_changed.emit()
    assert moved == []
    vm.active = True
    assert moved == [2]


def test_nothing_is_highlighted_before_the_first_line_is_sung(qt_app, track, service):
    """Almost every song has an intro, and the first line used to be lit
    through all of it.

    The scan started at index 0, which answers "line one" for any position at
    all — so a document whose first words land at 00:12 showed them highlighted
    from the moment the track began.
    """
    vm = _vm(qt_app, track, service, stored="[00:12.00]one\n[00:20.00]two")

    vm._test_player.position = 5.0
    vm._test_player.position_changed.emit()
    assert vm.current_line_index == -1

    vm._test_player.position = 13.0
    vm._test_player.position_changed.emit()
    assert vm.current_line_index == 0


def test_seeking_back_before_the_first_line_puts_the_highlight_out_again(
    qt_app, track, service
):
    vm = _vm(qt_app, track, service, stored="[00:12.00]one\n[00:20.00]two")
    vm._test_player.position = 25.0
    vm._test_player.position_changed.emit()
    assert vm.current_line_index == 1

    vm._test_player.position = 2.0
    vm._test_player.position_changed.emit()

    assert vm.current_line_index == -1


def test_the_right_line_is_lit_after_a_save_while_paused(qt_app, track, service):
    """No position arrives then to say which one it is."""
    vm = _vm(qt_app, track, service, stored=SYNCED)
    vm._test_player.position = 6.0
    vm._test_player.position_changed.emit()
    lit = []
    vm.current_line_changed.connect(lambda: lit.append(vm.current_line_index))
    service.save(int(track.id), "[00:01.00]one\n[00:07.00]two\n[00:09.00]three", SOURCE_MANUAL, write_tag=False)
    assert vm.current_line_index == 0 and lit == [0]
    service.save(int(track.id), PLAIN, SOURCE_MANUAL, write_tag=False)
    assert vm.current_line_index == -1 and lit == [0, -1]
