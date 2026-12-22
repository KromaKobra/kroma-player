"""Home's view model: arranging the widgets, and what holds still while somebody is on the page."""
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QObject, QPersistentModelIndex, Signal
from PySide6.QtTest import QSignalSpy

from app.activity import workers
from app.activity.home import HomeSnapshot, build_home
from app.activity.widgets import DEFAULT
from app.events.event_bus import EventBus
from app.library.row_cache import TrackRowCache
from app.queue.entries import saved_entry
from app.repositories.track_repository import TrackRepository
from app.viewmodels.home_view_model import HomeViewModel
from test_home_queries import TODAY, home_library, record, tracking  # noqa: F401
from test_home_workers import wait_for


class Activity(QObject):
    changed = Signal()
    history_changed = Signal()
    cleared_all = Signal()
    clear_finished = Signal(str)
    trackingSince = ''
    enabled, privateSession = True, False

    def __init__(self):
        super().__init__()
        self.kept = []

    def update_status(self, status):
        self.status = status

    def record_suggestions(self, rows):
        self.kept.append(rows)


class Player:
    def __init__(self):
        self.played = []

    def playEntries(self, entries):  # noqa: N802
        self.played.append(('alone', entries, None))

    def playCollection(self, entries, start=-1, shuffle=None):  # noqa: N802
        self.played.append(('list', entries, shuffle))


@pytest.fixture
def make(qt_app, home_library, monkeypatch):  # noqa: F811
    """Builds the view model, on the day the library's history is about."""
    f, made = home_library, []
    monkeypatch.setattr(workers, 'build_home', lambda paths, **kwargs: build_home(paths, TODAY, **kwargs))

    def build(widgets=None, active=True):
        activity, player = Activity(), Player()
        home = HomeViewModel(f['paths'], TrackRowCache(TrackRepository(f['session'])), EventBus(), activity,
                             SimpleNamespace(set_play_buckets=lambda mapping: None), player, None, None, None)
        made.append(home)
        if widgets is not None:
            home.widgets.restore([dict(name=name) for name in widgets])
        if active:
            home.setActive(True)
            settle(home)
        return SimpleNamespace(home=home, widgets=home.widgets, activity=activity, player=player, **f)
    yield build
    for home in made:
        home.shutdown()


def settle(home):
    wait_for(lambda: home.state == 'ready' and not home.busy)


def order(widgets):
    return [one['name'] for one in widgets.arrangement]


def filled(widgets):
    return [one['name'] for one in widgets.arrangement if one['filled']]


# ------------------------------------------------------------------- arranging


def test_the_rows_are_the_widgets_and_say_what_they_are(make):
    page = make()
    roles = {bytes(name).decode(): role for role, name in page.widgets.roleNames().items()}
    rows = [{name: page.widgets.data(page.widgets.index(n), role) for name, role in roles.items()}
            for n in range(page.widgets.rowCount())]
    assert [(row['name'], row['size']) for row in rows] == list(DEFAULT)
    assert rows[0]['resizable'] is False and rows[1]['resizable'] is True
    assert all(row['title'] and row['about'] and row['kind'] for row in rows)
    assert [row['name'] for row in rows if row['filled']] == ['continue_listening', 'from_playlists', 'recently_added']


def test_moving_moves_a_row_and_builds_nothing_anew(make):
    page = make(['recently_added', 'from_playlists', 'library_explored'])
    kept = QPersistentModelIndex(page.widgets.index(0))
    resets, moves, saved = (QSignalSpy(signal) for signal in (page.widgets.modelReset, page.widgets.rowsMoved, page.widgets.edited))
    page.widgets.move('recently_added', 2)
    assert order(page.widgets) == ['from_playlists', 'library_explored', 'recently_added'] and kept.row() == 2
    page.widgets.move('recently_added', 0)
    assert order(page.widgets) == ['recently_added', 'from_playlists', 'library_explored'] and kept.row() == 0
    page.widgets.move('recently_added', 1)
    assert kept.row() == 1 and moves.count() == 3 and resets.count() == 0 and saved.count() == 3
    page.widgets.move('recently_added', 1)
    assert saved.count() == 3


def test_what_is_saved_comes_back(make):
    page = make()
    assert page.widgets.saved is None and not page.widgets.arrangedByHand
    page.widgets.hide('overlooked')
    page.widgets.resize('last_7_days')
    page.widgets.add('top_artists')
    assert page.widgets.arrangedByHand
    again = make(active=False)
    again.widgets.restore(page.widgets.saved)
    assert again.widgets.arrangement == [dict(one, filled=False) for one in page.widgets.arrangement]
    again.widgets.reset()
    assert [(one['name'], one['size']) for one in again.widgets.arrangement] == list(DEFAULT) and again.widgets.saved is None


