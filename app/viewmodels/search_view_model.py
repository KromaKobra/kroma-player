"""Search ViewModel — a search of the library, and the list it answers with.

A search is four things the user chose — **what they typed**, **the filters**
they built, **the order** they asked for and **the kind** of answer they want.
This class holds those four, runs the search they describe through
`LibrarySearch` on the UI thread — a couple of milliseconds — and is the list
model the answer is drawn from. Track results are an ordered id vector and the
shared row cache fills the fields as they are painted.

It searches the library and nothing else. A plugin's track source is a
different thing — someone else's order, seconds away, honouring no filter — and
is `TrackSourceViewModel`'s. The two are never one list.

**Filters are about tracks.** While any is set the answer is tracks and only
tracks, whatever kind was asked for. An artist cannot be "above 120 BPM", and
a page of artists that ignored a filter the user can see would be exactly the
confusion filters are meant to remove.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from PySide6.QtCore import Property, QModelIndex, Signal, Slot

from app.events.event_bus import EventBus
from app.library.fields import LOCAL_ROW_KEYS
from app.library.list_model import TrackListModel
from app.library.row_cache import MISS, TrackRowCache
from app.library.selection import InMemorySelection
from app.repositories.track_filters import unknown_expr
from app.repositories.track_repository import TrackRepository
from app.search import shortcuts
from app.search.index import ALBUM, ARTIST, PLAYLIST
from app.search.library_search import LibraryResult, LibrarySearch
from app.search.normalize import fold
from app.search.search_query import (
    Clause,
    ClauseError,
    clause_to_dict,
    field_catalog,
    find_conflicts,
    parse_clause,
    parse_clauses,
)

KIND_ALL = "all"
KIND_TRACKS = "tracks"
KIND_ARTISTS = "artists"
KIND_ALBUMS = "albums"
KIND_PLAYLISTS = "playlists"
KINDS = (KIND_ALL, KIND_TRACKS, KIND_ARTISTS, KIND_ALBUMS, KIND_PLAYLISTS)

_NAME_KINDS = {KIND_ARTISTS: ARTIST, KIND_ALBUMS: ALBUM, KIND_PLAYLISTS: PLAYLIST}
# A filter that names things by id, and the kind of thing it names.
_ID_FIELDS = {"artistId": ARTIST, "albumId": ALBUM, "playlistId": PLAYLIST}


STATE_IDLE = "idle"                # nothing has been asked
STATE_RESULTS = "results"
STATE_EMPTY = "empty"              # asked, and nothing answered
STATE_ERROR = "error"              # asked, and the asking failed

# How many names the strip above the tracks may show, and of which kind.
STRIP_SIZE = 6
_STRIP_QUOTA = ((KIND_ARTISTS, 3), (KIND_ALBUMS, 2), (KIND_PLAYLISTS, 1))

RECENT_SIZE = 8


@dataclass
class _SearchState:
    """The library's answer to the search on screen."""

    ids: List[int] = field(default_factory=list)
    uids: List[int] = field(default_factory=list)
    rows: List[Dict[str, Any]] = field(default_factory=list)  # empty for a list of tracks
    selection: InMemorySelection = field(default_factory=InMemorySelection)
    #: The query these rows answer.
    query: str = ""
    status: str = STATE_IDLE
    error: str = ""
    #: Row at which approximate matches begin, or -1.
    approximate_from: int = -1


