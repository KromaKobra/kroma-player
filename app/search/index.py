"""The library as search sees it: folded, in memory, and nothing else.

A search has to compare what was typed against every title, artist and album
in the library, with the same folding on both sides (`app.search.normalize`).
SQLite cannot fold, so the text is read out once, folded here, and searched
here. For a library of a few thousand tracks that is a millisecond or two per
query; at the ceiling the track ids allow it is a few tens.

What is held is deliberately small. An entry carries the handful of strings
the matcher looks at and the few facts a tie-break needs — not the row. Every
other field of a result is still read through the row cache when it is painted,
exactly as for any other list.

**The index is a mirror, not a store.** Nothing is written through it and it
can be thrown away at any moment; `SearchIndex.load_tracks` builds it again
from one pass over the library. `generation` moves whenever its contents do,
which is what a cache of results keys itself on.

No Qt, no database: it is handed rows and answers ids. `LibrarySearch` in
`app/search/library_search.py` is what reads the rows and keeps it current.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable, Collection, Dict, Iterable, List, Mapping, Optional

from app.search.normalize import core_title, fold, qualifier_count, squash
from app.search.ranking import (
    INNER_MIN,
    SQUASHED_MIN,
    closest_words,
    name_key,
    needles,
    track_key,
)

ARTIST = "artist"
ALBUM = "album"
PLAYLIST = "playlist"
ENTITY_KINDS = (ARTIST, ALBUM, PLAYLIST)


@dataclass(frozen=True, slots=True)
class TrackEntry:
    """One track, as the matcher reads it. Every string is already folded.

    The ``_p`` fields are the same text with a space at each end and between
    values, so "is this a whole word" and "does a word start with this" are
    each one substring test.
    """

    id: int
    title: str
    core: str
    qualifiers: int
    title_p: str
    artists: tuple[str, ...]
    artists_p: str
    albums_p: str
    album_key: str
    album_position: int
    genres_p: str
    date: int
    # Every searchable word of the track in one string: the cheap test a
    # candidate has to pass before anything scores it.
    haystack: str
    # The multi-word fields with their spaces closed up, so `acdc` can find
    # `ac dc`. Empty when nothing in the track has a space to close.
    squashed: str


@dataclass(frozen=True, slots=True)
class NameEntry:
    """One artist, album or playlist, by name."""

    id: int
    name: str
    folded: str
    padded: str
    squashed: str
    count: int
    art: str = ""
    extra: Mapping[str, Any] = field(default_factory=dict)


def track_entry(
    row: Mapping[str, Any], fold_name: Callable[[str], str] = fold,
) -> TrackEntry:
    """A corpus row — see ``TrackRepository.search_corpus`` — as an entry.

    *fold_name* folds the artist, album and genre names. A build of the whole
    index passes a memoised one: those names repeat from track to track, and
    folding each once rather than once per credit is a good part of what a
    build costs.
    """
    raw_title = row.get("title")
    title = fold(raw_title)
    artists = tuple(a for a in (fold_name(n) for n in row.get("artists") or ()) if a)
    albums = [a for a in (fold_name(n) for n in row.get("albums") or ()) if a]
    genres = [g for g in (fold_name(n) for n in row.get("genres") or ()) if g]
    qualifiers = qualifier_count(raw_title)

    title_p = f" {title} "
    artists_p = f" {' '.join(artists)} "
    albums_p = f" {' '.join(albums)} "
    genres_p = f" {' '.join(genres)} "
    # Squashed per value, not across them: `ac dc` should close up, a track's
    # two artists should not run into each other.
    squashed = " ".join(squash(text) for text in (title, *artists, *albums) if " " in text)
    return TrackEntry(
        id=int(row["id"]),
        title=title,
        # With no qualifier the core is the whole title, already folded.
        core=core_title(raw_title) if qualifiers else title,
        qualifiers=qualifiers,
        title_p=title_p,
        artists=artists,
        artists_p=artists_p,
        albums_p=albums_p,
        album_key=albums[0] if albums else "",
        album_position=int(row.get("album_position") or 0),
        genres_p=genres_p,
        date=int(row.get("release_date") or 0),
        haystack=f"{title_p}|{artists_p}|{albums_p}|{genres_p}",
        squashed=squashed,
    )


def name_entry(row: Mapping[str, Any]) -> NameEntry:
    """``{id, name, count, art, ...}`` as an entry; the rest rides in ``extra``."""
    folded = fold(row.get("name"))
    return NameEntry(
        id=int(row["id"]),
        name=str(row.get("name") or ""),
        folded=folded,
        padded=f" {folded} ",
        squashed=squash(folded) if " " in folded else "",
        count=int(row.get("count") or 0),
        art=str(row.get("art") or ""),
        extra={k: v for k, v in row.items() if k not in ("id", "name", "count", "art")},
    )


def _candidate_tests(tokens: Iterable[str]) -> list[tuple[str, bool]]:
    """Per token: what to look for in a haystack, and whether squashed text counts.

    A token too short to match inside a word is looked for at the start of
    one, which is the same rule `ranking.match_kind` scores by — so the cheap
    test never passes a row the scoring would then refuse for length alone.
    """
    return [
        (token if len(token) >= INNER_MIN else f" {token}", len(token) >= SQUASHED_MIN)
        for token in tokens
    ]


class SearchIndex:
    """Folded tracks and names, and the scan that answers a query over them."""

    def __init__(self) -> None:
        self._tracks: Dict[int, TrackEntry] = {}
        self._names: Dict[str, Dict[int, NameEntry]] = {kind: {} for kind in ENTITY_KINDS}
        self._vocabulary: Optional[frozenset[str]] = None
        #: Moves on every change. A result worked out under one generation is
        #: not an answer under the next.
        self.generation = 0
        self.play_buckets: Dict[int, int] = {}

    def __len__(self) -> int:
        return len(self._tracks)

    def ids(self) -> set[int]:
        """Every track id in the index."""
        return set(self._tracks)

    # ------------------------------------------------------------------
    # Contents
    # ------------------------------------------------------------------

    def load_tracks(self, rows: Iterable[Mapping[str, Any]]) -> None:
        """Replace every track with *rows*."""
        folded: Dict[str, str] = {}

        def fold_name(name: str) -> str:
            found = folded.get(name)
            if found is None:
                found = folded[name] = fold(name)
            return found

        self._tracks = {int(row["id"]): track_entry(row, fold_name) for row in rows}
        self._changed()

    def put_track(self, row: Mapping[str, Any]) -> None:
        """Add one track, or replace the entry it already has."""
        self._tracks[int(row["id"])] = track_entry(row)
        self._changed()

    def remove_track(self, track_id: int) -> None:
        if self._tracks.pop(int(track_id), None) is not None:
            self._changed()

    def load_names(self, kind: str, rows: Iterable[Mapping[str, Any]]) -> None:
        """Replace every name of one *kind* — artists, albums or playlists."""
        self._names[kind] = {int(row["id"]): name_entry(row) for row in rows}
        self.generation += 1

    def _changed(self) -> None:
        self._vocabulary = None
        self.generation += 1

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def search_tracks(
        self, query: str, allowed: Optional[Collection[int]] = None,
    ) -> List[int]:
        """Ids of the tracks answering the folded *query*, most relevant first.

        *allowed* is the hard constraint: when given, nothing outside it is
        considered at all. It is applied before scoring rather than after, so
        a filtered search scores only what the filters left.

        Never truncated. "Play all" over the results has to mean all of them.
        """
        tokens = query.split()
        if not tokens:
            return []
        wanted = needles(tokens)
        tests = _candidate_tests(tokens)

        keys = []
        for entry in self._entries(allowed):
            haystack = entry.haystack
            for sought, squashed_counts in tests:
                if sought not in haystack and not (
                    squashed_counts and sought in entry.squashed
                ):
                    break
            else:
                key = track_key(entry, wanted, query, self.play_buckets.get(entry.id, 0))
                if key is not None:
                    keys.append(key)
        keys.sort()
        return [key[-1] for key in keys]

    def match_text(
        self, field_name: str, query: str, *, mode: str = "contains",
    ) -> set[int]:
        """Ids of the tracks whose *field_name* matches the folded *query*.

        The text half of a structured filter: `Title contains …`, `Artist name
        contains …`. It runs here rather than in SQL so that a filter folds
        exactly as the search box does — a title filter that could not find
        *Don’t* by typing ``dont`` would be a second, worse search.

        *mode* is ``contains`` (anywhere), ``startsWith`` or ``equals``, each
        against the whole folded value. For a field with several values —
        artists, albums, genres — one of them matching is enough.
        """
        if not query:
            return set()
        out: set[int] = set()
        for entry in self._tracks.values():
            if any(_text_matches(value, query, mode) for value in _values(entry, field_name)):
                out.add(entry.id)
        return out

    def search_names(self, kind: str, query: str, max_band: int = 3) -> List[NameEntry]:
        """The artists, albums or playlists whose name answers the folded *query*.

        *max_band* is how loose a match may be — see `name_key()` in
        `app/search/ranking.py`: 0 the name exactly, 1 starting with the
        query, 2 every word present, 3 a word found only inside another. A
        caller with room for six names and no room for a wrong one asks for 2.
        """
        tokens = query.split()
        if not tokens:
            return []
        wanted = needles(tokens)
        keyed = []
        for entry in self._names.get(kind, {}).values():
            key = name_key(entry, wanted, query)
            if key is not None and key[0] <= max_band:
                keyed.append((key, entry))
        keyed.sort(key=lambda pair: pair[0])
        return [entry for _key, entry in keyed]

    def names(self, kind: str) -> List[NameEntry]:
        """Every name of *kind*, in no particular order."""
        return list(self._names.get(kind, {}).values())

    def name(self, kind: str, entity_id: int) -> Optional[NameEntry]:
        return self._names.get(kind, {}).get(int(entity_id))

    def correct(self, query: str) -> str:
        """*query* with each word nothing matches replaced by the nearest that does.

        The words come from the library itself, so a correction is always to
        something that is actually there. A word that already matches — whole,
        or as the start of something — is left alone, and so is one nothing is
        close to; ``""`` when no word could be improved, which is the caller's
        cue that there is nothing to offer.
        """
        vocabulary = self.vocabulary()
        corrected, moved = [], False
        for word in query.split():
            if word in vocabulary or any(known.startswith(word) for known in vocabulary):
                corrected.append(word)
                continue
            nearest = closest_words(word, vocabulary)
            if nearest:
                corrected.append(nearest[0])
                moved = True
            else:
                corrected.append(word)
        return " ".join(corrected) if moved else ""

    def vocabulary(self) -> frozenset[str]:
        """Every distinct word in a title, an artist's name or an album's.

        Built the first time a correction is wanted and dropped when a track
        changes: most sessions never misspell anything, and a library that is
        never asked should not pay for the answer.
        """
        if self._vocabulary is None:
            words: set[str] = set()
            for entry in self._tracks.values():
                words.update(entry.title.split())
                words.update(entry.artists_p.split())
                words.update(entry.albums_p.split())
            self._vocabulary = frozenset(words)
        return self._vocabulary

    def _entries(self, allowed: Optional[Collection[int]]) -> Iterable[TrackEntry]:
        if allowed is None:
            return self._tracks.values()
        tracks = self._tracks
        # Walk whichever side is smaller. A filter that leaves forty tracks
        # should cost forty lookups, not a pass over the library.
        if len(allowed) < len(tracks):
            return [tracks[i] for i in allowed if i in tracks]
        allowed = allowed if isinstance(allowed, (set, frozenset)) else set(allowed)
        return [entry for entry in tracks.values() if entry.id in allowed]


def _values(entry: TrackEntry, field_name: str) -> tuple[str, ...]:
    if field_name == "title":
        return (entry.title,)
    if field_name == "artist":
        return entry.artists
    if field_name == "album":
        return tuple(_split_padded(entry.albums_p, entry.album_key))
    if field_name == "genre":
        return (entry.genres_p.strip(),)
    return ()


def _split_padded(padded: str, first: str) -> list[str]:
    """An entry's albums, as far as a filter needs them told apart.

    Album names are stored joined, because scoring only ever asks whether a
    word is among them. The primary album is known exactly; the rest are
    answered as one run, which is right for ``contains`` and is the only mode
    a filter offers on album names.
    """
    whole = padded.strip()
    if not whole:
        return []
    return [first, whole] if first and first != whole else [whole]


def _text_matches(value: str, query: str, mode: str) -> bool:
    if not value:
        return False
    if mode == "equals":
        return value == query
    if mode == "startsWith":
        return value.startswith(query)
    return query in value or (" " in value and squash(query) in squash(value))
