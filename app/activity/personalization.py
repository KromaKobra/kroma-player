"""Explainable, daily-stable recommendations over live library identities."""
from datetime import datetime, timedelta
import hashlib
import math

from .home import _day, _midnight, first_artist
from .semantics import PLAY_WEIGHT

RECOMMEND_MIN = 4


def _sample(pool, today, seed, key, weights=None, limit=12, per_artist=2, held=()):
    """Weighted sampling without replacement, after the songs *held* already.

    Each song has a number of its own for the day, so one that leaves the pool
    does not change where the others come.
    """
    def rank(row):
        digest = hashlib.sha256(f"{today.isoformat()}:{seed}:{key}:{row['id']}".encode()).digest()
        number = (int.from_bytes(digest[:8], 'big')+1) / 2**64
        return -math.log(number) / max(.01, weights(row) if weights else 1), row['id']

    counts, chosen = {}, []
    taken = {row['id'] for row in held}
    for row in (*held, *sorted((r for r in pool if r['id'] not in taken), key=rank)):
        artists = row.get('quota_artists') or [row['artist_id'] if row['artist_id'] is not None else ('unknown', row['id'])]
        if row['id'] in taken or all(counts.get(artist, 0) < per_artist for artist in artists):
            chosen.append(row)
            for artist in artists:
                counts[artist] = counts.get(artist, 0) + 1
            if len(chosen) == limit:
                break
    return chosen


