"""Rules exercised against the real library and activity schemas."""
from datetime import date, datetime, time, timedelta
import sqlite3
import pytest
from app.activity.home import ActivityPaths, build_home, open_reader, play_buckets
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
    assert [s['key'] for s in snapshot.sections] == ['recently_added', 'from_playlists']
    assert len(snapshot.tracks['recently_added']) == 20
    assert snapshot.stats['plays'] == snapshot.stats['week_ms'] == 0
    missing = ActivityPaths(fixture['paths'].activity.with_name('missing.db'), fixture['paths'].library)
    fallback = build_home(missing, TODAY)
    assert list(fallback.tracks) == ['recently_added']
    assert 'from_playlists' not in fallback.tracks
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
    assert build_home(f['paths'], TODAY, seed=99) == snapshot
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


def test_week_stats_include_partials_and_deleted_listening(home_library):
    f = home_library
    record(f, f['ids'][0], listened=5000)  # Tuesday
    record(f, f['ids'][1], days_ago=1)  # Monday
    record(f, f['ids'][2], days_ago=2)  # Sunday, previous week
    snapshot = build_home(f['paths'], TODAY)
    assert snapshot.stats == dict(today_ms=5000, week_ms=45000, plays=1, distinct_tracks=1, top_artist='Artist', open_ms=0, foreground_ms=0, launches=0)


def test_top_artist_is_the_first_one_credited_as_in_the_weekly_recap(home_library):
    f = home_library
    names = {}
    for name in ('First', 'Guest', 'Other'):
        names[name] = Artist(name=name)
        f['session'].add(names[name])
    for identifier, credited in zip(f['ids'], (('First', 'Guest'), ('Other', 'Guest'), ('First',))):
        f['session'].get(Track, identifier).artists = [names[name] for name in credited]
    f['session'].commit()
    record(f, f['ids'][0])
    record(f, f['ids'][1])
    record(f, f['ids'][2], listened=5000)
    # Guest is on 80 seconds of it, and First on 45. Only First's was theirs.
    assert build_home(f['paths'], TODAY).stats['top_artist'] == 'First'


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
    """The paths of a library of 60,000 tracks with 300,000 plays."""
    library = tmp_path / 'large-tracks.db'
    manager = DatabaseManager.from_path(library)
    with sqlite3.connect(library) as conn:
        conn.executemany('INSERT INTO tracks(id,title,duration_seconds,created_at) VALUES(?,?,180,20261117)',
                         ((i, f'Track {i}') for i in range(1, 60001)))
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
    assert [s['key'] for s in snapshot.sections] == ['recently_added']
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
