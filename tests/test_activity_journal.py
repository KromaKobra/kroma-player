"""Journal migration, lifecycle, retention and privacy boundaries."""
import json
import sqlite3
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from app.activity.catalog import CATALOG
from app.activity.recorder import ActivityRecorder, NullRecorder, create_recorder
from app.activity.schema import SCHEMA_VERSION, open_database
from app.activity.semantics import local_day
from app.activity.store import ActivityStore
from app.settings.activity import ActivitySettings
from app.settings.store import SettingsStore
from app.activity.sanitize import sanitize
from test_activity_store import play


def event(kind='download', **changes):
    now = int(time.time()*1000)
    return dict(dict(at=now, local_day=local_day(now)[0], kind=kind,
        category='history' if CATALOG[kind].category != 'diagnostic' else 'diagnostic',
        op_id='op', ok=0, detail={'outcome': 'failed'}, finalized=1), **changes)


@pytest.fixture
def journal(tmp_path):
    store = ActivityStore(tmp_path/'activity.db')
    yield store
    store.conn.close()


@pytest.fixture
def recorder(tmp_path):
    settings = ActivitySettings(SettingsStore({}, {}))
    recorder = create_recorder(tmp_path/'activity.db', settings)
    assert recorder.available
    yield recorder
    recorder.shutdown()


def rows(recorder):
    recorder.writer.queue.join()
    with sqlite3.connect(recorder.writer.path) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(r, detail=json.loads(r['detail'])) for r in conn.execute('SELECT * FROM events ORDER BY event_id')]


def test_a_new_history_is_version_1_and_reopening_changes_nothing(tmp_path):
    path = tmp_path/'activity.db'
    shapes = []
    for _ in range(2):
        conn = open_database(path)
        assert conn.execute('PRAGMA user_version').fetchone()[0] == SCHEMA_VERSION == 1
        conn.execute("INSERT OR IGNORE INTO meta VALUES('tracking_since','1234')")
        conn.commit()
        shapes.append([tuple(r) for r in conn.execute('SELECT type,name,sql FROM sqlite_master ORDER BY name')])
        assert conn.execute('SELECT value FROM meta').fetchone()[0] == '1234'
        conn.close()
    assert shapes[0] == shapes[1]


def test_job_updates_one_row_and_cannot_resurrect_after_clear(journal):
    with journal.conn:
        journal.upsert_event(event(finalized=0, ok=None))
        journal.upsert_event(event(finalized=0, ok=None))
        journal.upsert_event(event(update_only=True, ok=1))
        journal.upsert_event(event(update_only=True, ok=0))
    assert journal.conn.execute('SELECT COUNT(*),ok FROM events').fetchone()[:] == (1, 1)
    journal.clear()
    with journal.conn:
        assert not journal.upsert_event(event(update_only=True))
    assert journal.conn.execute('SELECT COUNT(*) FROM events').fetchone()[0] == 0


def test_recovery_marks_open_jobs_and_runs_once(journal):
    with journal.conn:
        journal.upsert_event(event(finalized=0, ok=None))
        journal.upsert_event(event('app.run', op_id='run', finalized=0, ok=None))
        journal.recover_open_events()
        journal.recover_open_events()
    actual = journal.diagnostics()
    assert {r['detail']['outcome'] for r in actual} == {'interrupted', 'unclean_exit'}
    assert journal.conn.execute('SELECT SUM(finalized) FROM events').fetchone()[0] == 2


def test_writer_recovers_unclean_run_and_closes_current_run(tmp_path):
    path = tmp_path/'activity.db'
    store = ActivityStore(path)
    with store.conn:
        store.upsert_event(event('app.run', finalized=0, op_id='dead', ok=None))
    store.conn.close()
    recorder = create_recorder(path, ActivitySettings(SettingsStore({}, {})))
    assert any(r['detail']['outcome'] == 'unclean_exit' for r in rows(recorder) if r['op_id'] == 'dead')
    recorder.shutdown()
    recorder.shutdown()
    with sqlite3.connect(path) as conn:
        result = conn.execute('SELECT ok,finalized,detail FROM events WHERE op_id=?', (recorder.run_id,)).fetchone()
        assert result[:2] == (1, 1)
        assert json.loads(result[2])['outcome'] == 'clean_close'


