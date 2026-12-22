"""The Statistics page's view model: what it asks for, and what it hands to QML."""
import calendar
from datetime import date, datetime, timedelta
import threading
from types import SimpleNamespace
import pytest
from PySide6.QtTest import QSignalSpy
from app.viewmodels.reader import Reader
from app.activity.home import ActivityPaths
from app.events.event_bus import EventBus
from app.queue.entries import saved_entry
from app.viewmodels import stats_view_model as module
from app.viewmodels.stats_view_model import StatsViewModel
from test_home_workers import Activity, wait_for
from test_stats_queries import Listener, TODAY, at, from_home, suggest


class Player:
    def __init__(self):
        self.entries, self.collection = [], []

    def playEntries(self, entries):
        self.entries = entries

    def playCollection(self, entries, start=-1, shuffle=None):
        assert start == -1 and shuffle is None      # the switch stays as it is
        self.collection = entries


@pytest.fixture
def listener(tmp_path):
    one = Listener(tmp_path)
    yield one
    one.close()


@pytest.fixture
def make(qt_app, listener, monkeypatch):
    class Today(date):
        @classmethod
        def today(cls):
            return TODAY
    monkeypatch.setattr(module, 'date', Today)
    made = []

    def build(paths=None, active=True):
        stats = StatsViewModel(paths or listener.paths, EventBus(), Activity(), Player())
        made.append(stats)
        stats.setActive(active)
        if active:
            settle(stats)
        return stats
    yield build
    for stats in made:
        stats.shutdown()


def settle(stats):
    wait_for(lambda: not stats.busy)


def titles(rows):
    return [row['title'] for row in rows]


def listed(stats):
    model = stats.list
    return [{bytes(name).decode(): model.data(model.index(row, 0), role) for role, name in model.roleNames().items()}
            for row in range(model.rowCount())]


# ------------------------------------------------------------ reading history


def test_nothing_is_read_until_the_page_is_open(make, listener, monkeypatch):
    calls = []
    real = module.build_stats
    monkeypatch.setattr(module, 'build_stats', lambda *a, **k: calls.append(1) or real(*a, **k))
    stats = make(active=False)
    stats.activity.history_changed.emit()
    assert stats.state == 'loading' and not stats.busy
    stats.setActive(True)
    settle(stats)
    assert stats.state == 'ready' and len(calls) == 1
    # Coming back to a page that is up to date does not read it again.
    stats.setActive(False)
    stats.setActive(True)
    assert not stats.busy
    stats.setActive(False)
    stats.activity.history_changed.emit()
    stats.setActive(True)
    settle(stats)
    assert len(calls) == 2


def test_the_newest_request_is_the_one_shown(make, monkeypatch):
    entered, release = threading.Event(), threading.Event()
    stats = make(active=False)
    real = module.build_stats

    def slow(paths, kind, *args, **kwargs):
        if kind == 'month':
            entered.set()
            assert release.wait(2)
        return real(paths, kind, *args, **kwargs)
    monkeypatch.setattr(module, 'build_stats', slow)
    shown = QSignalSpy(stats.changed)
    try:
        stats.setActive(True)
        wait_for(entered.is_set)
        stats.setRange('year')
        stats.setRange('week')
    finally:
        release.set()
    settle(stats)
    assert stats.range == 'week' and stats.title == 'Dec 21 – 27, 2026'
    assert shown.count() < 6     # neither the month nor the year was put up on the way


def test_new_plays_show_up(make, listener):
    stats = make()
    assert stats.empty
    listener.listen(listener.song('Song', 'A'), at(3))
    stats._debounce.setInterval(1)
    stats.activity.history_changed.emit()
    wait_for(lambda: not stats.empty)
    assert stats.totals['plays'] == 1


def test_a_deleted_song_can_no_longer_be_played(make, listener):
    song = listener.song('Song', 'A')
    listener.listen(song, at(3))
    stats = make()
    stats.rankedKind = 'songs'
    assert stats.ranking[0]['available']
    stats._debounce.setInterval(1)
    listener.delete(song)
    stats._bus.emit('track.deleted', song)
    wait_for(lambda: not stats.ranking[0]['available'])


