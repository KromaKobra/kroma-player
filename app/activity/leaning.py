"""How much a shuffle leans toward each song.

``taste.py`` says how much a song is liked. This turns that into how likely it is to
come up next, and has two more things to say. What was finished or skipped a moment ago
waits a while, so that starting a playlist again does not begin with the same songs.
And songs that were hardly ever played are named, for `mix()` to keep some places for.

`read_leaning()` reads both databases and takes a moment. What it returns answers from
memory, for any time after that. The amounts are those of design/music-personalization.md.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass, field
from datetime import date
from typing import Callable, Optional

from app.queue.order import Pull

from .home import ActivityPaths, open_reader
from .semantics import SKIPPED_EARLY
from .taste import SAID, Taste, read_taste

#: How much a score counts. At 0.35 a song is twice as likely to come up as at 0.
LEAN = 2.0

HOUR_MS = 60 * 60 * 1000
#: How likely a song still is after it was finished in the last hour or the last day,
#: or skipped early in the last six hours, which is as long as one sitting gets.
HOUR_AGO, DAY_AGO, SKIPPED = 0.35, 0.60, 0.35
SITTING_MS, DAY_MS = 6 * HOUR_MS, 24 * HOUR_MS

#: A new song was played at most this often, and does not score below this.
NEW_PLAYS, NEW_SCORE = 1, -0.10
#: How many songs have to say something before any of it counts.
SONGS_MIN = 4


@dataclass(frozen=True)
class Leaning:
    """What was read. Every song that is not in `pulls` is like `others`."""
    pulls: dict[int, Pull] = field(default_factory=dict)
    others: Pull = Pull()
    finished: dict[int, int] = field(default_factory=dict)  #: when, in milliseconds
    skipped: dict[int, int] = field(default_factory=dict)

    def at(self, now: float) -> Callable[[int], Pull]:
        """How much each song pulls at the time *now*, by its id."""
        now_ms, pulls = now * 1000, dict(self.pulls)
        for track_id in self.finished.keys() | self.skipped.keys():
            ago = now_ms - self.finished.get(track_id, -math.inf)
            waits = HOUR_AGO if ago < HOUR_MS else DAY_AGO if ago < DAY_MS else 1.0
            if now_ms - self.skipped.get(track_id, -math.inf) < SITTING_MS:
                waits = min(waits, SKIPPED)
            if waits < 1:
                pulls[track_id] = Pull(pulls.get(track_id, self.others).weight * waits)
        others = self.others
        return lambda track_id: pulls.get(track_id, others)


def read_leaning(paths: ActivityPaths, cancel: Optional[Callable[[], bool]] = None,
                 now: Optional[float] = None) -> Leaning:
    now = time.time() if now is None else now
    with open_reader(paths, cancel) as (conn, _reason):
        taste = read_taste(conn, date.fromtimestamp(now))
        if sum(map(bool, taste.songs.values())) < SONGS_MIN:
            return Leaning({song: Pull(math.exp(LEAN * SAID[opinion]))
                            for song, opinion in taste.opinions.items()})
        often = {row[0] for row in conn.execute("""SELECT i.library_id
            FROM history.items i JOIN history.item_stats s USING(item_id)
            WHERE i.kind='track' AND i.library_id IS NOT NULL AND s.play_count>?""", (NEW_PLAYS,))}
        # In order, so that the latest of each song is what stays. Not grouped by it:
        # that has SQLite go through every song there is.
        finished, skipped = {}, {}
        for track_id, ended_at, completed in conn.execute(f"""SELECT i.library_id,p.ended_at,p.completed
                FROM history.plays p INDEXED BY plays_time JOIN history.items i USING(item_id)
                WHERE p.started_at>=? AND p.finalized=1 AND (p.completed=1 OR {SKIPPED_EARLY})
                AND i.kind='track' AND i.library_id IS NOT NULL ORDER BY p.started_at""",
                (int(now * 1000) - DAY_MS,)):
            (finished if completed else skipped)[track_id] = ended_at
        return Leaning(_pulls(taste, often), Pull(new=True), finished, skipped)


def _pulls(taste: Taste, often: set[int]) -> dict[int, Pull]:
    """The songs there is something to say about, which can be a small part of the library."""
    known = often | taste.songs.keys() | taste.opinions.keys()
    known.update(song for song, artists in taste.credits.items()
                 if not taste.artists.keys().isdisjoint(artists))
    pulls = {}
    for song in known:
        score = taste.song(song)
        pulls[song] = Pull(math.exp(LEAN * score), song not in often and score >= NEW_SCORE
                           and taste.opinions.get(song) != "less")
    return pulls


__all__ = ["Leaning", "read_leaning"]
