"""Rules exercised against the real library and activity schemas."""
from datetime import date, datetime, time, timedelta
import sqlite3
import pytest
from app.activity.home import ActivityPaths, build_home, open_reader, play_buckets
from app.activity.stats import build_stats
from app.activity.store import ActivityStore
from app.database.connection import DatabaseManager
from app.models.track import Artist, Track
from app.models.playlist import Playlist, PlaylistTrack
from conftest import make_track

TODAY = date(2026, 11, 17)


@pytest.fixture
def home_library(tmp_path):
    library_path = tmp_path / 'tracks.db'
    manager = DatabaseManager.from_path(library_path)
    session = manager.create_session()
    artist = Artist(name='Artist')
    session.add(artist)
    session.flush()
    tracks = []
    for n in range(60):
        track = make_track(session, title=f'Track {n}', duration_seconds=180,
                           created_at=int(TODAY.strftime('%Y%m%d')), artists=[artist])
        session.add(track)
        tracks.append(track)
    session.commit()
    ids = [int(t.id) for t in tracks]
    playlist = Playlist(name='Playlist')
    session.add(playlist)
    session.flush()
    for pos, identifier in enumerate(ids[:4]):
        session.add(PlaylistTrack(playlist_id=playlist.id, track_id=identifier, position=pos))
    session.commit()
    store = ActivityStore(tmp_path / 'activity.db')
    paths = ActivityPaths(tmp_path / 'activity.db', library_path)
    fixture = dict(paths=paths, store=store, ids=ids, session=session, playlist_id=int(playlist.id))
    yield fixture
    store.conn.close()
    session.close()
    manager.engine.dispose()


def record(fixture, track, days_ago=0, listened=40000, intent='direct', context=None, serial=0,
           start_reason='selected'):
    store = fixture['store']
    day = TODAY - timedelta(days=days_ago)
    start = int(datetime.combine(day, time(12)).astimezone().timestamp()*1000) + serial*200000
    item = store.resolve_item('track', track, f'Track {track}', duration_s=180)
    ctx = store.resolve_item(*context) if context else None
    p = dict(play_key=f'{track}:{days_ago}:{serial}:{intent}', item_id=item,
             context_kind=context[0] if context else None, context_id=ctx,
             started_at=start, ended_at=start+listened, local_day=int(day.strftime('%Y%m%d')),
             utc_offset_min=0, listened_ms=listened, duration_ms=180000, furthest_ms=listened,
             start_reason=start_reason, end_reason='next', intent=intent, finalized=1)
    with store.conn:
        store.finalize_play(p)
    return item


def test_cold_start_and_unavailable_history_keep_library_useful(home_library):
    fixture = home_library
    snapshot = build_home(fixture['paths'], TODAY)
    assert snapshot.filled == ['continue_listening', 'recently_added', 'from_playlists', 'library_explored']
    assert len(snapshot.tracks['recently_added']) == 20
    missing = ActivityPaths(fixture['paths'].activity.with_name('missing.db'), fixture['paths'].library)
    fallback = build_home(missing, TODAY)
    assert list(fallback.tracks) == ['recently_added']
    assert fallback.filled == ['continue_listening', 'recently_added']
    assert fallback.status['reason']


def test_recent_minimum_window_live_items_and_partial_exclusion(home_library):
    f = home_library
    ids = f['ids']
    record(f, ids[0], days_ago=61)
    record(f, ids[1], listened=5000)
    for identifier in ids[2:4]:
        record(f, identifier)
    assert 'recently_played' not in build_home(f['paths'], TODAY).tracks
    record(f, ids[4])
    snapshot = build_home(f['paths'], TODAY)
    assert set(snapshot.tracks['recently_played']) == set(ids[2:5])
    # Even a missed deletion is filtered by the live library join.
    f['session'].delete(f['session'].get(Track, ids[4]))
    f['session'].commit()
    assert 'recently_played' not in build_home(f['paths'], TODAY).tracks


