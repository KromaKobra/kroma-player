"""Read-only activity queries, independent of Qt and the shared ORM session.

Library schema used here: tracks(id,title,cover_hash,created_at),
track_artists(track_id,artist_id,position), artists(id,name,image_hash),
track_albums(track_id,album_id,position), albums(id,name,cover_hash),
playlist_tracks(track_id,playlist_id,position), playlists(id,name,cover_hash).
There is currently no persisted unplayable flag in tracks. If introduced as
is_playable, the eligibility predicate excludes false values.
"""
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone
from pathlib import Path
import sqlite3

from .schema import SCHEMA_VERSION
from .semantics import PICKED, PLAY_WEIGHT, SKIPPED_EARLY

RECENT_MIN = 3
ROTATION_MIN = 5
SHELF_LIMIT = 20
CONTEXT_LIMIT = 8


@dataclass(frozen=True)
class ActivityPaths:
    activity: Path
    library: Path


@dataclass
class HomeSnapshot:
    sections: list = field(default_factory=list)
    tracks: dict = field(default_factory=dict)
    cards: dict = field(default_factory=dict)
    stats: dict = field(default_factory=dict)
    status: dict = field(default_factory=dict)
    buckets: dict = field(default_factory=dict)
    explanations: dict = field(default_factory=dict)
    #: Songs suggested here for the first time today, for the recorder to keep.
    suggestions: list = field(default_factory=list)
    recap: dict = field(default_factory=dict)


def _uri(path):
    return Path(path).resolve().as_uri() + '?mode=ro'


def _attach_history(conn, paths):
    """Add the listening history. Returns what is wrong if it cannot be read."""
    try:
        conn.execute('ATTACH DATABASE ? AS history', (_uri(paths.activity),))
        version = conn.execute('PRAGMA history.user_version').fetchone()[0]
        if version != SCHEMA_VERSION:
            raise ValueError('Unsupported activity schema')
        conn.execute('SELECT value FROM history.meta LIMIT 1').fetchone()
        for table, columns in (
            ('items', 'item_id,kind,library_id'),
            ('playback_failures', 'library_id,at'),
            ('suggestions', 'local_day,surface,item_id,position,reason'),
            ('item_stats', 'item_id,play_count'),
            ('daily_stats', 'local_day,play_count,listened_ms,open_ms,foreground_ms,launches'),
            ('plays', 'item_id,context_id,started_at,local_day,intent,start_reason,counted,skipped,finalized,listened_ms'),
        ):
            conn.execute(f'SELECT {columns} FROM history.{table} LIMIT 0')
    except (sqlite3.Error, ValueError):
        if any(r[1] == 'history' for r in conn.execute('PRAGMA database_list')):
            conn.execute('DETACH DATABASE history')
        return 'Listening history is unavailable. Your library is still ready to play.'
    return ''


@contextmanager
def open_reader(paths, cancel=None, history=True):
    """The library, and the listening history unless *history* is false."""
    conn = sqlite3.connect(':memory:', timeout=1, uri=True)
    conn.row_factory = sqlite3.Row
    if cancel:
        conn.set_progress_handler(lambda: int(cancel()), 1000)
    try:
        conn.execute('ATTACH DATABASE ? AS library', (_uri(paths.library),))
        reason = _attach_history(conn, paths) if history else ''
        conn.execute('PRAGMA query_only=ON')
        conn.execute('BEGIN')
        yield conn, reason
    finally:
        conn.close()


def _has_history(conn):
    return any(r[1] == 'history' for r in conn.execute('PRAGMA database_list'))


def _eligible(conn, alias='t'):
    columns = {r[1] for r in conn.execute('PRAGMA library.table_info(tracks)')}
    eligible = f'{alias}.is_playable=1' if 'is_playable' in columns else '1=1'
    if _has_history(conn):
        eligible += f' AND NOT EXISTS (SELECT 1 FROM history.playback_failures f WHERE f.library_id={alias}.id)'
    return eligible


def first_artist(track):
    """SQL for the artist a song is by, where *track* is SQL for its id.

    Listening time goes to this one alone, so that shares of it add up.
    """
    return (f'(SELECT artist_id FROM library.track_artists WHERE track_id={track}'
            ' ORDER BY position,artist_id LIMIT 1)')


