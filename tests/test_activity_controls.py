"""Control acknowledgements, range clearing and failure isolation."""
from datetime import datetime, timedelta
from types import SimpleNamespace
import sqlite3
import time
import pytest
from PySide6.QtTest import QSignalSpy, QTest
from app.activity.store import ActivityStore
from app.activity.recorder import create_recorder, NullRecorder
from app.activity.semantics import local_day
from app.settings.activity import ActivitySettings
from app.settings.store import SettingsStore
from app.viewmodels.activity_view_model import ActivityViewModel
from test_activity_store import play, assert_totals, suggestion


def wait_for(predicate):
    until = time.monotonic() + 3
    while not predicate() and time.monotonic() < until:
        QTest.qWait(10)
    assert predicate()


@pytest.mark.parametrize('period,remaining', [('hour', 3), ('today', 2), ('week', 1), ('everything', 0)])
def test_clear_ack_is_after_commit_and_counters_match(qt_app, tmp_path, monkeypatch, period, remaining):
    from app.viewmodels import activity_view_model as module
    now = datetime(2026, 11, 17, 12).astimezone()
    class Clock(datetime):
        @classmethod
        def now(cls):
            return now
    monkeypatch.setattr(module, 'datetime', Clock)
    path = tmp_path / 'activity.db'
    store = ActivityStore(path)
    for n, hours in enumerate((192, 48, 2, .5)):
        stamp = int((now-timedelta(hours=hours)).timestamp()*1000)
        day, offset = local_day(stamp)
        with store.conn:
            p = play(store, key=str(n), start=stamp)
            p.update(local_day=day, utc_offset_min=offset)
            store.finalize_play(p)
    store.conn.close()
    settings_store = SettingsStore({}, {})
    settings = ActivitySettings(settings_store)
    recorder = create_recorder(path, settings)
    tracker = SimpleNamespace(discard=lambda: None)
    vm = ActivityViewModel(settings, recorder, tracker, settings_store)
    observed = []
    def on_commit(kind, data):
        if kind == 'cleared':
            with sqlite3.connect(path) as conn:
                observed.append(conn.execute('SELECT COUNT(*) FROM plays').fetchone()[0])
    recorder.on_event.append(on_commit)
    try:
        vm.clearHistory(period)
        assert vm.busy
        wait_for(lambda: not vm.busy and bool(observed))
        assert not vm.error
        assert observed == [remaining]
        check = ActivityStore(path)
        assert check.conn.execute('SELECT COUNT(*) FROM plays').fetchone()[0] == remaining
        assert_totals(check)
        check.conn.close()
    finally:
        recorder.shutdown()


def test_it_says_when_a_suggestion_was_seen(qt_app, tmp_path):
    settings_store = SettingsStore({}, {})
    settings = ActivitySettings(settings_store)
    recorder = create_recorder(tmp_path / 'activity.db', settings)
    vm = ActivityViewModel(settings, recorder, SimpleNamespace(discard=lambda: None), settings_store)
    told, others = QSignalSpy(vm.suggestions_seen), QSignalSpy(vm.history_changed)
    try:
        vm.record_suggestions([suggestion(1)])
        vm.record_seen(20261117, 'overlooked', 'track', 1)
        vm.record_seen(20261117, 'overlooked', 'track', 1)
        vm.record_seen(20261117, 'overlooked', 'track', 2)
        wait_for(lambda: recorder.writer.queue.unfinished_tasks == 0)
        QTest.qWait(50)
        assert told.count() == 1 and others.count() == 0
    finally:
        vm.shutdown()
        recorder.shutdown()


def test_suggestions_based_on_history_being_cleared_are_not_kept(qt_app, tmp_path):
    """Their reasons would say what had been played, after it was cleared."""
    settings_store = SettingsStore({}, {})
    settings = ActivitySettings(settings_store)
    recorder = create_recorder(tmp_path / 'activity.db', settings)
    vm = ActivityViewModel(settings, recorder, SimpleNamespace(discard=lambda: None), settings_store)
    def kept():
        recorder.writer.queue.join()
        with sqlite3.connect(tmp_path / 'activity.db') as conn:
            return conn.execute('SELECT COUNT(*) FROM suggestions').fetchone()[0]
    try:
        vm.record_suggestions([suggestion()])
        assert kept() == 1
        vm.clearHistory('everything')
        vm.record_suggestions([suggestion()])
        wait_for(lambda: not vm.busy)
        assert kept() == 0
        vm.record_suggestions([suggestion()])
        assert kept() == 1
    finally:
        vm.shutdown()
        recorder.shutdown()


def test_control_failure_is_acknowledged_and_does_not_kill_writer(qt_app, tmp_path, monkeypatch):
    settings_store = SettingsStore({}, {})
    settings = ActivitySettings(settings_store)
    recorder = create_recorder(tmp_path / 'activity.db', settings)
    vm = ActivityViewModel(settings, recorder, SimpleNamespace(discard=lambda: None), settings_store)
    def fail(*args):
        raise ValueError('simulated')
    monkeypatch.setattr(ActivityStore, '_clear', fail)
    try:
        vm.clearHistory('everything')
        wait_for(lambda: not vm.busy)
        assert 'could not be changed' in vm.error
        assert recorder.available
    finally:
        recorder.shutdown()


def test_unavailable_controls_report_reason_without_raising(qt_app):
    store = SettingsStore({}, {})
    vm = ActivityViewModel(ActivitySettings(store), NullRecorder('Newer history schema'),
                           SimpleNamespace(discard=lambda: None), store)
    vm.clearHistory('everything')
    assert vm.error == 'Newer history schema'
    assert not vm.busy
    assert not vm.available


@pytest.mark.skipif(not hasattr(time, 'tzset'), reason='requires process timezone support')
@pytest.mark.parametrize('day,midnight_hour', [(datetime(2026, 3, 8), 5), (datetime(2026, 11, 1), 4)])
def test_clear_today_uses_the_offset_at_midnight(qt_app, monkeypatch, day, midnight_hour):
    from datetime import timezone
    from app.viewmodels import activity_view_model as module
    with monkeypatch.context() as patch:
        patch.setenv('TZ', 'America/New_York')
        time.tzset()
        try:
            now = day.replace(hour=17, tzinfo=timezone.utc).astimezone()
            class Clock(datetime):
                @classmethod
                def now(cls):
                    return now
            patch.setattr(module, 'datetime', Clock)
            calls = []
            def clear(since, request, period):
                calls.append(since)
                return True
            recorder = SimpleNamespace(available=True, private=False, reason='', on_event=[], clear=clear, read_diagnostics=lambda request: False)
            store = SettingsStore({}, {})
            vm = ActivityViewModel(ActivitySettings(store), recorder, SimpleNamespace(discard=lambda: None), store)
            vm.clearHistory('today')
            expected = day.replace(hour=midnight_hour, tzinfo=timezone.utc)
            assert calls == [int(expected.timestamp()*1000)]
        finally:
            patch.undo()
            time.tzset()
