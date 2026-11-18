"""Usage counts observable process/focus time, with gated, idempotent writes."""
from datetime import datetime
import sqlite3
import time
from types import SimpleNamespace

import pytest
from app.activity.usage import UsageMeter
from app.activity.store import ActivityStore
from test_activity_store import play
from test_activity_playback import rig  # noqa: F401


class Clock:
    def __init__(self, wall=1800000000):
        self.now, self.wall = 0., wall
    def advance(self, seconds):
        self.now += seconds
        self.wall += seconds


def test_focus_suspend_and_five_minute_write_cadence():
    clock = Clock()
    meter = UsageMeter('run', lambda: clock.now, lambda: clock.wall, True, True)
    sent = []
    recorder = SimpleNamespace(usage=lambda rows: sent.extend(rows) or True)
    for n in range(9):
        clock.advance(30)
        meter.tick(True, n < 4)
        meter.flush(recorder)
    assert not sent
    clock.advance(30)
    meter.tick(True, False)
    meter.flush(recorder)
    assert sum(r['open_ms'] for r in sent) == 300000
    assert sum(r['foreground_ms'] for r in sent) == 150000
    assert sum(r['launches'] for r in sent) == 1
    clock.advance(7200)
    meter.tick(True, False)
    assert not meter.rows
    clock.advance(30)
    meter.tick(True, False)
    assert sum(r['open_ms'] for r in meter.rows) == 30000


def test_midnight_splits_usage_into_frozen_local_days(monkeypatch):
    monkeypatch.setenv('TZ', 'America/New_York')
    time.tzset()
    try:
        clock = Clock(datetime(2026, 11, 1, 23, 59, 45).timestamp())
        meter = UsageMeter('run', lambda: clock.now, lambda: clock.wall, True, True)
        clock.advance(30)
        meter.tick(True, True)
        totals = {}
        for row in meter.rows:
            totals[row['local_day']] = totals.get(row['local_day'], 0)+row['open_ms']
        assert totals == {20261101: 15000, 20261102: 15000}
    finally:
        monkeypatch.undo()
        time.tzset()


def test_usage_duplicate_clear_prune_and_rebuild_preserve_counters(tmp_path):
    store = ActivityStore(tmp_path/'activity.db')
    row = dict(usage_key='run:1', started_at=100000, ended_at=130000,
               local_day=20261117, open_ms=30000, foreground_ms=30000, launches=1)
    try:
        with store.conn:
            store.record_usage([row, row])
            store.finalize_play(play(store))
            store.rebuild_stats()
        assert store.conn.execute('SELECT open_ms,foreground_ms,launches FROM daily_stats').fetchone()[:] == (30000, 30000, 1)
        store.clear(115000)
        assert store.conn.execute('SELECT open_ms,foreground_ms,launches FROM daily_stats').fetchone()[:] == (15000, 15000, 1)
        with store.conn:
            store.prune(200000)
        assert store.conn.execute('SELECT COUNT(*) FROM usage_intervals').fetchone()[0] == 0
        assert store.conn.execute('SELECT open_ms FROM daily_stats').fetchone()[0] == 15000
        store.clear()
        assert store.conn.execute('SELECT COUNT(*) FROM daily_stats').fetchone()[0] == 0
    finally:
        store.conn.close()


def test_privacy_toggle_flushes_public_time_and_excludes_private_interval(rig):
    rig.clock[0] += 10
    rig.recorder.private = True
    rig.clock[0] += 120
    rig.tracker.checkpoint()
    rig.recorder.private = False
    rig.clock[0] += 10
    rig.tracker.shutdown()
    with sqlite3.connect(rig.path) as conn:
        assert conn.execute('SELECT SUM(open_ms) FROM daily_stats').fetchone()[0] == 20000
        assert conn.execute('SELECT SUM(launches) FROM daily_stats').fetchone()[0] == 1


def test_disabled_usage_creates_no_rows():
    clock = Clock()
    meter = UsageMeter('off', lambda: clock.now, lambda: clock.wall, False, True)
    clock.advance(30)
    meter.tick(False, True)
    assert meter.rows == []


def test_phase3_migration_preserves_journal_and_adds_usage(tmp_path):
    from app.activity import schema
    path = tmp_path/'phase3.db'
    with sqlite3.connect(path) as conn:
        schema._initial(conn)
        schema._journal(conn)
        conn.execute("INSERT INTO events(at,local_day,kind,category,detail) VALUES(1,20261118,'source.failed','diagnostic','{}')")
        conn.execute('PRAGMA user_version=2')
    conn = schema.open_database(path)
    try:
        assert conn.execute('SELECT COUNT(*) FROM events').fetchone()[0] == 1
        columns = {r[1] for r in conn.execute('PRAGMA table_info(daily_stats)')}
        assert columns >= {'open_ms', 'foreground_ms', 'launches'}
        assert conn.execute('SELECT COUNT(*) FROM usage_intervals').fetchone()[0] == 0
    finally:
        conn.close()


def test_usage_inspection_verifies_counters_and_detects_corruption(tmp_path, monkeypatch, capsys):
    from app.activity.inspect import main
    path = tmp_path/'.data'/'activity.db'
    store = ActivityStore(path)
    try:
        with store.conn:
            store.record_usage([dict(usage_key='one', started_at=1000, ended_at=31000,
                local_day=20261118, open_ms=30000, foreground_ms=30000, launches=1)])
        monkeypatch.setattr('sys.argv', ['inspect', 'verify', '--vault', str(tmp_path)])
        assert main() == 0
        with store.conn:
            store.conn.execute('UPDATE daily_stats SET open_ms=open_ms+1')
        assert main() == 1
        assert 'Usage aggregates differ' in capsys.readouterr().out
    finally:
        store.conn.close()
