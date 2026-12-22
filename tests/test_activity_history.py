"""History cursor paging, stable deleted identities, atomic exports and workers."""
import json
import sqlite3
from types import SimpleNamespace

import pytest
from sqlalchemy import text
from app.activity.home import ActivityPaths
from app.activity.history import history_page, export_history
from app.activity.recorder import create_recorder
from app.settings.activity import ActivitySettings
from app.settings.store import SettingsStore
from app.viewmodels.activity_view_model import ActivityViewModel
from test_home_queries import home_library  # noqa: F401
from test_activity_store import play, suggestion
from test_activity_controls import wait_for


def test_cursor_has_no_duplicates_with_equal_timestamps_and_skips_open_rows(home_library):
    f = home_library
    store = f['store']
    with store.conn:
        for n in range(205):
            store.finalize_play(play(store, key=f'p{n:04}', item=store.resolve_item('track', f['ids'][0], 'Title', duration_s=180)))
        store.upsert_play(play(store, key='open', finalized=0))
    cursor, seen = None, []
    while True:
        page = history_page(f['paths'], cursor, limit=31)
        seen.extend(r['playKey'] for r in page['rows'])
        cursor = page['cursor']
        if not page['more']:
            break
    assert seen == [f'p{n:04}' for n in reversed(range(205))]
    assert len(set(seen)) == 205


def test_removed_item_never_inherits_reused_id_and_live_metadata_follows_rename(home_library):
    from sqlalchemy import text
    f = home_library
    store = f['store']
    identifier = f['ids'][0]
    with store.conn:
        store.finalize_play(play(store, item=store.resolve_item('track', identifier, 'Original', duration_s=180)))
    f['session'].execute(text('UPDATE tracks SET title=\'Renamed\' WHERE id=:id'), dict(id=identifier))
    f['session'].commit()
    assert history_page(f['paths'])['rows'][0]['title'] == 'Renamed'
    with store.conn:
        store.tombstone('track', identifier)
        store.resolve_item('track', identifier, 'New import', duration_s=180)
    row = history_page(f['paths'])['rows'][0]
    assert row['removed'] and row['trackId'] is None and row['title'] == 'Original'


def test_json_export_is_complete_and_cancel_preserves_existing_destination(home_library, tmp_path):
    f = home_library
    with f['store'].conn:
        f['store'].finalize_play(dict(play(f['store']), surface='overlooked', shuffled=0))
        f['store'].add_suggestions([suggestion(2)], at=100)
        f['store'].mark_seen(20261117, 'overlooked', 'track', 2, at=200)
    f['session'].execute(text("INSERT INTO track_feedback VALUES(:t,'favorite',300)"), dict(t=f['ids'][5]))
    f['session'].commit()
    output = tmp_path/'history.json'
    export_history(f['paths'], output)
    data = json.loads(output.read_text())
    assert data['format_version'] == 1
    assert len(data['plays']) == 1
    assert (data['plays'][0]['surface'], data['plays'][0]['shuffled']) == ('overlooked', 0)
    offered, = data['suggestions']
    assert (offered['surface'], offered['reason'], offered['seen_at']) == ('overlooked', 'First reason', 200)
    assert data['track_feedback'] == [dict(track_id=f['ids'][5], title='Track 5', artist='Artist', opinion='favorite', changed_at=300)]
    assert {i['item_id']: i['title'] for i in data['items']}[offered['item_id']] == 'Song 2', 'never played, but named'
    assert data['item_stats'][0]['play_count'] == 1
    assert data['tracking_since']
    previous = output.read_bytes()
    with pytest.raises((InterruptedError, sqlite3.OperationalError)):
        export_history(f['paths'], output, cancel=lambda: True)
    assert output.read_bytes() == previous
    assert list(tmp_path.glob('*.part')) == []
    with pytest.raises(ValueError):
        export_history(f['paths'], tmp_path/'invalid.txt')


def test_export_refuses_managed_data_files(home_library, tmp_path):
    f = home_library
    folder = tmp_path/'.data'
    folder.mkdir()
    with pytest.raises(ValueError):
        export_history(ActivityPaths(folder/'activity.db', f['paths'].library), folder/'settings.json')


def test_history_viewmodel_load_clear_play_and_export(qt_app, home_library, tmp_path):
    f = home_library
    with f['store'].conn:
        f['store'].finalize_play(play(f['store']))
    settings_store = SettingsStore({}, {})
    settings = ActivitySettings(settings_store)
    recorder = create_recorder(f['paths'].activity, settings)
    played, exported = [], []
    vm = ActivityViewModel(settings, recorder, SimpleNamespace(discard=lambda: None), settings_store,
                           paths=f['paths'], player=SimpleNamespace(playEntries=played.append))
    vm.history_exported.connect(exported.append)
    try:
        vm.setHistoryActive(True)
        wait_for(lambda: not vm.historyLoading and vm.historyModel.rowCount() == 1)
        vm.playHistoryRow(0)
        assert played == [[dict(id=1, sourceType='history')]]
        output = tmp_path/'export.json'
        vm.exportHistory(str(output))
        wait_for(lambda: not vm.exportBusy)
        assert exported == [str(output)]
        assert json.loads(output.read_text())['plays']
        vm.clearHistory('everything')
        wait_for(lambda: not vm.busy and not vm.historyLoading and vm.historyModel.rowCount() == 0)
    finally:
        vm.shutdown()
        recorder.shutdown()


def test_clear_during_history_read_rejects_stale_rows(qt_app, home_library, monkeypatch):
    import threading
    from app.activity import history_workers
    f = home_library
    with f['store'].conn:
        f['store'].finalize_play(play(f['store']))
    entered, release = threading.Event(), threading.Event()
    real = history_workers.history_page
    calls = []
    def slow(*args, **kwargs):
        calls.append(1)
        if len(calls) == 1:
            snapshot = real(*args, **kwargs)
            entered.set()
            assert release.wait(3)
            return snapshot
        return real(*args, **kwargs)
    monkeypatch.setattr(history_workers, 'history_page', slow)
    store = SettingsStore({}, {})
    settings = ActivitySettings(store)
    recorder = create_recorder(f['paths'].activity, settings)
    vm = ActivityViewModel(settings, recorder, SimpleNamespace(discard=lambda: None), store, paths=f['paths'])
    try:
        vm.setHistoryActive(True)
        wait_for(entered.is_set)
        vm.clearHistory('everything')
        wait_for(lambda: not vm.busy)
        release.set()
        wait_for(lambda: len(calls) == 2 and not vm.historyLoading)
        assert vm.historyModel.rowCount() == 0
    finally:
        release.set()
        vm.shutdown()
        recorder.shutdown()