def test_rotation_gates_score_and_cross_shelf_deduplication(home_library):
    f = home_library
    ids = f['ids']
    for identifier in ids[:6]:
        for day in (2, 3, 4):
            record(f, identifier, days_ago=day, intent='context' if identifier == ids[0] else 'direct')
    # Fill the recent shelf with a separate, more recent set.
    for identifier in ids[6:26]:
        record(f, identifier, serial=identifier)
    snapshot = build_home(f['paths'], TODAY, seed=99)
    assert snapshot.tracks['on_rotation'][-1] == ids[0]  # passive plays weigh half
    flattened = [i for ids_ in snapshot.tracks.values() for i in ids_]
    assert len(flattened) == len(set(flattened))
    assert build_home(f['paths'], TODAY, seed=99).tracks == snapshot.tracks
    # Two recent passive skips suppress one candidate; direct skips do not.
    record(f, ids[1], listened=5000, intent='context', serial=20)
    record(f, ids[1], listened=5000, intent='context', serial=21)
    record(f, ids[2], listened=5000, intent='direct', serial=20)
    record(f, ids[2], listened=5000, intent='direct', serial=21)
    rotation = build_home(f['paths'], TODAY).tracks['on_rotation']
    assert ids[1] not in rotation and ids[2] in rotation
    record(f, ids[1], serial=22)
    # A later counted play cancels suppression (it is now on the recent shelf).
    assert ids[1] in build_home(f['paths'], TODAY).tracks['recently_played']


def test_skipping_songs_that_followed_a_picked_one_suppresses_them(home_library):
    """Twenty selected songs are all direct, but only the first was picked."""
    f = home_library
    picked, followed, *others = f['ids'][:7]
    for identifier in (picked, followed, *others):
        for day in (2, 3, 4):
            record(f, identifier, days_ago=day)
    for identifier in f['ids'][10:30]:
        record(f, identifier, serial=identifier)
    for serial in (20, 21):
        record(f, picked, listened=5000, serial=serial)
        record(f, followed, listened=5000, serial=serial, start_reason='next')
    rotation = build_home(f['paths'], TODAY).tracks['on_rotation']
    assert picked in rotation and followed not in rotation


def test_single_day_loop_does_not_qualify_for_rotation(home_library):
    f = home_library
    for identifier in f['ids'][:30]:
        for serial in range(3):
            record(f, identifier, serial=serial)
    assert 'on_rotation' not in build_home(f['paths'], TODAY).tracks


def test_context_cards_require_three_tracks_and_live_collection(home_library):
    f = home_library
    record(f, f['ids'][0], context=('playlist', f['playlist_id']))
    snapshot = build_home(f['paths'], TODAY)
    card = snapshot.cards['jump_back_in'][0]
    assert card['title'] == 'Playlist'
    assert card['id'] == f['playlist_id']
    f['session'].query(PlaylistTrack).filter(PlaylistTrack.playlist_id == f['playlist_id']).delete()
    f['session'].commit()
    assert not build_home(f['paths'], TODAY).cards


def tracking(f, days):
    stamp = int(datetime.combine(TODAY-timedelta(days=days), time.min).astimezone().timestamp()*1000)
    with f['store'].conn:
        f['store'].conn.execute("UPDATE meta SET value=? WHERE key='tracking_since'", (str(stamp),))


# ------------------------------------------------------- one widget at a time


def test_only_the_widgets_on_home_are_built_and_from_the_top(home_library):
    f = home_library
    for identifier in f['ids'][:6]:
        record(f, identifier)
    shelves = ['recently_added', 'recently_played', 'last_7_days']
    snapshot = build_home(f['paths'], TODAY, widgets=shelves)
    assert snapshot.filled == shelves and list(snapshot.tracks) == shelves[:2]
    assert not snapshot.cards and not snapshot.recap and not snapshot.artists and not snapshot.hours and not snapshot.explored
    assert build_home(f['paths'], TODAY, widgets=[]).filled == []
    assert build_home(f['paths'], TODAY, widgets=['concerts_nearby', 'recently_added']).filled == ['recently_added']


