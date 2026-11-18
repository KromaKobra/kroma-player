"""Versioned, transactional SQLite schema. Check version before any writes."""
import sqlite3
from pathlib import Path


class ActivityStoreTooNew(RuntimeError):
    pass


DDL = '''
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS items(
 item_id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL,
 library_id INTEGER, title TEXT NOT NULL DEFAULT '', subtitle TEXT NOT NULL DEFAULT '',
 duration_s REAL NOT NULL DEFAULT 0, removed_at INTEGER);
CREATE UNIQUE INDEX IF NOT EXISTS live_item ON items(kind,library_id) WHERE library_id IS NOT NULL;
CREATE TABLE IF NOT EXISTS plays(
 play_key TEXT PRIMARY KEY, item_id INTEGER NOT NULL REFERENCES items(item_id),
 context_kind TEXT, context_id INTEGER REFERENCES items(item_id),
 started_at INTEGER NOT NULL, ended_at INTEGER NOT NULL,
 local_day INTEGER NOT NULL, utc_offset_min INTEGER NOT NULL,
 listened_ms INTEGER NOT NULL, duration_ms INTEGER NOT NULL, furthest_ms INTEGER NOT NULL,
 start_reason TEXT NOT NULL, end_reason TEXT NOT NULL, intent TEXT NOT NULL,
 outcome TEXT NOT NULL, counted INTEGER NOT NULL, completed INTEGER NOT NULL,
 skipped INTEGER NOT NULL, repeat INTEGER NOT NULL DEFAULT 0, finalized INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS plays_time ON plays(started_at);
CREATE INDEX IF NOT EXISTS plays_item_time ON plays(item_id,started_at);
CREATE INDEX IF NOT EXISTS plays_day ON plays(local_day);
CREATE INDEX IF NOT EXISTS plays_context_time ON plays(context_id,started_at);
CREATE TABLE IF NOT EXISTS item_stats(
 item_id INTEGER PRIMARY KEY REFERENCES items(item_id), play_count INTEGER NOT NULL DEFAULT 0,
 complete_count INTEGER NOT NULL DEFAULT 0, skip_count INTEGER NOT NULL DEFAULT 0,
 listened_ms INTEGER NOT NULL DEFAULT 0, first_played_at INTEGER, last_played_at INTEGER);
CREATE TABLE IF NOT EXISTS pruned_dates(
 item_id INTEGER PRIMARY KEY REFERENCES items(item_id), first_played_at INTEGER, last_played_at INTEGER);
CREATE TABLE IF NOT EXISTS daily_stats(
 local_day INTEGER PRIMARY KEY, play_count INTEGER NOT NULL DEFAULT 0,
 complete_count INTEGER NOT NULL DEFAULT 0, skip_count INTEGER NOT NULL DEFAULT 0,
 listened_ms INTEGER NOT NULL DEFAULT 0);
'''


def _initial(conn):
    # Do not use executescript: it commits before executing, breaking atomic migrations.
    for statement in DDL.split(';'):
        if statement.strip():
            conn.execute(statement)


def _journal(conn):
    conn.execute("""CREATE TABLE IF NOT EXISTS events(
        event_id INTEGER PRIMARY KEY AUTOINCREMENT, at INTEGER NOT NULL,
        local_day INTEGER NOT NULL, kind TEXT NOT NULL, category TEXT NOT NULL,
        item_id INTEGER REFERENCES items(item_id), context_id INTEGER REFERENCES items(item_id),
        op_id TEXT, ok INTEGER, detail TEXT NOT NULL DEFAULT '{}', finalized INTEGER NOT NULL DEFAULT 1)""")
    conn.execute('CREATE INDEX IF NOT EXISTS events_time ON events(at)')
    conn.execute('CREATE INDEX IF NOT EXISTS events_kind_time ON events(kind,at)')
    conn.execute('CREATE INDEX IF NOT EXISTS events_problems ON events(at) WHERE ok=0')
    conn.execute('CREATE UNIQUE INDEX IF NOT EXISTS events_op ON events(op_id) WHERE op_id IS NOT NULL')
    # Separate from items so disabling diagnostics can remove all diagnostic state.
    conn.execute("""CREATE TABLE IF NOT EXISTS playback_failures(
        library_id INTEGER PRIMARY KEY, at INTEGER NOT NULL)""")


def _usage(conn):
    columns = {r[1] for r in conn.execute('PRAGMA table_info(daily_stats)')}
    for name in ('open_ms', 'foreground_ms', 'launches'):
        if name not in columns:
            conn.execute(f'ALTER TABLE daily_stats ADD COLUMN {name} INTEGER NOT NULL DEFAULT 0')
    conn.execute("""CREATE TABLE IF NOT EXISTS usage_intervals(
        usage_key TEXT PRIMARY KEY, started_at INTEGER NOT NULL, ended_at INTEGER NOT NULL,
        local_day INTEGER NOT NULL, open_ms INTEGER NOT NULL,
        foreground_ms INTEGER NOT NULL, launches INTEGER NOT NULL)""")
    conn.execute('CREATE INDEX IF NOT EXISTS usage_time ON usage_intervals(ended_at)')
    conn.execute('CREATE INDEX IF NOT EXISTS plays_history ON plays(started_at,play_key)')


MIGRATIONS = (_initial, _journal, _usage)
SCHEMA_VERSION = len(MIGRATIONS)


def open_database(path):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=1)
    try:
        version = conn.execute('PRAGMA user_version').fetchone()[0]
        if version > SCHEMA_VERSION:
            raise ActivityStoreTooNew('History was created by a newer version of Kroma Player')
        conn.execute('PRAGMA foreign_keys=ON')
        conn.execute('PRAGMA journal_mode=WAL')
        conn.execute('PRAGMA synchronous=NORMAL')
        for i in range(version, SCHEMA_VERSION):
            with conn:
                conn.execute('BEGIN IMMEDIATE')
                MIGRATIONS[i](conn)
                conn.execute(f'PRAGMA user_version={i + 1}')
        conn.row_factory = sqlite3.Row
        return conn
    except Exception:
        conn.close()
        raise
