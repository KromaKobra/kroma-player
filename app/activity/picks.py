"""Picks for today and the album for today, which are chosen once a day.

What was chosen is saved with the other suggestions and read back, so neither plays
nor imports change it. A song that is deleted or that the listener wants less of drops
out of the picks, and nothing takes its place until tomorrow.
"""
from collections import Counter
from datetime import date, datetime, timedelta
from functools import cached_property
import hashlib
import math

from app.library.recording_match import recording_of, same_recording
from .home import _date, _day, _midnight
from .semantics import SKIPPED_EARLY

# Songs by artists you play, songs from long ago, and songs by artists you never played.
PLACES = (5, 4, 3)
PICKS_MIN = 4
PER_ARTIST = 2
PLAYS_MIN = 3           # before an artist is one you play, unless you have a favorite by them
SETTLED = 21            # days before "never played" says something
LEAN = 3                # how much a score counts in the draw: at 0.33 a song has e times the chance

IGNORED_DAYS, IGNORED_REST, SKIPPED_REST = 3, 30, 90
ALBUM_MIN, ALBUM_REST = 4, 14


def _ignored(seen, played, today):
    """Whether what was seen on these days has a rest. Each third day that it was
    not played on or after gives it one."""
    count, until = 0, date.min
    for day in seen:
        if day > until and (played is None or day > played):
            count += 1
            if count == IGNORED_DAYS:
                count, until = 0, day + timedelta(days=IGNORED_REST)
    return today <= until


def _local(timestamp_ms):
    return datetime.fromtimestamp(timestamp_ms/1000).date() if timestamp_ms else None


def _times(count, noun='times'):
    return 'once' if count == 1 else f'{count} {noun}'


def last_in(row, today):
    """How often a song was played, and when that was."""
    last = _local(row['last_at'])
    return f"Played {_times(row['plays'])}, last in {last:%B}" + (f' {last.year}' if last.year != today.year else '')


