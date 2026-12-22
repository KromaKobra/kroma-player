"""What the Statistics page shows for a range of days, independent of Qt.

Everything about a range is summed from the same rows of `plays`, so the parts of
a chart add up to its total. A play belongs to the day and the hour it started in,
on the clock where the listener was, which is how the history keeps it. Neither a
clock change nor a move to another time zone moves it afterwards.

Time counts every play of a second or more. Songs played are only those that
passed the threshold in semantics.py.
"""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

from .home import _date, _day, _eligible, _has_history, _midnight, first_artist, open_reader
from .semantics import CAME_WITH, LEFT_PARTWAY, PICKED, SKIPPED_EARLY

KINDS = ('week', 'month', 'year', 'all')
#: The ways a song can have started, in the order they are listed when equal.
STARTS = ('picked', 'queued', 'collection', 'list', 'autoplay')
ALBUM_MIN = 3           # songs, so that a single is not an album
GENRE_SHARE = .6        # of the time has to have a genre before genres are shown
YEAR_BARS = 24
UNPLAYED_LIMIT = 50

_START = f"""CASE WHEN {PICKED} THEN 'picked' WHEN NOT {CAME_WITH} THEN 'queued'
    WHEN context_kind IN ('album','artist','playlist') THEN 'collection'
    WHEN context_kind='autoplay' THEN 'autoplay' ELSE 'list' END"""
_HOUR = '(p.started_at + p.utc_offset_min*60000)/3600000%24'
_DAYS = 'p.local_day BETWEEN ? AND ?'


@dataclass(slots=True)
class Entry:
    """Something listening is counted under, with the songs behind it."""
    id: int | None      # in the library, or None if there is no page for it
    name: str
    subtitle: str = ''
    cover: str = ''
    listened_ms: int = 0
    plays: int = 0
    songs: list = field(default_factory=list)

    def add(self, song):
        self.listened_ms += song.listened_ms
        self.plays += song.plays
        self.songs.append(song)


@dataclass(slots=True)
class Song(Entry):
    artist_id: int | None = None
    album_id: int | None = None
    year: int | None = None


@dataclass
class StatsSnapshot:
    kind: str = 'month'
    first: date | None = None
    last: date | None = None
    began: date | None = None       # the first day there is any detail for
    earlier: bool = False           # whether there is history before this range
    later: bool = False
    unit: str = 'day'
    timeline: list = field(default_factory=list)
    focus: int = -1                 # the bar everything else is about, or -1 for all
    totals: dict = field(default_factory=dict)
    change: dict | None = None
    songs: list = field(default_factory=list)
    artists: list = field(default_factory=list)
    albums: list = field(default_factory=list)
    genres: list = field(default_factory=list)
    starts: list = field(default_factory=list)
    shuffle: dict = field(default_factory=dict)
    hours: list = field(default_factory=list)
    years: list = field(default_factory=list)
    undated_ms: int = 0
    explored: dict = field(default_factory=dict)
    suggestions: list = field(default_factory=list)
    cleared_before: date | None = None
    reason: str = ''


# ------------------------------------------------------------------ the ranges


