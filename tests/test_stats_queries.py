"""What the Statistics page shows, worked out from a real library and history."""
from collections import Counter
from datetime import date, datetime, timedelta, timezone
import random
import sqlite3
import time as clock
import pytest
from app.activity.home import ActivityPaths
from app.activity.semantics import local_day
from app.activity.stats import build_stats, ranked, songs_at
from app.activity.store import ActivityStore
from app.database.connection import DatabaseManager
from app.models.track import Artist, Genre, Track
from conftest import make_track
from test_home_queries import large_history  # noqa: F401

TODAY = date(2026, 12, 22)      # a Tuesday
SINCE = date(2026, 11, 17)


class Listener:
    """A small library and somebody who listens to it."""

    def __init__(self, folder):
        self.manager = DatabaseManager.from_path(folder / 'tracks.db')
        self.session = self.manager.create_session()
        self.artists = {}
        self.store = ActivityStore(folder / 'activity.db')
        self.paths = ActivityPaths(folder / 'activity.db', folder / 'tracks.db')
        self.serial = 0
        self.began(SINCE)

    def began(self, day):
        self.meta('tracking_since', datetime.combine(day, datetime.min.time()).astimezone())

    def meta(self, key, when):
        with self.store.conn:
            self.store.conn.execute('INSERT OR REPLACE INTO meta VALUES(?,?)', (key, str(int(when.timestamp()*1000))))

    def song(self, title, *artists, album='', released=20200101, genres=()):
        for name in artists:
            if name not in self.artists:
                self.artists[name] = Artist(name=name)
                self.session.add(self.artists[name])
                self.session.flush()
        track = make_track(self.session, title=title, duration_seconds=180, album=album, release_date=released,
                           genres=[self.genre(name) for name in genres])
        self.session.add(track)
        self.session.flush()
        for position, name in enumerate(artists):
            self.session.execute(Track.artists.property.secondary.insert().values(
                track_id=track.id, artist_id=self.artists[name].id, position=position))
        self.session.commit()
        return int(track.id)

    def genre(self, name):
        found = self.session.query(Genre).filter_by(name=name).first() or Genre(name=name)
        self.session.add(found)
        return found

    def delete(self, track):
        self.session.delete(self.session.get(Track, track))
        self.session.commit()
        with self.store.conn:
            self.store.tombstone('track', track)

    def listen(self, track, when, seconds=60, *, offset=None, end='finished', start='selected', intent='direct',
               context=None, shuffled=None):
        """*when* is on the clock where the listener was, *offset* minutes from UTC."""
        self.serial += 1
        if offset is None:
            moment = when.astimezone()
            day, offset = local_day(int(moment.timestamp()*1000))
        else:
            moment = when.replace(tzinfo=timezone(timedelta(minutes=offset)))
            day = int(when.strftime('%Y%m%d'))
        at, ms = int(moment.timestamp()*1000), int(seconds*1000)
        row = self.session.get(Track, track)
        with self.store.conn:
            item = self.store.resolve_item('track', track, row.title, ', '.join(a.name for a in row.artists), 180)
            self.store.finalize_play(dict(
                play_key=str(self.serial), item_id=item, context_kind=context, context_id=None, started_at=at,
                ended_at=at+ms, local_day=day, utc_offset_min=offset, listened_ms=ms, duration_ms=180000,
                furthest_ms=ms, start_reason=start, end_reason=end, intent=intent, finalized=1, shuffled=shuffled))

    def close(self):
        self.store.conn.close()
        self.session.close()
        self.manager.engine.dispose()


@pytest.fixture
def listener(tmp_path):
    one = Listener(tmp_path)
    yield one
    one.close()


def at(day, hour=12, minute=0, month=12, year=2026):
    return datetime(year, month, day, hour, minute)


def stats(listener, kind='month', **kwargs):
    return build_stats(listener.paths, kind, today=kwargs.pop('today', TODAY), **kwargs)


