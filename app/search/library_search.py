"""A search of the library, from what was asked to the ids that answer it.

`SearchIndex` matches text and `TrackRepository` compiles structured filters;
neither knows about the other. This is the one place they meet, and the rule
for how is short enough to state whole:

1. **Filters first, as a hard constraint.** Every clause is resolved to a set
   of track ids — the ones SQL can answer in SQL, the text ones on the folded
   index — and the sets are intersected. Nothing outside the result is looked
   at again, by anything.
2. **Text second, inside that set.** The index scores only what the filters
   left.
3. **Then the order.** Relevance when there is text and nothing else was asked
   for; the library's own newest-first when there is no text; and the
   repository's sort, applied to the same set, when a field was named.

A typed query that finds almost nothing is tried once more with its words
corrected against the library's own vocabulary. Those rows are reported apart
(`LibraryResult.approximate_from`) and never mixed into an explicit sort: a
guess scattered through a list ordered by tempo is noise.

It also owns keeping the index true. The index is a mirror of the library, so
something has to tell it when the library moves; the methods at the bottom are
what a view model calls from its event handlers. Nothing is re-read until the
next search asks — a burst of edits costs one refresh, not one each.

No Qt. A view model holds one of these and calls it on the UI thread.
"""
from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, Iterable, List, Mapping, Optional, Sequence

from app.repositories.track_filters import imprecise_expr, unknown_expr
from app.search.index import ALBUM, ARTIST, ENTITY_KINDS, PLAYLIST, NameEntry, SearchIndex
from app.search.normalize import fold
from app.search.search_query import CONTAINS, EQ, NOT_CONTAINS, STARTS_WITH, Clause

# What a filter-only search is ordered by when nothing else was asked for:
# newest first, which is the Library page's own default.
DEFAULT_ORDER = "stashedDate"

_TEXT_MODES = {
    CONTAINS: "contains", NOT_CONTAINS: "contains",
    STARTS_WITH: "startsWith", EQ: "equals",
}

# A typed search that returns fewer rows than this is asked again with its
# spelling corrected. Low on purpose: three real answers are an answer.
FEW_RESULTS = 5

# Results remembered per index generation, so backspacing to a query already
# answered, or coming Back to a search, costs nothing.
MEMO_SIZE = 8

NameSource = Callable[[], Iterable[Mapping[str, Any]]]


@dataclass
class LibraryResult:
    """Track ids answering one search, in the order they should be shown."""

    ids: List[int] = field(default_factory=list)
    #: Row at which approximate matches begin, or -1 when there are none.
    approximate_from: int = -1
    #: The corrected query those rows answer, folded. ``""`` with none.
    corrected: str = ""