class Suggestions:
    """The suggesting widgets of one build of Home, see shelves.py."""

    def __init__(self, shelves):
        self.shelves, self.conn, self.snapshot = shelves, shelves.conn, shelves.snapshot
        self.today = today = shelves.today
        conn, tracking = self.conn, self.snapshot.status['tracking_since']
        self.tracking_date = datetime.fromtimestamp(tracking/1000).date() if tracking else today
        self.tracked, self.age = bool(tracking), (today-self.tracking_date).days
        self.cutoff, self.midnight = _midnight(today-timedelta(days=60)), _midnight(today)
        # Lifetime counters are bounded by library size, including when detail was pruned.
        self.rows = [dict(r) for r in conn.execute(f'''SELECT t.id,t.title,t.duration_seconds,t.created_at,
            i.item_id,COALESCE(s.play_count,0) plays,COALESCE(s.complete_count,0) completes,
            s.last_played_at last_at,{first_artist('t.id')} artist_id
            FROM library.tracks t LEFT JOIN history.items i ON i.kind='track' AND i.library_id=t.id
            LEFT JOIN history.item_stats s USING(item_id) WHERE {shelves.eligible} ORDER BY t.id''')]
        credits = {}
        for track_id, artist_id in conn.execute('SELECT track_id,artist_id FROM library.track_artists ORDER BY track_id,position,artist_id'):
            credits.setdefault(track_id, []).append(artist_id)
        for row in self.rows:
            row['quota_artists'] = credits.get(row['id'], [])
        self.artists = {r[0]: r[1] for r in conn.execute('SELECT id,name FROM library.artists')}
        self.artist_plays = {r['id']: dict(r) for r in conn.execute(f'''SELECT a.id,
            COUNT(*) plays,SUM({PLAY_WEIGHT}) weight
            FROM history.plays p INDEXED BY plays_time JOIN history.items i USING(item_id)
            JOIN library.track_artists ta ON ta.track_id=i.library_id
            JOIN library.artists a ON a.id=ta.artist_id
            WHERE p.started_at>=? AND p.finalized=1 AND p.counted=1 AND i.kind='track'
            GROUP BY a.id ORDER BY weight DESC,a.id''', (self.cutoff,))}
        # What the widgets on Home have suggested today already, and why.
        self.offered = {}
        for surface, track_id, reason in conn.execute('''SELECT s.surface,i.library_id,s.reason
                FROM history.suggestions s JOIN history.items i USING(item_id)
                WHERE s.local_day=? AND i.library_id IS NOT NULL ORDER BY s.position''', (_day(today),)):
            if surface in shelves.names:
                self.offered.setdefault(surface, {})[track_id] = reason

    def available(self):
        """The songs free to suggest. One that was played today has had its turn."""
        return [r for r in self.rows if r['id'] not in self.shelves.used and r['item_id'] not in self.shelves.suppressed
                and (r['last_at'] or 0) < self.midnight]

    def recommend(self, name, pool, explain, weights=None, still=None, **kwargs):
        """Fill a shelf, keeping what is on it since earlier today where it was.

        *still* is what may stay, where that is more than *pool*. A ranking that
        shifts with every play decides which songs come in, not which have to go.
        """
        earlier = self.offered.get(name, {})
        fits = {r['id']: r for r in (pool if still is None else still)}
        elsewhere = {i for other, songs in self.offered.items() if other != name for i in songs}
        chosen = _sample([r for r in pool if r['id'] not in elsewhere], self.today, self.shelves.seed, name, weights,
                         held=[fits[i] for i in earlier if i in fits], **kwargs)
        if not self.shelves.songs(name, [r['id'] for r in chosen], RECOMMEND_MIN):
            return False
        reasons = {r['id']: earlier.get(r['id']) or explain(r) for r in chosen}
        self.snapshot.explanations[name] = reasons
        self.snapshot.suggestions += [
            dict(local_day=_day(self.today), surface=name, reason=reasons[r['id']],
                 item=dict(kind='track', library_id=r['id'], title=r['title'] or '',
                           subtitle=', '.join(self.artists[a] for a in r['quota_artists'] if a in self.artists),
                           duration_s=r['duration_seconds'] or 0))
            for r in chosen if r['id'] not in earlier]
        return True

    def rediscover(self):
        if self.age < 60:
            return False
        pool = []
        for r in self.available():
            if r['plays'] >= 4 and r['completes'] >= 2 and r['last_at'] is not None:
                days = (self.today-datetime.fromtimestamp(r['last_at']/1000).date()).days
                if days >= 45:
                    pool.append((r['plays']*min(days/45, 4), r))
        pool.sort(key=lambda pair: (-pair[0], pair[1]['id']))
        return self.recommend(
            'rediscover', [r for _, r in pool[:60]],
            lambda r: f"Played {r['plays']} times, last in {datetime.fromtimestamp(r['last_at']/1000):%B}",
            still=[r for _, r in pool])

    def overlooked(self):
        if self.age < 21:
            return False
        return self.recommend(
            'overlooked', [r for r in self.available() if not r['plays'] and r['created_at']
                           and r['created_at'] <= _day(self.today-timedelta(days=21))],
            lambda r: f'Not played since {self.tracking_date:%b %d, %Y}',
            weights=lambda r: 1+sum(self.artist_plays.get(a, {}).get('weight', 0) for a in r['quota_artists']))

    def more_from_artists(self):
        if not self.tracked:
            return False
        top = [identifier for identifier, data in self.artist_plays.items() if data['plays'] >= 5][:5]
        available, more = self.available(), []
        for row in available:
            chosen_artist = next((a for a in top if a in row['quota_artists']), None)
            if chosen_artist is not None and row['plays'] <= 1:
                more.append(dict(row, artist_id=chosen_artist))
        return self.recommend(
            'more_from_artists', more,
            lambda r: f"Because you played {self.artists[r['artist_id']]} {self.artist_plays[r['artist_id']]['plays']} times in the last 60 days",
            still=available, per_artist=3)

    def from_playlists(self):
        if not self.tracked:
            return False
        curated = {r[0] for r in self.conn.execute('''SELECT DISTINCT pt.track_id FROM library.playlist_tracks pt
            JOIN library.playlists pl ON pl.id=pt.playlist_id''')}
        since = max(self.tracking_date, self.today-timedelta(days=60))
        return self.recommend(
            'from_playlists', [r for r in self.available() if r['id'] in curated
                               and (r['last_at'] is None or r['last_at'] < self.cutoff)],
            lambda r: f'In your playlists · Not played since {since:%b %d, %Y}', per_artist=12)

    def albums(self):
        """Cards of the albums with the most songs played lately."""
        by_id, album_tracks = {r['id'] for r in self.rows}, {}
        for track_id, album_id in self.conn.execute('SELECT track_id,album_id FROM library.track_albums'):
            if track_id in by_id:
                album_tracks.setdefault(album_id, set()).add(track_id)
        heard = {r[0] for r in self.conn.execute('''SELECT DISTINCT i.library_id
            FROM history.plays p INDEXED BY plays_time JOIN history.items i USING(item_id)
            WHERE p.started_at>=? AND p.finalized=1 AND p.counted=1 AND i.kind='track' ''', (self.cutoff,))}
        albums = {r[0]: r for r in self.conn.execute('SELECT id,name,cover_hash FROM library.albums')}
        for album_id, ids in sorted(album_tracks.items(), key=lambda pair: (-len(pair[1] & heard), pair[0])):
            if len(ids) >= 4 and len(ids & heard) >= 3:
                album = albums[album_id]
                yield dict(id=album_id, kind='album', title=album[1], coverHash=album[2] or '',
                           subtitle=f'{len(ids & heard)} tracks played in the last 60 days')