class Picks:
    """Both of them for one build of Home, from what personalization.py has read."""

    def __init__(self, suggestions):
        self.all, self.conn, self.today = suggestions, suggestions.conn, suggestions.today
        self.taste = suggestions.taste

    # -------------------------------------------------------- what has a rest

    @cached_property
    def _seen(self):
        """The days on which each song and album was on screen as a suggestion."""
        seen = {}
        for kind, identifier, day in self.conn.execute('''SELECT DISTINCT i.kind,i.library_id,s.local_day
                FROM history.suggestions s JOIN history.items i USING(item_id)
                WHERE s.seen_at IS NOT NULL AND i.library_id IS NOT NULL ORDER BY s.local_day'''):
            seen.setdefault((kind, identifier), []).append(_date(day))
        return seen

    @cached_property
    def _skipped(self):
        """When each song was last skipped early, as far back as that matters."""
        return dict(tuple(r) for r in self.conn.execute(f'''SELECT item_id,MAX(started_at) FROM history.plays INDEXED BY plays_time
            WHERE started_at>=? AND finalized=1 AND {SKIPPED_EARLY} GROUP BY item_id''',
            (_midnight(self.today-timedelta(days=SKIPPED_REST)),)))

    def _rests(self, row):
        return (self._skipped.get(row['item_id'], 0) > (row['last_at'] or 0)
                or _ignored(self._seen.get(('track', row['id']), ()), _local(row['last_at']), self.today))

    # ------------------------------------------------------------ the artists

    @cached_property
    def _ever(self):
        """Every play that counted, by artist."""
        return dict(tuple(r) for r in self.conn.execute('''SELECT ta.artist_id,SUM(s.play_count) FROM history.item_stats s
            JOIN history.items i USING(item_id) JOIN library.track_artists ta ON ta.track_id=i.library_id
            WHERE i.kind='track' GROUP BY ta.artist_id'''))

    @cached_property
    def _of_deleted(self):
        """The artists of songs that were played and are gone, as the history has them.

        It has them in one text with commas, and a name can have a comma of its own.
        """
        names = set()
        for (text,) in self.conn.execute('''SELECT DISTINCT i.subtitle FROM history.items i JOIN history.item_stats s USING(item_id)
                WHERE i.kind='track' AND i.library_id IS NULL AND s.play_count>0'''):
            parts = text.split(', ')
            names.update(', '.join(parts[a:b]) for a in range(len(parts)) for b in range(a+1, len(parts)+1))
        return names

    def _is_yours(self, artist):
        known = self.taste.artist(artist)
        return known.score > 0 and (known.plays >= PLAYS_MIN or known.favorites > 0)

    def _never_played(self, row):
        artists = row['quota_artists']
        return bool(artists) and not any(self._ever.get(a) or self.all.artists.get(a) in self._of_deleted for a in artists)

    def _about_artist(self, row):
        """Why a song is here because of who it is by, or nothing."""
        for artist in sorted(row['quota_artists'], key=lambda a: -self.taste.artist(a).score):
            name, favorites = self.all.artists.get(artist), self.taste.artist(artist).favorites
            lately = self.all.artist_plays.get(artist, {}).get('plays', 0)
            if name is None:
                continue
            if lately >= PLAYS_MIN:
                return f'Because you played {name} {lately} times in the last 60 days'
            if favorites:
                return f"You have {'a favorite' if favorites == 1 else f'{favorites} favorites'} by {name}"
            if self._ever.get(artist, 0) >= PLAYS_MIN:
                return f'You have played {name} {self._ever[artist]} times since {self.all.since}'
        return ''

    def why(self, row):
        """What is true of a pick now, which can be more than when it was chosen."""
        if row['plays'] >= self.all.OFTEN:
            return last_in(row, self.today)
        if about := self._about_artist(row):
            return about
        if row['plays']:
            return last_in(row, self.today)
        if self._never_played(row) and (name := self.all.artists.get(row['quota_artists'][0])):
            return f'Nothing by {name} played since {self.all.since}'
        return f'Not played since {self.all.since}'

    # --------------------------------------------------------------- the picks

    def picks(self):
        shelves, snapshot, earlier = self.all.shelves, self.all.snapshot, self.all.offered.get('picks')
        if earlier is None:
            chosen = self._draw()
            if len(chosen) < PICKS_MIN:
                return False
        else:
            rows = {row['id']: row for row in self.all.rows}
            chosen = [rows[i] for i in earlier if i in rows and i not in shelves.less]
        if not shelves.songs('picks', [row['id'] for row in chosen]):
            return False
        snapshot.explanations['picks'] = {row['id']: self.why(row) for row in chosen}
        snapshot.played['picks'] = [row['id'] for row in chosen if (row['last_at'] or 0) >= self.all.midnight]
        self.all.keep('picks', chosen)
        return True

    def _draw(self):
        elsewhere = {i for songs in self.all.offered.values() for i in songs}
        free = [row for row in self.all.available() if row['id'] not in elsewhere and not self._rests(row)]
        unplayed, long_ago = [row for row in free if not row['plays']], _day(self.today-timedelta(days=SETTLED))
        yours = [row for row in unplayed if any(map(self._is_yours, row['quota_artists']))]
        others = {row['id'] for row in unplayed} - {row['id'] for row in yours}
        strangers = [row for row in unplayed if row['id'] in others and row['created_at'] and row['created_at'] <= long_ago
                     and self._never_played(row) and all(self.taste.artist(a).score >= 0 for a in row['quota_artists'])
                     ] if self.all.age >= SETTLED else []
        order = self.all.order('picks', lambda row: math.exp(LEAN*self.taste.song(row['id'])))
        pools = [iter(sorted(pool, key=order)) for pool in (yours, self.all.often(free), strangers)]
        chosen, missing = [[] for _ in pools], 0
        # What a group is short of goes to the next one, and round to the first.
        for places in (PLACES, (0,)*len(PLACES)):
            for group, pool, own in zip(chosen, pools, places):
                missing += own
                while missing and (row := next(pool, None)):
                    if self._goes_with(row, [other for some in chosen for other in some]):
                        group.append(row)
                        missing -= 1
        # Evenly, so that the ones in view are of every kind.
        placed = [((n+.5)/len(group), kind, row) for kind, group in enumerate(chosen) for n, row in enumerate(group)]
        return [row for _, _, row in sorted(placed, key=lambda one: one[:2])]

    def _goes_with(self, row, others):
        """Not a third one by somebody, nor another version of one that is there."""
        by = Counter(artist for other in others for artist in other['quota_artists'])
        return (all(by[artist] < PER_ARTIST for artist in row['quota_artists'])
                and not any(same_recording(self._recording(row), self._recording(other)) for other in others))

    def _recording(self, row):
        return recording_of(row['title'], self.all.credit(row), row['duration_seconds'])

    # --------------------------------------------------------------- the album

    def album(self):
        rows, albums = {row['id']: row for row in self.all.rows}, {}
        for track_id, album_id in self.conn.execute('SELECT track_id,album_id FROM library.track_albums ORDER BY position,track_id'):
            if track_id in rows:
                albums.setdefault(album_id, []).append(rows[track_id])
        earlier = [i for i in self.all.albums_today if i in albums]
        chosen = earlier[0] if earlier else self._choose(albums)
        if chosen is None:
            return False
        songs = albums[chosen]
        name, cover = self.conn.execute('SELECT name,cover_hash FROM library.albums WHERE id=?', (chosen,)).fetchone()
        artists = Counter(row['artist_id'] for row in songs if row['artist_id'] in self.all.artists).most_common()
        by = self.all.artists[artists[0][0]] + (' and others' if len(artists) > 1 else '') if artists else ''
        card = dict(id=chosen, kind='album', title=name, coverHash=cover or '', subtitle=by)
        self.all.shelves.cards('album_today', [card])
        self.all.snapshot.explanations['album_today'] = {chosen: self._why_album(songs)}
        if not earlier:
            self.all.snapshot.suggestions.append(dict(
                local_day=_day(self.today), surface='album_today', reason=self._why_album(songs),
                item=dict(kind='album', library_id=chosen, title=name or '', subtitle=by)))
        return True

    def _why_album(self, songs):
        played = sum(1 for row in songs if row['plays'])
        if not played:
            return f'None of its {len(songs)} songs played since {self.all.since}'
        return f'You have played all {played} of its songs' if played == len(songs) else f'You have played {played} of its {len(songs)} songs'

    def _choose(self, albums):
        lately = {r[0] for r in self.conn.execute('''SELECT i.library_id FROM history.suggestions s JOIN history.items i USING(item_id)
            WHERE s.surface='album_today' AND s.local_day>?''', (_day(self.today-timedelta(days=ALBUM_REST)),))}
        best = None
        for album_id, songs in albums.items():
            liked = sum(self.taste.by(row['id']) for row in songs) / len(songs)
            last = _local(max(row['last_at'] or 0 for row in songs))
            if (len(songs) < ALBUM_MIN or album_id in lately or liked < 0 or ('album', album_id) in self.all.shelves.used_cards
                    or last is None and self.all.age < SETTLED
                    or _ignored(self._seen.get(('album', album_id), ()), last, self.today)):
                continue
            new = sum(1 for row in songs if not row['plays'] and row['id'] not in self.all.shelves.less) / len(songs)
            # Between equals it is a matter of the day.
            draw = hashlib.sha256(f'{self.today.isoformat()}:album:{album_id}'.encode()).digest()
            worth = round(math.exp(2*liked) * (.25+new), 6), draw, album_id
            best = max(best or worth, worth)
        return best[2] if best else None


__all__ = ['Picks', 'last_in']