def test_catalog_retention_cap_and_kept_clear_audit(journal):
    now = int(time.time()*1000)
    with journal.conn:
        for kind, days in (('download', 366), ('source.failed', 91), ('history.cleared', 1000)):
            journal.upsert_event(event(kind, at=now-days*86400000, op_id=kind))
        journal.conn.executemany("INSERT INTO events(at,local_day,kind,category,detail) VALUES(?,20261118,'plugin.crashed','diagnostic','{}')", [(now+n,) for n in range(5010)])
        journal.prune_events()
    assert journal.conn.execute("SELECT COUNT(*) FROM events WHERE category='diagnostic'").fetchone()[0] == 5000
    assert journal.conn.execute("SELECT COUNT(*) FROM events WHERE kind='history.cleared'").fetchone()[0] == 1
    assert journal.conn.execute("SELECT COUNT(*) FROM events WHERE kind='download'").fetchone()[0] == 0


def test_history_clear_and_diagnostic_clear_are_transactional(journal):
    with journal.conn:
        journal.finalize_play(play(journal))
        journal.upsert_event(event())
        journal.upsert_event(event('source.failed', op_id='diagnostic'))
    journal.clear()
    assert [r['kind'] for r in journal.diagnostics()] == ['source.failed']
    with journal.conn:
        journal.clear_diagnostics()
    assert not journal.diagnostics()


@pytest.mark.parametrize('history,diagnostics,private,expected', [
    (False, False, False, set()), (False, True, False, {'source.failed', 'download'}),
    (True, False, False, {'playlist.created', 'download'}),
    (True, True, True, {'source.failed', 'download'}),
])
def test_independent_gates(recorder, history, diagnostics, private, expected):
    # Startup app.run was collected before these preferences were changed.
    recorder.settings.enabled = history
    recorder.settings.diagnostics_enabled = diagnostics
    recorder.private = private
    for kind in ('playlist.created', 'source.failed', 'download'):
        recorder.event(kind, detail={'title': 'Secret title', 'query': 'never store'})
    actual = [r for r in rows(recorder) if r['kind'] != 'app.run']
    assert {r['kind'] for r in actual} == expected
    if private or not history:
        assert 'Secret title' not in json.dumps(actual)
    assert 'never store' not in json.dumps(actual)


def test_sanitizer_scrubs_urls_paths_tokens_and_echoed_queries(tmp_path):
    text = f'failed My private query https://example.test/a?x=secret /var/music/song.opus C:\\Users\\Me\\song.mp3 token=abc password="hello world" {Path.home()}/music {tmp_path}/audio'
    safe = sanitize(text, vault=tmp_path, sensitive=['My private query'])
    for secret in ('My private query', 'example.test', '/var/music', 'Users', 'abc', 'hello world', str(tmp_path), str(Path.home())):
        assert secret not in safe
    assert len(sanitize('a'*500)) == 300


def test_job_privacy_changes_and_error_redaction(recorder):
    job = recorder.job('download', title='Title', sensitive=('Secret query',))
    job.finish(message='Secret query https://example.test/a /tmp/music.opus token=abc', error_type='PluginError')
    job.finish(ok=True)
    row = next(r for r in rows(recorder) if r['kind'] == 'download')
    assert row['detail']['error_type'] == 'PluginError'
    assert 'Secret query' not in row['detail']['message']
    assert 'example.test' not in row['detail']['message']
    recorder.private = True
    private_job = recorder.job('export', name='Private playlist')
    recorder.private = False
    private_job.finish(ok=True)
    assert 'Private playlist' not in json.dumps(rows(recorder))


def test_null_recorder_accepts_optional_collaborators():
    recorder = NullRecorder()
    recorder.job('download').finish(ok=True)
    assert not recorder.event('source.failed')
    assert not recorder.clear_diagnostics('clear')
    assert not recorder.read_diagnostics('read')


def test_private_report_omits_old_titles_and_messages(qt_app, recorder):
    from app.viewmodels.activity_view_model import ActivityViewModel
    vm = ActivityViewModel(recorder.settings, recorder, SimpleNamespace(discard=lambda: None), SettingsStore({}, {}))
    try:
        vm._problems = [dict(at=1, kind='download', ok=0, detail=dict(title='Old title', artist='Old artist', message='Old title failed', name='Playlist', error_type='PluginError'))]
        recorder.private = True
        report = vm.diagnostic_report()
        assert all(secret not in report for secret in ('Old title', 'Old artist', 'Playlist'))
        assert 'PluginError' in report
    finally:
        vm.shutdown()


def test_active_deck_error_is_reported_once_and_idle_deck_is_ignored(qt_app):
    from PySide6.QtCore import QObject
    from PySide6.QtMultimedia import QMediaPlayer
    from app.audio.qt_multimedia_backend import QtMultimediaBackend
    backend = QtMultimediaBackend.__new__(QtMultimediaBackend)
    QObject.__init__(backend)
    backend._decks = [SimpleNamespace(), SimpleNamespace()]
    backend._active_index = 0
    backend._error_reported = False
    backend.current_track = object()
    seen = []
    backend.playback_error.connect(seen.append)
    backend._on_error(backend._idle, QMediaPlayer.Error.ResourceError)
    assert seen == []
    backend._on_error(backend._active, QMediaPlayer.Error.ResourceError)
    backend._on_media_status_changed(backend._active, QMediaPlayer.MediaStatus.InvalidMedia)
    assert seen == ['ResourceError']