def weekly_recap(conn, today, status):
    """Frozen local-day sums; never infer elapsed week length across DST."""
    end = today-timedelta(days=today.weekday())
    start = end-timedelta(days=7)
    first, last = _day(start), _day(end-timedelta(days=1))
    start_ms, end_ms = _midnight(start), _midnight(end)
    if status.get('tracking_since', 0) > start_ms or status.get('detail_pruned_before', 0) > start_ms:
        return {}
    total = conn.execute('''SELECT COALESCE(SUM(listened_ms),0),COALESCE(SUM(play_count),0)
        FROM history.daily_stats WHERE local_day BETWEEN ? AND ?''', (first, last)).fetchone()
    if total[0] < 1800000:
        return {}
    previous_start = start-timedelta(days=7)
    previous = conn.execute('''SELECT COALESCE(SUM(listened_ms),0) FROM history.daily_stats
        WHERE local_day>=? AND local_day<?''', (_day(previous_start), first)).fetchone()[0]
    complete_previous = status.get('tracking_since', 0) <= _midnight(previous_start)
    tracks = [dict(r) for r in conn.execute('''SELECT i.item_id,i.library_id id,
        COALESCE(t.title,i.title) title,COUNT(*) plays,SUM(p.listened_ms) listened_ms
        FROM history.plays p INDEXED BY plays_day JOIN history.items i USING(item_id)
        LEFT JOIN library.tracks t ON t.id=i.library_id
        WHERE p.local_day BETWEEN ? AND ? AND p.finalized=1 AND p.counted=1
        GROUP BY i.item_id ORDER BY plays DESC,listened_ms DESC,i.item_id LIMIT 5''', (first, last))]
    artists = [dict(r) for r in conn.execute(f'''SELECT COALESCE(a.name,NULLIF(i.subtitle,''),'Unknown artist') name,
        SUM(p.listened_ms) listened_ms FROM history.plays p INDEXED BY plays_day
        JOIN history.items i USING(item_id)
        LEFT JOIN library.artists a ON a.id={first_artist('i.library_id')}
        WHERE p.local_day BETWEEN ? AND ? AND p.finalized=1
        GROUP BY name ORDER BY listened_ms DESC,name LIMIT 3''', (first, last))]
    busiest = conn.execute('''SELECT local_day FROM history.daily_stats WHERE local_day BETWEEN ? AND ?
        ORDER BY listened_ms DESC,local_day LIMIT 1''', (first, last)).fetchone()
    first_heard = conn.execute('''SELECT COUNT(DISTINCT s.item_id) FROM history.item_stats s
        JOIN history.plays p ON p.item_id=s.item_id AND p.started_at=s.first_played_at
        WHERE p.local_day BETWEEN ? AND ? AND p.finalized=1 AND p.counted=1''', (first, last)).fetchone()[0]
    usage = conn.execute('''SELECT COALESCE(SUM(open_ms),0),COALESCE(SUM(foreground_ms),0)
        FROM history.daily_stats WHERE local_day BETWEEN ? AND ?''', (first, last)).fetchone()
    return dict(start=start.isoformat(), end=(end-timedelta(days=1)).isoformat(),
                listened_ms=total[0], plays=total[1], tracks=tracks, artists=artists, open_ms=usage[0], foreground_ms=usage[1],
                busiest_day=str(busiest[0]), first_heard=first_heard,
                previous_ms=previous if complete_previous else None,
                change_ms=total[0]-previous if complete_previous else None)
