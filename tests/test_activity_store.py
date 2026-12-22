import random
import sqlite3
import pytest
from app.activity.store import ActivityStore
from app.activity.schema import open_database, ActivityStoreTooNew


@pytest.fixture
def store(tmp_path):
    store = ActivityStore(tmp_path / 'activity.db')
    yield store
    store.conn.close()


def play(store, key='one', listened=40000, finalized=1, start=100000, item=None):
    item = item or store.resolve_item('track', 1, 'Song', duration_s=180)
    return dict(play_key=key, item_id=item, context_kind=None, context_id=None,
                started_at=start, ended_at=start+listened, local_day=20261117,
                utc_offset_min=-300, listened_ms=listened, duration_ms=180000,
                furthest_ms=listened, start_reason='selected', end_reason='next',
                intent='direct', finalized=finalized)


def assert_totals(store):
    for table, key in [('item_stats', 'item_id'), ('daily_stats', 'local_day')]:
        actual = {r[0]: tuple(r[1:]) for r in store.conn.execute(f'SELECT {key},play_count,complete_count,skip_count,listened_ms FROM {table}') if any(r[1:])}
        expected = {r[0]: tuple(r[1:]) for r in store.conn.execute(f'SELECT {key},SUM(counted),SUM(completed),SUM(skipped),SUM(listened_ms) FROM plays WHERE finalized=1 GROUP BY {key}')}
        assert actual == expected


def test_checkpoints_recovery_duplicates(store):
    p = play(store, finalized=0)
    store.upsert_play(p)
    store.upsert_play(p)
    assert store.conn.execute('SELECT COUNT(*) FROM item_stats').fetchone()[0] == 0
    store.recover_open_plays()
    store.recover_open_plays()
    store.finalize_play(p)
    assert store.conn.execute('SELECT end_reason FROM plays').fetchone()[0] == 'interrupted'
    assert_totals(store)


def suggestion(track=1, surface='overlooked', day=20261117, reason='First reason'):
    return dict(local_day=day, surface=surface, reason=reason,
                item=dict(kind='track', library_id=track, title=f'Song {track}', subtitle='Artist', duration_s=180))


def suggested(store):
    return [tuple(r) for r in store.conn.execute("""SELECT local_day,surface,library_id,reason,made_at
        FROM suggestions JOIN items USING(item_id) ORDER BY local_day,surface,position""")]


def test_a_song_is_suggested_once_a_day_in_each_place(store):
    with store.conn:
        store.add_suggestions([suggestion(3), suggestion(1)], at=100)
        store.add_suggestions([suggestion(1, reason='Another reason'), suggestion(2)], at=200)
        store.add_suggestions([suggestion(1, surface='rediscover'), suggestion(1, day=20261118)], at=300)
    assert suggested(store) == [
        (20261117, 'overlooked', 3, 'First reason', 100),
        (20261117, 'overlooked', 1, 'First reason', 100),
        (20261117, 'overlooked', 2, 'First reason', 200),
        (20261117, 'rediscover', 1, 'First reason', 300),
        (20261118, 'overlooked', 1, 'First reason', 300)]


def test_clearing_and_pruning_take_suggestions_along(store):
    with store.conn:
        for track, at in ((1, 100), (2, 500), (3, 900)):
            store.add_suggestions([suggestion(track)], at=at)
    store.clear(900)
    assert [r[2] for r in suggested(store)] == [1, 2]
    with store.conn:
        store.prune(500)
    assert [r[2] for r in suggested(store)] == [2]
    store.clear()
    assert suggested(store) == []
    assert store.conn.execute('SELECT COUNT(*) FROM items').fetchone()[0] == 0


def seen(store):
    return [r[0] for r in store.conn.execute('SELECT seen_at FROM suggestions ORDER BY local_day,surface,position')]


def test_a_suggestion_is_seen_once_and_only_where_it_was(store):
    album = dict(suggestion(1, surface='album_today'), item=dict(kind='album', library_id=1, title='Album'))
    with store.conn:
        store.add_suggestions([suggestion(1), suggestion(1, surface='rediscover'), suggestion(1, day=20261118), album], at=100)
        assert store.mark_seen(20261117, 'overlooked', 'track', 1, at=500)
        assert not store.mark_seen(20261117, 'overlooked', 'track', 1, at=600)
        assert not store.mark_seen(20261117, 'overlooked', 'track', 2, at=600)      # never suggested
        assert store.mark_seen(20261117, 'album_today', 'album', 1, at=700)
    assert seen(store) == [700, 500, None, None]
    # Suggesting it again leaves that as it was.
    with store.conn:
        store.add_suggestions([suggestion(1)], at=900)
    assert seen(store) == [700, 500, None, None]