def _next_month(day):
    return date(day.year + day.month // 12, day.month % 12 + 1, 1)


def period(kind, day):
    """The week, month or year with *day* in it, as its first and last day."""
    if kind == 'week':
        first = day - timedelta(days=day.weekday())
        return first, first + timedelta(days=6)
    if kind == 'month':
        first = day.replace(day=1)
        return first, _next_month(first) - timedelta(days=1)
    return date(day.year, 1, 1), date(day.year, 12, 31)


def _bars(kind, first, last):
    """The unit of the timeline, and the days each bar of it covers."""
    unit = 'day' if kind in ('week', 'month') or (kind == 'all' and (last - first).days < 62) else 'month'
    if kind == 'all' and (last.year - first.year)*12 + last.month - first.month >= 36:
        unit = 'year'
    bars, day = [], first
    while day <= last:
        end = min(last, day if unit == 'day' else period(unit, day)[1])
        bars.append((day, end))
        day = end + timedelta(days=1)
    return unit, bars


def _compared(kind, first, days):
    """As many days, from the start of the period before if that is long enough."""
    before = first - timedelta(days=1)
    start = period(kind, before)[0]
    if (before - start).days + 1 < days:
        start = first - timedelta(days=days)
    return start, start + timedelta(days=days-1)


# ------------------------------------------------------------------- the songs


def _songs(conn, where, values):
    """The songs heard in the plays that match, with what each adds up to."""
    rows = conn.execute(f'''SELECT heard.ms,heard.plays,i.title old_title,i.subtitle old_artist,t.id,t.title,t.cover_hash,
        t.release_date,{first_artist('t.id')} artist_id,
        (SELECT album_id FROM library.track_albums WHERE track_id=t.id ORDER BY album_position,album_id LIMIT 1) album_id
        FROM (SELECT p.item_id,SUM(p.listened_ms) ms,SUM(p.counted) plays FROM history.plays p INDEXED BY plays_day
              WHERE p.finalized=1 AND {where} GROUP BY p.item_id) heard
        JOIN history.items i ON i.item_id=heard.item_id
        LEFT JOIN library.tracks t ON i.kind='track' AND t.id=i.library_id''', values).fetchall()
    credits = defaultdict(list)
    for track, name in conn.execute('''SELECT ta.track_id,a.name FROM library.track_artists ta
            JOIN library.artists a ON a.id=ta.artist_id ORDER BY ta.track_id,ta.position,a.id'''):
        credits[track].append(name)
    return ranked([Song(
        id=r['id'], name=(r['title'] if r['id'] is not None else r['old_title']) or 'Unknown song',
        subtitle=', '.join(credits[r['id']]) if r['id'] in credits else r['old_artist'],
        cover=r['cover_hash'] or '', listened_ms=r['ms'], plays=r['plays'], artist_id=r['artist_id'],
        album_id=r['album_id'], year=(r['release_date'] or 0)//10000 or None) for r in rows])


def ranked(entries, by='time'):
    """Most listened first. By plays, leaves out what never counted as one."""
    if by == 'plays':
        return sorted((e for e in entries if e.plays), key=lambda e: (-e.plays, -e.listened_ms, e.name.casefold(), e.id or 0))
    return sorted(entries, key=lambda e: (-e.listened_ms, -e.plays, e.name.casefold(), e.id or 0))


def songs_at(paths, first, last, weekday, hour, cancel=None):
    """The songs started in one hour of the week, on any such day of the range."""
    day = first + timedelta(days=(weekday - first.weekday()) % 7)
    days = [_day(day + timedelta(days=n)) for n in range(0, (last - day).days + 1, 7)]
    with open_reader(paths, cancel) as (conn, reason):
        if reason:
            raise ValueError(reason)
        return _songs(conn, f"p.local_day IN ({','.join('?'*len(days))}) AND {_HOUR}=?", (*days, hour)) if days else []


def _artists(conn, songs):
    """Songs under the artist they are by. A deleted one goes by its name."""
    known = {r['id']: r for r in conn.execute('SELECT id,name,image_hash FROM library.artists')}
    by_name = {r['name']: r['id'] for r in known.values()}
    found = {}
    for song in songs:
        artist = song.artist_id if song.id is not None else by_name.get(song.subtitle)
        key = artist if artist in known else song.subtitle or 'Unknown artist'
        if key not in found:
            row = known.get(artist)
            found[key] = Entry(row['id'], row['name'], cover=row['image_hash'] or '') if row else Entry(None, key)
        found[key].add(song)
    return ranked(found.values())


def _albums(conn, songs):
    known = {r['id']: r for r in conn.execute('''SELECT id,name,cover_hash FROM library.albums WHERE id IN
        (SELECT album_id FROM library.track_albums GROUP BY album_id HAVING COUNT(*)>=?)''', (ALBUM_MIN,))}
    found = {}
    for song in songs:
        row = known.get(song.album_id)
        if row:
            found.setdefault(row['id'], Entry(row['id'], row['name'], cover=row['cover_hash'] or '')).add(song)
    return ranked(found.values())


def _genres(conn, songs):
    """A song with two genres counts for both, so these do not add up to the total."""
    names = defaultdict(list)
    for track, name in conn.execute('''SELECT tg.track_id,g.name FROM library.track_genres tg
            JOIN library.genres g ON g.id=tg.genre_id ORDER BY g.name'''):
        names[track].append(name)
    found = {}
    for song in songs:
        for name in names.get(song.id, ()):
            found.setdefault(name, Entry(None, name)).add(song)
    tagged = sum(song.listened_ms for song in songs if song.id in names)
    return ranked(found.values()) if tagged >= GENRE_SHARE*sum(s.listened_ms for s in songs) else []


def _years(songs):
    """Time by release year, as few enough bars to read, and what has no date.

    A little music far older than the rest shares the first bar. When it is more
    than a little, every bar is a decade.
    """
    dated = [song for song in songs if song.year]
    undated = sum(song.listened_ms for song in songs if not song.year)
    if not dated:
        return [], undated
    newest, oldest = max(s.year for s in dated), min(s.year for s in dated)
    first = max(oldest, newest - YEAR_BARS + 1)
    older = sum(song.listened_ms for song in dated if song.year < first)
    if older > .1*sum(song.listened_ms for song in dated):
        bars = {decade: Entry(None, f'{decade}s') for decade in range(oldest//10*10, newest+1, 10)}
        for song in dated:
            bars[song.year//10*10].add(song)
    else:
        bars = {year: Entry(None, str(year)) for year in range(first, newest+1)}
        if older:
            bars[first].name += ' and earlier'
        for song in dated:
            bars[max(first, song.year)].add(song)
    return list(bars.values()), undated


def explored(conn, today):
    """How much of the library has been played for as long as there is history, and some that has not."""
    tracking = _kept(conn, today)[0]
    played = "SELECT i.library_id FROM history.item_stats s JOIN history.items i USING(item_id) WHERE i.kind='track' AND s.play_count>0"
    total, heard = conn.execute(f'''SELECT COUNT(*),COALESCE(SUM(id IN ({played} AND i.library_id IS NOT NULL)),0)
        FROM library.tracks''').fetchone()
    unplayed = [r[0] for r in conn.execute(f'''SELECT t.id FROM library.tracks t WHERE {_eligible(conn)}
        AND t.id NOT IN ({played} AND i.library_id IS NOT NULL) ORDER BY RANDOM() LIMIT {UNPLAYED_LIMIT}''')]
    return dict(played=heard, total=total, since=date.fromtimestamp(tracking/1000) if tracking else today, unplayed=unplayed)


# ------------------------------------------------- what Home shows some of as well


def _kept(conn, today):
    """When tracking began and up to when detail was cleared, as stamps or 0, and the first day with any."""
    meta = {r['key']: int(r['value']) for r in conn.execute(
        "SELECT key,value FROM history.meta WHERE key IN ('tracking_since','detail_pruned_before')")}
    tracking, cleared = meta.get('tracking_since', 0), meta.get('detail_pruned_before', 0)
    since = max(tracking, cleared)
    began = date.fromtimestamp(since/1000) if since else today
    # Where the listener was when it began, the day can have been another one.
    oldest = conn.execute('SELECT MIN(local_day) FROM history.plays INDEXED BY plays_day').fetchone()[0]
    return tracking, cleared, min(began, today, _date(oldest) if oldest else today)


def _state(ms, first, last, began, today):
    """Why a bar is empty, if that is not for want of listening.

    After flying west there can be plays from a day still to come here.
    """
    return '' if ms else 'before' if last < began else 'future' if first > today else ''


def listening(conn, first, last):
    """The time of each day, and of each hour of the week from midnight on Monday."""
    by_day, by_hour = defaultdict(int), [[0]*24 for _ in range(7)]
    for r in conn.execute(f'''SELECT p.local_day day,{_HOUR} hour,SUM(p.listened_ms) ms
            FROM history.plays p INDEXED BY plays_day WHERE {_DAYS} AND p.finalized=1
            GROUP BY p.local_day,hour''', (_day(first), _day(last))):
        day = _date(r['day'])
        by_day[day] += r['ms']
        by_hour[day.weekday()][r['hour']] += r['ms']
    return by_day, by_hour


def _listened(conn, first, last):
    return conn.execute(f'''SELECT COALESCE(SUM(p.listened_ms),0) FROM history.plays p INDEXED BY plays_day
        WHERE {_DAYS} AND p.finalized=1''', (_day(first), _day(last))).fetchone()[0]


def last_days(conn, today, count=7):
    """The days up to today, and what as many before them came to if all of that is known."""
    tracking, cleared, began = _kept(conn, today)
    first, since = today - timedelta(days=count-1), max(tracking, cleared)
    by_day = listening(conn, first, today)[0]
    days = [first + timedelta(days=n) for n in range(count)]
    known = since and since <= _midnight(first - timedelta(days=count))
    return dict(days=[dict(day=day, ms=by_day[day], state=_state(by_day[day], day, day, began, today)) for day in days],
                listened_ms=sum(by_day[day] for day in days),
                before_ms=_listened(conn, first - timedelta(days=count), first - timedelta(days=1)) if known else None)


def most_played(conn, first, last):
    """The artists of those days, the most listened first."""
    return _artists(conn, _songs(conn, _DAYS, (_day(first), _day(last))))


def _suggested(conn, days):
    """How many of the suggestions of each widget were seen, and what came of them there
    on the same day. An album is played when any song is as a part of it.

    One that was played was seen, however short that was. Days from before anything was
    known to be seen are left out, or all that is known of them would be the played ones.
    """
    came_of = '''(SELECT MAX(1+p.completed) FROM history.plays p WHERE p.{0}=s.item_id AND p.local_day=s.local_day
        AND p.surface=s.surface AND p.finalized=1 AND p.counted=1)'''
    return [dict(key=r['surface'], seen=r['seen'], played=r['played'], finished=None if r['album'] else r['finished'])
            for r in conn.execute(f'''SELECT surface,MAX(album) album,COUNT(*) seen,SUM(heard>0) played,SUM(heard=2) finished FROM (
                SELECT s.surface,s.seen_at,i.kind='album' album,
                COALESCE(CASE i.kind WHEN 'album' THEN {came_of.format('context_id')} ELSE {came_of.format('item_id')} END,0) heard
                FROM history.suggestions s JOIN history.items i USING(item_id) WHERE s.local_day BETWEEN ? AND ?
                AND s.local_day>=(SELECT MIN(local_day) FROM history.suggestions WHERE seen_at IS NOT NULL))
            WHERE seen_at IS NOT NULL OR heard>0 GROUP BY surface ORDER BY seen DESC,surface''', days)]


# -------------------------------------------------------------------- the page


def build_stats(paths, kind='month', day=None, focus=None, today=None, cancel=None):
    """The page for the period with *day* in it, which is the current one if None.

    *focus* is the first day of one bar of its timeline. Everything but the
    timeline is then about that bar.
    """
    today = today or date.today()
    with open_reader(paths, cancel) as (conn, reason):
        page = StatsSnapshot(kind=kind, reason=reason)
        if not _has_history(conn):
            return page
        tracking, cleared, began = _kept(conn, today)
        since = max(tracking, cleared)
        if cleared > tracking:
            page.cleared_before = date.fromtimestamp(cleared/1000)

        day = max(began, min(day or today, today))
        first, last = (began, today) if kind == 'all' else period(kind, day)
        page.first, page.last, page.began = first, last, began
        page.earlier, page.later = first > began, last < today
        page.unit, bars = _bars(kind, first, last)
        page.focus = next((n for n, bar in enumerate(bars) if bar[0] == focus), -1)

        by_day, page.hours = listening(conn, first, last)
        for a, b in bars:
            ms = sum(by_day[a + timedelta(days=n)] for n in range((b - a).days + 1))
            page.timeline.append(dict(first=a, last=b, ms=ms, state=_state(ms, a, b, began, today)))

        # From here on, the bar that was chosen or all of them.
        if page.focus >= 0:
            first, last = bars[page.focus]
            page.hours = listening(conn, first, last)[1]
        days = (_day(first), _day(last))

        within = 'FROM history.plays p INDEXED BY plays_day WHERE p.local_day BETWEEN ? AND ? AND p.finalized=1'
        starts = {r['start']: r for r in conn.execute(f'''SELECT {_START} start,SUM(listened_ms) ms,SUM(counted) plays,
            SUM({SKIPPED_EARLY}) skipped,SUM({LEFT_PARTWAY}) partway,
            SUM(CASE WHEN shuffled IS NOT NULL THEN listened_ms ELSE 0 END) known,
            SUM(CASE WHEN shuffled=1 THEN listened_ms ELSE 0 END) shuffled {within} GROUP BY start''', days)}
        page.starts = sorted((dict(key=key, ms=starts[key]['ms']) for key in STARTS if key in starts), key=lambda s: -s['ms'])
        # Shuffle has no say in what Autoplay adds.
        lists = [starts[key] for key in ('collection', 'list') if key in starts]
        page.shuffle = dict(on_ms=sum(r['shuffled'] for r in lists), known_ms=sum(r['known'] for r in lists))

        page.songs = _songs(conn, _DAYS, days)
        page.artists = _artists(conn, page.songs)
        page.albums = _albums(conn, page.songs)
        page.genres = _genres(conn, page.songs)
        page.years, page.undated_ms = _years(page.songs)

        elapsed = max(0, (min(last, today) - max(first, began)).days + 1)
        page.totals = dict(
            listened_ms=sum(r['ms'] for r in starts.values()), plays=sum(r['plays'] for r in starts.values()),
            skipped_early=sum(r['skipped'] for r in starts.values()),
            left_partway=sum(r['partway'] for r in starts.values()),
            different=sum(song.plays > 0 for song in page.songs), once=sum(song.plays == 1 for song in page.songs),
            first_plays=conn.execute('''SELECT COUNT(DISTINCT s.item_id) FROM history.plays p INDEXED BY plays_day
                JOIN history.item_stats s ON s.item_id=p.item_id AND s.first_played_at=p.started_at
                WHERE p.local_day BETWEEN ? AND ? AND p.finalized=1 AND p.counted=1''', days).fetchone()[0],
            days=elapsed)

        if kind != 'all' and page.focus < 0 and first >= began:
            start, end = _compared(kind, first, elapsed)
            if since and since <= _midnight(start):
                page.change = dict(first=start, last=end, ms=page.totals['listened_ms'] - _listened(conn, start, end))
        page.explored = explored(conn, today)
        page.suggestions = _suggested(conn, days)
        return page


__all__ = ['KINDS', 'Entry', 'Song', 'StatsSnapshot', 'build_stats', 'explored', 'last_days', 'listening', 'most_played',
           'period', 'ranked', 'songs_at']