def test_a_change_shows_at_once_and_fills_the_shelves_anew(make):
    page = make(['recently_added', 'from_playlists'])
    assert set(page.home.tracks('from_playlists').track_ids()) == set(page.ids[:4])
    first = page.home.tracks('recently_added').track_ids()
    assert not set(first) & set(page.ids[:4])       # there are 60 new songs, and 20 of them fit
    page.home.setHeld(True)                         # as it is while somebody arranges it
    page.widgets.hide('recently_added')
    assert order(page.widgets) == ['from_playlists']
    page.widgets.add('library_explored')
    settle(page.home)
    assert filled(page.widgets) == ['from_playlists', 'library_explored']
    assert page.home.explored['total'] == 60
    assert page.home.tracks('recently_added').track_ids() == []


def test_the_upper_shelf_has_the_song_as_soon_as_it_is_moved(make, home_library):  # noqa: F811
    for identifier in home_library['ids'][-6:]:
        record(home_library, identifier)
    page = make(['recently_added', 'recently_played'])
    assert filled(page.widgets) == ['recently_added']   # which has all six
    page.widgets.move('recently_played', 0)
    settle(page.home)
    assert filled(page.widgets) == ['recently_played', 'recently_added']
    assert set(page.home.tracks('recently_played').track_ids()) == set(page.ids[-6:])
    assert not set(page.home.tracks('recently_added').track_ids()) & set(page.ids[-6:])


# --------------------------------------------------- holding still for a visitor


def test_nothing_moves_while_somebody_is_on_the_page(make, home_library):  # noqa: F811
    f = home_library
    for n, identifier in enumerate(f['ids'][:3]):
        record(f, identifier, serial=n)
    page = make(['last_7_days', 'recently_played', 'top_artists', 'recently_added'])
    before = page.home.tracks('recently_played').track_ids()
    arranged = QSignalSpy(page.widgets.arranged_changed)
    page.home.setHeld(True)
    for n, identifier in enumerate(f['ids'][3:5]):
        record(f, identifier, serial=10+n)
    page.activity.history_changed.emit()
    page.home._update()
    settle(page.home)
    assert page.home.tracks('recently_played').track_ids() == before and arranged.count() == 0
    assert page.home.artists[0]['listenedMs'] == 120000
    assert page.home.week['ms'] == 200000, 'a chart stays where it is, so it goes on'
    page.home.setHeld(False)
    assert page.home.tracks('recently_played').track_ids() == [f['ids'][4], f['ids'][3], *before]
    assert page.home.artists[0]['listenedMs'] == 200000


def test_a_shelf_does_not_appear_or_go_under_the_pointer(make, home_library):  # noqa: F811
    f = home_library
    page = make(['recently_played', 'recently_added'])
    assert filled(page.widgets) == ['recently_added']
    page.home.setHeld(True)
    for n, identifier in enumerate(f['ids'][:3]):
        record(f, identifier, serial=n)
    page.activity.history_changed.emit()
    page.home._update()
    settle(page.home)
    assert filled(page.widgets) == ['recently_added']
    page.home.setHeld(False)
    assert filled(page.widgets) == ['recently_played', 'recently_added']


def test_the_first_answer_is_shown_wherever_the_pointer_is(make):
    page = make(['recently_added'], active=False)
    page.home.setHeld(True)
    page.home.setActive(True)
    settle(page.home)
    assert filled(page.widgets) == ['recently_added']


def test_coming_back_to_the_page_shows_what_is_new_wherever_the_pointer_is(make, home_library):  # noqa: F811
    f = home_library
    page = make(['recently_played', 'recently_added'])
    page.home.setHeld(True)
    page.home.setActive(False)
    for n, identifier in enumerate(f['ids'][:3]):
        record(f, identifier, serial=n)
    page.activity.history_changed.emit()
    page.home._update()
    settle(page.home)
    page.home.setActive(True)
    page.home.setHeld(True)
    settle(page.home)
    assert filled(page.widgets) == ['recently_played', 'recently_added']