class SearchViewModel(TrackListModel):
    """The library search interface and its results list."""

    search_results_changed = Signal()
    result_count_changed = Signal()
    query_changed = Signal()
    filters_changed = Signal()
    sort_changed = Signal()
    kind_changed = Signal()
    # `state` and `error`.
    state_changed = Signal()
    # `summary`, `kindCounts`, `topMatches`.
    summary_changed = Signal()
    recent_changed = Signal()

    # Library changes arrive on whatever thread did the work, so they are
    # bounced through a signal to land back on the UI thread before anything
    # here touches the index or the model — as `TrackQuery` does.
    _library_event = Signal(str, int)

    # The row kinds that serve their own values instead of the row cache. A
    # track row has a `tracks` row behind it and must go to the cache; these do
    # not exist there at all. See `local_value`.
    _SELF_SERVED_KINDS = frozenset({"artist", "album", "playlist"})

    def __init__(
        self,
        track_repository: TrackRepository,
        event_bus: EventBus,
        row_cache: Optional[TrackRowCache] = None,
        artist_service=None,
        album_service=None,
        playlist_service=None,
        parent=None,
        activity=None,
    ) -> None:
        super().__init__(row_cache, None, parent)
        from app.activity.recorder import NullRecorder
        self._activity = activity if activity is not None else NullRecorder()
        self.private_session = lambda: False
        self._repo = track_repository
        self.event_bus = event_bus

        # Each name source is optional and untyped: a search with no artist
        # service simply finds no artists, so a caller assembling a cut-down
        # registry gets a search that works with fewer answers rather than one
        # that does not work.
        self._library = LibrarySearch(
            track_repository,
            artists=artist_service.name_rows if artist_service is not None else None,
            albums=album_service.name_rows if album_service is not None else None,
            playlists=(
                (lambda: _playlist_rows(playlist_service))
                if playlist_service is not None else None
            ),
        )

        # The query.
        self._query: str = ""
        self._clauses: List[Clause] = []
        self._sort_field: str = ""
        self._sort_ascending: bool = True
        self._kind: str = KIND_ALL

        self._state = _SearchState()
        self._selection = self._state.selection

        self._summary: Dict[str, Any] = {}
        self._kind_counts: Dict[str, int] = {}
        self._top_matches: List[Dict[str, Any]] = []
        self._recent: List[Dict[str, Any]] = []
        self._next_uid: int = 0

        self._library_event.connect(self._on_library_event)
        for name, kind in (
            ("track.added", "track"), ("track.updated", "updated"),
            ("track.deleted", "deleted"),
            ("artist.updated", "names"), ("artist.deleted", "names"),
            ("album.created", "names"), ("album.updated", "names"),
            ("album.deleted", "names"),
            # The running order an album search is ranked by.
            ("album.reordered", "names"),
            ("playlist.created", "playlists"), ("playlist.updated", "playlists"),
            ("playlist.deleted", "playlists"), ("playlist.track_added", "playlists"),
            ("playlist.track_removed", "playlists"),
        ):
            event_bus.subscribe(name, self._bounce(kind))

    def _bounce(self, kind: str):
        """A bus handler that does nothing but re-emit on this object's thread.

        Reads only an id off whatever the event carried — an ORM object
        travelling between threads is not something to walk on the far side.
        """
        def handler(*payload: Any) -> None:
            first = payload[0] if payload else 0
            identifier = first if isinstance(first, int) else getattr(first, "id", 0)
            self._library_event.emit(kind, int(identifier or 0))
        return handler

    # ------------------------------------------------------------------
    # Rows that are not library tracks
    # ------------------------------------------------------------------

    def local_value(self, row: int, key: str) -> Any:
        """Serve artist, album and playlist rows from their own dicts."""
        rows = self._state.rows
        if not rows or row >= len(rows):
            return MISS
        # A list holds a dict per row only when the rows are names rather than
        # tracks; a track row has a `tracks` row behind it and must go to the
        # cache. Getting this membership test wrong is how a whole kind of row
        # comes out blank and stays blank.
        if rows[row].get("rowKind") not in self._SELF_SERVED_KINDS:
            return MISS
        return rows[row].get(key)

    def row_value(self, row: int, key: str) -> Any:
        if key == "matchHint":
            start = self._state.approximate_from
            return "similar" if 0 <= start <= row else ""
        rows = self._state.rows
        if rows and row < len(rows):
            # A name has no track id. Report that as None rather than 0 so a
            # GUI can tell "not a library track" from "id 0".
            if key == "trackId":
                return self._ids[row] or None
            # ROW fields with no database behind them — the fields of a name
            # row. These never reach ``local_value``: ``data()`` sends the
            # whole ROW tier here.
            if key in LOCAL_ROW_KEYS:
                value = rows[row].get(key)
                # `rowKind` is the one field every row must answer. A delegate
                # branches on it, so leaving it null would make a track row
                # indistinguishable from one that had not loaded yet.
                if value is None and key == "rowKind":
                    return "track"
                return value
        elif key == "rowKind":
            return "track"
        return super().row_value(row, key)

    # ------------------------------------------------------------------
    # The query
    # ------------------------------------------------------------------

    def _get_query(self) -> str:
        return self._query

    def _set_query(self, text: str) -> None:
        text = str(text or "")
        if text == self._query:
            return
        self._query = text
        self.query_changed.emit()
        self._run_library()

    #: What is in the search box. Setting it searches at once, synchronously.
    query = Property(str, _get_query, _set_query, notify=query_changed)

    @Slot()
    def runSearch(self) -> None:  # noqa: N802
        """Run the search again, now.

        Not called ``submit``: this class is a ``QAbstractItemModel``, which
        already has a virtual slot by that name returning ``bool``, and a slot
        here would override it — Qt then complains about the return value
        every time it is called.
        """
        self._run_library()

    def _get_filters(self) -> List[Dict[str, Any]]:
        return [self._describe(clause) for clause in self._clauses]

    def _set_filters(self, raw: Any) -> None:
        self._apply_clauses(parse_clauses(_as_list(raw)))

    #: The filters, as ``[{field, op, value, names}]``. AND-ed.
    #: ``names`` is there for a filter that holds ids — the artists, albums or
    #: playlists they stand for, so a GUI can label one without asking again.
    filters = Property("QVariantList", _get_filters, _set_filters, notify=filters_changed)

    def _describe(self, clause: Clause) -> Dict[str, Any]:
        described = clause_to_dict(clause)
        kind = _ID_FIELDS.get(clause.field)
        if kind is not None and clause.value is not None:
            ids = clause.value if isinstance(clause.value, tuple) else (clause.value,)
            described["names"] = [
                (entry.name if entry is not None else "")
                for entry in (self._library.name(kind, i) for i in ids)
            ]
        return described

    def _apply_clauses(self, clauses: List[Clause]) -> None:
        if clauses == self._clauses:
            return
        self._clauses = clauses
        self.filters_changed.emit()
        # The effective kind follows the filters — see `effectiveKind`.
        self.kind_changed.emit()
        self._run_library()

    @Slot("QVariant", result=str)
    def addFilter(self, raw: Any) -> str:  # noqa: N802
        """Add one filter. Returns ``""``, or the reason it is not a filter."""
        try:
            clause = parse_clause(_plain(raw))
        except ClauseError as exc:
            return str(exc)
        if clause not in self._clauses:
            self._apply_clauses(self._clauses + [clause])
        return ""

    @Slot(int, "QVariant", result=str)
    def replaceFilter(self, index: int, raw: Any) -> str:  # noqa: N802
        """Replace the filter at *index* — an edit. Returns ``""`` or the reason."""
        if not 0 <= index < len(self._clauses):
            return self.addFilter(raw)
        try:
            clause = parse_clause(_plain(raw))
        except ClauseError as exc:
            return str(exc)
        clauses = list(self._clauses)
        clauses[index] = clause
        self._apply_clauses(clauses)
        return ""

    @Slot(int)
    def removeFilter(self, index: int) -> None:  # noqa: N802
        if 0 <= index < len(self._clauses):
            self._apply_clauses(self._clauses[:index] + self._clauses[index + 1:])

    @Slot()
    def clearFilters(self) -> None:  # noqa: N802
        self._apply_clauses([])

    @Slot("QVariant", result="QVariantMap")
    def previewFilter(self, raw: Any) -> Dict[str, Any]:  # noqa: N802
        """What one filter would do, before it is applied.

        ``{valid, reason, count, unknown, total}`` — whether it is a filter at
        all and if not why, how many tracks it selects on its own, how many it
        could not compare for lack of a value, and how many tracks there are.
        What an editor shows under the field while a value is being typed.
        """
        total = self._repo.count_ids()
        try:
            clause = parse_clause(_plain(raw))
        except ClauseError as exc:
            return {"valid": False, "reason": str(exc), "count": 0, "unknown": 0, "total": total}
        missing = unknown_expr(clause)
        return {
            "valid": True, "reason": "",
            "count": self._library.preview_count([clause]),
            "unknown": self._repo.count_ids([], missing) if missing is not None else 0,
            "total": total,
        }

    @Slot(str, str, int, result="QVariantList")
    def filterValues(self, field_key: str, text: str, limit: int) -> List[Dict[str, Any]]:  # noqa: N802
        """What a filter on *field_key* can be set to: ``[{value, label, count, art}]``.

        The values that are actually in the library — its artists, albums and
        playlists by id, its genres and keys by name — narrowed by *text* and
        ordered the way a picker wants: best match first when something was
        typed, biggest first when nothing was.
        """
        limit = max(1, int(limit or 50))
        kind = _ID_FIELDS.get(field_key)
        if kind is not None:
            if fold(text):
                entries = self._library.names(kind, text)
            else:
                entries = sorted(
                    self._library.all_names(kind),
                    key=lambda entry: (-entry.count, entry.folded, entry.id),
                )
            return [
                {"value": entry.id, "label": entry.name, "count": entry.count, "art": entry.art}
                for entry in entries[:limit]
            ]
        wanted = fold(text)
        return [
            {"value": value, "label": value, "count": count, "art": ""}
            for value, count in self._repo.value_counts(field_key)
            if not wanted or wanted in fold(value)
        ][:limit]

    @Slot(str, bool, result=str)
    def absorbShortcuts(self, text: str, final: bool) -> str:  # noqa: N802
        """Turn the shortcuts in *text* into filters. Returns what is left.

        ``bpm>120 house`` becomes the filter *BPM above 120* and the text
        ``house``. With *final* false the token still being typed is left
        alone.
        """
        remaining, found = shortcuts.parse(text, bool(final))
        if not found:
            return text
        self._apply_clauses(
            self._clauses + [clause for clause in found if clause not in self._clauses]
        )
        return remaining

    @Property("QVariantList", constant=True)
    def filterFields(self) -> List[Dict[str, Any]]:  # noqa: N802
        """Every field a filter may name: ``[{key, kind, ops, nullable}]``."""
        return field_catalog()

    def _get_sort_field(self) -> str:
        return self._sort_field

    def _set_sort_field(self, key: str) -> None:
        self.setSort(key, self._sort_ascending)

    #: A field key to order by, or ``""`` for the natural order: relevance
    #: when something is typed, newest first when only filters are set.
    sortField = Property(str, _get_sort_field, _set_sort_field, notify=sort_changed)  # noqa: N815

    def _get_sort_ascending(self) -> bool:
        return self._sort_ascending

    def _set_sort_ascending(self, ascending: bool) -> None:
        self.setSort(self._sort_field, ascending)

    sortAscending = Property(  # noqa: N815
        bool, _get_sort_ascending, _set_sort_ascending, notify=sort_changed
    )

    @Slot(str, bool)
    def setSort(self, key: str, ascending: bool) -> None:  # noqa: N802
        """Order the results by *key*, or by nothing in particular for ``""``."""
        key, ascending = str(key or ""), bool(ascending)
        if key == self._sort_field and ascending == self._sort_ascending:
            return
        self._sort_field, self._sort_ascending = key, ascending
        self.sort_changed.emit()
        self._run_library()

    def _get_kind(self) -> str:
        return self._kind

    def _set_kind(self, kind: str) -> None:
        kind = str(kind or "").strip().lower()
        if kind not in KINDS or kind == self._kind:
            return
        self._kind = kind
        self.kind_changed.emit()
        self._run_library()

    #: What counts as an answer: ``all``, ``tracks``, ``artists``, ``albums``
    #: or ``playlists``. See `effectiveKind`.
    kind = Property(str, _get_kind, _set_kind, notify=kind_changed)

    @Property(str, notify=kind_changed)
    def effectiveKind(self) -> str:  # noqa: N802
        """The kind actually in force: ``tracks`` whenever a filter is set."""
        if self._clauses and self._kind != KIND_ALL:
            return KIND_TRACKS
        return self._kind

    @Slot()
    def reset(self) -> None:
        """Back to an empty search of everything: no text, no filters, no order."""
        self._query = ""
        self._sort_field, self._sort_ascending, self._kind = "", True, KIND_ALL
        self._clauses = []
        self.query_changed.emit()
        self.filters_changed.emit()
        self.sort_changed.emit()
        self.kind_changed.emit()
        self._run_library()

    # ------------------------------------------------------------------
    # What came back
    # ------------------------------------------------------------------

    @Property(int, notify=result_count_changed)
    def result_count(self) -> int:
        return len(self._ids)

    @Property(str, notify=state_changed)
    def state(self) -> str:
        """Where the search stands: ``idle``, ``results``, ``empty`` or ``error``."""
        return self._state.status

    @Property(str, notify=state_changed)
    def error(self) -> str:
        """Why, when `state` is ``error``. For the user to read."""
        return self._state.error

    @Property("QVariantMap", notify=summary_changed)
    def summary(self) -> Dict[str, Any]:
        """What the library search did, beyond the rows — for the page to say.

        ``{tracks, libraryTotal, approximateFrom, corrected, excluded,
        conflicts, broaden}``:

        - ``tracks`` — how many tracks matched, whatever kind is showing.
        - ``approximateFrom`` / ``corrected`` — the row from which matches are
          approximate, and the spelling they answer; -1 and ``""`` with none.
        - ``excluded`` — ``[{index, unknown, imprecise}]``: per filter, the
          tracks left out because they have no value to compare, or a date
          too coarse to place.
        - ``conflicts`` — ``[[i, j]]``: pairs of filters no track can satisfy.
        - ``broaden`` — ``[{index, count}]``: for an empty result, what
          removing each filter would find.
        """
        return dict(self._summary)

    @Property("QVariantMap", notify=summary_changed)
    def kindCounts(self) -> Dict[str, int]:  # noqa: N802
        """How many of each kind the library search matched."""
        return dict(self._kind_counts)

    @Property("QVariantList", notify=summary_changed)
    def topMatches(self) -> List[Dict[str, Any]]:  # noqa: N802
        """The few artists, albums and playlists whose *name* is what was typed.

        ``[{kind, id, name, art, count, isComplete}]``, at most six, and only
        under ``all`` with no filters set. Drawn beside the tracks rather than
        among them, so a name can be a way in without ever pushing a track off
        the top of the list.
        """
        return [dict(match) for match in self._top_matches]

    @staticmethod
    def _diagnostic_clauses(clauses):
        from app.search.search_query import FIELDS
        return [{'field': c.field, 'op': c.op} for c in clauses
                if c.field in FIELDS and c.op in FIELDS[c.field].ops]

    def _run_library(self) -> None:
        """Answer the query from the library and put the answer in its state."""
        state = self._state
        text = self._query.strip()
        clauses = list(self._clauses)
        kind = self.effectiveKind
        state.query = text
        state.error = ""
        state.approximate_from = -1

        ids: List[int] = []
        rows: List[Dict[str, Any]] = []
        summary: Dict[str, Any] = {
            "tracks": 0, "libraryTotal": 0, "approximateFrom": -1, "corrected": "",
            "excluded": [], "conflicts": [], "broaden": [],
        }
        counts: Dict[str, int] = {}
        strip: List[Dict[str, Any]] = []

        if not text and not clauses:
            state.status = STATE_IDLE
        else:
            try:
                found = self._library.tracks(
                    text, clauses, self._sort_field, self._sort_ascending,
                )
                names = self._names(text) if text and not clauses else {}
                if kind in _NAME_KINDS:
                    rows = [_name_row(kind, entry) for entry in names.get(kind, [])]
                    ids = [0] * len(rows)
                else:
                    ids = found.ids
                    state.approximate_from = found.approximate_from
                    if kind == KIND_ALL:
                        strip = self._strip(text) if names else []
                counts = {KIND_TRACKS: len(found.ids)}
                counts.update({name: len(entries) for name, entries in names.items()})
                summary = self._summarise(text, clauses, found)
                state.status = STATE_RESULTS if ids else STATE_EMPTY
            except Exception as exc:  # noqa: BLE001
                state.status, state.error = STATE_ERROR, str(exc)
                self._activity.event('search.failed', ok=0,
                    detail=dict(error_type=type(exc).__name__, result_kind=kind,
                                clauses=self._diagnostic_clauses(clauses)))

        state.ids = list(ids)
        state.uids = self._mint_uids(len(ids))
        state.rows = rows
        state.selection.clear()
        self._summary, self._kind_counts, self._top_matches = summary, counts, strip
        self._selection = state.selection
        self.set_ids(state.ids, state.uids)
        self._announce()
        self.summary_changed.emit()

    def _names(self, text: str) -> Dict[str, list]:
        return {
            kind: self._library.names(index_kind, text)
            for kind, index_kind in _NAME_KINDS.items()
        }

    def _strip(self, text: str) -> List[Dict[str, Any]]:
        """Up to `STRIP_SIZE` names for the strip, a few of each kind.

        Only names matched as words — never one found inside another word. The
        strip has room for six and none for a guess: under ``avo`` it should
        offer *AVØ* and not *Veronica Bravo*.
        """
        found = {
            kind: self._library.names(index_kind, text, max_band=2)
            for kind, index_kind in _NAME_KINDS.items()
        }
        strip: List[Dict[str, Any]] = []
        for kind, quota in _STRIP_QUOTA:
            strip.extend(_strip_item(kind, entry) for entry in found[kind][:quota])
        # Room left over goes to whichever kind had more to give.
        for kind, quota in _STRIP_QUOTA:
            for entry in found[kind][quota:]:
                if len(strip) >= STRIP_SIZE:
                    return strip
                strip.append(_strip_item(kind, entry))
        return strip[:STRIP_SIZE]

    def _summarise(
        self, text: str, clauses: List[Clause], found: LibraryResult,
    ) -> Dict[str, Any]:
        summary: Dict[str, Any] = {
            "tracks": len(found.ids),
            "libraryTotal": len(self._library.index),
            "approximateFrom": found.approximate_from,
            "corrected": found.corrected,
            "excluded": [], "conflicts": [], "broaden": [],
        }
        if clauses:
            summary["excluded"] = self._library.excluded(text, clauses)
            summary["conflicts"] = [list(pair) for pair in find_conflicts(clauses)]
            if not found.ids:
                summary["broaden"] = self._library.broaden(text, clauses)
        return summary

    # ------------------------------------------------------------------
    # Recent searches
    # ------------------------------------------------------------------

    @Property("QVariantList", notify=recent_changed)
    def recentSearches(self) -> List[Dict[str, Any]]:  # noqa: N802
        """This session's searches, newest first: ``[{text, filters}]``.

        Only the ones somebody meant — see `rememberSearch`. Not kept between
        launches: a search is where you were, and a filter still narrowing
        things a week later is how a search comes to look broken.
        """
        return [dict(entry) for entry in self._recent]

    @Slot()
    def rememberSearch(self) -> None:  # noqa: N802
        """Record the search on screen as one worth coming back to.

        Called by a GUI at the moments that mean it was: a result played or
        opened, Enter pressed, the search taken somewhere else. Never on a
        keystroke — that would remember ``s``, ``sk`` and ``skr``.
        """
        if self.private_session():
            return
        text = self._query.strip()
        filters = self._get_filters()
        if not text and not filters:
            return
        entry = {"text": text, "filters": filters}
        key = (text.casefold(), repr(filters))
        kept = [e for e in self._recent if (e["text"].casefold(), repr(e["filters"])) != key]
        self._recent = ([entry] + kept)[:RECENT_SIZE]
        self.recent_changed.emit()

    @Slot(int)
    def applyRecent(self, index: int) -> None:  # noqa: N802
        """Run a remembered search again."""
        if not 0 <= index < len(self._recent):
            return
        entry = self._recent[index]
        if entry["text"] != self._query:
            self._query = entry["text"]
            self.query_changed.emit()
        self._clauses = parse_clauses(entry["filters"])
        self.filters_changed.emit()
        self.kind_changed.emit()
        self._run_library()

    def set_play_buckets(self, mapping) -> None:
        self._library.set_play_buckets(mapping)

    @Slot()
    def clearRecent(self) -> None:  # noqa: N802
        if self._recent:
            self._recent = []
            self.recent_changed.emit()

    # ------------------------------------------------------------------
    # Rows
    # ------------------------------------------------------------------

    def _mint_uids(self, count: int) -> List[int]:
        first = self._next_uid
        self._next_uid += count
        return list(range(first, self._next_uid))

    def _announce(self) -> None:
        self.search_results_changed.emit()
        self.result_count_changed.emit()
        self.state_changed.emit()

    # ------------------------------------------------------------------
    # Event bus handlers
    # ------------------------------------------------------------------

    @Slot(str, int)
    def _on_library_event(self, kind: str, identifier: int) -> None:
        """The library moved. Keep the index true; touch the list as little as possible.

        Only a deletion changes the rows on screen, because only a deletion
        makes one of them wrong. An edit repaints the row it changed; an
        addition waits for the next search. Re-running the search under
        someone reading its results would reset their scroll and their
        selection to tell them something they did not ask.
        """
        if kind == "deleted":
            self._library.track_removed(identifier)
            self._on_track_deleted(identifier)
        elif kind == "updated":
            self._library.track_changed(identifier)
            self.invalidate_track(identifier)
        elif kind == "track":
            self._library.track_changed(identifier)
        elif kind == "playlists":
            self._library.names_changed(PLAYLIST)
        else:
            self._library.names_changed()

    def _on_track_deleted(self, track_id: int) -> None:
        track_id = int(track_id)
        self._cache.invalidate(track_id)
        state = self._state
        rows = [i for i, tid in enumerate(state.ids) if tid == track_id]
        if not rows:
            return
        for row in reversed(rows):
            self.beginRemoveRows(QModelIndex(), row, row)
            state.selection.set_selected(state.uids[row], False)
            state.ids.pop(row)
            state.uids.pop(row)
            if state.rows:
                state.rows.pop(row)
            if 0 <= state.approximate_from and row < state.approximate_from:
                state.approximate_from -= 1
            self._set_vectors(state.ids, state.uids)
            self.endRemoveRows()
        self._announce()
        self.refresh_selection()