def test_failed_instance_finalization_does_not_clear_its_failure(journal):
    with journal.conn:
        p = play(journal, start=int(time.time()*1000))
        journal.upsert_event(event('playback.failed', at=p['started_at']+10000,
            item=dict(kind='track', library_id=1)))
        journal.finalize_play(p)
    assert journal.conn.execute('SELECT COUNT(*) FROM playback_failures').fetchone()[0] == 1


def test_clear_diagnostics_commits_and_open_job_cannot_restore_it(qt_app, recorder):
    from app.viewmodels.activity_view_model import ActivityViewModel
    from test_activity_controls import wait_for
    job = recorder.job('download', title='Title')
    recorder.event('plugin.crashed', ok=0, detail={'plugin_id': 'example'})
    vm = ActivityViewModel(recorder.settings, recorder, SimpleNamespace(discard=lambda: None), SettingsStore({}, {}))
    try:
        wait_for(lambda: len(vm.recentProblems) == 1)
        vm.clearDiagnostics()
        assert vm.busy
        wait_for(lambda: not vm.busy)
        job.finish(outcome='failed')
        assert not [r for r in rows(recorder) if r['kind'] in ('download', 'plugin.crashed')]
        wait_for(lambda: not vm.recentProblems)
    finally:
        vm.shutdown()


def test_copy_report_refreshes_queued_writes_and_rechecks_private_mode(qt_app, recorder):
    from PySide6.QtGui import QGuiApplication
    from app.viewmodels.activity_view_model import ActivityViewModel
    from test_activity_controls import wait_for
    vm = ActivityViewModel(recorder.settings, recorder, SimpleNamespace(discard=lambda: None), SettingsStore({}, {}))
    try:
        job = recorder.job('download', title='Private old title')
        job.finish(message='Private old title failed', error_type='ExampleError')
        QGuiApplication.clipboard().setText('before')
        vm.copyDiagnosticReport()
        recorder.private = True
        wait_for(lambda: QGuiApplication.clipboard().text() != 'before')
        report = QGuiApplication.clipboard().text()
        assert 'ExampleError' in report
        assert 'Private old title' not in report
    finally:
        vm.shutdown()


def test_shutdown_finalizes_pending_jobs_without_misreporting_clean_run(recorder):
    job = recorder.job('download')
    recorder.shutdown()
    with sqlite3.connect(recorder.writer.path) as conn:
        unfinished = conn.execute('SELECT COUNT(*) FROM events WHERE finalized=0').fetchone()[0]
        outcome = json.loads(conn.execute('SELECT detail FROM events WHERE op_id=?', (job.op_id,)).fetchone()[0])
        run = json.loads(conn.execute('SELECT detail FROM events WHERE op_id=?', (recorder.run_id,)).fetchone()[0])
    assert unfinished == 0
    assert outcome['outcome'] == 'interrupted'
    assert run['outcome'] == 'clean_close'


def test_cap_includes_shared_job_rows_and_preserves_active_run(journal):
    now = int(time.time()*1000)
    with journal.conn:
        journal.upsert_event(event('app.run', finalized=0, ok=None))
        journal.conn.executemany("INSERT INTO events(at,local_day,kind,category,detail) VALUES(?,20261118,'download','history','{}')", [(now+n,) for n in range(5001)])
        journal.prune_events()
    assert journal.conn.execute('SELECT COUNT(*) FROM events').fetchone()[0] == 5000
    assert journal.conn.execute("SELECT finalized FROM events WHERE kind='app.run'").fetchone()[0] == 0


