"""Read-only history paging and streaming JSON export, independent of Qt."""
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import tempfile
import time

from .home import open_reader, _has_history, _status
from .schema import SCHEMA_VERSION

SELECT_PLAYS = '''SELECT p.*,t.id library_id,
    COALESCE(t.title,i.title) title,COALESCE((SELECT GROUP_CONCAT(name, ', ') FROM (
        SELECT a.name FROM library.track_artists ta JOIN library.artists a ON a.id=ta.artist_id
        WHERE ta.track_id=t.id ORDER BY ta.position,a.id)),i.subtitle,'') artist,
    COALESCE(ca.name,cr.name,cp.name,c.title,'') context_title FROM history.plays p INDEXED BY plays_history
    JOIN history.items i ON i.item_id=p.item_id
    LEFT JOIN library.tracks t ON t.id=i.library_id
    LEFT JOIN history.items c ON c.item_id=p.context_id
    LEFT JOIN library.albums ca ON c.kind='album' AND ca.id=c.library_id
    LEFT JOIN library.artists cr ON c.kind='artist' AND cr.id=c.library_id
    LEFT JOIN library.playlists cp ON c.kind='playlist' AND cp.id=c.library_id'''


def history_page(paths, cursor=None, limit=100, cancel=None):
    limit = max(1, min(int(limit), 200))
    with open_reader(paths, cancel) as (conn, reason):
        if reason or not _has_history(conn):
            raise ValueError(reason or 'Listening history is unavailable.')
        clause, params = '', []
        if cursor:
            clause = ' AND p.started_at<=? AND (p.started_at<? OR p.play_key<?)'
            params = [cursor[0], cursor[0], cursor[1]]
        rows = conn.execute(SELECT_PLAYS + ' WHERE p.finalized=1' + clause +
            ' ORDER BY p.started_at DESC,p.play_key DESC LIMIT ?', (*params, limit+1)).fetchall()
        more = len(rows) > limit
        result = []
        for row in rows[:limit]:
            local = datetime.fromtimestamp(row['started_at']/1000, timezone.utc) + timedelta(minutes=row['utc_offset_min'])
            result.append(dict(playKey=row['play_key'], trackId=row['library_id'], title=row['title'],
                artist=row['artist'], startedAt=row['started_at'], when=local.strftime('%b %d, %Y · %H:%M'),
                localDay=row['local_day'], listenedMs=row['listened_ms'], outcome='skipped' if row['skipped'] else row['outcome'],
                contextKind=row['context_kind'] or '', contextTitle=row['context_title'] or '', intent=row['intent'],
                removed=row['library_id'] is None))
        cursor = [result[-1]['startedAt'], result[-1]['playKey']] if result else cursor
        return dict(rows=result, cursor=cursor, more=more)


def export_history(paths, destination, cancel=None):
    """Atomic, cancellable export of one consistent snapshot, with bounded memory."""
    destination = Path(destination).expanduser().absolute()
    if destination.suffix.lower() != '.json':
        raise ValueError('Choose a JSON file for history export.')
    protected = {Path(paths.activity).resolve(), Path(paths.library).resolve()}
    managed = [Path(paths.activity).resolve().parent, Path(paths.library).resolve().parent]
    if destination.resolve() in protected or any(parent.name == '.data' and destination.resolve().is_relative_to(parent) for parent in managed):
        raise ValueError('Choose a file outside the activity and library databases.')
    temp_path = None
    try:
        with open_reader(paths, cancel) as (conn, reason):
            if reason or not _has_history(conn):
                raise ValueError(reason or 'Listening history is unavailable.')
            status = _status(conn, paths, '')
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=destination.parent,
                    prefix='.'+destination.name+'.', suffix='.part', delete=False) as out:
                temp_path = Path(out.name)
                header = dict(format_version=1, activity_schema=SCHEMA_VERSION,
                    exported_at=int(time.time()*1000), tracking_since=status['tracking_since'],
                    detail_pruned_before=status['detail_pruned_before'])
                out.write(json.dumps(header, ensure_ascii=False)[:-1])
                queries = {
                    'items': '''SELECT * FROM history.items WHERE item_id IN (
                        SELECT item_id FROM history.plays WHERE finalized=1 UNION SELECT context_id FROM history.plays WHERE finalized=1
                        UNION SELECT item_id FROM history.item_stats
                        UNION SELECT item_id FROM history.suggestions
                        UNION SELECT item_id FROM history.events WHERE category='history' AND finalized=1
                        UNION SELECT context_id FROM history.events WHERE category='history' AND finalized=1)''',
                    'plays': 'SELECT * FROM history.plays WHERE finalized=1 ORDER BY started_at,play_key',
                    'daily_stats': 'SELECT * FROM history.daily_stats ORDER BY local_day',
                    'usage_intervals': 'SELECT * FROM history.usage_intervals ORDER BY started_at,usage_key',
                    'item_stats': 'SELECT * FROM history.item_stats ORDER BY item_id',
                    'suggestions': 'SELECT * FROM history.suggestions ORDER BY local_day,surface,position',
                    # Said and not observed, so it is kept with the library.
                    'track_feedback': '''SELECT f.track_id,t.title,(SELECT GROUP_CONCAT(name, ', ') FROM (
                        SELECT a.name FROM library.track_artists ta JOIN library.artists a ON a.id=ta.artist_id
                        WHERE ta.track_id=t.id ORDER BY ta.position,a.id)) artist,f.opinion,f.changed_at
                        FROM library.track_feedback f JOIN library.tracks t ON t.id=f.track_id ORDER BY f.changed_at,f.track_id''',
                    'events': "SELECT * FROM history.events WHERE category='history' AND finalized=1 ORDER BY at,event_id",
                }
                for name, sql in queries.items():
                    out.write(',\n'+json.dumps(name)+':[')
                    separator = ''
                    for row in conn.execute(sql):
                        if cancel and cancel():
                            raise InterruptedError('History export cancelled.')
                        value = dict(row)
                        if name == 'events':
                            value['detail'] = json.loads(value['detail'])
                        out.write(separator+json.dumps(value, ensure_ascii=False))
                        separator = ',\n'
                    out.write(']')
                out.write('}\n')
                out.flush()
                os.fsync(out.fileno())
            if cancel and cancel():
                raise InterruptedError('History export cancelled.')
            os.replace(temp_path, destination)
            temp_path = None
        return str(destination)
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)