def _plain(raw: Any) -> Any:
    """A value from QML as plain Python — a ``QJSValue`` unwrapped."""
    return raw.toVariant() if hasattr(raw, "toVariant") else raw


def _as_list(raw: Any) -> list:
    raw = _plain(raw)
    return list(raw) if isinstance(raw, (list, tuple)) else []


def _playlist_rows(playlist_service: Any) -> List[Dict[str, Any]]:
    """Every playlist as ``{id, name, count, art}``, for the search index."""
    return [
        {"id": int(row["id"]), "name": row.get("name") or "",
         "count": int(row.get("track_count") or 0), "art": row.get("cover_hash") or ""}
        for row in playlist_service.get_summaries()
    ]


def _strip_item(kind: str, entry: Any) -> Dict[str, Any]:
    return {
        "kind": kind[:-1], "id": entry.id, "name": entry.name, "art": entry.art,
        "count": entry.count, "isComplete": bool(entry.extra.get("is_complete", False)),
    }


def _name_row(kind: str, entry: Any) -> Dict[str, Any]:
    """An artist, album or playlist as a row of a track list.

    Its name and picture are mirrored onto the track fields a plain delegate
    already binds, so a GUI that has not learned about `rowKind` shows the
    name and the artwork rather than an empty row.
    """
    mirrored = {"title": entry.name, "coverHash": entry.art}
    if kind == KIND_ARTISTS:
        return {
            "rowKind": "artist", "artistId": entry.id, "artistName": entry.name,
            "artistImageHash": entry.art, "artistTrackCount": entry.count, **mirrored,
        }
    if kind == KIND_ALBUMS:
        return {
            "rowKind": "album", "albumId": entry.id, "albumName": entry.name,
            "albumCoverHash": entry.art, "albumTrackCount": entry.count,
            "albumIsComplete": bool(entry.extra.get("is_complete", False)), **mirrored,
        }
    return {
        "rowKind": "playlist", "playlistId": entry.id, "playlistName": entry.name,
        "playlistCoverHash": entry.art, "playlistTrackCount": entry.count, **mirrored,
    }