def test_a_failure_says_so_and_can_be_tried_again(make, monkeypatch):
    real = module.build_stats
    monkeypatch.setattr(module, 'build_stats', lambda *a, **k: 1/0)
    stats = make()
    assert stats.state == 'error' and stats.message
    monkeypatch.setattr(module, 'build_stats', real)
    stats.refresh()
    settle(stats)
    assert stats.state == 'ready' and stats.message == ''


def test_an_hour_that_cannot_be_read_says_so(make, listener, monkeypatch):
    listener.listen(listener.song('Song', 'A'), at(8, 9))
    stats = make()
    monkeypatch.setattr(module, 'songs_at', lambda *a, **k: 1/0)
    stats.showHour(1, 9)
    settle(stats)
    assert stats.state == 'error' and stats.list.rowCount() == 0


def test_history_that_cannot_be_read(make, listener):
    stats = make(ActivityPaths(listener.paths.activity.with_name('missing.db'), listener.paths.library))
    assert stats.state == 'unavailable' and 'unavailable' in stats.message


def test_clearing_history_empties_the_page_at_once(make, listener):
    listener.listen(listener.song('Song', 'A'), at(3))
    stats = make()
    stats.showRanking()
    closed = QSignalSpy(stats.list_closed)
    stats.activity.cleared_all.emit()
    assert stats.empty and stats.ranking == [] and stats.list.rowCount() == 0
    assert closed.count() == 1


def test_closing_while_it_reads(make, monkeypatch):
    entered = threading.Event()

    def forever(*args, cancel, **kwargs):
        entered.set()
        while not cancel():
            pass
    monkeypatch.setattr(module, 'build_stats', forever)
    stats = make(active=False)
    stats.setActive(True)
    wait_for(entered.is_set)
    stats.shutdown()
    assert not stats.busy
    stats.refresh()
    assert not stats.busy


def test_the_page_moves_on_with_the_day(make, listener, monkeypatch):
    stats = make()
    stats.setRange('week')
    settle(stats)

    class Later(date):
        @classmethod
        def today(cls):
            return date(2026, 12, 28)
    monkeypatch.setattr(module, 'date', Later)
    stats._check_day()
    settle(stats)
    assert stats.title == 'Dec 28, 2026 – Jan 3, 2027'


# ----------------------------------------------------------------- the ranges


def test_going_back_and_forward(make):
    stats = make()
    assert stats.title == 'December 2026' and stats.canGoBack and not stats.canGoForward
    stats.step(1)
    assert not stats.busy
    # Two quick presses are two steps, though the first has not been read yet.
    stats.setRange('week')
    stats.step(-1)
    stats.step(-1)
    settle(stats)
    assert stats.title == 'Dec 7 – 13, 2026' and stats.canGoBack and stats.canGoForward
    for _ in range(9):
        stats.step(-1)
    settle(stats)
    assert stats.title == 'Nov 16 – 22, 2026' and not stats.canGoBack


def test_another_range_stays_where_it_was(make, listener):
    song = listener.song('Song', 'A')
    listener.listen(song, at(20, month=11))
    listener.listen(song, at(3))
    stats = make()
    stats.step(-1)
    settle(stats)
    stats.selectBar(19)
    settle(stats)
    assert stats.focusTitle == 'Friday, November 20'
    stats.setRange('week')
    settle(stats)
    assert stats.title == 'Nov 16 – 22, 2026' and stats.focusTitle == '' and stats.focus == -1
    stats.setRange('all')
    settle(stats)
    assert stats.title == 'Since November 17, 2026'
    assert not stats.canGoBack and not stats.canGoForward


def test_last_week_for_the_recap(make):
    stats = make()
    stats.step(-1)
    stats.showLastWeek()
    settle(stats)
    assert stats.range == 'week' and stats.title == 'Dec 14 – 20, 2026'