def test_cleared_history_goes_at_once_and_does_not_come_back(make, home_library):  # noqa: F811
    f = home_library
    for n, identifier in enumerate(f['ids'][:3]):
        record(f, identifier, serial=n)
    page = make(['last_7_days', 'recently_played', 'recently_added'])
    page.home.setHeld(True)
    record(f, f['ids'][3], serial=9)
    page.activity.history_changed.emit()
    page.home._update()
    settle(page.home)               # and waits for the pointer to leave
    with f['store'].conn:
        for table in ('plays', 'item_stats', 'daily_stats'):
            f['store'].conn.execute(f'DELETE FROM {table}')
    page.activity.cleared_all.emit()
    assert filled(page.widgets) == [] and page.home.week == {} and page.home.tracks('recently_played').track_ids() == []
    page.home.setHeld(False)
    assert filled(page.widgets) == []
    page.activity.clear_finished.emit('')
    settle(page.home)
    assert filled(page.widgets) == ['recently_added']


def test_a_shelf_that_did_not_change_is_left_alone(make):
    """A list that is filled again goes back to its start."""
    page = make(['recently_added', 'from_playlists'])
    resets = [QSignalSpy(page.home.tracks(name).modelReset) for name in ('recently_added', 'from_playlists')]
    page.home.refresh()
    settle(page.home)
    assert [spy.count() for spy in resets] == [0, 0]


# ----------------------------------------------------- when nothing is recorded


@pytest.mark.parametrize('switch', ['privateSession', 'enabled'])
def test_suggestions_are_left_out_while_nothing_is_recorded(make, switch):
    page = make(['recently_added', 'from_playlists'])
    assert filled(page.widgets) == ['recently_added', 'from_playlists'] and page.activity.kept
    page.activity.kept.clear()
    setattr(page.activity, switch, not getattr(page.activity, switch))
    page.activity.changed.emit()
    settle(page.home)
    assert filled(page.widgets) == ['recently_added'] and page.activity.kept == []
    # The songs it had are free for the others, and it is still where it was.
    assert order(page.widgets) == ['recently_added', 'from_playlists']
    setattr(page.activity, switch, not getattr(page.activity, switch))
    page.activity.changed.emit()
    settle(page.home)
    assert filled(page.widgets) == ['recently_added', 'from_playlists']


# ---------------------------------------------------------------- playing from it


def test_playing_a_whole_shelf(make):
    page = make(['recently_added', 'library_explored', 'continue_listening'])
    page.home.playShelf('recently_added')
    page.home.playUnplayed()
    page.home.shuffleAll()
    page.home.playShelf('on_rotation')      # there is nothing on it
    (_, shelf, as_it_is), (_, unplayed, _), (_, everything, shuffled) = page.player.played
    assert [e['id'] for e in shelf] == page.home.tracks('recently_added').track_ids() and as_it_is is None
    assert len(unplayed) == 50 and len(everything) == 60 and shuffled is True
    assert [saved_entry(entries[0])['surface'] for entries in (shelf, unplayed, everything)] == [
        'recently_added', 'library_explored', 'continue_listening']


def test_opening_a_top_artist(make, home_library):  # noqa: F811
    record(home_library, home_library['ids'][0])
    page = make(['top_artists'])
    opened = QSignalSpy(page.home.open_requested)
    page.home.openArtist(0)
    page.home.openArtist(1)
    assert opened.count() == 1 and opened.at(0) == ['artist', 1]


# ------------------------------------------------------------------- the figures


def test_the_week_and_the_recap_in_words(make, home_library):  # noqa: F811
    f = home_library
    tracking(f, 30)
    record(f, f['ids'][0], listened=60000)                      # Tuesday, November 17
    record(f, f['ids'][1], days_ago=8, listened=30000)
    for n in range(12):
        record(f, f['ids'][n % 2], days_ago=5, listened=180000, serial=n)
    page = make(['last_7_days', 'weekly_recap'])
    week = page.home.week
    assert [day['label'] for day in week['days']] == ['Wed', 'Thu', 'Fri', 'Sat', 'Sun', 'Mon', 'Today']
    assert (week['days'][1]['name'], week['days'][6]['name']) == ('Thursday, November 12', 'Today')
    assert week['days'][1]['day'] == '2026-11-12'
    assert week['ms'] == 60000 + 12*180000 and week['compared'] and week['change'] == week['ms'] - 30000
    recap = page.home.recap
    assert (recap['range'], recap['busiest'], recap['artist']) == ('Nov 9 – 15, 2026', 'Thursday', 'Artist')
    assert recap['ms'] == 12*180000 + 30000 and [track['plays'] for track in recap['tracks']] == [7, 6]


def test_a_snapshot_without_anything(make, monkeypatch):
    monkeypatch.setattr(workers, 'build_home', lambda *args, **kwargs: HomeSnapshot())
    page = make()
    assert (page.home.week, page.home.recap, page.home.artists, page.home.hours, page.home.explored) == ({}, {}, [], [], {})
