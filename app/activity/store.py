"""Writer-thread operations. Callers own transactions, except clear-all VACUUM."""
import json
import sqlite3
import time
from .schema import open_database
from .catalog import CATALOG, DIAGNOSTIC_LIMIT
from .semantics import MIN_LISTEN_MS, SESSION_GAP_MS, classify


class ActivityStore:
    def __init__(self, path):
        self.conn = open_database(path)
        with self.conn:
            self.conn.execute("INSERT OR IGNORE INTO meta VALUES('tracking_since',?)", (str(int(time.time()*1000)),))

    def resolve_item(self, kind, library_id, title='', subtitle='', duration_s=0):
        row = self.conn.execute('SELECT * FROM items WHERE kind=? AND library_id=?', (kind, library_id)).fetchone()
        if row and kind == 'track' and row['duration_s'] and duration_s and abs(row['duration_s'] - duration_s) > 2:
            self.tombstone(kind, library_id)
            row = None
        if row:
            self.conn.execute('UPDATE items SET title=?,subtitle=?,duration_s=? WHERE item_id=?',
                              (title, subtitle, duration_s, row['item_id']))
            return row['item_id']
        return self.conn.execute('INSERT INTO items(kind,library_id,title,subtitle,duration_s) VALUES(?,?,?,?,?)',
                                 (kind, library_id, title, subtitle, duration_s)).lastrowid

    def tombstone(self, kind, library_id):
        if kind == 'track':
            self.conn.execute('DELETE FROM playback_failures WHERE library_id=?', (library_id,))
        self.conn.execute('UPDATE items SET library_id=NULL,removed_at=? WHERE kind=? AND library_id=?',
                          (int(time.time()*1000), kind, library_id))

    def reconcile(self, library_path):
        library = sqlite3.connect(library_path.resolve().as_uri() + '?mode=ro', uri=True)
        try:
            for kind, table in (('track', 'tracks'), ('album', 'albums'), ('artist', 'artists'), ('playlist', 'playlists')):
                items = self.conn.execute(
                    'SELECT library_id,duration_s FROM items WHERE kind=? AND library_id IS NOT NULL',
                    (kind,),
                ).fetchall()
                if items and not library.in_transaction:
                    library.execute("BEGIN")
                duration = 'duration_seconds' if kind == 'track' else '0'
                # Keep each indexed lookup within SQLite's bind-parameter limit.
                for start in range(0, len(items), 500):
                    batch = items[start:start + 500]
                    ids = [row['library_id'] for row in batch]
                    placeholders = ','.join('?' for _ in ids)
                    live = dict(library.execute(
                        f'SELECT id,{duration} FROM {table} WHERE id IN ({placeholders})', ids,
                    ))
                    for row in batch:
                        item_id = row['library_id']
                        old_duration = row['duration_s']
                        new_duration = live.get(item_id)
                        if item_id not in live or (
                            old_duration and new_duration and abs(new_duration - old_duration) > 2
                        ):
                            self.tombstone(kind, item_id)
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
            if p['counted']:
                self.conn.execute('DELETE FROM playback_failures WHERE library_id=(SELECT library_id FROM items WHERE item_id=?) AND at<?', (p['item_id'], p['started_at']))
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

    def add_suggestions(self, rows, at):
        """Keep what Home offered. A song already offered there that day stays as it was."""
        for row in rows:
            day, surface = row['local_day'], row['surface']
            self.conn.execute('''INSERT OR IGNORE INTO suggestions(local_day,surface,item_id,position,reason,made_at)
                SELECT ?,?,?,COALESCE(MAX(position)+1,0),?,? FROM suggestions WHERE local_day=? AND surface=?''',
                (day, surface, self.resolve_item(**row['item']), row['reason'], at, day, surface))

    def mark_seen(self, day, surface, kind, library_id, at):
        """Say that a suggestion was on screen. Whether that is news."""
        return self.conn.execute('''UPDATE suggestions SET seen_at=? WHERE local_day=? AND surface=? AND seen_at IS NULL
            AND item_id=(SELECT item_id FROM items WHERE kind=? AND library_id=?)''',
            (at, day, surface, kind, library_id)).rowcount > 0

    def recover_open_plays(self):
        for row in self.conn.execute('SELECT * FROM plays WHERE finalized=0 ORDER BY started_at').fetchall():
            self.finalize_play(dict(row, end_reason='interrupted'))

    def upsert_event(self, event, before=None):
        e = dict(event)
        update_only = e.pop('update_only', False)
        old = self.conn.execute('SELECT finalized FROM events WHERE op_id=?', (e['op_id'],)).fetchone() if e['op_id'] else None
        if (update_only and old is None) or (old and old[0]):
            return False
        item, context = e.pop('item', None), e.pop('context', None)
        def reference(value):
            if not value:
                return None
            if set(value) <= {'kind', 'library_id'}:
                row = self.conn.execute('SELECT item_id FROM items WHERE kind=? AND library_id=?', (value['kind'], value['library_id'])).fetchone()
                if row:
                    return row[0]
            return self.resolve_item(**value)
        e['item_id'], e['context_id'] = reference(item), reference(context)
        e['detail'] = json.dumps(e['detail'], ensure_ascii=False, sort_keys=True)
        fields = tuple(e)
        self.conn.execute(f"INSERT INTO events({','.join(fields)}) VALUES({','.join('?' for _ in fields)}) ON CONFLICT(op_id) WHERE op_id IS NOT NULL DO UPDATE SET " + ','.join(f'{k}=excluded.{k}' for k in fields if k not in ('op_id', 'at', 'local_day')), tuple(e.values()))
        if e['kind'] == 'playback.failed' and item:
            self.conn.execute('INSERT INTO playback_failures VALUES(?,?) ON CONFLICT(library_id) DO UPDATE SET at=excluded.at', (item['library_id'], e['at']))
        self.prune_events(before)
        return True

    def recover_open_events(self):
        for row in self.conn.execute('SELECT event_id,kind,detail FROM events WHERE finalized=0').fetchall():
            detail = json.loads(row['detail'])
            detail['outcome'] = 'unclean_exit' if row['kind'] == 'app.run' else 'interrupted'
            self.conn.execute('UPDATE events SET finalized=1,ok=0,detail=? WHERE event_id=?', (json.dumps(detail), row['event_id']))

    def prune_events(self, before=None):
        now = int(time.time()*1000)
        for kind, spec in CATALOG.items():
            if spec.days:
                cutoff = max(now - spec.days*86400000, before or 0)
                self.conn.execute('DELETE FROM events WHERE kind=? AND at<? AND finalized=1', (kind, cutoff))
        diagnostic_kinds = tuple(kind for kind, spec in CATALOG.items() if spec.category != 'history')
        placeholders = ','.join('?' for _ in diagnostic_kinds)
        self.conn.execute(f"""DELETE FROM events WHERE event_id IN (
            SELECT event_id FROM events WHERE kind IN ({placeholders})
            ORDER BY finalized,at DESC,event_id DESC LIMIT -1 OFFSET ?)""", (*diagnostic_kinds, DIAGNOSTIC_LIMIT))
        self.conn.execute('DELETE FROM playback_failures WHERE at<?', (now-90*86400000,))

    def diagnostics(self):
        rows = []
        for row in self.conn.execute("""SELECT at,kind,ok,detail FROM events
                WHERE ok=0 ORDER BY at DESC,event_id DESC LIMIT 50"""):
            rows.append(dict(row, detail=json.loads(row['detail'])))
        return rows

    def clear_diagnostics(self):
        for kind, spec in CATALOG.items():
            if spec.category != 'history':
                self.conn.execute('DELETE FROM events WHERE kind=?', (kind,))
        self.conn.execute('DELETE FROM playback_failures')

    def record_usage(self, rows):
        for row in rows:
            if row['open_ms'] < 0 or not 0 <= row['foreground_ms'] <= row['open_ms']:
                raise ValueError('Invalid usage interval')
            fields = tuple(row)
            inserted = self.conn.execute(f"INSERT OR IGNORE INTO usage_intervals({','.join(fields)}) VALUES({','.join('?' for _ in fields)})", tuple(row.values())).rowcount
            if inserted:
                self.conn.execute('INSERT OR IGNORE INTO daily_stats(local_day) VALUES(?)', (row['local_day'],))
                self.conn.execute('UPDATE daily_stats SET open_ms=open_ms+?,foreground_ms=foreground_ms+?,launches=launches+? WHERE local_day=?',
                    (row['open_ms'], row['foreground_ms'], row['launches'], row['local_day']))

    def _clear_usage(self, since):
        for row in self.conn.execute('SELECT * FROM usage_intervals WHERE ended_at>=?', (since,)).fetchall():
            full = row['started_at'] >= since
            removed = row['open_ms'] if full else min(row['open_ms'], row['ended_at']-since)
            foreground = row['foreground_ms'] if full else min(removed, row['foreground_ms'])
            launches = row['launches'] if full else 0
            self.conn.execute('UPDATE daily_stats SET open_ms=open_ms-?,foreground_ms=foreground_ms-?,launches=launches-? WHERE local_day=?',
                (removed, foreground, launches, row['local_day']))
            if full:
                self.conn.execute('DELETE FROM usage_intervals WHERE usage_key=?', (row['usage_key'],))
            else:
                self.conn.execute('UPDATE usage_intervals SET ended_at=?,open_ms=open_ms-?,foreground_ms=foreground_ms-? WHERE usage_key=?',
                    (since, removed, foreground, row['usage_key']))

    def prune(self, before):
        self.conn.execute('DELETE FROM usage_intervals WHERE ended_at<?', (before,))
        self.conn.execute('DELETE FROM suggestions WHERE made_at<?', (before,))
        self.prune_events(before)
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
            for table in ('plays', 'suggestions', 'item_stats', 'daily_stats', 'pruned_dates', 'usage_intervals'):
                self.conn.execute(f'DELETE FROM {table}')
            self.conn.execute("DELETE FROM events WHERE category='history'")
            self.conn.execute('UPDATE events SET item_id=NULL,context_id=NULL')
            self.conn.execute('DELETE FROM items')
            self.conn.execute("DELETE FROM meta WHERE key IN ('tracking_since','detail_pruned_before')")
            self.conn.execute("INSERT INTO meta VALUES('tracking_since',?)", (str(int(time.time()*1000)),))
            return
        cutoff = self.conn.execute("SELECT value FROM meta WHERE key='detail_pruned_before'").fetchone()
        if cutoff and since < int(cutoff[0]):
            raise ValueError('Range includes pruned detail; clear everything instead')
        self._clear_usage(since)
        self.conn.execute('DELETE FROM suggestions WHERE made_at>=?', (since,))
        self.conn.execute('UPDATE suggestions SET seen_at=NULL WHERE seen_at>=?', (since,))
        self.conn.execute("DELETE FROM events WHERE category='history' AND at>=?", (since,))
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
        self.conn.execute('UPDATE daily_stats SET play_count=0,complete_count=0,skip_count=0,listened_ms=0')
        for row in self.conn.execute('SELECT * FROM plays WHERE finalized=1 ORDER BY started_at').fetchall():
            self.apply_play_delta(row)