def test_one_day_from_a_bar_on_home(make, listener):
    song = listener.song('Song', 'A')
    listener.listen(song, at(13))
    listener.listen(song, at(16))
    stats = make()
    stats.showDay('2026-12-13')         # a Sunday, at the end of the week before last
    settle(stats)
    assert stats.range == 'week' and stats.focusTitle == 'Sunday, December 13'
    assert stats.totals['listened_ms'] == 60000 and stats.timeline[6]['ms'] == 60000
    stats.showDay('nonsense')
    assert stats.focusTitle == 'Sunday, December 13'


def test_selecting_a_bar_and_letting_go_of_it(make, listener):
    listener.listen(listener.song('One', 'A'), at(3))
    listener.listen(listener.song('Two', 'B'), at(4))
    stats = make()
    stats.selectBar(9)      # nothing was played on the 10th
    stats.selectBar(25)     # nor on a day that has not come
    assert not stats.busy
    stats.selectBar(3)
    settle(stats)
    assert stats.focus == 3 and stats.focusTitle == 'Friday, December 4'
    assert titles(stats.ranking) == ['B'] and stats.change == {}
    stats.selectBar(2)
    settle(stats)
    assert titles(stats.ranking) == ['A']
    stats.selectBar(2)
    settle(stats)
    assert stats.focus == -1 and len(stats.ranking) == 2
    stats.selectBar(3)
    stats.step(-1)
    settle(stats)
    assert stats.focus == -1 and stats.title == 'November 2026'


def test_bars_are_named(make, listener):
    stats = make()
    assert [stats.timeline[n]['label'] for n in (0, 30)] == ['1', '31']
    assert stats.timeline[0]['name'] == 'Tuesday, December 1'
    stats.setRange('week')
    settle(stats)
    assert [bar['label'] for bar in stats.timeline] == ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun']
    stats.setRange('year')
    settle(stats)
    assert (stats.timeline[10]['label'], stats.timeline[10]['name']) == ('Nov', 'November 2026')
    listener.began(date(2025, 11, 17))
    stats.setRange('all')
    settle(stats)
    assert [bar['label'] for bar in stats.timeline[:3]] == ['Nov', 'Dec', '2026']


# --------------------------------------------------------------- the sections


def test_shares_add_up_to_a_hundred(make, listener):
    song = listener.song('Song', 'A')
    for seconds, started in ((60, {}), (60, dict(intent='queued')), (60, dict(intent='context', context='album'))):
        listener.listen(song, at(3), seconds, **started)
    stats = make()
    assert sorted(part['percent'] for part in stats.starts) == [33, 33, 34]
    assert {part['name'] for part in stats.starts} == {'You picked it', 'You queued it', 'Album, artist or playlist'}


def test_the_change_names_what_it_is_against(make, listener):
    listener.began(date(2026, 10, 30))
    listener.listen(listener.song('Song', 'A'), at(3), 60)
    stats = make()
    assert stats.change == {'ms': 60000, 'range': 'Nov 1 – 22'}


def test_the_busiest_hour(make, listener):
    stats = make()
    assert stats.busiest == ''
    song = listener.song('Song', 'A')
    listener.listen(song, at(6, 14), 100)
    listener.listen(song, at(7, 9), 60)
    stats.refresh()
    settle(stats)
    assert stats.busiest == f'Sundays around {stats.hourNames[14]}'
    assert len(stats.hours) == 168 and stats.hours[6*24+14] == 100000


def test_release_years_have_a_short_label_and_a_whole_name(make, listener):
    """Bars are narrow, so "and earlier" is said in the name and marked in the label."""
    listener.listen(listener.song('New', 'A', released=20260101), at(6), 170)
    for n in range(12):
        listener.listen(listener.song(f'New {n}', 'A', released=20250101), at(6), 170)
    listener.listen(listener.song('Old', 'A', released=19600101), at(6), 60)
    years = make().years
    assert (years[0]['label'], years[0]['name']) == ('≤2003', '2003 and earlier')
    assert (years[-1]['label'], years[-1]['name']) == ('2026', '2026')