def named(rows):
    return [(r.name, r.listened_ms // 1000, r.plays) for r in rows]


# ---------------------------------------------------------------- the parts


def test_every_part_adds_up_to_the_total(listener):
    chance = random.Random(3)
    songs = [listener.song(f'Song {n}', f'Artist {n % 7}', released=chance.choice([None, 19990000 + n, 20200101]))
             for n in range(40)]
    for n in range(300):
        listener.listen(chance.choice(songs), at(1) + timedelta(minutes=chance.randrange(21*24*60)),
                        chance.uniform(2, 180), end=chance.choice(['finished', 'next']),
                        start=chance.choice(['selected', 'auto', 'next', 'restart']),
                        intent=chance.choice(['direct', 'queued', 'context']),
                        context=chance.choice([None, 'album', 'library', 'autoplay']))
    for track in songs[:5]:
        listener.delete(track)
    for focus in (None, date(2026, 12, 4)):
        page = stats(listener, focus=focus)
        total = page.totals['listened_ms']
        assert total > 0
        assert sum(part['ms'] for part in page.starts) == total
        assert sum(map(sum, page.hours)) == total
        assert sum(song.listened_ms for song in page.songs) == total
        assert sum(artist.listened_ms for artist in page.artists) == total
        assert sum(years.listened_ms for years in page.years) + page.undated_ms == total
        shown = page.timeline if focus is None else [page.timeline[page.focus]]
        assert sum(bar['ms'] for bar in shown) == total
        assert sum(song.plays for song in page.songs) == page.totals['plays']


def test_partial_plays_count_as_time_and_not_as_songs_played(listener):
    first, second = listener.song('First', 'A'), listener.song('Second', 'A')
    listener.listen(first, at(3), 170)
    listener.listen(first, at(4), 170)
    listener.listen(second, at(5), 100, end='next')
    listener.listen(second, at(6), 10, end='next')
    totals = stats(listener).totals
    assert totals['listened_ms'] == 450000
    assert (totals['plays'], totals['different'], totals['once']) == (3, 2, 1)
    assert (totals['skipped_early'], totals['left_partway']) == (1, 1)
    assert totals['days'] == 22


def test_first_plays_are_songs_with_nothing_before_the_range(listener):
    old, new, sampled = (listener.song(name, 'A') for name in ('Old', 'New', 'Sampled'))
    listener.listen(old, at(20, month=11))
    listener.listen(old, at(3))
    listener.listen(new, at(3))
    listener.listen(new, at(4))
    listener.listen(sampled, at(4), 5)
    assert stats(listener).totals['first_plays'] == 1
    assert stats(listener, day=date(2026, 11, 20)).totals['first_plays'] == 1


def test_how_songs_started(listener):
    song = listener.song('Song', 'A')
    for seconds, started in ((40, dict()),
                             (50, dict(start='restart')),
                             (60, dict(start='auto')),              # the second of two selected songs
                             (70, dict(intent='queued', start='auto')),
                             (80, dict(intent='context', context='album')),
                             (90, dict(intent='context', context='playlist')),
                             (100, dict(intent='context', context='library')),
                             (110, dict(intent='context')),
                             (120, dict(intent='context', context='autoplay'))):
        listener.listen(song, at(3), seconds, **started)
    assert {part['key']: part['ms'] // 1000 for part in stats(listener).starts} == {
        'picked': 90, 'queued': 130, 'collection': 170, 'list': 210, 'autoplay': 120}


def test_shuffle_is_shown_for_the_plays_that_say(listener):
    song = listener.song('Song', 'A')
    listener.listen(song, at(3), 100, intent='context', context='album')
    assert stats(listener).shuffle == dict(on_ms=0, known_ms=0)
    listener.listen(song, at(3), 40, intent='context', context='album', shuffled=1)
    listener.listen(song, at(3), 50, intent='context', context='library', shuffled=0)
    listener.listen(song, at(3), 60, intent='context', context='autoplay', shuffled=1)
    assert stats(listener).shuffle == dict(on_ms=40000, known_ms=90000)


# ---------------------------------------------------------------- the ranges


@pytest.mark.parametrize('kind, day, first, last, back, forward', [
    ('week', None, (2026, 12, 21), (2026, 12, 27), True, False),
    ('week', (2026, 12, 20), (2026, 12, 14), (2026, 12, 20), True, True),
    ('month', None, (2026, 12, 1), (2026, 12, 31), True, False),
    ('month', (2026, 11, 30), (2026, 11, 1), (2026, 11, 30), False, True),
    ('year', None, (2026, 1, 1), (2026, 12, 31), False, False),
    ('all', None, (2026, 11, 17), (2026, 12, 22), False, False),
    # Neither the time before there was any history nor the future can be asked for.
    ('month', (2025, 3, 1), (2026, 11, 1), (2026, 11, 30), False, True),
    ('week', (2027, 3, 1), (2026, 12, 21), (2026, 12, 27), True, False),
])
def test_ranges(listener, kind, day, first, last, back, forward):
    page = stats(listener, kind, day=day and date(*day))
    assert (page.first, page.last) == (date(*first), date(*last))
    assert (page.earlier, page.later) == (back, forward)


def test_a_bar_is_a_day_a_month_or_a_year(listener):
    def bars(kind, **kwargs):
        page = stats(listener, kind, **kwargs)
        return page.unit, len(page.timeline)
    assert bars('week') == ('day', 7)
    assert bars('month') == ('day', 31)
    assert bars('year') == ('month', 12)
    assert bars('all') == ('day', 36)
    listener.began(date(2025, 6, 10))
    assert bars('all') == ('month', 19)
    listener.began(date(2020, 6, 10))
    assert bars('all') == ('year', 7)


def test_bars_outside_the_history_say_so(listener):
    page = stats(listener, day=date(2026, 11, 20))
    assert [bar['state'] for bar in page.timeline] == ['before']*16 + ['']*14
    assert [bar['state'] for bar in stats(listener, 'week').timeline] == ['', ''] + ['future']*5


def test_a_play_belongs_to_the_day_and_hour_it_started_in(listener):
    song = listener.song('Song', 'A')
    listener.listen(song, at(3, 23, 59), 120)       # until 00:01 on Friday
    page = stats(listener, 'week', day=date(2026, 12, 3))
    assert [bar['ms'] for bar in page.timeline] == [0, 0, 0, 120000, 0, 0, 0]
    assert page.hours[3][23] == 120000


def test_the_hour_that_comes_twice_when_the_clocks_go_back(listener):
    listener.began(date(2026, 10, 1))
    song = listener.song('Song', 'A')
    for offset in (-240, -300):
        listener.listen(song, at(1, 1, 30, month=11), 60, offset=offset)
    page = stats(listener, day=date(2026, 11, 1))
    assert page.timeline[0]['ms'] == page.hours[6][1] == page.totals['listened_ms'] == 120000


def test_listening_in_another_time_zone_keeps_the_time_it_had_there(listener):
    song = listener.song('Song', 'A')
    listener.listen(song, at(5, 0, 30), 60, offset=840)     # Kiritimati, where it is still Friday in London
    listener.listen(song, at(5, 23, 30), 60, offset=-660)   # Midway, where it is Sunday in London already
    page = stats(listener)
    assert page.timeline[4]['ms'] == page.totals['listened_ms'] == 120000
    assert page.hours[5][0] == page.hours[5][23] == 60000


def test_history_that_began_a_day_earlier_somewhere_else_is_not_cut_off(listener):
    song = listener.song('Song', 'A')
    listener.listen(song, at(16, 23, month=11), 60, offset=-660)
    assert stats(listener, 'all').first == date(2026, 11, 16)
    assert stats(listener, 'all').totals['listened_ms'] == 60000


def test_a_day_that_is_still_to_come_here_has_a_bar_if_it_was_heard(listener):
    """Flying west, tomorrow has been already."""
    song = listener.song('Song', 'A')
    tomorrow = TODAY + timedelta(days=1)
    listener.listen(song, at(tomorrow.day, 1), 60, offset=840)
    page = stats(listener)
    bar = page.timeline[tomorrow.day-1]
    assert bar['ms'] == page.totals['listened_ms'] == 60000 and bar['state'] == ''
    assert page.timeline[tomorrow.day]['state'] == 'future'


# ----------------------------------------------------------- the comparison


def test_the_change_is_against_as_many_days(listener):
    listener.began(date(2026, 10, 30))
    song = listener.song('Song', 'A')
    listener.listen(song, at(2), 100)
    listener.listen(song, at(22, month=11), 30)
    listener.listen(song, at(23, month=11), 170)    # too late in the month to compare with
    assert stats(listener).change == dict(first=date(2026, 11, 1), last=date(2026, 11, 22), ms=70000)
    # Looking at one day of it says nothing about the month.
    assert stats(listener, focus=date(2026, 12, 2)).change is None


def test_a_month_longer_than_the_one_before_reaches_further_back(listener):
    listener.began(date(2025, 12, 1))
    page = stats(listener, day=date(2026, 3, 5))
    assert (page.change['first'], page.change['last']) == (date(2026, 1, 29), date(2026, 2, 28))


@pytest.mark.parametrize('kind, day', [('month', None), ('all', None), ('year', None), ('week', (2026, 11, 24))])
def test_there_is_no_change_without_complete_history_for_both(listener, kind, day):
    assert stats(listener, kind, day=day and date(*day)).change is None


# ------------------------------------------------------------ one bar of it


def test_a_bar_narrows_everything_but_the_bars(listener):
    one, two = listener.song('One', 'A'), listener.song('Two', 'B', released=19990101)
    listener.listen(one, at(3, 9), 60)
    listener.listen(two, at(4, 22), 90)
    page = stats(listener, focus=date(2026, 12, 4))
    assert page.focus == 3
    assert [bar['ms'] for bar in page.timeline[2:4]] == [60000, 90000]
    assert page.totals['listened_ms'] == page.hours[4][22] == 90000 and page.totals['days'] == 1
    assert [song.name for song in page.songs] == ['Two']
    assert [years.name for years in page.years] == ['1999']


def test_a_month_of_a_year_narrows_it_to_that_month(listener):
    song = listener.song('Song', 'A')
    listener.listen(song, at(20, month=11), 60)
    listener.listen(song, at(3), 90)
    page = stats(listener, 'year', focus=date(2026, 11, 1))
    assert page.focus == 10 and page.totals['listened_ms'] == 60000
    assert page.totals['days'] == 14    # there is history for these


def test_a_bar_that_is_not_there_narrows_nothing(listener):
    listener.listen(listener.song('Song', 'A'), at(3))
    page = stats(listener, focus=date(2026, 11, 20))
    assert page.focus == -1 and page.totals['plays'] == 1


# ------------------------------------------------------------- most played


def test_artists_are_ranked_by_the_first_one_credited(listener):
    listener.listen(listener.song('Together', 'Zoe', 'Adam'), at(3), 100)
    listener.listen(listener.song('Alone', 'Adam'), at(3), 60)
    artists = stats(listener).artists
    assert named(artists) == [('Zoe', 100, 1), ('Adam', 60, 1)]
    assert artists[0].id == int(listener.artists['Zoe'].id)


def test_songs_are_ranked_by_time_or_by_plays(listener):
    long, often = listener.song('Long', 'A', 'B'), listener.song('Often', 'A')
    listener.listen(long, at(3), 170)
    listener.listen(often, at(3), 40)
    listener.listen(often, at(4), 40)
    listener.listen(listener.song('Sampled', 'A'), at(4), 10)
    songs = stats(listener).songs
    assert named(ranked(songs, 'time')) == [('Long', 170, 1), ('Often', 80, 2), ('Sampled', 10, 0)]
    # One that was never played to where it counts has no place among the most played.
    assert named(ranked(songs, 'plays')) == [('Often', 80, 2), ('Long', 170, 1)]
    assert ranked(songs, 'time')[0].subtitle == 'A, B'


def test_albums_need_three_songs(listener):
    album = [listener.song(f'Track {n}', 'A', album='Whole') for n in range(3)]
    listener.listen(album[0], at(3), 60)
    listener.listen(album[1], at(3), 50)
    listener.listen(listener.song('Single', 'A', album='Single'), at(3), 170)
    page = stats(listener)
    assert named(page.albums) == [('Whole', 110, 2)]
    assert [song.id for song in page.albums[0].songs] == album[:2]


def test_deleted_songs_stay_in_the_figures(listener):
    kept, gone, lost = listener.song('Kept', 'A'), listener.song('Gone', 'A'), listener.song('Lost', 'B')
    listener.listen(kept, at(3), 60)
    listener.listen(gone, at(3), 100)
    listener.listen(lost, at(3), 50)
    listener.delete(gone)
    listener.delete(lost)
    listener.session.delete(listener.artists['B'])
    listener.session.commit()
    page = stats(listener)
    assert [(song.name, song.subtitle, song.id) for song in page.songs] == [
        ('Gone', 'A', None), ('Kept', 'A', kept), ('Lost', 'B', None)]
    assert named(page.artists) == [('A', 160, 2), ('B', 50, 1)]
    assert page.artists[1].id is None
    assert page.undated_ms == 150000


# ------------------------------------------------- when, how old, what kind


def test_songs_of_an_hour(listener):
    morning, evening = listener.song('Morning', 'A'), listener.song('Evening', 'B')
    listener.listen(morning, at(1, 9, 5), 60)           # a Tuesday
    listener.listen(morning, at(8, 9, 50), 60)
    listener.listen(evening, at(8, 21), 60)
    listener.listen(evening, at(9, 9), 60)              # a Wednesday
    found = songs_at(listener.paths, date(2026, 12, 1), date(2026, 12, 31), 1, 9)
    assert named(found) == [('Morning', 120, 2)]
    assert songs_at(listener.paths, date(2026, 12, 2), date(2026, 12, 2), 1, 9) == []


def released(listener, *years):
    for number, (year, seconds) in enumerate(years):
        listener.listen(listener.song(f'{year} {number}', 'A', released=year and year*10000), at(3), seconds)
    return stats(listener)


def test_release_years(listener):
    page = released(listener, (2019, 60), (2021, 30), (2021, 40), (None, 20))
    assert [(y.name, y.listened_ms) for y in page.years] == [('2019', 60000), ('2020', 0), ('2021', 70000)]
    assert page.undated_ms == 20000
    assert [song.name for song in page.years[2].songs] == ['2021 2', '2021 1']


def test_a_few_much_older_songs_share_a_bar(listener):
    page = released(listener, (1969, 10), (2002, 100), (2025, 100))
    assert len(page.years) == 24
    assert (page.years[0].name, page.years[0].listened_ms) == ('2002 and earlier', 110000)


def test_music_from_all_over_is_shown_by_decade(listener):
    page = released(listener, (1969, 100), (1985, 100), (2025, 100))
    assert [(y.name, y.listened_ms) for y in page.years] == [
        ('1960s', 100000), ('1970s', 0), ('1980s', 100000), ('1990s', 0), ('2000s', 0), ('2010s', 0), ('2020s', 100000)]


def test_genres_wait_until_most_of_the_time_has_one(listener):
    listener.listen(listener.song('Tagged', 'A', genres=['House', 'Techno']), at(3), 60)
    listener.listen(listener.song('Untagged', 'A'), at(3), 50)
    assert stats(listener).genres == []
    listener.listen(listener.song('Also tagged', 'A', genres=['House']), at(3), 40)
    assert named(stats(listener).genres) == [('House', 100, 2), ('Techno', 60, 1)]


# ------------------------------------------------------ what is not played


def test_library_explored_is_for_as_long_as_there_is_history(listener):
    played, sampled, fresh, broken = (listener.song(name, 'A') for name in ('Played', 'Sampled', 'Fresh', 'Broken'))
    listener.listen(played, at(20, month=11))
    listener.listen(sampled, at(3), 5)
    listener.listen(listener.song('Gone', 'A'), at(3))
    listener.delete(5)
    with listener.store.conn:
        listener.store.conn.execute('INSERT INTO playback_failures VALUES(?,1)', (broken,))
    page = stats(listener)
    assert (page.explored['played'], page.explored['total'], page.explored['since']) == (1, 4, SINCE)
    assert Counter(page.explored['unplayed']) == Counter([sampled, fresh])


def test_older_detail_that_was_cleared_is_said_to_be_missing(listener):
    old, new = listener.song('Old', 'A'), listener.song('New', 'A')
    listener.listen(old, at(20, month=11))
    listener.listen(new, at(20))
    assert stats(listener).cleared_before is None
    cutoff = datetime(2026, 12, 10, 12).astimezone()
    with listener.store.conn:
        listener.store.prune(int(cutoff.timestamp()*1000))
    page = stats(listener, 'all')
    assert page.cleared_before == page.first == date(2026, 12, 10)
    assert page.totals['plays'] == 1
    assert page.explored['played'] == 2 and page.explored['since'] == SINCE
    # A song first played before that is not new.
    listener.listen(old, at(21))
    assert stats(listener).totals['first_plays'] == 1
    assert not stats(listener).earlier


# ------------------------------------------------------------- without any


def test_no_history_yet(listener):
    listener.song('Song', 'A')
    listener.began(TODAY)
    page = stats(listener)
    assert page.reason == '' and not page.earlier and not page.later
    assert page.totals['listened_ms'] == page.totals['plays'] == 0
    assert page.songs == page.artists == page.albums == page.years == []
    assert page.explored['played'] == 0 and page.explored['total'] == 1
    assert [bar['state'] for bar in page.timeline[20:23]] == ['before', '', 'future']


def test_history_that_cannot_be_read_says_why(listener):
    missing = ActivityPaths(listener.paths.activity.with_name('missing.db'), listener.paths.library)
    page = build_stats(missing, 'month', today=TODAY)
    assert 'unavailable' in page.reason
    assert page.songs == [] and page.timeline == []


def test_nothing_is_written(listener):
    listener.listen(listener.song('Song', 'A'), at(3))
    before = [path.read_bytes() for path in (listener.paths.activity, listener.paths.library)]
    stats(listener)
    songs_at(listener.paths, date(2026, 12, 1), date(2026, 12, 31), 1, 9)
    assert [path.read_bytes() for path in (listener.paths.activity, listener.paths.library)] == before


def test_a_month_does_not_read_the_whole_history(large_history, monkeypatch):  # noqa: F811
    from contextlib import contextmanager
    from app.activity import stats as module
    original, plans = module.open_reader, []

    @contextmanager
    def traced(paths, cancel=None):
        with original(paths, cancel) as (conn, reason):
            queries = []
            conn.set_trace_callback(queries.append)
            yield conn, reason
            conn.set_trace_callback(None)
            for query in queries:
                if 'history.plays' in query:
                    plans.extend(r[3] for r in conn.execute('EXPLAIN QUERY PLAN ' + query))
    monkeypatch.setattr(module, 'open_reader', traced)
    assert build_stats(large_history, 'month', today=date(2026, 11, 17)).totals['plays']
    songs_at(large_history, date(2026, 11, 1), date(2026, 11, 17), 1, 12)
    assert plans
    assert not [p for p in plans if p.startswith(('SCAN p', 'SCAN history.plays'))], plans


@pytest.mark.speed
def test_fourteen_years_of_plays(large_history):  # noqa: F811
    from tests.speed import SLOWER_MACHINE
    for kind, limit in (('month', .5), ('all', 3)):
        began = clock.perf_counter()
        build_stats(large_history, kind, today=date(2026, 11, 17))
        elapsed = clock.perf_counter() - began
        assert elapsed < limit * SLOWER_MACHINE, f'{kind} took {elapsed:.3f}s'


def test_a_build_can_be_stopped(listener):
    with pytest.raises(sqlite3.OperationalError):
        for n in range(200):
            listener.song(f'Song {n}', 'A')
        build_stats(listener.paths, 'month', today=TODAY, cancel=lambda: True)


# ------------------------------------------------------------ what came of suggestions


def suggest(listener, day, surface, songs, seen=(), kind='track'):
    with listener.store.conn:
        listener.store.add_suggestions([dict(local_day=int(day.strftime('%Y%m%d')), surface=surface, reason='',
                                             item=dict(kind=kind, library_id=song)) for song in songs], at=1)
        for song in seen:
            assert listener.store.mark_seen(int(day.strftime('%Y%m%d')), surface, kind, song, 2)


def from_home(listener, track, when, surface, album=None, **kwargs):
    listener.listen(track, when, context='album' if album else None, **kwargs)
    with listener.store.conn:
        listener.store.conn.execute('UPDATE plays SET surface=?,context_id=? WHERE play_key=?', (
            surface, listener.store.resolve_item('album', album, 'Album') if album else None, str(listener.serial)))


def suggestions(listener, **kwargs):
    page = build_stats(listener.paths, kwargs.pop('kind', 'week'), today=TODAY, **kwargs)
    return {one['key']: (one['seen'], one['played'], one['finished']) for one in page.suggestions}


def test_a_suggestion_counts_as_played_if_it_was_played_from_there_that_day(listener):
    songs = [listener.song(f'Song {n}', 'Artist') for n in range(8)]
    monday, yesterday = TODAY - timedelta(days=1), TODAY - timedelta(days=1)
    suggest(listener, TODAY, 'picks', songs[:6], seen=songs[:4])
    from_home(listener, songs[0], at(TODAY.day, 9), 'picks', seconds=180)               # finished
    from_home(listener, songs[1], at(TODAY.day, 10), 'picks', seconds=60, end='next')   # played
    from_home(listener, songs[1], at(TODAY.day, 10, 30), 'picks', seconds=60, end='next')
    from_home(listener, songs[2], at(TODAY.day, 11), 'picks', seconds=3, end='next')    # not for long enough
    listener.listen(songs[3], at(TODAY.day, 12), seconds=180)                           # not from there
    from_home(listener, songs[3], at(TODAY.day, 13), 'overlooked', seconds=180)
    from_home(listener, songs[4], at(TODAY.day, 14), 'picks', seconds=180)              # seen, if only for a moment
    assert suggestions(listener) == {'picks': (5, 3, 2)}
    # On another day it is another suggestion.
    suggest(listener, yesterday, 'picks', songs[:2], seen=songs[:2])
    suggest(listener, yesterday, 'overlooked', songs[6:], seen=songs[6:])
    assert suggestions(listener) == {'picks': (7, 3, 2), 'overlooked': (2, 0, 0)}
    assert suggestions(listener, focus=monday) == {'picks': (2, 0, 0), 'overlooked': (2, 0, 0)}
    assert suggestions(listener, day=TODAY - timedelta(days=7)) == {}


def test_an_album_is_played_when_one_of_its_songs_is_as_part_of_it(listener):
    songs = [listener.song(f'Song {n}', 'Artist', album='Album') for n in range(4)]
    suggest(listener, TODAY, 'album_today', [1], seen=[1], kind='album')
    from_home(listener, songs[0], at(TODAY.day, 9), 'album_today', seconds=180, album=2)
    assert suggestions(listener) == {'album_today': (1, 0, None)}
    for song in songs:
        from_home(listener, song, at(TODAY.day, 10, song), 'album_today', seconds=180, album=1)
    assert suggestions(listener) == {'album_today': (1, 1, None)}


def test_days_from_before_it_was_known_what_was_seen_are_left_out(listener):
    songs = [listener.song(f'Song {n}', 'Artist') for n in range(4)]
    suggest(listener, TODAY - timedelta(days=3), 'overlooked', songs)
    from_home(listener, songs[0], at(TODAY.day - 3, 9), 'overlooked', seconds=180)
    assert suggestions(listener, kind='all') == {}
    suggest(listener, TODAY, 'overlooked', songs, seen=songs[1:2])
    assert suggestions(listener, kind='all') == {'overlooked': (1, 0, 0)}, 'or all that is known of would be a success'
