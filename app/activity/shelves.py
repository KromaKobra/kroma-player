"""What each widget of Home has to show.

The widgets are built from the top down, because a song or an album that is in
one of them is left out of those below it. One that is not on Home is not built,
and what it would have had is free for the others.

Two of them are chosen for the whole day. Once they are, they come before all others.
"""
from datetime import timedelta
from functools import cached_property

from .home import SHELF_LIMIT, _day, _has_history, _midnight
from .personalization import Suggestions, weekly_recap
from .semantics import PICKED, PLAY_WEIGHT, SKIPPED_EARLY
from .stats import explored, last_days, listening, most_played
from .widgets import BY_NAME

RECENT_MIN = 3
ROTATION_MIN = 5
CONTEXT_LIMIT = 8
WEEKS = 4       # of hours and artists: every weekday is in it as often as the others
ARTIST_LIMIT = 5


class Shelves:
    def __init__(self, conn, snapshot, names, today, added_today, seed, eligible):
        self.conn, self.snapshot, self.today, self.added_today = conn, snapshot, today, added_today
        self.names, self.seed, self.eligible = [name for name in names if name in BY_NAME], seed, eligible
        self.used, self.used_cards = set(), set()

    def build(self):
        names, filled = self.names, set()
        if not _has_history(self.conn):     # Home still has what the library knows
            names = [name for name in names if name in ('continue_listening', 'recently_added', 'favorites')]
        elif 'picks' in names or 'album_today' in names:
            names = sorted(names, key=lambda name: not self.suggestions.chosen(name))
        for name in names:
            if getattr(self, name)():
                filled.add(name)
        self.snapshot.filled += [name for name in self.names if name in filled]

    def songs(self, name, ids, minimum=1):
        ids = [i for i in ids if i not in self.used][:SHELF_LIMIT]
        if len(ids) < minimum:
            return False
        self.snapshot.tracks[name] = ids
        self.used.update(ids)
        return True

    def cards(self, name, found):
        """*found* gives cards for as long as there is room for them."""
        cards = []
        for card in found:
            if (card['kind'], card['id']) not in self.used_cards:
                cards.append(card)
                if len(cards) == CONTEXT_LIMIT:
                    break
        if cards:
            self.snapshot.cards[name] = cards
            self.used_cards.update((card['kind'], card['id']) for card in cards)
        return bool(cards)

    # ---------------------------------------------------------- from the library

    def continue_listening(self):
        self.snapshot.library = [r[0] for r in self.conn.execute(
            f'SELECT t.id FROM library.tracks t WHERE {self.eligible} ORDER BY t.id')]
        return bool(self.snapshot.library)

    def recently_added(self):
        added = self.conn.execute(f'''SELECT t.id FROM library.tracks t WHERE t.created_at>=? AND {self.eligible}
            ORDER BY t.created_at DESC,t.id DESC LIMIT 60''', (_day(self.added_today-timedelta(days=30)),))
        return self.songs('recently_added', [r[0] for r in added])

    def favorites(self):
        """All of them, also those that are elsewhere on Home."""
        favorites = [r[0] for r in self.conn.execute(f'''SELECT t.id
            FROM library.track_feedback f JOIN library.tracks t ON t.id=f.track_id
            WHERE f.opinion='favorite' AND {self.eligible} ORDER BY f.changed_at DESC,t.id DESC''')]
        if favorites:
            self.snapshot.tracks['favorites'] = favorites
        return bool(favorites)

    @cached_property
    def less(self):
        """The songs that the listener wants less of."""
        return {r[0] for r in self.conn.execute("SELECT track_id FROM library.track_feedback WHERE opinion='less'")}

    # -------------------------------------------------------- what was played lately

    def jump_back_in(self):
        return self.cards('jump_back_in', self._contexts())

    def _contexts(self):
        for row in self.conn.execute('''SELECT i.kind,i.library_id,MAX(p.started_at) last_at
                FROM history.plays p INDEXED BY plays_time JOIN history.items i ON i.item_id=p.context_id
                WHERE p.started_at>=? AND p.counted=1 AND p.finalized=1
                AND i.library_id IS NOT NULL GROUP BY i.item_id ORDER BY last_at DESC,i.item_id DESC''',
                (_midnight(self.today - timedelta(days=30)),)):
            kind, library_id = row['kind'], row['library_id']
            if kind not in ('album', 'artist', 'playlist'):
                continue
            table, join_table = {'album': ('albums', 'track_albums'),
                                 'artist': ('artists', 'track_artists'),
                                 'playlist': ('playlists', 'playlist_tracks')}[kind]
            count = self.conn.execute(f'''SELECT COUNT(DISTINCT t.id) FROM library.{join_table} j
                JOIN library.tracks t ON t.id=j.track_id WHERE j.{kind}_id=? AND {self.eligible}''', (library_id,)).fetchone()[0]
            cover = 'image_hash' if kind == 'artist' else 'cover_hash'
            entity = self.conn.execute(f'SELECT name,{cover} FROM library.{table} WHERE id=?', (library_id,)).fetchone()
            if entity and count >= 3:
                yield dict(id=library_id, kind=kind, title=entity[0], coverHash=entity[1] or '', subtitle=f'{count} tracks')

    def recently_played(self):
        recent = self.conn.execute(f'''SELECT t.id,MAX(p.started_at) last_at FROM history.plays p INDEXED BY plays_time
            JOIN history.items i USING(item_id) JOIN library.tracks t ON t.id=i.library_id
            WHERE p.started_at>=? AND p.finalized=1 AND p.counted=1 AND i.kind='track' AND {self.eligible}
            GROUP BY t.id ORDER BY last_at DESC,t.id LIMIT 20''', (_midnight(self.today-timedelta(days=60)),))
        return self.songs('recently_played', [r[0] for r in recent], RECENT_MIN)

    @cached_property
    def suppressed(self):
        """Items to leave alone for now.

        A skip is never a dislike. Only repeated passive skips, with no subsequent
        counted play, temporarily suppress recommendations.
        """
        passive_skip = f'({SKIPPED_EARLY} AND NOT {PICKED})'
        return {r[0] for r in self.conn.execute(f'''SELECT item_id FROM history.plays INDEXED BY plays_time
            WHERE started_at>=? AND finalized=1 GROUP BY item_id
            HAVING SUM({passive_skip})>=2
            AND COALESCE(MAX(CASE WHEN counted=1 THEN started_at END),0)
                < MAX(CASE WHEN {passive_skip} THEN started_at ELSE 0 END)''',
            (_midnight(self.today-timedelta(days=14)),))}

    def on_rotation(self):
        rotation = self.conn.execute(f'''SELECT t.id,i.item_id,
            3*COUNT(DISTINCT p.local_day)+SUM({PLAY_WEIGHT}) score
            FROM history.plays p INDEXED BY plays_time JOIN history.items i USING(item_id)
            JOIN library.tracks t ON t.id=i.library_id
            WHERE p.started_at>=? AND p.finalized=1 AND p.counted=1 AND i.kind='track' AND {self.eligible}
            GROUP BY i.item_id HAVING COUNT(*)>=3 AND COUNT(DISTINCT p.local_day)>=2
            ORDER BY score DESC,MAX(p.started_at) DESC,t.id''', (_midnight(self.today-timedelta(days=28)),))
        return self.songs('on_rotation', [r[0] for r in rotation if r[1] not in self.suppressed and r[0] not in self.less],
                          ROTATION_MIN)

    # ------------------------------------------------------------- what is suggested

    @cached_property
    def suggestions(self):
        return Suggestions(self)

    def picks(self):
        return self.suggestions.daily.picks()

    def album_today(self):
        return self.suggestions.daily.album()

    def rediscover(self):
        return self.suggestions.rediscover()

    def overlooked(self):
        return self.suggestions.overlooked()

    def more_from_artists(self):
        return self.suggestions.more_from_artists()

    def from_playlists(self):
        return self.suggestions.from_playlists()

    def albums_on_rotation(self):
        return self.cards('albums_on_rotation', self.suggestions.albums())

    # ------------------------------------------------------------------ in figures

    @cached_property
    def _listened(self):
        """Whether there is anything to draw a chart of, now or once."""
        return self.conn.execute('SELECT EXISTS(SELECT 1 FROM history.daily_stats WHERE listened_ms>0)').fetchone()[0] == 1

    @property
    def _weeks(self):
        return self.today - timedelta(days=7*WEEKS-1), self.today

    def last_7_days(self):
        self.snapshot.week = last_days(self.conn, self.today) if self._listened else {}
        return self._listened

    def weekly_recap(self):
        self.snapshot.recap = weekly_recap(self.conn, self.today, self.snapshot.status)
        return bool(self.snapshot.recap)

    def top_artists(self):
        self.snapshot.artists = most_played(self.conn, *self._weeks)[:ARTIST_LIMIT]
        return bool(self.snapshot.artists)

    def when_you_listen(self):
        self.snapshot.hours = listening(self.conn, *self._weeks)[1]
        return any(map(any, self.snapshot.hours))

    def library_explored(self):
        self.snapshot.explored = explored(self.conn, self.today)
        return self.snapshot.explored['total'] > 0


__all__ = ['Shelves']