@pytest.mark.parametrize('outcome', ['completed', 'failed', 'cancelled'])
def test_export_attempt_records_one_final_outcome(qt_app, recorder, monkeypatch, outcome):
    from PySide6.QtCore import QObject, Signal
    from app.viewmodels import export_view_model as module
    from app.settings.export import ExportSettings
    from test_download_cap import _FakeThread
    class Worker(QObject):
        stage = Signal(str)
        progress = Signal(int, int)
        finished = Signal(int, int, str)
        failed = Signal(str)
        cancelled = Signal(int)
        done = Signal()
        error_type = 'EncodeError'
        def __init__(self, request):
            super().__init__()
        def run(self):
            pass
        def moveToThread(self, thread):
            pass
    monkeypatch.setattr(module, 'QThread', _FakeThread)
    monkeypatch.setattr(module, 'ExportWorker', Worker)
    monkeypatch.setattr(module, 'preflight', lambda request: None)
    vm = module.ExportViewModel(None, None, ExportSettings(SettingsStore({}, {})), activity=recorder)
    vm._start([object()], 'Named playlist')
    worker, thread = vm._worker, vm._thread
    if outcome == 'completed':
        worker.finished.emit(1, 0, '/private/export')
        worker.finished.emit(1, 0, '/private/export')
    elif outcome == 'failed':
        worker.failed.emit('Cannot encode /private/file.wav https://example.test token=abc')
    else:
        worker.cancelled.emit(0)
    worker.done.emit()
    thread.finish()
    actual = [r for r in rows(recorder) if r['kind'] == 'export']
    assert len(actual) == 1
    assert actual[0]['finalized'] == 1
    detail = actual[0]['detail']
    assert detail['requested'] == 1 and detail['outcome'] == outcome
    if outcome == 'failed':
        assert detail['error_type'] == 'EncodeError'
        assert all(secret not in detail['message'] for secret in ('/private', 'example.test', 'abc'))


def test_local_import_attempt_records_format_and_paired_metadata(qt_app, recorder, monkeypatch):
    from PySide6.QtCore import QObject, Signal
    from app.viewmodels import import_view_model as module
    from test_download_cap import _FakeThread
    class Worker(QObject):
        finished = Signal(int, int)
        failed = Signal(int, str)
        done = Signal(int)
        error_type = 'TranscodeError'
        def __init__(self, *args, **kwargs):
            super().__init__()
        def run(self):
            pass
        def moveToThread(self, thread):
            pass
    monkeypatch.setattr(module, 'QThread', _FakeThread)
    monkeypatch.setattr(module, 'ImportStashWorker', Worker)
    vm = module.ImportViewModel(None, None, activity=recorder)
    result = dict(uid=1, title='Title', artist='Artist', source_path='/private/input.flac', metadata_override=True)
    vm._start_stash(1, result)
    worker, thread = vm._stash_worker, vm._stash_thread
    worker.failed.emit(1, 'Cannot read /private/input.flac')
    worker.failed.emit(1, 'duplicate')
    worker.done.emit(1)
    thread.finish()
    actual = [r for r in rows(recorder) if r['kind'] == 'import']
    assert len(actual) == 1 and actual[0]['finalized'] == 1
    assert actual[0]['detail']['format'] == 'flac'
    assert actual[0]['detail']['metadata_override'] is True
    assert actual[0]['detail']['error_type'] == 'TranscodeError'
    assert '/private' not in actual[0]['detail']['message']


def test_string_path_and_clear_audit_range(qt_app, tmp_path):
    from app.viewmodels.activity_view_model import ActivityViewModel
    from test_activity_controls import wait_for
    settings_store = SettingsStore({}, {})
    settings = ActivitySettings(settings_store)
    recorder = create_recorder(str(tmp_path/'activity.db'), settings)
    vm = ActivityViewModel(settings, recorder, SimpleNamespace(discard=lambda: None), settings_store)
    try:
        assert any(r['kind'] == 'app.run' for r in rows(recorder))
        vm.clearHistory('hour')
        wait_for(lambda: not vm.busy)
        audit = next(r for r in rows(recorder) if r['kind'] == 'history.cleared')
        assert audit['detail']['range'] == 'hour'
    finally:
        vm.shutdown()
        recorder.shutdown()


def test_private_attempt_stays_diagnostic_and_never_copies_later_item_title(recorder):
    recorder.private = True
    job = recorder.job('download', title='Private title')
    recorder.private = False
    job.finish(ok=True, name='Private name', item=dict(kind='track', library_id=7,
        title='Private title', subtitle='Private artist', duration_s=180))
    actual = next(r for r in rows(recorder) if r['kind'] == 'download')
    assert actual['category'] == 'diagnostic'
    assert 'Private' not in json.dumps(actual)
    with sqlite3.connect(recorder.writer.path) as conn:
        assert conn.execute('SELECT title,subtitle FROM items').fetchone() == ('', '')


@pytest.mark.parametrize('message,secret', [
    ('failed "/tmp/music folder/private file.opus"', 'private file'),
    ("failed 'C:\\Users\\Someone\\My Music\\private.wav'", 'private.wav'),
    ('response {"token": "private-value"}', 'private-value'),
    ('failed key=private-value', 'private-value'),
])
def test_sanitizer_handles_quoted_paths_and_secret_keys(message, secret):
    assert secret not in sanitize(message)
