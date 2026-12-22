"""Home's view model: arranging the widgets, and what holds still while somebody is on the page."""
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QObject, QPersistentModelIndex, Signal
from PySide6.QtTest import QSignalSpy
from sqlalchemy import text

from app.activity import workers
from app.activity.home import HomeSnapshot, build_home
from app.activity.widgets import DEFAULT
from app.events.event_bus import EventBus
from app.library.row_cache import TrackRowCache
from app.models.track import Album, Artist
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
        self.kept, self.seen = [], []

    def update_status(self, status):
        self.status = status

    def record_suggestions(self, rows):
        self.kept.append(rows)

    def record_seen(self, *what):
        self.seen.append(what)
        return not self.privateSession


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
        activity, player, bus = Activity(), Player(), EventBus()
        albums = SimpleNamespace(get_track_ids=lambda identifier: f['ids'][:5])
        home = HomeViewModel(f['paths'], TrackRowCache(TrackRepository(f['session'])), bus, activity,
                             SimpleNamespace(set_play_buckets=lambda mapping: None), player, albums, None, None)
        made.append(home)
        if widgets is not None:
            home.widgets.restore([dict(name=name) for name in widgets])
        if active:
            home.setActive(True)
            settle(home)
        return SimpleNamespace(home=home, widgets=home.widgets, activity=activity, player=player, bus=bus, **f)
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
    assert [row['name'] for row in rows if row['filled']] == ['continue_listening', 'recently_added']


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


# --------------------------------------------------------- what is chosen for the day


@pytest.fixture
def liked(home_library):  # noqa: F811
    """Three artists who are played, with 8 songs each, and an album of 5 by the first."""
    f = home_library
    session, by = f['session'], [Artist(name=f'Liked {n}') for n in range(3)]
    session.add_all(by)
    session.flush()
    session.execute(text('DELETE FROM track_artists'))
    session.execute(text('UPDATE tracks SET created_at=20200101'))
    for n, song in enumerate(f['ids'][:24]):
        session.execute(text('INSERT INTO track_artists(track_id,artist_id,position) VALUES(:t,:a,0)'), dict(t=song, a=by[n % 3].id))
    album = Album(name='Today')
    session.add(album)
    session.flush()
    for n, song in enumerate(f['ids'][6:21:3]):
        session.execute(text('INSERT INTO track_albums(track_id,album_id,position) VALUES(:t,:a,:n)'), dict(t=song, a=album.id, n=n))
    session.commit()
    for song in f['ids'][:3]:
        for serial in range(4):
            record(f, song, days_ago=1, serial=serial)
    f['album'] = int(album.id)
    tracking(f, 30)
    return f


def say(f, song, opinion):
    f['session'].execute(text('DELETE FROM track_feedback WHERE track_id=:t'), dict(t=song))
    if opinion:
        f['session'].execute(text('INSERT INTO track_feedback VALUES(:t,:o,1)'), dict(t=song, o=opinion))
    f['session'].commit()


def test_the_album_for_today_opens_and_plays_as_an_album(make, liked):
    page = make(['album_today', 'last_7_days'])
    card, = page.home.cards('album_today').rows
    assert (card['kind'], card['id'], card['title'], card['subtitle']) == ('album', liked['album'], 'Today', 'Liked 0')
    assert page.home.reasons['album_today'][str(liked['album'])].startswith('None of its 5 songs played since')
    opened = QSignalSpy(page.home.open_requested)
    page.home.openCard('album_today', 0)
    assert opened.at(0) == ['album', liked['album']]
    page.home.playCard('album_today', 0)
    (_, entries, _), = page.player.played
    assert len(entries) == 5 and saved_entry(entries[0]) == dict(
        id=liked['ids'][0], sourceType='album', sourceId=liked['album'], surface='album_today', via='context')


def test_a_pick_that_is_played_is_marked_also_while_somebody_is_on_the_page(make, liked):
    page = make(['picks'])
    with liked['store'].conn:
        liked['store'].add_suggestions(page.activity.kept[0], at=1)
    picks = page.home.tracks('picks').track_ids()
    assert len(picks) == 6 and page.home.played == {'picks': {}}
    page.home.setHeld(True)
    record(liked, picks[2])
    page.activity.history_changed.emit()
    page.home._update()
    settle(page.home)
    assert page.home.played == {'picks': {str(picks[2]): True}}
    assert page.home.tracks('picks').track_ids() == picks


def test_less_of_a_song_takes_it_away_at_once_and_leaves_the_rest_in_place(make, liked):
    page = make(['picks', 'recently_added'])
    with liked['store'].conn:
        liked['store'].add_suggestions(page.activity.kept[0], at=1)
    model = page.home.tracks('picks')
    picks, resets, removed, inserted = model.track_ids(), QSignalSpy(model.modelReset), QSignalSpy(model.rowsRemoved), QSignalSpy(model.rowsInserted)
    page.home.setHeld(True)
    say(liked, picks[3], 'less')
    page.bus.emit('track.opinion_changed', [picks[3]], 'less')
    settle(page.home)
    assert model.track_ids() == picks[:3] + picks[4:]
    assert (resets.count(), removed.count(), inserted.count()) == (0, 1, 0), 'so that it stays where it is scrolled to'
    # And back, where it was.
    say(liked, picks[3], '')
    page.bus.emit('track.opinion_changed', [picks[3]], '')
    settle(page.home)
    assert model.track_ids() == picks


def test_an_opinion_from_elsewhere_is_there_when_somebody_comes_back(make, liked):
    page = make(['favorites', 'recently_added'])
    assert filled(page.widgets) == []
    page.home.setActive(False)
    say(liked, liked['ids'][5], 'favorite')
    page.bus.emit('track.opinion_changed', [liked['ids'][5]], 'favorite')
    settle(page.home)
    page.home.setActive(True)
    settle(page.home)
    assert page.home.tracks('favorites').track_ids() == [liked['ids'][5]]


def test_a_suggestion_is_seen_once_a_day_and_only_if_it_is_one(make, liked):
    page = make(['picks', 'album_today', 'jump_back_in', 'recently_played'])
    pick = page.home.tracks('picks').track_ids()[0]
    for _ in range(2):
        page.home.markSeen('picks', pick)
        page.home.markSeen('album_today', liked['album'])
        page.home.markSeen('recently_played', liked['ids'][0])
        page.home.markSeen('picks', 999)
        page.home.markSeen('nothing', pick)
    assert page.activity.seen == [(20261117, 'picks', 'track', pick), (20261117, 'album_today', 'album', liked['album'])]
    # What was cleared can be seen again.
    page.activity.clear_finished.emit('')
    settle(page.home)
    page.home.markSeen('picks', pick)
    assert len(page.activity.seen) == 3


def test_what_was_not_recorded_was_not_seen(make, liked):
    page = make(['picks'])
    pick = page.home.tracks('picks').track_ids()[0]
    page.activity.privateSession = True
    page.home.markSeen('picks', pick)
    page.activity.privateSession = False
    page.home.markSeen('picks', pick)
    page.home.markSeen('picks', pick)
    assert len(page.activity.seen) == 2, 'once in vain and once for good'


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
