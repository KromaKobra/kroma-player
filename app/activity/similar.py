"""What Autoplay plays when an album or a playlist ends.

Songs from the library that share an artist, a genre or a playlist with the
songs that have just been played. They are matched on tags, so a quiet album is
followed by quiet songs whatever else was played this week. Listening history
only keeps out what was heard in the last day, and settles close calls.

How alike two things are is worked out from 0 to 1 for each of the three, and
added up:

* **Artist:** how much of the album or playlist the song's artist is on,
  against the artist who is on most of it.
* **Genre:** how well the genres match, counting those most of the songs have
  for more. A genre the others do not have counts against a song.
* **Playlists:** how much of them is on the same playlist, and how much of that
  playlist they are. One that holds everything says nothing.
"""
from __future__ import annotations

import math
import random
import time
from collections import Counter, defaultdict
from typing import Callable, Iterable, NamedTuple, Optional

from app.library.recording_match import Recording, recording_of, same_recording

from .home import ActivityPaths, _eligible, _has_history, open_reader

LIMIT = 20
#: How many of those may be by one artist, for as long as there are others.
PER_ARTIST = 5

#: How much chance and a liking for the artist can add to a match. Enough to
#: decide between songs that are about as similar, so that the same album is not
#: always followed by the same songs, and too little to decide anything else.
CHANCE, LIKING = 0.2, 0.1

DAY_MS = 24 * 60 * 60 * 1000
#: How far back a liking for an artist goes. The same as on Home.
LIKING_DAYS = 60


class Similar(NamedTuple):
    ids: list[int]
    more: bool  #: whether there would have been others


def find_similar(
    paths: ActivityPaths,
    like: frozenset[int],
    without: frozenset[int],
    *,
    use_history: bool,
    only: Optional[frozenset[int]] = None,
    limit: int = LIMIT,
    rng: Optional[random.Random] = None,
    now: Optional[float] = None,
    cancel: Optional[Callable[[], bool]] = None,
) -> Similar:
    """Find songs similar to *like*, in no particular order.

    *without* is what not to come up with, in this release or another. *only*
    limits it to certain songs. Without *use_history* the file with the
    listening history is not opened at all.
    """
    rng = rng or random.Random()
    with open_reader(paths, cancel, history=use_history) as (conn, _reason):
        artists = _groups(conn, "SELECT track_id,artist_id FROM library.track_artists")
        scores = _scores(conn, like, artists)
        allowed = {row[0] for row in conn.execute(
            f"SELECT t.id FROM library.tracks t WHERE {_eligible(conn)}")}
        allowed -= without
        if only is not None:
            allowed &= only
        liking: dict[int, float] = {}
        if _has_history(conn):
            today = int((time.time() if now is None else now) * 1000)
            allowed -= _played_since(conn, today - DAY_MS)
            liking = _liking(conn, today - LIKING_DAYS * DAY_MS)

        ranked = []
        for track_id in sorted(allowed & scores.keys()):
            liked = max((liking.get(a, 0.0) for a in artists.get(track_id, ())), default=0.0)
            extra = 1 + CHANCE * rng.random() + LIKING * liked
            ranked.append((-scores[track_id] * extra, track_id))
        ranked.sort()
        return _pick([track_id for _, track_id in ranked], artists, _Recordings(conn, without), limit)


def _groups(conn, query: str) -> dict[int, list[int]]:
    """The second column of *query*, collected by the first."""
    found = defaultdict(list)
    for member, group in conn.execute(query):
        found[member].append(group)
    return found