def test_weekdays_are_named_from_monday(make):
    assert make().dayNames == list(calendar.day_name)


def test_the_most_played_can_be_told_apart_two_ways(make, listener, monkeypatch):
    long, often = listener.song('Long', 'A'), listener.song('Often', 'B')
    listener.listen(long, at(3), 170)
    listener.listen(often, at(3), 40)
    listener.listen(often, at(4), 40)
    for n in range(9):
        listener.listen(listener.song(f'Other {n}', f'Other {n}'), at(5), 35)
    stats = make()
    # From what was read already.
    monkeypatch.setattr(module, 'build_stats', None)
    assert titles(stats.ranking)[:2] == ['A', 'B'] and len(stats.ranking) == 8 and stats.rankingCount == 11
    stats.rankedBy = 'plays'
    assert titles(stats.ranking)[:2] == ['B', 'A']
    stats.rankedKind = 'songs'
    assert titles(stats.ranking)[:2] == ['Often', 'Long']
    assert stats.ranking[0]['subtitle'] == 'B' and stats.ranking[0]['plays'] == 2
    stats.rankedKind = 'nonsense'
    stats.rankedBy = 'nonsense'
    assert (stats.rankedKind, stats.rankedBy) == ('songs', 'plays')
    assert not stats.busy


# ------------------------------------------------------------ playing and lists


def test_opening_an_artist_and_playing_a_song(make, listener):
    song = listener.song('Song', 'A')
    listener.listen(song, at(3))
    stats = make()
    opened = QSignalSpy(stats.open_requested)
    stats.activateRanked(0)
    assert opened.at(0) == ['artist', int(listener.artists['A'].id)]
    stats.rankedKind = 'songs'
    stats.activateRanked(0)
    assert stats.player.entries == [dict(id=song, sourceType='statistics')]
    stats.activateRanked(5)
    assert opened.count() == 1


def test_playing_what_is_most_played(make, listener):
    album = [listener.song(f'{n}', 'A', album='Album') for n in range(3)]
    other = listener.song('Other', 'B')
    gone = listener.song('Gone', 'B')
    for seconds, track in ((60, album[1]), (90, album[2]), (170, other), (30, gone)):
        listener.listen(track, at(3), seconds)
    listener.delete(gone)
    stats = make()
    stats.playRanking()
    ids = [entry['id'] for entry in stats.player.collection]
    assert ids == [other, album[2], album[1]]       # B, then A, each with the most played first
    stats.rankedKind = 'albums'
    stats.playRanking()
    assert [entry['id'] for entry in stats.player.collection] == [album[2], album[1]]
    # As the queue saves them, so that the source is still known after a restart.
    assert {saved_entry(entry).get('sourceType') for entry in stats.player.collection} == {'statistics'}


def test_playing_something_unplayed(make, listener):
    listener.listen(listener.song('Heard', 'A'), at(3))
    new = [listener.song(f'New {n}', 'A') for n in range(3)]
    stats = make()
    assert stats.explored == dict(played=1, total=4, since='November 17, 2026', unplayed=3)
    stats.playUnplayed()
    assert sorted(entry['id'] for entry in stats.player.collection) == new


def test_the_whole_ranking_as_a_list(make, listener):
    for n in range(12):
        listener.listen(listener.song(f'Song {n:02}', f'Artist {n:02}'), at(3), 100-n)
    stats = make()
    ready = QSignalSpy(stats.list_ready)
    stats.showRanking()
    assert ready.count() == 1 and stats.listTitle == 'Artists' and stats.listNote == 'December 2026'
    rows = listed(stats)
    assert [row['title'] for row in rows] == [f'Artist {n:02}' for n in range(12)]
    assert rows[0]['kind'] == 'artist' and rows[0]['listenedMs'] == 100000 and rows[0]['share'] == 1
    opened = QSignalSpy(stats.open_requested)
    stats.activateRow(11)
    assert opened.at(0) == ['artist', int(listener.artists['Artist 11'].id)]
    stats.playList()
    assert len(stats.player.collection) == 12


