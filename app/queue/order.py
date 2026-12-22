"""How a shuffled collection is put in order.

One function, so the queue decides *what* is mixed and this decides *how*. The
random source is the caller's, which is what lets a test fix the seed.

A plain random order often puts songs by one artist together, and people hear
that as broken. So the songs are drawn at random, but one that comes too soon
after another like it is usually turned down. Usually rather than always, or the
order would stop being a surprise. How soon and how usually is worked out in
``design/music-personalization.md``.

A song that is turned down comes up again a little later. It does not simply go
back among all the others: an artist with half of the playlist would be turned
down so often that most of their songs were left over, and played in one long
run at the end.

The draw can lean toward the songs somebody likes. They come up sooner, and that
is all: every song still comes out once. How much each is liked is worked out
elsewhere and passed in, because nothing here knows what anybody has listened to.
"""
from __future__ import annotations

from collections import Counter, deque
from itertools import chain
from random import Random
from typing import Callable, Hashable, Iterable, Iterator, NamedTuple, Optional, TypeVar

from app.library.recording_match import Recording, same_recording

T = TypeVar("T")

# How likely a song is to be let through when an artist it credits was heard in
# the last two songs, and when an album it is on was heard in the last three.
# One with too much of the list for that many in between gets fewer, see _gaps.
ARTIST_GAP, ARTIST_CHANCE = 2, 0.35
ALBUM_GAP, ALBUM_CHANCE = 3, 0.60

# How many songs come between two copies of one song. In a short list it is
# fewer, because keeping to it would leave nothing to choose between.
COPY_GAP = 5

# How many songs may be turned down for one place. It only runs out in a list
# that is nearly all one song, which would otherwise take minutes to mix.
MOST_TURNED_DOWN = 30

# When the draw leans, this share of the first songs is drawn from the new ones
# alone, or somebody would hear little but what they already play.
NEW_SHARE, NEW_WITHIN = 0.15, 50


class Traits(NamedTuple):
    """What tells the mix that two songs are alike."""
    song: Hashable
    artists: frozenset[int] = frozenset()
    albums: frozenset[int] = frozenset()
    #: For telling that two tracks are releases of one song. This one is not
    #: known, and never matches another.
    recording: Recording = Recording("", 0, frozenset())


class Pull(NamedTuple):
    """How much a shuffle leans toward a song."""
    weight: float = 1.0  #: with twice as much, it is twice as likely to be the next one
    new: bool = False    #: whether it is one of those that some places are kept for


def mix(
    songs: Iterable[T],
    rng: Random,
    traits: Callable[[T], Traits] = Traits,
    before: Iterable[Traits] = (),
    pull: Optional[Callable[[T], Pull]] = None,
) -> Iterator[T]:
    """Yield *songs* in a random order that spreads out the ones that are alike.

    ``before`` is what will have played by the time the first of them does,
    oldest first. It counts like the songs of the mix itself, so a new pass does
    not open with the song that ended the last one.

    ``pull`` is how much to lean toward each song. Without it all are alike.
    """
    line = list(songs)
    if pull is None:
        rng.shuffle(line)
    else:
        line = _leaning(line, rng, [pull(song) for song in line])
    known = [traits(song) for song in line]
    artist_gaps = _gaps([song.artists for song in known], ARTIST_GAP)
    album_gaps = _gaps([song.albums for song in known], ALBUM_GAP)
    copy_gap = max(1, min(COPY_GAP, (len(line) - 1) // 2))
    recent = deque(before, maxlen=COPY_GAP)

    while line:
        turned_down = []
        while line and len(turned_down) < MOST_TURNED_DOWN:
            song = line.pop()
            chance = _chance(traits(song), recent, artist_gaps, album_gaps, copy_gap)
            if rng.random() < chance:
                break
            turned_down.append((chance, song))
        else:
            # None was let through, and one has to play.
            best = max(range(len(turned_down)), key=lambda i: turned_down[i][0])
            _, song = turned_down.pop(best)

        recent.append(traits(song))
        yield song

        # Within the next eighth of what is left: soon enough not to pile up,
        # and far enough not to come back in step with the song it was too near.
        for _, waiting in turned_down:
            wait = rng.randint(0, min(len(line), max(3, len(line) // 8)))
            line.insert(len(line) - wait, waiting)


def _leaning(songs: list[T], rng: Random, pulls: list[Pull]) -> list[T]:
    """Draw *songs* by how much each one pulls. The last of the list is the first drawn."""
    # Sorting by these is the same as drawing one after another, each time by the
    # weights of the ones that are left.
    waits = [rng.expovariate(1.0) / weight for weight, _new in pulls]
    left = sorted(range(len(songs)), key=waits.__getitem__, reverse=True)
    new = [i for i, (_weight, is_new) in enumerate(pulls) if is_new]
    rng.shuffle(new)

    first: list[int] = []
    drawn = set()
    while left and len(first) < NEW_WITHIN:
        source = new if new and rng.random() < NEW_SHARE else left
        song = source.pop()
        if song not in drawn:       # it can be in both
            drawn.add(song)
            first.append(song)
    return [songs[i] for i in chain((i for i in left if i not in drawn), reversed(first))]


def _gaps(groups: list[frozenset[int]], most: int) -> dict[int, int]:
    """How many songs to ask for between two of one group, where *most* is too many.

    An artist with half of the list has one other song for each of theirs, so
    asking for two in between is asking for the impossible. They would be turned
    down as readily one song apart as back to back, and end up no better spread.
    """
    return {group: max(1, (len(groups) - size) // size)
            for group, size in Counter(chain.from_iterable(groups)).items()
            if (len(groups) - size) // size < most}


def _chance(song: Traits, recent: deque[Traits], artist_gaps: dict[int, int],
            album_gaps: dict[int, int], copy_gap: int) -> float:
    """How likely *song* is to be let through after the *recent* ones.

    Below zero for a copy of one of them, and the nearer that one the lower, so
    if there is nothing but copies the one heard longest ago is the best.
    """
    by_artist = by_album = False
    for ago, other in enumerate(reversed(recent)):
        if ago < copy_gap and (song.song == other.song
                               or same_recording(song.recording, other.recording)):
            return ago - copy_gap
        if ago < ARTIST_GAP and not by_artist and not song.artists.isdisjoint(other.artists):
            by_artist = any(ago < artist_gaps.get(artist, ARTIST_GAP)
                            for artist in song.artists & other.artists)
        if ago < ALBUM_GAP and not by_album and not song.albums.isdisjoint(other.albums):
            by_album = any(ago < album_gaps.get(album, ALBUM_GAP)
                           for album in song.albums & other.albums)
    return (ARTIST_CHANCE if by_artist else 1.0) * (ALBUM_CHANCE if by_album else 1.0)