def _scores(conn, like: frozenset[int], artists: dict[int, list[int]]) -> dict[int, float]:
    """How similar each song is to *like*, for the ones that are at all."""
    scores: dict[int, float] = defaultdict(float)

    credited = Counter(a for track_id in like for a in artists.get(track_id, ()))
    if credited:
        most = max(credited.values())
        for track_id, theirs in artists.items():
            shared = max(credited[a] for a in theirs)
            if shared:
                # The root, because a playlist's second artist still belongs in it.
                scores[track_id] += math.sqrt(shared / most)

    genres = _groups(conn, "SELECT track_id,genre_id FROM library.track_genres")
    tagged = Counter(g for track_id in like for g in genres.get(track_id, ()))
    length = math.sqrt(sum(n * n for n in tagged.values()))
    for track_id, theirs in genres.items() if tagged else ():
        shared = sum(tagged[g] for g in theirs)
        if shared:
            scores[track_id] += shared / (length * math.sqrt(len(theirs)))

    playlists = _groups(conn, "SELECT DISTINCT playlist_id,track_id FROM library.playlist_tracks")
    together: dict[int, float] = defaultdict(float)
    for members in playlists.values():
        shared = sum(track_id in like for track_id in members)
        if shared:
            for track_id in members:
                together[track_id] += shared / math.sqrt(len(members) * len(like))
    for track_id, much in together.items():
        scores[track_id] += min(1.0, much)
    return scores


def _played_since(conn, when: int) -> set[int]:
    """What has been played since, for however short a time."""
    return {row[0] for row in conn.execute("""SELECT DISTINCT i.library_id
        FROM history.plays p INDEXED BY plays_time JOIN history.items i USING(item_id)
        WHERE p.started_at>=? AND i.kind='track' AND i.library_id IS NOT NULL""", (when,))}


def _liking(conn, since: int) -> dict[int, float]:
    """How much each artist has been played, from 0 to 1 for the most played.

    A song that came along with others says less than one that was picked.
    """
    plays = dict(conn.execute("""SELECT ta.artist_id,
        SUM(CASE WHEN p.intent='context' THEN 0.5 ELSE 1 END)
        FROM history.plays p INDEXED BY plays_time JOIN history.items i USING(item_id)
        JOIN library.track_artists ta ON ta.track_id=i.library_id
        WHERE p.started_at>=? AND p.finalized=1 AND p.counted=1 AND i.kind='track'
        GROUP BY ta.artist_id""", (since,)))
    most = math.log1p(max(plays.values(), default=0))
    return {artist: math.log1p(count) / most for artist, count in plays.items()}


class _Recordings:
    """Which recordings there are already, whatever release they are from."""

    def __init__(self, conn, taken: Iterable[int]) -> None:
        self._conn = conn
        self._by_title: dict[str, list[Recording]] = defaultdict(list)
        # The whole table when that is most of it, rather than one at a time.
        rows = {row[0]: row for row in conn.execute(self._QUERY)} if taken else {}
        for track_id in taken:
            if track_id in rows:
                self._add(rows[track_id])

    _QUERY = """SELECT t.id,t.title,t.duration_seconds,
        (SELECT GROUP_CONCAT(a.name,', ') FROM library.track_artists ta
         JOIN library.artists a ON a.id=ta.artist_id WHERE ta.track_id=t.id)
        FROM library.tracks t"""

    def _add(self, row) -> bool:
        recording = recording_of(row[1], row[3], row[2])
        same_title = self._by_title[recording.key]
        if any(same_recording(recording, other) for other in same_title):
            return False
        same_title.append(recording)
        return True

    def add(self, track_id: int) -> bool:
        """Take a song in. False if it is one of those already here."""
        return self._add(self._conn.execute(self._QUERY + " WHERE t.id=?", (track_id,)).fetchone())


def _pick(ranked: list[int], artists: dict[int, list[int]], taken: _Recordings,
          limit: int) -> Similar:
    """Take the best, without letting one artist have most of the places."""
    chosen, passed_over = [], []
    counts: Counter = Counter()
    left = iter(ranked)
    for track_id in left:
        if len(chosen) == limit:
            return Similar(chosen, True)
        credited = artists.get(track_id, ())
        if any(counts[artist] >= PER_ARTIST for artist in credited):
            passed_over.append(track_id)
        elif taken.add(track_id):
            chosen.append(track_id)
            counts.update(credited)
    for place, track_id in enumerate(passed_over):
        if len(chosen) == limit:
            return Similar(chosen, True)
        if taken.add(track_id):
            chosen.append(track_id)
    return Similar(chosen, False)
