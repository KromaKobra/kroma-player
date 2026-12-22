"""How much the listener seems to like a song or an artist, from -1 to 1. 0 is not knowing.

Each play says something, for or against, going by how it began and how it ended. That
fades to half in 45 days. A play of a song says a little about its artists too, so a song
that was never heard is worth as much as who it is by. The values are those of
design/music-personalization.md, where the plan did not decide otherwise.

What the listener has said about a song outweighs that, and does not fade. An artist is
harder to count against: it takes early skips of three different songs on two days.
"""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import NamedTuple

from .semantics import CAME_WITH, PICKED, SKIPPED_EARLY

HALF_LIFE = 45          # days
DAYS = 180              # and what is older says nothing

FINISHED, PLAYED = 1.0, .35
SKIPPED, SKIPPED_LATER = .85, .35       # before 8 seconds, and after
LATER_MS = 8000
# A song that came along with others says less for itself, and skipping it says more.
FOR = {'picked': 1.0, 'queued': .85, 'came_with': .55}
AGAINST = {'picked': .65, 'queued': .85, 'came_with': 1.0}

# For and against: what one day can add, and how much of it goes to a song's artists.
SONG_A_DAY, ARTIST_A_DAY = (2.0, 1.5), (4.0, 3.0)
ARTIST_SHARE = (.7, .25)
FIRST_ARTIST = .7       # of that, and the others share the rest
SONG_PRIOR, ARTIST_PRIOR = 2, 3         # how much it takes to be sure
QUORUM_SONGS, QUORUM_DAYS = 3, 2
SONG, ARTIST, SAID = .6, .4, {'favorite': .45, 'less': -.45}


class Heard(NamedTuple):
    song: int
    day: date
    start: str              # 'picked', 'queued' or 'came_with'
    end: str                # 'finished', 'played', 'skipped' or 'left'
    listened_ms: int


@dataclass(slots=True)
class Artist:
    """The score, and the facts it can be explained with."""
    score: float = 0.0
    plays: int = 0          # that counted, in the days that are looked at
    favorites: int = 0
    liked: float = 0.0
    disliked: float = 0.0


@dataclass(slots=True)
class Taste:
    credits: dict           # the artists of each song, the first one first
    opinions: dict = field(default_factory=dict)
    songs: dict = field(default_factory=dict)
    artists: dict = field(default_factory=dict)

    def artist(self, identifier):
        return self.artists.get(identifier) or Artist()

    def by(self, identifier):
        """The score of those a song is by."""
        return sum(share * self.artist(a).score for a, share in _shares(self.credits.get(identifier, ())))

    def song(self, identifier):
        said = SAID.get(self.opinions.get(identifier), 0)
        return max(-1.0, min(1.0, SONG*self.songs.get(identifier, 0.0) + ARTIST*self.by(identifier) + said))


def _shares(artists):
    if len(artists) == 1:
        return [(artists[0], 1.0)]
    return [(a, FIRST_ARTIST if n == 0 else (1-FIRST_ARTIST)/(len(artists)-1)) for n, a in enumerate(artists)]


def _value(play):
    if play.end == 'skipped':
        return 0.0, AGAINST[play.start] * (SKIPPED if play.listened_ms < LATER_MS else SKIPPED_LATER)
    return FOR[play.start] * {'finished': FINISHED, 'played': PLAYED}.get(play.end, 0.0), 0.0


def _score(liked, disliked, prior):
    return (liked - disliked) / (liked + disliked + prior)


def _totals(days, most, today):
    """Evidence by day as one number for and one against each: ``{(what, day): [for, against]}``."""
    totals = defaultdict(lambda: [0.0, 0.0])
    for (what, day), values in days.items():
        age = 2 ** (-max(0, (today - day).days)/HALF_LIFE)
        for side in (0, 1):
            totals[what][side] += min(most[side], values[side]) * age
    return totals


def taste(plays, credits, opinions, today):
    """What *plays* and *opinions* come to on *today*, which is the same all day long
    for the same plays. *credits* has the artists of each song."""
    songs, artists = defaultdict(lambda: [0.0, 0.0]), defaultdict(lambda: [0.0, 0.0])
    skipped = defaultdict(set)
    known = Taste(credits, opinions)
    found = defaultdict(Artist)
    for play in plays:
        if (today - play.day).days > DAYS:
            continue
        for side, value in enumerate(_value(play)):
            songs[play.song, play.day][side] += value
        for artist in credits.get(play.song, ()):
            found[artist].plays += play.end in ('finished', 'played')
            if play.end == 'skipped':
                skipped[artist].add((play.song, play.day))
    for (song, day), values in songs.items():
        for artist, share in _shares(credits.get(song, ())):
            for side in (0, 1):
                artists[artist, day][side] += share * ARTIST_SHARE[side] * min(SONG_A_DAY[side], values[side])

    known.songs = {song: _score(*both, SONG_PRIOR) for song, both in _totals(songs, SONG_A_DAY, today).items()}
    for artist, (liked, disliked) in _totals(artists, ARTIST_A_DAY, today).items():
        different, on = ({one[n] for one in skipped[artist]} for n in (0, 1))
        found[artist].liked = liked
        found[artist].disliked = disliked if len(different) >= QUORUM_SONGS and len(on) >= QUORUM_DAYS else 0.0
    # A favorite counts for its artists like a song that was picked and finished today.
    for song, opinion in opinions.items():
        for artist, share in _shares(credits.get(song, ())) if opinion == 'favorite' else ():
            found[artist].favorites += 1
            found[artist].liked += share * ARTIST_SHARE[0] * FINISHED
    for artist in found.values():
        artist.score = _score(artist.liked, artist.disliked, ARTIST_PRIOR)
    known.artists = dict(found)
    return known


def read_credits(conn):
    """The artists of every song, in the order they are credited."""
    credits = {}
    for track_id, artist_id in conn.execute('SELECT track_id,artist_id FROM library.track_artists ORDER BY track_id,position,artist_id'):
        credits.setdefault(track_id, []).append(artist_id)
    return credits


def read_taste(conn, today, credits=None):
    """`taste()` of the history and the library that *conn* is reading, see home.py."""
    from .home import _date, _day, _has_history
    plays = []
    if _has_history(conn):
        plays = [Heard(r[0], _date(r[1]), *r[2:]) for r in conn.execute(f'''
            SELECT i.library_id,p.local_day,
            CASE WHEN {PICKED} THEN 'picked' WHEN {CAME_WITH} THEN 'came_with' ELSE 'queued' END,
            CASE WHEN completed=1 THEN 'finished' WHEN counted=1 THEN 'played' WHEN {SKIPPED_EARLY} THEN 'skipped' ELSE 'left' END,
            p.listened_ms FROM history.plays p INDEXED BY plays_day JOIN history.items i USING(item_id)
            WHERE p.local_day>=? AND p.finalized=1 AND i.kind='track' AND i.library_id IS NOT NULL''',
            (_day(today-timedelta(days=DAYS)),))]
    return taste(plays, read_credits(conn) if credits is None else credits,
                 dict(tuple(r) for r in conn.execute('SELECT track_id,opinion FROM library.track_feedback')), today)


__all__ = ['Artist', 'Heard', 'Taste', 'read_credits', 'read_taste', 'taste']