def test_clearing_a_period_forgets_what_was_seen_in_it(store):
    with store.conn:
        store.add_suggestions([suggestion(1), suggestion(2)], at=100)
        store.mark_seen(20261117, 'overlooked', 'track', 1, at=200)
        store.mark_seen(20261117, 'overlooked', 'track', 2, at=800)
    store.clear(700)
    assert seen(store) == [200, None]


def test_random_finalizations_clears_and_rebuilds(store):
    rng = random.Random(26)
    for n in range(200):
        p = play(store, key=str(n), start=n*200000, listened=rng.randrange(1000, 180001))
        store.upsert_play(dict(p, finalized=0))
        store.upsert_play(p)
        store.upsert_play(p)
        if n % 17 == 0:
            store.clear(n*200000-1000000)
        assert_totals(store)
    before = [tuple(r) for r in store.conn.execute('SELECT * FROM daily_stats')]
    store.rebuild_stats()
    assert [tuple(r) for r in store.conn.execute('SELECT * FROM daily_stats')] == before
    store.clear()
    assert store.conn.execute('SELECT COUNT(*) FROM items').fetchone()[0] == 0
    assert_totals(store)


def test_identity_and_pruning(store):
    old = store.resolve_item('track', 10, 'Old', duration_s=180)
    store.finalize_play(play(store, item=old))
    assert store.resolve_item('track', 10, 'Renamed', duration_s=180) == old
    store.tombstone('track', 10)
    new = store.resolve_item('track', 10, 'New', duration_s=180)
    assert new > old
    assert store.conn.execute('SELECT library_id FROM items WHERE item_id=?', (old,)).fetchone()[0] is None
    store.prune(200000)
    assert store.conn.execute('SELECT play_count FROM item_stats').fetchone()[0] == 1
    with pytest.raises(ValueError):
        store.rebuild_stats()


def test_too_new_is_unchanged(tmp_path):
    path = tmp_path / 'new.db'
    with sqlite3.connect(path) as conn:
        conn.execute('PRAGMA user_version=900')
    before = path.read_bytes()
    with pytest.raises(ActivityStoreTooNew):
        open_database(path)
    assert path.read_bytes() == before


def test_subsecond_and_repeat(store):
    store.finalize_play(play(store, listened=999))
    assert store.conn.execute('SELECT COUNT(*) FROM plays').fetchone()[0] == 0
    store.finalize_play(play(store))
    store.finalize_play(play(store, key='two', start=150000))
    assert store.conn.execute("SELECT repeat FROM plays WHERE play_key='two'").fetchone()[0] == 1
    assert_totals(store)


def test_reconcile_duration_and_missing_ids(store, tmp_path):
    path = tmp_path / 'tracks.db'
    with sqlite3.connect(path) as conn:
        conn.executescript('CREATE TABLE tracks(id INTEGER, duration_seconds REAL); INSERT INTO tracks VALUES(1,190); CREATE TABLE albums(id INTEGER); CREATE TABLE artists(id INTEGER); CREATE TABLE playlists(id INTEGER);')
    store.resolve_item('track', 1, duration_s=180)
    store.resolve_item('track', 2, duration_s=180)
    store.reconcile(path)
    assert store.conn.execute('SELECT COUNT(*) FROM items WHERE library_id IS NOT NULL').fetchone()[0] == 0


def test_clear_recent_after_prune_preserves_lifetime_dates(store):
    store.finalize_play(play(store, key='old', start=100000))
    store.finalize_play(play(store, key='new', start=900000))
    store.prune(500000)
    store.clear(800000)
    row = store.conn.execute('SELECT * FROM item_stats').fetchone()
    assert row['play_count'] == 1
    assert row['first_played_at'] == row['last_played_at'] == 100000