def test_a_song_is_on_the_upper_of_two_shelves(home_library):
    f = home_library
    for identifier in f['ids'][:6]:
        record(f, identifier)
    for above, below in (('recently_played', 'recently_added'), ('recently_added', 'recently_played')):
        shown = build_home(f['paths'], TODAY, widgets=[above, below]).tracks
        assert not set(shown[above]) & set(shown.get(below, ()))
        assert len(shown[above]) == (6 if above == 'recently_played' else 20)


def test_the_last_seven_days_match_statistics(home_library):
    f = home_library
    tracking(f, 40)
    for n, (days_ago, listened) in enumerate(((0, 5000), (0, 40000), (1, 60000), (6, 90000), (7, 100000), (13, 20000), (14, 70000))):
        record(f, f['ids'][n], days_ago=days_ago, listened=listened)
    f['session'].delete(f['session'].get(Track, f['ids'][2]))     # its time was still spent
    f['session'].commit()
    week = build_home(f['paths'], TODAY, widgets=['last_7_days']).week
    assert [(day['day'], day['ms']) for day in week['days']] == [
        (TODAY-timedelta(days=n), ms) for n, ms in ((6, 90000), (5, 0), (4, 0), (3, 0), (2, 0), (1, 60000), (0, 45000))]
    assert week['listened_ms'] == 195000 and week['before_ms'] == 120000
    page = build_stats(f['paths'], 'all', today=TODAY)
    assert page.unit == 'day'
    bars = {bar['first']: bar['ms'] for bar in page.timeline}
    assert all(bars[day['day']] == day['ms'] for day in week['days'])


def test_the_last_seven_days_are_compared_only_with_seven_whole_ones(home_library):
    f = home_library
    tracking(f, 13)
    record(f, f['ids'][0])
    assert build_home(f['paths'], TODAY, widgets=['last_7_days']).week['before_ms'] == 0
    tracking(f, 12)
    assert build_home(f['paths'], TODAY, widgets=['last_7_days']).week['before_ms'] is None
    tracking(f, 3)
    days = build_home(f['paths'], TODAY, widgets=['last_7_days']).week['days']
    assert [day['state'] for day in days] == ['before']*3 + ['']*4


def test_the_chart_stays_after_a_week_without_music(home_library):
    f = home_library
    assert build_home(f['paths'], TODAY, widgets=['last_7_days']).filled == [], 'nobody has listened yet'
    record(f, f['ids'][0], days_ago=9)
    snapshot = build_home(f['paths'], TODAY, widgets=['last_7_days'])
    assert snapshot.filled == ['last_7_days'] and snapshot.week['listened_ms'] == 0


def test_four_weeks_of_artists_and_hours(home_library):
    f = home_library
    names = {}
    for name in ('First', 'Other', 'Guest'):
        names[name] = Artist(name=name)
        f['session'].add(names[name])
    for identifier, credited in zip(f['ids'], (('First', 'Guest'), ('Other', 'Guest'), ('First',), ('Other',))):
        f['session'].get(Track, identifier).artists = [names[name] for name in credited]
    f['session'].commit()
    record(f, f['ids'][0])
    record(f, f['ids'][1])
    record(f, f['ids'][2], days_ago=27, listened=5000)
    record(f, f['ids'][3], days_ago=28, listened=90000)
    snapshot = build_home(f['paths'], TODAY, widgets=['top_artists', 'when_you_listen'])
    # Guest is on 80 seconds of it, and First on 45. Only First's was theirs.
    assert [(a.name, a.listened_ms) for a in snapshot.artists] == [('First', 45000), ('Other', 40000)]
    assert snapshot.artists[0].id == names['First'].id
    assert sum(map(sum, snapshot.hours)) == 85000
    weekdays = {TODAY.weekday(), (TODAY-timedelta(days=27)).weekday()}
    assert {day for day in range(7) if any(snapshot.hours[day])} == weekdays


def test_library_explored_and_everything_there_is_to_play(home_library):
    f = home_library
    record(f, f['ids'][0])
    record(f, f['ids'][1], listened=5000)
    with f['store'].conn:
        f['store'].conn.execute('INSERT INTO playback_failures VALUES(?,1)', (f['ids'][2],))
    snapshot = build_home(f['paths'], TODAY, widgets=['library_explored', 'continue_listening'])
    assert (snapshot.explored['played'], snapshot.explored['total']) == (1, 60)
    assert len(snapshot.explored['unplayed']) == 50 and not {f['ids'][0], f['ids'][2]} & set(snapshot.explored['unplayed'])
    assert snapshot.library == [i for i in f['ids'] if i != f['ids'][2]]


