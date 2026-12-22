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

SHELF_LIMIT = 20


@dataclass(frozen=True)
class ActivityPaths:
    activity: Path
    library: Path


@dataclass
class HomeSnapshot:
    day: int = 0                                    # that it is of, as in 20261213
    #: The widgets that have something to show, from the top.
    filled: list = field(default_factory=list)
    tracks: dict = field(default_factory=dict)
    cards: dict = field(default_factory=dict)
    week: dict = field(default_factory=dict)
    artists: list = field(default_factory=list)
    hours: list = field(default_factory=list)       # 24 for each day from Monday
    explored: dict = field(default_factory=dict)
    library: list = field(default_factory=list)     # every song that can be played
    status: dict = field(default_factory=dict)
    buckets: dict = field(default_factory=dict)
    explanations: dict = field(default_factory=dict)
    #: What is suggested here for the first time today, for the recorder to keep.
    suggestions: list = field(default_factory=list)
    #: The songs of a shelf that were played today, for a shelf that keeps them.
    played: dict = field(default_factory=dict)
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


def _date(day):
    return date(day // 10000, day // 100 % 100, day % 100)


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


def build_home(paths, today=None, seed=None, include_home=True, cancel=None, widgets=None):
    """What the *widgets* of Home show, by name and from the top. All of them if None."""
    from .shelves import Shelves
    from .widgets import WIDGETS
    explicit_day = today is not None
    today = today or date.today()
    if isinstance(today, int):
        today = datetime.strptime(str(today), '%Y%m%d').date()
    # Library stashed dates use UTC, as does Search's added:30d filter.
    # Listening days retain their local-calendar meaning.
    added_today = today if explicit_day else datetime.now(timezone.utc).date()
    with open_reader(paths, cancel) as (conn, reason):
        snapshot = HomeSnapshot(day=_day(today), status=_status(conn, paths, reason), buckets=play_buckets(conn))
        if include_home:
            names = [widget.name for widget in WIDGETS] if widgets is None else widgets
            Shelves(conn, snapshot, names, today, added_today, seed, _eligible(conn)).build()
        return snapshot