def test_migration_failure_rolls_back_and_retries(tmp_path, monkeypatch):
    from app.activity import schema
    path = tmp_path / 'migrate.db'
    schema.open_database(path).close()
    def interrupted(conn):
        conn.execute('CREATE TABLE IF NOT EXISTS extra(id INTEGER)')
        raise RuntimeError('interrupted')
    original = schema.MIGRATIONS
    version = schema.SCHEMA_VERSION
    monkeypatch.setattr(schema, 'MIGRATIONS', (*original, interrupted))
    monkeypatch.setattr(schema, 'SCHEMA_VERSION', version + 1)
    with pytest.raises(RuntimeError):
        schema.open_database(path)
    with sqlite3.connect(path) as conn:
        assert conn.execute('PRAGMA user_version').fetchone()[0] == version
        assert conn.execute("SELECT name FROM sqlite_master WHERE name='extra'").fetchone() is None
    def complete(conn):
        conn.execute('CREATE TABLE IF NOT EXISTS extra(id INTEGER)')
    monkeypatch.setattr(schema, 'MIGRATIONS', (*original, complete))
    conn = schema.open_database(path)
    assert conn.execute('PRAGMA user_version').fetchone()[0] == version + 1
    conn.close()


def test_a_history_from_v1_4_0_keeps_everything(tmp_path, monkeypatch):
    from app.activity import schema
    from app.activity.inspect import main
    path = tmp_path / '.data' / 'activity.db'
    monkeypatch.setattr(schema, 'MIGRATIONS', schema.MIGRATIONS[:1])
    monkeypatch.setattr(schema, 'SCHEMA_VERSION', 1)
    old = ActivityStore(path)
    with old.conn:
        old.finalize_play(play(old))
        old.finalize_play(play(old, key='skipped', start=900000, listened=5000))
        old.upsert_play(play(old, key='open', start=1900000, finalized=0))
    def contents(conn):
        """Every row as it was, by the columns there were."""
        return {table: [tuple(r) for r in conn.execute(f"SELECT {','.join(columns)} FROM {table} ORDER BY 1,2")]
                for table, columns in tables.items()}
    tables = {r[0]: [c[1] for c in old.conn.execute(f'PRAGMA table_info({r[0]})')]
              for r in old.conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall()}
    before = contents(old.conn)
    old.conn.close()
    monkeypatch.undo()

    store = ActivityStore(path)
    try:
        assert store.conn.execute('PRAGMA user_version').fetchone()[0] == schema.SCHEMA_VERSION == 2
        assert contents(store.conn) == before
        assert {tuple(r) for r in store.conn.execute('SELECT surface,shuffled FROM plays')} == {(None, None)}
        assert store.conn.execute('SELECT COUNT(*) FROM suggestions').fetchone()[0] == 0
        with store.conn:
            store.recover_open_plays()
            store.finalize_play(dict(play(store, key='new', start=2900000), surface='overlooked', shuffled=1))
        assert_totals(store)
        monkeypatch.setattr('sys.argv', ['inspect', 'verify', '--vault', str(tmp_path)])
        assert main() == 0
    finally:
        store.conn.close()


def test_inspect_verify_is_read_only_and_honest_after_pruning(tmp_path, monkeypatch, capsys):
    from app.activity.inspect import main
    path = tmp_path / '.data' / 'activity.db'
    store = ActivityStore(path)
    with store.conn:
        store.finalize_play(play(store))
    monkeypatch.setattr('sys.argv', ['inspect', 'verify', '--vault', str(tmp_path)])
    assert main() == 0
    assert 'match' in capsys.readouterr().out
    with store.conn:
        store.prune(200000)
    assert main() == 2
    assert 'pruned' in capsys.readouterr().out
    store.conn.close()


def test_clear_everything_reclaims_the_database_and_wal(tmp_path):
    path = tmp_path / 'activity.db'
    store = ActivityStore(path)
    try:
        with store.conn:
            for n in range(300):
                store.resolve_item('track', n, title='Long title ' * 500)
        store.conn.execute('PRAGMA wal_checkpoint(TRUNCATE)')
        before = path.stat().st_size
        store.clear()
        assert path.stat().st_size < before / 2
        wal = path.with_name(path.name + '-wal')
        assert not wal.exists() or wal.stat().st_size == 0
    finally:
        store.conn.close()