def test_an_empty_library_fills_nothing(tmp_path):
    manager = DatabaseManager.from_path(tmp_path / 'tracks.db')
    manager.create_session().close()
    store = ActivityStore(tmp_path / 'activity.db')
    assert build_home(ActivityPaths(tmp_path / 'activity.db', tmp_path / 'tracks.db'), TODAY).filled == []
    store.conn.close()
    manager.engine.dispose()


def test_an_album_is_on_one_of_two_rows_of_cards(home_library):
    from app.models.track import Album
    f = home_library
    album = Album(name='Album')
    f['session'].add(album)
    f['session'].flush()
    for identifier in f['ids'][:4]:
        f['session'].get(Track, identifier).albums.append(album)
    f['session'].commit()
    for identifier in f['ids'][:4]:
        record(f, identifier, context=('album', int(album.id)))
    for above, below in (('jump_back_in', 'albums_on_rotation'), ('albums_on_rotation', 'jump_back_in')):
        cards = build_home(f['paths'], TODAY, widgets=[above, below]).cards
        assert [card['id'] for card in cards[above]] == [album.id] and below not in cards


def test_buckets_exclude_tombstones_and_missing_library_rows(home_library):
    f = home_library
    for n, count in enumerate((1, 2, 3, 9, 10)):
        for serial in range(count):
            record(f, f['ids'][n], serial=serial)
    with open_reader(f['paths']) as (conn, _):
        assert play_buckets(conn) == dict(zip(f['ids'][:5], (-1, -1, -2, -2, -3)))
    with f['store'].conn:
        f['store'].tombstone('track', f['ids'][4])
    with open_reader(f['paths']) as (conn, _):
        assert f['ids'][4] not in play_buckets(conn)
        with pytest.raises(sqlite3.OperationalError):
            conn.execute('DELETE FROM history.plays')


