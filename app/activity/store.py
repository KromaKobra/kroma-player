"""Writer-thread operations. Callers own transactions, except clear-all VACUUM."""
import sqlite3
import time
from .schema import open_database
from .semantics import MIN_LISTEN_MS, SESSION_GAP_MS, classify


class ActivityStore:
    def __init__(self, path):
        self.conn = open_database(path)
        with self.conn:
            self.conn.execute("INSERT OR IGNORE INTO meta VALUES('tracking_since',?)", (str(int(time.time()*1000)),))

    def resolve_item(self, kind, library_id, title='', subtitle='', duration_s=0):
        row = self.conn.execute('SELECT * FROM items WHERE kind=? AND library_id=?', (kind, library_id)).fetchone()
        if row and kind == 'track' and abs(row['duration_s'] - duration_s) > 2:
            self.tombstone(kind, library_id)
            row = None
        if row:
            self.conn.execute('UPDATE items SET title=?,subtitle=?,duration_s=? WHERE item_id=?',
                              (title, subtitle, duration_s, row['item_id']))
            return row['item_id']
        return self.conn.execute('INSERT INTO items(kind,library_id,title,subtitle,duration_s) VALUES(?,?,?,?,?)',
                                 (kind, library_id, title, subtitle, duration_s)).lastrowid

    def tombstone(self, kind, library_id):
        self.conn.execute('UPDATE items SET library_id=NULL,removed_at=? WHERE kind=? AND library_id=?',
                          (int(time.time()*1000), kind, library_id))

    def reconcile(self, library_path):
        library = sqlite3.connect(library_path.resolve().as_uri() + '?mode=ro', uri=True)
        try:
            for kind, table in (('track', 'tracks'), ('album', 'albums'), ('artist', 'artists'), ('playlist', 'playlists')):
                columns = 'id,duration_seconds' if kind == 'track' else 'id'
                live = dict((r[0], r[1] if kind == 'track' else 0) for r in library.execute(f'SELECT {columns} FROM {table}'))
                for row in self.conn.execute('SELECT * FROM items WHERE kind=? AND library_id IS NOT NULL', (kind,)).fetchall():
                    if row['library_id'] not in live or (kind == 'track' and abs(live[row['library_id']] - row['duration_s']) > 2):
                        self.tombstone(kind, row['library_id'])
        finally:
            library.close()

    def upsert_play(self, play):
        p = dict(play)
        old = self.conn.execute('SELECT finalized FROM plays WHERE play_key=?', (p['play_key'],)).fetchone()
        if old and old['finalized']:
            return False
        if p['listened_ms'] < MIN_LISTEN_MS:
            return False
        p.update(classify(p['listened_ms'], p['duration_ms'], p['furthest_ms'], p['end_reason']))
        if p['finalized']:
            previous = self.conn.execute('SELECT item_id,ended_at FROM plays WHERE finalized=1 AND counted=1 AND started_at<=? ORDER BY started_at DESC LIMIT 1', (p['started_at'],)).fetchone()
            p['repeat'] = int(bool(p['counted'] and previous and previous['item_id'] == p['item_id']
                                   and 0 <= p['started_at'] - previous['ended_at'] <= SESSION_GAP_MS))
        else:
            p['repeat'] = 0
        fields = tuple(p)
        self.conn.execute(f"INSERT INTO plays({','.join(fields)}) VALUES({','.join('?' for _ in fields)}) ON CONFLICT(play_key) DO UPDATE SET " + ','.join(f'{k}=excluded.{k}' for k in fields if k != 'play_key'), tuple(p.values()))
        if p['finalized']:
            self.apply_play_delta(p)
        return bool(p['finalized'])

    def finalize_play(self, play):
        return self.upsert_play(dict(play, finalized=1))

    def apply_play_delta(self, p, sign=1):
        values = tuple(sign * p[k] for k in ('counted', 'completed', 'skipped', 'listened_ms'))
        for table, key, value in (('item_stats', 'item_id', p['item_id']), ('daily_stats', 'local_day', p['local_day'])):
            self.conn.execute(f'INSERT OR IGNORE INTO {table}({key}) VALUES(?)', (value,))
            self.conn.execute(f'UPDATE {table} SET play_count=play_count+?,complete_count=complete_count+?,skip_count=skip_count+?,listened_ms=listened_ms+? WHERE {key}=?', (*values, value))
        if p['counted'] and sign > 0:
            self.conn.execute('UPDATE item_stats SET first_played_at=MIN(COALESCE(first_played_at,?),?),last_played_at=MAX(COALESCE(last_played_at,?),?) WHERE item_id=?', (p['started_at'],p['started_at'],p['started_at'],p['started_at'],p['item_id']))

    def recover_open_plays(self):
        for row in self.conn.execute('SELECT * FROM plays WHERE finalized=0 ORDER BY started_at').fetchall():
            self.finalize_play(dict(row, end_reason='interrupted'))

    def prune(self, before):
        self.conn.execute('''INSERT INTO pruned_dates(item_id,first_played_at,last_played_at)
            SELECT item_id,MIN(started_at),MAX(started_at) FROM plays
            WHERE finalized=1 AND counted=1 AND started_at<? GROUP BY item_id
            ON CONFLICT(item_id) DO UPDATE SET
              first_played_at=MIN(first_played_at,excluded.first_played_at),
              last_played_at=MAX(last_played_at,excluded.last_played_at)''', (before,))
        self.conn.execute('DELETE FROM plays WHERE finalized=1 AND started_at<?', (before,))
        self.conn.execute('''INSERT INTO meta VALUES('detail_pruned_before',?)
            ON CONFLICT(key) DO UPDATE SET value=CAST(MAX(CAST(meta.value AS INTEGER),
            CAST(excluded.value AS INTEGER)) AS TEXT)''', (str(before),))

    def clear(self, since=None):
        """Atomically clear detail and its counters; all-history also reclaims space."""
        with self.conn:
            self._clear(since)
        if since is None:
            self.reclaim_space()

    def reclaim_space(self):
        """Finish VACUUM in WAL mode; readers may temporarily defer truncation."""
        self.conn.execute('VACUUM')
        return self.conn.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()[0] == 0

    def _clear(self, since):
        if since is None:
            for table in ('plays', 'item_stats', 'daily_stats', 'pruned_dates', 'items', 'meta'):
                self.conn.execute(f'DELETE FROM {table}')
            self.conn.execute("INSERT INTO meta VALUES('tracking_since',?)", (str(int(time.time()*1000)),))
            return
        cutoff = self.conn.execute("SELECT value FROM meta WHERE key='detail_pruned_before'").fetchone()
        if cutoff and since < int(cutoff[0]):
            raise ValueError('Range includes pruned detail; clear everything instead')
        affected = set()
        for row in self.conn.execute('SELECT * FROM plays WHERE started_at>=?', (since,)).fetchall():
            if row['finalized']:
                self.apply_play_delta(row, -1)
                affected.add(row['item_id'])
        self.conn.execute('DELETE FROM plays WHERE started_at>=?', (since,))
        for item in affected:
            dates = self.conn.execute('''SELECT MIN(first_at),MAX(last_at) FROM (
                SELECT MIN(started_at) first_at,MAX(started_at) last_at FROM plays
                WHERE item_id=? AND finalized=1 AND counted=1
                UNION ALL SELECT first_played_at,last_played_at FROM pruned_dates WHERE item_id=?)''', (item, item)).fetchone()
            self.conn.execute('UPDATE item_stats SET first_played_at=?,last_played_at=? WHERE item_id=?', (*dates, item))

    def rebuild_stats(self):
        """Rebuild from retained detail only; unavailable once detail was pruned."""
        if self.conn.execute("SELECT 1 FROM meta WHERE key='detail_pruned_before'").fetchone():
            raise ValueError('Cannot rebuild lifetime statistics from pruned history')
        self.conn.execute('DELETE FROM item_stats')
        self.conn.execute('DELETE FROM daily_stats')
        for row in self.conn.execute('SELECT * FROM plays WHERE finalized=1 ORDER BY started_at').fetchall():
            self.apply_play_delta(row)