def play_buckets(conn):
    if not _has_history(conn):
        return {}
    return {r[0]: -3 if r[1] >= 10 else -2 if r[1] >= 3 else -1
            for r in conn.execute('''SELECT i.library_id,s.play_count
                FROM history.item_stats s JOIN history.items i USING(item_id)
                JOIN library.tracks t ON t.id=i.library_id
                WHERE i.kind='track' AND s.play_count>0''')}


def _day(value):
    return int(value.strftime('%Y%m%d'))


def _midnight(value):
    return int(datetime.combine(value, time.min).astimezone().timestamp() * 1000)


def _status(conn, paths, reason):
    meta = dict(conn.execute('SELECT key,value FROM history.meta')) if _has_history(conn) else {}
    size = 0
    for suffix in ('', '-wal'):
        try:
            size += Path(str(paths.activity) + suffix).stat().st_size
        except OSError:
            pass
    return dict(tracking_since=int(meta.get('tracking_since', 0)), database_bytes=size,
                detail_pruned_before=int(meta.get('detail_pruned_before', 0)), reason=reason)


def build_home(paths, today=None, seed=None, include_home=True, cancel=None):
    """Bounded history windows and daily-seeded, explainable recommendations."""
    explicit_day = today is not None
    today = today or date.today()
    if isinstance(today, int):
        today = datetime.strptime(str(today), '%Y%m%d').date()
    # Library stashed dates use UTC, as does Search's added:30d filter.
    # Listening days retain their local-calendar meaning.
    added_today = today if explicit_day else datetime.now(timezone.utc).date()
    with open_reader(paths, cancel) as (conn, reason):
        snapshot = HomeSnapshot(status=_status(conn, paths, reason), buckets=play_buckets(conn))
        if not include_home:
            return snapshot
        eligible = _eligible(conn)
        used = set()

        def shelf(key, title, ids, minimum=1):
            ids = [i for i in ids if i not in used][:SHELF_LIMIT]
            if len(ids) >= minimum:
                snapshot.tracks[key] = ids
                snapshot.sections.append(dict(key=key, title=title, kind='tracks', count=len(ids)))
                used.update(ids)

        if _has_history(conn):
            contexts = []
            for row in conn.execute('''SELECT i.kind,i.library_id,MAX(p.started_at) last_at
                    FROM history.plays p INDEXED BY plays_time JOIN history.items i ON i.item_id=p.context_id
                    WHERE p.started_at>=? AND p.counted=1 AND p.finalized=1
                    AND i.library_id IS NOT NULL GROUP BY i.item_id ORDER BY last_at DESC,i.item_id DESC''',
                    (_midnight(today - timedelta(days=30)),)):
                kind, library_id = row['kind'], row['library_id']
                if kind not in ('album', 'artist', 'playlist'):
                    continue
                table, join_table = {'album': ('albums', 'track_albums'),
                                     'artist': ('artists', 'track_artists'),
                                     'playlist': ('playlists', 'playlist_tracks')}[kind]
                count = conn.execute(f'''SELECT COUNT(DISTINCT t.id) FROM library.{join_table} j
                    JOIN library.tracks t ON t.id=j.track_id WHERE j.{kind}_id=? AND {eligible}''', (library_id,)).fetchone()[0]
                cover = 'image_hash' if kind == 'artist' else 'cover_hash'
                entity = conn.execute(f'SELECT name,{cover} FROM library.{table} WHERE id=?', (library_id,)).fetchone()
                if entity and count >= 3:
                    contexts.append(dict(id=library_id, kind=kind, title=entity[0], coverHash=entity[1] or '',
                                         subtitle=f'{count} tracks'))
                if len(contexts) == CONTEXT_LIMIT:
                    break
            if contexts:
                snapshot.cards['jump_back_in'] = contexts
                snapshot.sections.append(dict(key='jump_back_in', title='Jump back in', kind='cards', count=len(contexts)))

            recent = conn.execute(f'''SELECT t.id,MAX(p.started_at) last_at FROM history.plays p INDEXED BY plays_time
                JOIN history.items i USING(item_id) JOIN library.tracks t ON t.id=i.library_id
                WHERE p.started_at>=? AND p.finalized=1 AND p.counted=1 AND i.kind='track' AND {eligible}
                GROUP BY t.id ORDER BY last_at DESC,t.id LIMIT 20''', (_midnight(today-timedelta(days=60)),))
            shelf('recently_played', 'Recently played', [r[0] for r in recent], RECENT_MIN)

            # A skip is never a dislike. Only repeated passive skips, with no
            # subsequent counted play, temporarily suppress recommendations.
            passive_skip = f'({SKIPPED_EARLY} AND NOT {PICKED})'
            suppressed = {r[0] for r in conn.execute(f'''SELECT item_id FROM history.plays INDEXED BY plays_time
                WHERE started_at>=? AND finalized=1 GROUP BY item_id
                HAVING SUM({passive_skip})>=2
                AND COALESCE(MAX(CASE WHEN counted=1 THEN started_at END),0)
                    < MAX(CASE WHEN {passive_skip} THEN started_at ELSE 0 END)''',
                (_midnight(today-timedelta(days=14)),))}
            rotation = conn.execute(f'''SELECT t.id,i.item_id,
                3*COUNT(DISTINCT p.local_day)+SUM({PLAY_WEIGHT}) score
                FROM history.plays p INDEXED BY plays_time JOIN history.items i USING(item_id)
                JOIN library.tracks t ON t.id=i.library_id
                WHERE p.started_at>=? AND p.finalized=1 AND p.counted=1 AND i.kind='track' AND {eligible}
                GROUP BY i.item_id HAVING COUNT(*)>=3 AND COUNT(DISTINCT p.local_day)>=2
                ORDER BY score DESC,MAX(p.started_at) DESC,t.id''', (_midnight(today-timedelta(days=28)),))
            shelf('on_rotation', 'On rotation', [r[0] for r in rotation if r[1] not in suppressed], ROTATION_MIN)

        added = conn.execute(f'''SELECT t.id FROM library.tracks t WHERE t.created_at>=? AND {eligible}
            ORDER BY t.created_at DESC,t.id DESC LIMIT 60''', (_day(added_today-timedelta(days=30)),))
        shelf('recently_added', 'Recently added', [r[0] for r in added])
        if _has_history(conn):
            from .personalization import add_personalization, weekly_recap
            add_personalization(conn, snapshot, today, seed, used, suppressed, shelf, eligible)
            snapshot.recap = weekly_recap(conn, today, snapshot.status)

        monday = _day(today-timedelta(days=today.weekday()))
        stats = dict(today_ms=0, week_ms=0, plays=0, distinct_tracks=0, top_artist='', open_ms=0, foreground_ms=0, launches=0)
        if _has_history(conn):
            totals = conn.execute('''SELECT COALESCE(SUM(listened_ms),0),COALESCE(SUM(play_count),0),
                COALESCE(SUM(CASE WHEN local_day=? THEN listened_ms ELSE 0 END),0)
                FROM history.daily_stats WHERE local_day BETWEEN ? AND ?''', (_day(today), monday, _day(today))).fetchone()
            stats.update(week_ms=totals[0], plays=totals[1], today_ms=totals[2])
            usage = conn.execute('SELECT COALESCE(SUM(open_ms),0),COALESCE(SUM(foreground_ms),0),COALESCE(SUM(launches),0) FROM history.daily_stats WHERE local_day BETWEEN ? AND ?', (monday, _day(today))).fetchone()
            stats.update(open_ms=usage[0], foreground_ms=usage[1], launches=usage[2])
            stats['distinct_tracks'] = conn.execute('''SELECT COUNT(DISTINCT item_id) FROM history.plays INDEXED BY plays_day
                WHERE local_day BETWEEN ? AND ? AND finalized=1 AND counted=1''', (monday, _day(today))).fetchone()[0]
            artist = conn.execute(f'''SELECT a.name,SUM(p.listened_ms) total FROM history.plays p INDEXED BY plays_day
                JOIN history.items i USING(item_id) JOIN library.artists a ON a.id={first_artist('i.library_id')}
                WHERE p.local_day BETWEEN ? AND ? AND p.finalized=1 AND i.kind='track'
                GROUP BY a.id ORDER BY total DESC,a.id LIMIT 1''', (monday, _day(today))).fetchone()
            stats['top_artist'] = artist[0] if artist else ''
        snapshot.stats = stats
        return snapshot