@pytest.fixture
def large_history(tmp_path):
    """The paths of a library of 60,000 tracks by 3,600 artists with 300,000 plays."""
    library = tmp_path / 'large-tracks.db'
    manager = DatabaseManager.from_path(library)
    with sqlite3.connect(library) as conn:
        conn.executemany('INSERT INTO tracks(id,title,duration_seconds,created_at) VALUES(?,?,180,20261117)',
                         ((i, f'Track {i}') for i in range(1, 60001)))
        conn.executemany('INSERT INTO artists(id,name) VALUES(?,?)', ((i, f'Artist {i}') for i in range(3600)))
        # Going by the days below, 60 of each 1,000 tracks were played in the last 60 days. Each
        # artist has one of them, so all of them are among the ones played lately.
        conn.executemany('INSERT INTO track_artists(track_id,artist_id,position) VALUES(?,?,0)',
                         ((i+1, i//1000*60 + i % 1000 % 60) for i in range(60000)))
    paths = ActivityPaths(tmp_path / 'large-activity.db', library)
    store = ActivityStore(paths.activity)
    with store.conn:
        store.conn.executemany("INSERT INTO items(kind,library_id) VALUES('track',?)", ((i,) for i in range(1, 60001)))
        store.conn.execute('INSERT INTO item_stats(item_id,play_count) SELECT item_id,5 FROM items')
        start = int(datetime.combine(TODAY, time(12)).astimezone().timestamp()*1000)
        days = [int((TODAY-timedelta(days=n)).strftime('%Y%m%d')) for n in range(1000)]
        store.conn.executemany('''INSERT INTO plays(play_key,item_id,started_at,ended_at,local_day,utc_offset_min,
            listened_ms,duration_ms,furthest_ms,start_reason,end_reason,intent,outcome,counted,completed,skipped,finalized)
            VALUES(?,?,?,?,?,0,40000,180000,40000,'auto','finished','context','play',1,0,0,1)''',
            ((str(n), n % 60000 + 1, start-(n % 1000)*86400000, start-(n % 1000)*86400000+40000, days[n % 1000])
             for n in range(300000)))
    yield paths
    store.conn.close()
    manager.engine.dispose()


def test_large_history_uses_time_indexes(large_history, monkeypatch):
    from contextlib import contextmanager
    from app.activity import home
    original = home.open_reader
    plans = []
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
    monkeypatch.setattr(home, 'open_reader', traced)
    snapshot = build_home(large_history, TODAY)
    assert len(snapshot.buckets) == 60000
    assert plans
    assert not any(p.startswith('SCAN p') or p.startswith('SCAN history.plays') for p in plans), plans


@pytest.mark.speed
def test_large_history_stays_bounded(large_history):
    import time as clock
    from tests.speed import SLOWER_MACHINE
    began = clock.perf_counter()
    build_home(large_history, TODAY)
    elapsed = clock.perf_counter() - began
    assert elapsed < 1.0 * SLOWER_MACHINE, f'Home build took {elapsed:.3f}s'


def test_recently_added_uses_search_utc_date_at_local_evening(home_library, monkeypatch):
    from datetime import timezone
    from app.activity import home
    from app.repositories import track_filters
    from app.repositories.track_repository import TrackRepository
    from app.search.search_query import parse_clause
    class LocalDate(date):
        @classmethod
        def today(cls):
            return date(2026, 11, 17)
    class Clock(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 11, 18, 1, tzinfo=timezone.utc)
    monkeypatch.setattr(home, 'date', LocalDate)
    monkeypatch.setattr(home, 'datetime', Clock)
    monkeypatch.setattr(track_filters, '_today', lambda: date(2026, 11, 18))
    f = home_library
    with sqlite3.connect(f['paths'].library) as conn:
        conn.execute('UPDATE tracks SET created_at=0')
        conn.execute('UPDATE tracks SET created_at=20261018 WHERE id=?', (f['ids'][0],))
        conn.execute('UPDATE tracks SET created_at=20261019 WHERE id=?', (f['ids'][1],))
    expected = TrackRepository(f['session']).query_ids([parse_clause({'field': 'stashedDate', 'op': 'last', 'value': '30d'})])
    assert build_home(f['paths']).tracks['recently_added'] == expected == [f['ids'][1]]


@pytest.mark.parametrize('kind', ['corrupt', 'newer', 'malformed', 'missing_failures'])
def test_unreadable_history_falls_back_without_modifying_the_file(home_library, kind):
    f = home_library
    path = f['paths'].activity.with_name(kind + '.db')
    if kind == 'corrupt':
        path.write_bytes(b'not a sqlite database')
    elif kind == 'missing_failures':
        store = ActivityStore(path)
        with store.conn:
            store.conn.execute('DROP TABLE playback_failures')
        store.conn.close()
    else:
        from app.activity.schema import SCHEMA_VERSION
        with sqlite3.connect(path) as conn:
            conn.execute('PRAGMA user_version=' + ('999' if kind == 'newer' else str(SCHEMA_VERSION)))
            conn.execute('CREATE TABLE meta(key TEXT,value TEXT)')
    before = path.read_bytes()
    snapshot = build_home(ActivityPaths(path, f['paths'].library), TODAY)
    assert snapshot.status['reason']
    assert snapshot.filled == ['continue_listening', 'recently_added']
    assert path.read_bytes() == before


def test_playback_failure_exclusion_and_later_counted_success(home_library):
    from test_activity_journal import event
    fixture = home_library
    identifier = fixture['ids'][-1]
    store = fixture['store']
    record(fixture, identifier)
    with store.conn:
        store.upsert_event(event('playback.failed', at=int(datetime.combine(TODAY, time(12)).astimezone().timestamp()*1000)+1, item=dict(kind='track', library_id=identifier)))
    def visible():
        return {i for ids in build_home(fixture['paths'], TODAY).tracks.values() for i in ids}
    assert identifier not in visible()
    record(fixture, identifier, serial=1, listened=2000)
    assert identifier not in visible(), 'a partial is insufficient to clear a failure'
    record(fixture, identifier, serial=2)
    assert identifier in visible()