class LibrarySearch:
    """Runs searches over the library and keeps the index they run on current."""

    def __init__(
        self,
        track_repository: Any,
        *,
        artists: Optional[NameSource] = None,
        albums: Optional[NameSource] = None,
        playlists: Optional[NameSource] = None,
    ) -> None:
        self._repo = track_repository
        self._sources: Dict[str, Optional[NameSource]] = {
            ARTIST: artists, ALBUM: albums, PLAYLIST: playlists,
        }
        self.index = SearchIndex()
        self.history_generation = 0

        # Nothing is read until the first search wants it: most launches go
        # straight to playing something, and a library nobody has searched
        # should not have been read to be searchable.
        self._tracks_loaded = False
        self._stale_tracks: set[int] = set()
        self._stale_names: set[str] = set(ENTITY_KINDS)
        self._memo: "OrderedDict[tuple, LibraryResult]" = OrderedDict()

    # ------------------------------------------------------------------
    # Searching
    # ------------------------------------------------------------------

    def set_play_buckets(self, mapping: Mapping[int, int]) -> None:
        buckets = dict(mapping)
        if buckets != self.index.play_buckets:
            self.index.play_buckets = buckets
            self.history_generation += 1
            self._memo.clear()

    def tracks(
        self,
        text: str,
        clauses: Sequence[Clause] = (),
        sort_field: str = "",
        ascending: bool = True,
    ) -> LibraryResult:
        """The tracks answering *text* under *clauses*, ordered.

        ``sort_field`` ``""`` means "the natural order": relevance when there
        is text, newest first when there is not. Naming a field orders the
        same set by it and drops approximate matches.
        """
        self._refresh_tracks()
        query = fold(text)
        key = (self.index.generation, self.history_generation, query, _clauses_key(clauses), sort_field, ascending)
        found = self._memo.get(key)
        if found is not None:
            self._memo.move_to_end(key)
            return found

        result = self._run(query, list(clauses), sort_field, ascending)
        self._memo[key] = result
        while len(self._memo) > MEMO_SIZE:
            self._memo.popitem(last=False)
        return result

    def _run(
        self, query: str, clauses: List[Clause], sort_field: str, ascending: bool,
    ) -> LibraryResult:
        if not query and not clauses:
            return LibraryResult()

        in_sql = [clause for clause in clauses if not clause.is_indexed_text]
        by_text = self._text_allowed(clauses)
        if by_text is not None and not by_text:
            return LibraryResult()

        if not query:
            # Filters and nothing typed: there is no relevance to order by, so
            # the order is the library's own — newest first — or the one asked
            # for. Either way it is the repository's to produce.
            ordered = self._repo.query_ids(
                in_sql, sort_field or DEFAULT_ORDER, ascending if sort_field else False,
            )
            if by_text is not None:
                ordered = [i for i in ordered if i in by_text]
            return LibraryResult(ordered)

        allowed: Optional[set[int]] = by_text
        if in_sql:
            selected = set(self._repo.query_ids(in_sql))
            allowed = selected if allowed is None else allowed & selected
            if not allowed:
                return LibraryResult()

        ids = self.index.search_tracks(query, allowed)
        if sort_field:
            members = set(ids)
            ordered = self._repo.query_ids(in_sql, sort_field, ascending)
            return LibraryResult([i for i in ordered if i in members])

        result = LibraryResult(ids)
        if len(ids) < FEW_RESULTS:
            corrected = self.index.correct(query)
            if corrected:
                seen = set(ids)
                extra = [
                    i for i in self.index.search_tracks(corrected, allowed) if i not in seen
                ]
                if extra:
                    result = LibraryResult(ids + extra, len(ids), corrected)
        return result

    def _text_allowed(self, clauses: Sequence[Clause]) -> Optional[set[int]]:
        """The tracks every *text* clause accepts, or ``None`` if there are none.

        Text clauses are answered here, on the index, rather than compiled to
        SQL — so ``Title contains dont`` finds *Don’t* for the same reason the
        search box does. A filter that folded differently from the box beside
        it would be a second search with different rules.
        """
        allowed: Optional[set[int]] = None
        for clause in clauses:
            if not clause.is_indexed_text:
                continue
            matched = self.index.match_text(
                clause.field, fold(clause.value), mode=_TEXT_MODES[clause.op],
            )
            if clause.op == NOT_CONTAINS:
                matched = self.index.ids() - matched
            allowed = matched if allowed is None else allowed & matched
        return allowed

    def allowed_ids(self, clauses: Sequence[Clause], *extra: Any) -> set[int]:
        """The tracks every one of *clauses* accepts — the hard constraint.

        *extra* is further SQL expressions to hold as well; see `excluded`.
        """
        self._refresh_tracks()
        in_sql = [clause for clause in clauses if not clause.is_indexed_text]
        by_text = self._text_allowed(clauses)
        if by_text is not None and not by_text:
            return set()
        if not in_sql and not extra and by_text is not None:
            return by_text
        selected = set(self._repo.query_ids(in_sql, extra=extra))
        return selected if by_text is None else selected & by_text

    # ------------------------------------------------------------------
    # Questions about the filters, rather than through them
    # ------------------------------------------------------------------

    def preview_count(self, clauses: Sequence[Clause]) -> int:
        """How many tracks *clauses* select on their own, with nothing typed.

        What a filter editor shows while a value is being adjusted.
        """
        if not any(clause.is_indexed_text for clause in clauses):
            return self._repo.count_ids(list(clauses))
        return len(self.allowed_ids(clauses))

    def excluded(self, text: str, clauses: Sequence[Clause]) -> List[Dict[str, int]]:
        """Per clause, the tracks it left out for lack of a value to compare.

        ``[{index, unknown, imprecise}]``, for the clauses where either is more
        than zero. ``unknown`` counts tracks that satisfy everything else and
        have no value for the clause's field at all; ``imprecise`` counts
        those whose date is too coarse to say — a track known only to be from
        2024, against "after 15 June 2024".

        This is the other half of filters being hard constraints. Leaving
        those tracks out is right; leaving them out *silently*, in a library
        where nineteen tracks in twenty have no tempo, reads as a search that
        does not work.
        """
        clauses = list(clauses)
        query = fold(text)
        out: List[Dict[str, int]] = []
        for index, clause in enumerate(clauses):
            others = clauses[:index] + clauses[index + 1:]
            counts = {}
            for name, expression in (
                ("unknown", unknown_expr(clause)),
                ("imprecise", imprecise_expr(clause)),
            ):
                counts[name] = 0
                if expression is None:
                    continue
                left_out = self.allowed_ids(others, expression)
                if left_out and query:
                    left_out = set(self.index.search_tracks(query, left_out))
                counts[name] = len(left_out)
            if counts["unknown"] or counts["imprecise"]:
                out.append({"index": index, **counts})
        return out

    def broaden(self, text: str, clauses: Sequence[Clause]) -> List[Dict[str, int]]:
        """Per clause, how many tracks the search would find without it.

        ``[{index, count}]`` for every clause whose removal finds something.
        Asked only when a filtered search came back empty: it is the answer
        to "which of these is the one in my way".
        """
        clauses = list(clauses)
        out: List[Dict[str, int]] = []
        for index in range(len(clauses)):
            others = clauses[:index] + clauses[index + 1:]
            if not others and not fold(text):
                continue
            count = len(self.tracks(text, others).ids)
            if count:
                out.append({"index": index, "count": count})
        return out

    def names(self, kind: str, text: str, max_band: int = 3) -> List[NameEntry]:
        """The artists, albums or playlists whose name answers *text*, best first."""
        self._refresh_names(kind)
        return self.index.search_names(kind, fold(text), max_band)

    def name(self, kind: str, entity_id: int) -> Optional[NameEntry]:
        """One artist, album or playlist by id — for labelling a filter."""
        self._refresh_names(kind)
        return self.index.name(kind, entity_id)

    def all_names(self, kind: str) -> List[NameEntry]:
        self._refresh_names(kind)
        return self.index.names(kind)

    # ------------------------------------------------------------------
    # Staying current
    # ------------------------------------------------------------------

    def track_changed(self, track_id: int) -> None:
        """A track was added or edited. Its entry is re-read on the next search."""
        if track_id:
            self._stale_tracks.add(int(track_id))
        # A track changing hands changes two artists' counts, and adding one
        # can create an artist outright.
        self._stale_names.update(ENTITY_KINDS)

    def track_removed(self, track_id: int) -> None:
        self._stale_tracks.discard(int(track_id))
        self.index.remove_track(int(track_id))
        self._stale_names.update(ENTITY_KINDS)

    def names_changed(self, kind: Optional[str] = None) -> None:
        """An artist, album or playlist was renamed, split, created or removed.

        A rename reaches every track that carries the name, and nothing says
        which those are without asking — so for artists and albums the tracks
        are read again whole. That is one pass over the library, taken once,
        on the next search. A playlist's name is not part of any track.
        """
        if kind is None:
            self._stale_names.update(ENTITY_KINDS)
        else:
            self._stale_names.add(kind)
        if kind != PLAYLIST:
            self._tracks_loaded = False

    def invalidate(self) -> None:
        """Forget everything. The next search reads the library again."""
        self._tracks_loaded = False
        self._stale_tracks.clear()
        self._stale_names.update(ENTITY_KINDS)

    def _refresh_tracks(self) -> None:
        if not self._tracks_loaded:
            self.index.load_tracks(self._repo.search_corpus())
            self._tracks_loaded = True
            self._stale_tracks.clear()
            return
        if not self._stale_tracks:
            return
        wanted = sorted(self._stale_tracks)
        self._stale_tracks.clear()
        found = set()
        for row in self._repo.search_corpus(wanted):
            self.index.put_track(row)
            found.add(int(row["id"]))
        # Asked for and not there: deleted between the edit and now.
        for track_id in wanted:
            if track_id not in found:
                self.index.remove_track(track_id)

    def _refresh_names(self, kind: str) -> None:
        if kind not in self._stale_names:
            return
        self._stale_names.discard(kind)
        source = self._sources.get(kind)
        self.index.load_names(kind, source() if source is not None else ())


def _clauses_key(clauses: Sequence[Any]) -> tuple:
    """*clauses* as something hashable, for the result memo."""
    return tuple(repr(clause) for clause in clauses)
