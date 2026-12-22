import sqlite3
from app.activity.writer import ActivityWriter
from app.activity.recorder import create_recorder, NullRecorder
from app.settings.activity import ActivitySettings
from test_activity_store import play
from app.activity.store import ActivityStore


def test_overflow_does_not_block(tmp_path):
    writer = ActivityWriter(tmp_path / 'activity.db', capacity=1)
    assert writer.submit('tombstone', 'track', 1)
    assert not writer.submit('tombstone', 'track', 2)
    assert writer.dropped == 1


def test_poisoned_message_isolated_and_shutdown_drains(tmp_path):
    path = tmp_path / 'activity.db'
    writer = ActivityWriter(path)
    writer.start()
    assert writer.ready.wait(2)
    writer.submit('invalid')
    for n in range(20):
        writer.submit('start', str(n), dict(library_id=n, title='Title', duration_s=180), None)
    assert writer.shutdown()
    with sqlite3.connect(path) as conn:
        assert conn.execute('SELECT COUNT(*) FROM items').fetchone()[0] == 20
    assert not writer.error


def test_repeated_failures_degrade(tmp_path):
    writer = ActivityWriter(tmp_path / 'activity.db')
    for _ in range(5):
        writer.submit('invalid')
    writer.start()
    assert writer.ready.wait(2)
    writer.join(2)
    assert writer.error
    assert not writer.submit('tombstone', 'track', 1)


def test_invalid_and_newer_database_fail_open(tmp_path):
    path = tmp_path / 'activity.db'
    path.write_bytes(b'corrupt history')
    recorder = create_recorder(path, ActivitySettings(None))
    assert isinstance(recorder, NullRecorder)
    assert not recorder.start('x', {})
    assert not recorder.write({})
    assert recorder.shutdown()


def test_crash_checkpoint_recovers_once(tmp_path):
    path = tmp_path / 'activity.db'
    store = ActivityStore(path)
    with store.conn:
        store.upsert_play(play(store, finalized=0))
    store.conn.close()
    for _ in range(2):
        writer = ActivityWriter(path)
        writer.start()
        assert writer.ready.wait(2)
        assert writer.shutdown()
    with sqlite3.connect(path) as conn:
        assert conn.execute('SELECT end_reason FROM plays').fetchone()[0] == 'interrupted'
        assert conn.execute('SELECT play_count FROM item_stats').fetchone()[0] == 1


def test_unwritable_parent_is_null(tmp_path):
    parent = tmp_path / 'file'
    parent.write_text('not a directory')
    assert isinstance(create_recorder(parent / 'activity.db', ActivitySettings(None)), NullRecorder)


def test_discarded_recorder_releases_its_writer(tmp_path):
    import gc
    import weakref
    settings = ActivitySettings(None)
    recorder = create_recorder(tmp_path / 'activity.db', settings)
    writer = recorder.writer
    reference = weakref.ref(recorder)
    # An externally retained settings facade must not keep the writer alive.
    del recorder
    gc.collect()
    writer.join(2)
    assert reference() is None
    assert not writer.is_alive()


def test_discarded_registry_closes_activity_database(qt_app, tmp_path):
    import gc
    import weakref
    from app.bootstrap import create_service_registry
    from app.utils.library_paths import set_library_root
    set_library_root(tmp_path / 'registry-vault')
    registry = create_service_registry()
    writer = registry.get_service('activity_recorder').writer
    # Retaining a view model, as a QML engine does, must not retain the container.
    home = registry.get_service('home_view_model')
    stats = registry.get_service('stats_view_model')
    activity = registry.get_service('activity_view_model')
    tracker = registry.get_service('playback_tracker')
    reference = weakref.ref(registry)
    del registry
    gc.collect()
    writer.join(2)
    assert reference() is None
    assert not writer.is_alive()
    assert not home._calendar.isActive() and not stats._calendar.isActive()
    assert not activity._health.isActive()
    assert not tracker.timer.isActive()