def test_the_songs_of_an_hour_a_year_and_a_genre(make, listener):
    morning = listener.song('Morning', 'A', released=20190501, genres=['House'])
    evening = listener.song('Evening', 'B', released=20210501, genres=['House', 'Techno'])
    listener.listen(morning, at(8, 9), 60)
    listener.listen(evening, at(8, 21), 90)
    stats = make()
    ready = QSignalSpy(stats.list_ready)
    stats.showHour(1, 9)
    wait_for(lambda: ready.count() == 1)
    assert stats.listTitle == f'Tuesdays, {stats.hourNames[9]} to {stats.hourNames[10]}'
    assert [row['title'] for row in listed(stats)] == ['Morning']
    stats.activateRow(0)
    assert stats.player.entries == [dict(id=morning, sourceType='statistics')]
    settle(stats)
    stats.showHour(2, 9)        # an empty one
    assert not stats.busy and ready.count() == 1
    stats.showYear(2)
    assert stats.listTitle == 'Released in 2021' and [row['title'] for row in listed(stats)] == ['Evening']
    stats.showYear(1)
    assert ready.count() == 2
    assert titles(stats.genres) == ['House', 'Techno']
    stats.showGenre(1)
    assert stats.listTitle == 'Techno' and [row['title'] for row in listed(stats)] == ['Evening']


def test_a_list_is_about_the_bar_that_is_selected(make, listener):
    song, other = listener.song('Song', 'A'), listener.song('Other', 'A')
    listener.listen(song, at(1, 9), 60)
    listener.listen(other, at(8, 9), 60)
    stats = make()
    stats.selectBar(7)
    settle(stats)
    ready = QSignalSpy(stats.list_ready)
    stats.showHour(1, 9)
    wait_for(lambda: ready.count() == 1)
    assert [row['title'] for row in listed(stats)] == ['Other'] and stats.listNote == 'Tuesday, December 8'


def test_what_was_cleared_is_named(make, listener):
    stats = make()
    assert stats.clearedBefore == ''
    with listener.store.conn:
        listener.store.prune(int(datetime(2026, 12, 10, 12).astimezone().timestamp()*1000))
    stats.refresh()
    settle(stats)
    assert stats.clearedBefore == 'December 10, 2026'


def test_the_reader_is_one_thread_at_a_time(qt_app):
    """Whatever is asked for while it runs, only the last of it is done."""
    release, ran = threading.Event(), []
    reader = Reader()
    answers = []
    reader.answered.connect(answers.append)

    def job(name):
        def run(cancel):
            ran.append(name)
            if name == 'first':
                assert release.wait(2)
            return name
        return run
    try:
        for name in ('first', 'second', 'third'):
            reader.ask(job(name))
        release.set()
        wait_for(lambda: not reader.busy)
    finally:
        reader.shutdown()
    assert ran in (['first', 'third'], ['third']) and answers == ['third']


# --------------------------------------------------------------------- suggestions


def test_what_came_of_suggestions_is_told_by_widget(make, listener):
    songs = [listener.song(f'Song {n}', 'Artist') for n in range(4)]
    stats = make()
    assert stats.suggestions == []
    suggest(listener, TODAY, 'picks', songs, seen=songs)
    suggest(listener, TODAY, 'from_a_later_version', songs, seen=songs)
    suggest(listener, TODAY, 'album_today', [1], seen=[1], kind='album')
    from_home(listener, songs[0], at(TODAY.day, 9), 'picks', seconds=180)
    stats.activity.suggestions_seen.emit()
    stats._update()
    settle(stats)
    assert stats.suggestions == [
        dict(title='Picks for today', seen=4, played=1, finished=1, percent=25),
        dict(title='Album for today', seen=1, played=0, finished=-1, percent=0)]
