"""Track Source ViewModel — the rows a plugin's track source answers with.

A plugin can declare a **track source**: something that takes a query and
answers with rows of recordings, which Kroma may or may not already have. The
core knows nothing about what is behind one. It asks, shows the answer, marks
the rows the library already holds, and fetches a row into the library when
asked — the fetching itself being another plugin call. This class is that, and
the list model a plugin's page is drawn from.

**How a source is asked is the plugin's to say**, in its manifest
(`TrackSourceDecl`): from how many characters, a page of how many rows up to
how many, how long an answer may be reused, and whether to ask as the text
changes or only when the user submits. Nothing here assumes a network, a rate
limit or a catalogue; a plugin with any of those says so.

**One request in flight.** Each carries a token; a newer one tells the running
worker to stop, waits for its thread to go, and an answer carrying any token
but the latest is dropped — so a slow reply can never land under newer text.

**Failure is a state.** `state` is ``idle searching results empty error
unavailable``, and `error` is the plugin's or the host's own sentence. A GUI
draws it; nothing about a failed request is a toast.

Each source keeps its own rows, query and selection, so moving between two
plugins' pages, or leaving one and coming back, loses nothing.

**Nothing a source returns touches the database** until `downloadRow` has
fetched it, and then only through the same path every other import ends at.

Library search is `SearchViewModel`'s, and the two never share a list: one is
ranked over the library on the UI thread, the other is whatever order a plugin
answered in, seconds later.
"""

from __future__ import annotations

import time
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from PySide6.QtCore import Property, QModelIndex, QThread, Signal, Slot

from app.artwork.cover_service import CoverService
from app.events.event_bus import EventBus
from app.importer.import_workers import FetchAudioWorker
from app.library.fields import LOCAL_ROW_KEYS
from app.library.list_model import TrackListModel
from app.library.row_cache import MISS, TrackRowCache
from app.library.selection import InMemorySelection
from app.plugins.source_worker import TrackSourceWorker
from app.services.track_service import TrackService
from app.viewmodels.worker_threads import own_worker

STATE_IDLE = "idle"                # nothing has been asked
STATE_SEARCHING = "searching"      # a request is out
STATE_RESULTS = "results"
STATE_EMPTY = "empty"              # asked, and nothing answered
STATE_ERROR = "error"              # asked, and the asking failed
STATE_UNAVAILABLE = "unavailable"  # the source's plugin cannot be used

# Answers kept across every source. Each source says how long its own are
# good for; this only bounds how many are held at once.
CACHE_SIZE = 40

# What a source that declares nothing is asked with — the same defaults as
# `TrackSourceDecl`, for a provider that does not carry one.
_DEFAULT_POLICY: Dict[str, Any] = {
    "minQuery": 2, "pageSize": 20, "maxRows": 100,
    "cacheSeconds": 600, "searchAsYouType": False,
}

# Source rows are flat dicts using snake_case keys; catalog field keys are
# camelCase. Anything not listed here spells the same in both.
_ROW_KEY: Dict[str, str] = {
    "externalIds": "external_ids",
    "coverUrl": "cover_url",
    "coverHash": "cover_hash",
    "stashedDate": "stashed_date",
}


@dataclass
class _SourceState:
    """Rows, request bookkeeping and selection for one track source."""

    ids: List[int] = field(default_factory=list)          # library ids; 0 = not in the library
    uids: List[int] = field(default_factory=list)
    rows: List[Dict[str, Any]] = field(default_factory=list)
    selection: InMemorySelection = field(default_factory=InMemorySelection)
    #: The query these rows answer — not necessarily what is typed now.
    query: str = ""
    status: str = STATE_IDLE
    error: str = ""
    #: The request this state is waiting on. An answer carrying any other is late.
    token: int = 0
    more: bool = False
    loading_more: bool = False
    more_error: str = ""


def _cache_key(key: str, query: str) -> Tuple[str, str]:
    return key, " ".join(query.casefold().split())


class TrackSourceViewModel(TrackListModel):
    """One plugin track source at a time, and the rows it answered with."""

    query_changed = Signal()
    source_changed = Signal()
    # `sources` or `unavailableSources` changed — a plugin was turned on or off.
    sources_changed = Signal()
    # `state`, `error`, `isDraft`, `answeredQuery`, `canLoadMore`,
    # `isLoadingMore`, `loadMoreError`.
    state_changed = Signal()
    result_count_changed = Signal()

    # Download lifecycle, keyed by row uid
    download_completed = Signal(int, int)   # uid, track_id
    download_failed = Signal(int, str)      # uid, message
    download_finished = Signal(int)         # uid
    # Refused before it began, and why: nothing can fetch it, or its plugin's
    # terms have not been agreed to. Separate from download_failed because
    # nothing went wrong — the GUI answers this one with a route to Settings →
    # Plugins rather than an error.
    download_blocked = Signal(int, str)     # uid, reason
    # Refused before it began: a different download is still running. Also not a
    # failure, and a different answer again — there is nothing to turn on and
    # nothing to fix, only something to wait for.
    download_busy = Signal(int)             # uid that was turned away
    # What the download in flight is doing, as its source reports it.
    download_progress = Signal(int, str, float)  # uid, stage, percent (-1 unknown)
    # `downloadingUid` / `isDownloading` changed.
    downloading_changed = Signal()

    # A library track was deleted. Bus handlers can run on worker threads, so
    # this bounces the id back onto the UI thread before the model is touched.
    _track_deleted = Signal(int)

    def __init__(
        self,
        registry: Any,
        event_bus: EventBus,
        track_service: TrackService,
        cover_service: Optional[CoverService] = None,
        row_cache: Optional[TrackRowCache] = None,
        lyrics_service=None,
        parent=None,
        activity=None,
    ) -> None:
        super().__init__(row_cache, None, parent)
        from app.activity.recorder import NullRecorder
        self._activity = activity if activity is not None else NullRecorder()
        self._activity_jobs = {}
        self._activity_attempts = {}
        from uuid import uuid4
        self._activity_request_id = uuid4().hex
        # The providers. ``None`` — a plain install — means there are no
        # sources, and this model is simply empty.
        self._registry = registry
        self.event_bus = event_bus
        self.track_service = track_service
        self.cover_service = cover_service
        # Optional: a download with no lyrics service keeps no lyrics, which is
        # the same outcome as a lookup that found none.
        self._lyrics_service = lyrics_service

        self._query: str = ""
        self._source: str = ""
        # One state per source, made the first time it is shown and kept while
        # the source exists — moving away and back loses nothing.
        self._states: Dict[str, _SourceState] = {}
        self._idle = _SourceState()
        self._selection = self._idle.selection
        self._sources: List[Dict[str, Any]] = self._read_sources()
        self._unavailable: List[Dict[str, Any]] = self._read_unavailable()

        self._next_uid: int = 0
        self._next_token: int = 0
        # One download at a time — see `downloadRow`. Single-valued rather than
        # a map on purpose: two downloads in flight is not a state this class
        # can represent, so it is not a state a caller can talk it into.
        self._download_thread: Optional[QThread] = None
        self._download_worker: Optional[FetchAudioWorker] = None
        self._downloading_uid: int = -1
        # One request at a time, and the one waiting to follow it: a newer
        # request replaces whatever is waiting, and starts when the thread of
        # the one it overtook has gone.
        self._request_thread: Optional[QThread] = None
        self._request_worker: Optional[TrackSourceWorker] = None
        self._pending: Optional[Tuple[str, str, int, int, int]] = None
        # Not `_cache`: that is the row cache `TrackListModel` reads through.
        self._answers: "OrderedDict[Tuple[str, str], Tuple[float, list, bool]]" = OrderedDict()

        self._track_deleted.connect(self._on_track_deleted)
        event_bus.subscribe("track.deleted", self._bounce_deleted)
        if registry is not None and hasattr(registry, "changed"):
            registry.changed.connect(self._on_providers_changed)

    def _bounce_deleted(self, *payload: Any) -> None:
        first = payload[0] if payload else 0
        identifier = first if isinstance(first, int) else getattr(first, "id", 0)
        self._track_deleted.emit(int(identifier or 0))

    @property
    def _active(self) -> _SourceState:
        if not self._source:
            return self._idle
        return self._states.setdefault(self._source, _SourceState())

    def _policy(self, key: Optional[str] = None) -> Dict[str, Any]:
        key = self._source if key is None else key
        for source in self._sources:
            if source["key"] == key:
                return source
        return _DEFAULT_POLICY

    # ------------------------------------------------------------------
    # Rows, which carry their own values
    # ------------------------------------------------------------------

    def local_value(self, row: int, key: str) -> Any:
        """Serve every field from the row the source returned.

        A row here is not a `tracks` row, even when the library holds the same
        recording: what is shown is what the source said, and a row cache that
        has never heard of it would answer with nothing, forever.
        """
        rows = self._active.rows
        if not rows or row >= len(rows):
            return MISS
        return rows[row].get(_ROW_KEY.get(key, key))

    def row_value(self, row: int, key: str) -> Any:
        rows = self._active.rows
        if rows and row < len(rows):
            # A row the library does not hold has no track id. Report that as
            # None rather than 0 so a GUI can tell "not a library track" from
            # "id 0".
            if key == "trackId":
                return self._ids[row] or None
            # ROW fields with no database behind them — `coverUrl` above all,
            # which is the only artwork such a row has. These never reach
            # ``local_value``: ``data()`` sends the whole ROW tier here.
            if key in LOCAL_ROW_KEYS:
                value = rows[row].get(_ROW_KEY.get(key, key))
                # `rowKind` is the one field every row must answer, so a
                # delegate can branch on it unconditionally.
                if value is None and key == "rowKind":
                    return "track"
                return value
        elif key == "rowKind":
            return "track"
        return super().row_value(row, key)

    # ------------------------------------------------------------------
    # Sources
    # ------------------------------------------------------------------

    @Property("QVariantList", notify=sources_changed)
    def sources(self) -> List[Dict[str, Any]]:
        """The usable track sources: ``[{key, label, icon, plugin, minQuery,
        pageSize, maxRows, cacheSeconds, searchAsYouType}]``.

        Empty on a plain install, which with `unavailableSources` also empty is
        a GUI's cue to offer no source at all. The asking policy is the
        plugin's, copied from its manifest, so a GUI can say "type at least
        three characters" without guessing.
        """
        return [dict(source) for source in self._sources]

    @Property("QVariantList", notify=sources_changed)
    def unavailableSources(self) -> List[Dict[str, Any]]:  # noqa: N802
        """Sources an installed plugin would offer if it could be used.

        ``[{key, label, plugin, pluginName, reason, enabled, needsConsent}]``
        — turned off (``enabled`` false), waiting on its terms, incompatible,
        or stopped after crashing. Listed so a GUI can show the source with
        the reason beside it rather than have it disappear; one may be made
        current, and `state` is then ``unavailable``.
        """
        return [dict(source) for source in self._unavailable]

    def _get_source(self) -> str:
        return self._source

    def _set_source(self, key: str) -> None:
        key = str(key or "")
        if key and key not in self._known_keys():
            return
        if key == self._source:
            return
        self._source = key
        self._activate(self._active)
        self.source_changed.emit()
        self._announce()
        # Choosing a source with something already typed is asking it that
        # question — through the cache first, so coming back to an answer
        # already given asks nothing.
        state = self._active
        typed = self._query.strip()
        if key and typed and typed != state.query and self._source_issue() is None:
            self._submit(key)

    #: The source on screen, by key, or ``""`` for none.
    source = Property(str, _get_source, _set_source, notify=source_changed)

    @Slot(str)
    def setSource(self, key: str) -> None:  # noqa: N802
        """Show *key*'s rows — and ask it what is typed, if it has not been."""
        self._set_source(key)

    @Property(str, notify=source_changed)
    def label(self) -> str:
        """What the source on screen is called, as its plugin names it."""
        for source in self._sources + self._unavailable:
            if source["key"] == self._source:
                return str(source.get("label") or "")
        return ""

    def _known_keys(self) -> set:
        return {s["key"] for s in self._sources} | {s["key"] for s in self._unavailable}

    def _source_issue(self) -> Optional[Dict[str, Any]]:
        return next((s for s in self._unavailable if s["key"] == self._source), None)

    def _read_sources(self) -> List[Dict[str, Any]]:
        if self._registry is None:
            return []
        out = []
        for source in self._registry.track_sources():
            decl = getattr(source, "source", None)
            out.append({
                "key": source.key, "label": source.label, "icon": source.icon,
                "plugin": source.plugin_id,
                "minQuery": int(getattr(decl, "min_query", _DEFAULT_POLICY["minQuery"])),
                "pageSize": int(getattr(decl, "page_size", _DEFAULT_POLICY["pageSize"])),
                "maxRows": int(getattr(decl, "max_rows", _DEFAULT_POLICY["maxRows"])),
                "cacheSeconds": int(getattr(decl, "cache_seconds", _DEFAULT_POLICY["cacheSeconds"])),
                "searchAsYouType": bool(
                    getattr(decl, "search_as_you_type", _DEFAULT_POLICY["searchAsYouType"])
                ),
            })
        return out

    def _read_unavailable(self) -> List[Dict[str, Any]]:
        reader = getattr(self._registry, "unavailable_track_sources", None)
        if reader is None:
            return []
        usable = {source["key"] for source in self._sources}
        return [dict(s) for s in reader() if s.get("key") not in usable]

    @Slot()
    def _on_providers_changed(self) -> None:
        """A plugin went on or off. Re-read the sources.

        A source that has gone entirely takes its rows with it — there is
        nothing left that could fetch them — and if it was the one on screen,
        none is. One that has only become unusable stays, with the reason.
        """
        self._sources = self._read_sources()
        self._unavailable = self._read_unavailable()
        known = self._known_keys()
        for key in list(self._states):
            if key not in known:
                del self._states[key]
        self.sources_changed.emit()
        if self._source and self._source not in known:
            self._source = ""
            self._activate(self._idle)
            self.source_changed.emit()
            self._announce()
        else:
            self.refresh_identity_roles()
            self.state_changed.emit()

    def _activate(self, state: _SourceState) -> None:
        """Point the model at one source's rows."""
        self._selection = state.selection
        self.set_ids(state.ids, state.uids)

    def _announce(self) -> None:
        self.result_count_changed.emit()
        self.state_changed.emit()

    # ------------------------------------------------------------------
    # The query, and where it stands
    # ------------------------------------------------------------------

    def _get_query(self) -> str:
        return self._query

    def _set_query(self, text: str) -> None:
        text = str(text or "")
        if text == self._query:
            return
        self._query = text
        self.query_changed.emit()
        if self._source and self._policy()["searchAsYouType"] and self._source_issue() is None:
            self._submit(self._source)
        else:
            # Not asked yet. What changed is only that the text and the rows
            # now disagree — `isDraft`.
            self.state_changed.emit()

    #: What to ask. Setting it asks nothing unless the source said to be asked
    #: as the text changes; otherwise `runSearch()` does.
    query = Property(str, _get_query, _set_query, notify=query_changed)

    @Slot()
    def runSearch(self) -> None:  # noqa: N802
        """Ask the source on screen for what is typed, from its first row.

        Not called ``submit``: this class is a ``QAbstractItemModel``, which
        already has a virtual slot by that name returning ``bool``.
        """
        if self._source and self._source_issue() is None:
            self._submit(self._source)

    @Property(str, notify=state_changed)
    def state(self) -> str:
        """Where the source on screen stands — one of the ``STATE_*`` words."""
        if self._source and self._source_issue() is not None:
            return STATE_UNAVAILABLE
        return self._active.status

    @Property(str, notify=state_changed)
    def error(self) -> str:
        """Why, when `state` is ``error`` or ``unavailable``. For the user to read."""
        issue = self._source_issue() if self._source else None
        if issue is not None:
            return str(issue.get("reason") or "")
        return self._active.error

    @Property(bool, notify=state_changed)
    def isDraft(self) -> bool:  # noqa: N802
        """Whether the text holds something the source has not been asked."""
        typed = self._query.strip()
        state = self._active
        return bool(self._source) and bool(typed) and typed != state.query \
            and state.status != STATE_SEARCHING

    @Property(str, notify=state_changed)
    def answeredQuery(self) -> str:  # noqa: N802
        """The query the rows on screen answer, which is not always what is typed."""
        return self._active.query

    @Property(bool, notify=state_changed)
    def canLoadMore(self) -> bool:  # noqa: N802
        return self._active.more

    @Property(bool, notify=state_changed)
    def isLoadingMore(self) -> bool:  # noqa: N802
        return self._active.loading_more

    @Property(str, notify=state_changed)
    def loadMoreError(self) -> str:  # noqa: N802
        """Why the last request for more rows failed. The rows already here stay."""
        return self._active.more_error

    @Property(int, notify=result_count_changed)
    def result_count(self) -> int:
        return len(self._ids)

    # ------------------------------------------------------------------
    # Asking
    # ------------------------------------------------------------------

    def _submit(self, key: str) -> None:
        """Ask the source *key* for what is typed, from its first row."""
        state = self._states.setdefault(key, _SourceState())
        policy = self._policy(key)
        typed = self._query.strip()
        self._next_token += 1
        state.token = self._next_token
        state.loading_more, state.more_error, state.error = False, "", ""

        if not typed or len(typed) < policy["minQuery"]:
            # Nothing to ask. Whatever was showing answered a different
            # question, so it goes.
            state.query, state.status, state.more = "", STATE_IDLE, False
            self._set_rows(state, [])
            self._drop_pending()
            return

        state.query = typed
        cached = self._cache_get(key, typed, policy["cacheSeconds"])
        if cached is not None:
            rows, more = cached
            state.more = more
            rows = [dict(r) for r in rows]
            self._mark_owned(rows)
            state.status = STATE_RESULTS if rows else STATE_EMPTY
            self._set_rows(state, rows)
            # Anything still out is for an older question.
            self._drop_pending()
            return

        state.status, state.more = STATE_SEARCHING, False
        self._set_rows(state, [])
        self._ask(key, typed, 0, min(policy["pageSize"], policy["maxRows"]), state.token)

    def _drop_pending(self) -> None:
        self._pending = None
        if self._request_worker is not None:
            self._request_worker.cancel()

    @Slot()
    def loadMore(self) -> None:  # noqa: N802
        """Ask the source on screen for its next page and add it to the list."""
        state = self._active
        if not self._source or not state.more or state.loading_more \
                or state.status != STATE_RESULTS:
            return
        self._next_token += 1
        state.token = self._next_token
        state.loading_more, state.more_error = True, ""
        self.state_changed.emit()
        # The last page is only as long as the cap leaves room for.
        policy = self._policy()
        limit = min(policy["pageSize"], policy["maxRows"] - len(state.rows))
        self._ask(self._source, state.query, len(state.rows), limit, state.token)

    @Slot()
    def cancelSearch(self) -> None:  # noqa: N802
        """Stop waiting for the request in flight."""
        state = self._active
        if state.status != STATE_SEARCHING and not state.loading_more:
            return
        self._next_token += 1
        state.token = self._next_token
        self._drop_pending()
        if state.loading_more:
            state.loading_more = False
        else:
            state.status, state.query = STATE_IDLE, ""
        self.state_changed.emit()

    @Slot()
    def retry(self) -> None:
        """Ask again — after an error, or for more rows that did not arrive."""
        if not self._source:
            return
        state = self._active
        if state.more_error:
            state.more_error = ""
            self.loadMore()
        else:
            self._answers.pop(_cache_key(self._source, self._query.strip()), None)
            self._submit(self._source)

    def _ask(self, key: str, query: str, offset: int, limit: int, token: int) -> None:
        """Queue one request. It starts now, or when the one it overtook is gone.

        Not called ``_request``: that is `TrackListModel`'s row fetch, and a
        method here by that name would replace it.

        Only one request is ever in flight, and only one ever waits: a newer
        request replaces whatever was waiting, because what was waiting has
        just been overtaken too. The running one is told to stop rather than
        left to finish work nobody will look at.
        """
        self._pending = (key, query, offset, limit, token)
        if self._request_thread is not None:
            if self._request_worker is not None:
                self._request_worker.cancel()
            return
        self._start_pending()

    def _start_pending(self) -> None:
        pending, self._pending = self._pending, None
        if pending is None:
            return
        key, query, offset, limit, token = pending
        state = self._states.get(key)
        if state is None or state.token != token:
            return  # overtaken while it waited
        source = self._registry.track_source(key) if self._registry is not None else None
        if source is None:
            self._on_request_failed(key, token, "That source is no longer available.")
            return

        thread = QThread(self)
        worker = TrackSourceWorker(source, query, token, offset, limit)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(self._on_request_finished)
        worker.failed.connect(self._on_request_failed)
        own_worker(thread, worker, self._on_request_stopped)
        self._request_thread = thread
        self._request_worker = worker
        thread.start()

    @Slot(str, int, list)
    def _on_request_finished(self, key: str, token: int, results: list) -> None:
        state = self._states.get(key)
        # The source went while it was asked, or the answer is to a question
        # that has since been replaced. Either way it has nowhere to go — and
        # must not land under text it does not answer.
        if state is None or state.token != token:
            return
        policy = self._policy(key)
        results = list(results)
        self._mark_owned(results)
        fetched = len(state.rows) + len(results) if state.loading_more else len(results)
        # A short page is the last one; so is reaching the cap.
        asked = min(policy["pageSize"], policy["maxRows"] - (fetched - len(results)))
        more = len(results) >= asked and fetched < policy["maxRows"]

        if state.loading_more:
            state.loading_more, state.more = False, more
            self._append_rows(state, results)
        else:
            state.more = more
            state.status = STATE_RESULTS if results else STATE_EMPTY
            self._set_rows(state, results)
        self._cache_put(key, state.query, state.rows, state.more, policy["cacheSeconds"])

    @Slot(str, int, str)
    def _on_request_failed(self, key: str, token: int, message: str) -> None:
        state = self._states.get(key)
        if state is None or state.token != token:
            return
        self._activity.event('source.failed', ok=0, op_id=f'source:{self._activity_request_id}:{token}',
            detail=dict(source=key, plugin_id=self._policy(key).get('plugin', ''),
                        stage='more' if state.loading_more else 'first',
                        error_type=getattr(self._request_worker, 'error_type', 'SourceError')))
        if state.loading_more:
            # The rows already here are still an answer. Only the asking for
            # more failed, and that is said beside them rather than instead.
            state.loading_more, state.more_error = False, str(message)
        else:
            state.status, state.error = STATE_ERROR, str(message)
            state.more = False
        if state is self._active:
            self.state_changed.emit()

    @Slot()
    def _on_request_stopped(self) -> None:
        """The request's thread has gone. Release it, and start whatever waited."""
        self._request_thread = None
        self._request_worker = None
        self._start_pending()

    def _mark_owned(self, rows: List[Dict[str, Any]]) -> None:
        """Note on each row which library track it already is, if any.

        Through `find_owned`, which is the same question the import list asks
        and asks it the same way: by every id that names the recording, and
        then by the recording itself — so the badge here and the list there
        cannot disagree about one row.
        """
        if not rows:
            return
        for row, track_id in zip(rows, self.track_service.find_owned(rows)):
            row["id"] = track_id

    def _mint_uids(self, count: int) -> List[int]:
        first = self._next_uid
        self._next_uid += count
        return list(range(first, self._next_uid))

    def _set_rows(self, state: _SourceState, rows: List[Dict[str, Any]]) -> None:
        state.rows = rows
        state.ids = [int(r.get("id") or 0) for r in rows]
        state.uids = self._mint_uids(len(rows))
        state.selection.clear()
        if state is self._active:
            self._activate(state)
            self._announce()

    def _append_rows(self, state: _SourceState, rows: List[Dict[str, Any]]) -> None:
        if not rows:
            if state is self._active:
                self.state_changed.emit()
            return
        first = len(state.rows)
        active = state is self._active
        if active:
            self.beginInsertRows(QModelIndex(), first, first + len(rows) - 1)
        state.rows.extend(rows)
        state.ids.extend(int(r.get("id") or 0) for r in rows)
        state.uids.extend(self._mint_uids(len(rows)))
        if active:
            self._set_vectors(state.ids, state.uids)
            self.endInsertRows()
            self._announce()

    def _cache_get(self, key: str, query: str, seconds: int) -> Optional[Tuple[list, bool]]:
        found = self._answers.get(_cache_key(key, query))
        if found is None:
            return None
        stamp, rows, more = found
        if time.monotonic() - stamp > seconds:
            del self._answers[_cache_key(key, query)]
            return None
        self._answers.move_to_end(_cache_key(key, query))
        return rows, more

    def _cache_put(self, key: str, query: str, rows: list, more: bool, seconds: int) -> None:
        if seconds <= 0:
            return
        # A copy: rows on screen gain a library id when they are downloaded,
        # and an answer reused later must be marked afresh, not remembered.
        self._answers[_cache_key(key, query)] = (time.monotonic(), [dict(r) for r in rows], more)
        self._answers.move_to_end(_cache_key(key, query))
        while len(self._answers) > CACHE_SIZE:
            self._answers.popitem(last=False)

    # ------------------------------------------------------------------
    # Rows
    # ------------------------------------------------------------------

    @Slot(int, result="QVariant")
    def sourceRow(self, uid: int):  # noqa: N802
        """The whole row behind *uid*, as the source returned it, or ``None``.

        A row carries more than the roles expose — the artwork URLs have no
        catalog field at all, and the release date is not spelled ``date`` —
        and pairing a local file with it wants all of it. Reads every source's
        rows rather than the one on screen, so moving between pages does not
        change the answer. A copy, so a GUI cannot edit the rows out from
        under the model.
        """
        found = self._find_row(uid)
        return dict(found[1]) if found is not None else None

    def _find_row(self, uid: int) -> Optional[tuple[_SourceState, Dict[str, Any], int]]:
        for state in self._states.values():
            if uid in state.uids:
                index = state.uids.index(uid)
                return state, state.rows[index], index
        return None

    @Slot(int)
    def _on_track_deleted(self, track_id: int) -> None:
        """A library track went. Rows that were it are no longer in the library.

        They stay on the page — the source still offers them — and become
        something that can be fetched again.
        """
        track_id = int(track_id)
        if track_id <= 0:
            return
        self._cache.invalidate(track_id)
        for state in self._states.values():
            for row, tid in enumerate(state.ids):
                if tid != track_id:
                    continue
                state.ids[row] = 0
                state.rows[row]["id"] = None
                if state is self._active:
                    self._set_vectors(state.ids, state.uids)
                    self.dataChanged.emit(self.index(row), self.index(row))

    # ------------------------------------------------------------------
    # Downloads
    # ------------------------------------------------------------------

    @Property(int, notify=downloading_changed)
    def downloadingUid(self) -> int:  # noqa: N802
        """The row being downloaded right now, or -1 when idle.

        The one place a GUI should read a row's download state from. A row that
        latches its own spinner on click instead will lose it: these cells live
        in list delegates, and scrolling one out of the cache buffer and back
        destroys and rebuilds it with every local flag at its default. Read off
        here it cannot drift — the same reason `importVM.stashingUid` exists.

        Read-only by construction. There is no setter, so a GUI cannot claim or
        release the slot; only `downloadRow` and a thread ending move it.
        """
        return self._downloading_uid

    @Property(bool, notify=downloading_changed)
    def isDownloading(self) -> bool:  # noqa: N802
        """Whether a download is in flight. What greys out the other buttons."""
        return self._downloading_uid >= 0

    @Slot(int)
    def downloadRow(self, uid: int) -> None:  # noqa: N802
        """Start one download, if nothing else is downloading.

        **Downloads run one at a time, and the limit is enforced here.** Not in
        the GUI: a dimmed button is a courtesy, and this method is the only way
        to reach `FetchAudioWorker` from a source's rows, so it is where the
        limit has to hold however the call arrives.

        The reason is that every download ends by writing to the database
        through the one `Session` the whole application shares
        (`bootstrap.create_session`), and a SQLAlchemy session is not
        thread-safe. Two workers finishing at once can interleave their flushes:
        one commits the other's half-built track, `get_or_create` resolves the
        same artist twice, or the session raises mid-flush and a download that
        actually succeeded is reported as failed. The import pipeline reached
        the same conclusion about the same write path first; see the note atop
        `app.importer.import_workers`.

        Three ways in and three different answers, in this order:

        * the row already downloading — silence. Clicking it twice means the
          user wants what is already happening.
        * nothing can fetch it — `download_blocked`, with the reason, so the
          GUI can offer Settings → Plugins. Ahead of the busy check because that
          stays the honest answer whether or not something else is running.
        * something else downloading — `download_busy`, and nothing starts.
        """
        uid = int(uid)
        if uid < 0 or uid == self._downloading_uid:
            return
        found = self._find_row(uid)
        if found is None:
            return
        _state, row, _index = found

        # Refused here so no thread is ever started for a download that cannot
        # happen. The plugin host checks consent again on its own, immediately
        # before the request goes out.
        source = self._registry.audio_source_for(row) if self._registry is not None else None
        if source is None:
            self._activity.event('download.blocked', ok=0, detail={'reason': 'no_source'})
            self.download_blocked.emit(
                uid, "No enabled plugin can fetch this track. "
                     "Install or turn one on in Settings → Plugins.",
            )
            return
        if not self._registry.has_consent(source.plugin_id):
            self._activity.event('download.blocked', ok=0, detail=dict(reason='no_consent', plugin_id=source.plugin_id))
            self.download_blocked.emit(uid, f"{source.name} needs you to agree to its terms first.")
            return

        if self._downloading_uid >= 0:
            self.download_busy.emit(uid)
            return

        # The row this download came from already knows every credited artist
        # and their identities — the fetched file may only know the primary's.
        # It is sitting in memory either way, so handing it over costs nothing
        # and identifies the whole credit rather than a third of it. Added only
        # when non-empty: `fetch_and_stash` counts any non-empty value as a win
        # and an empty *list* passes that test, so `[]` here would erase what
        # the source did supply.
        override: Optional[Dict[str, Any]] = (
            {"artist_refs": row["artist_refs"]} if row.get("artist_refs") else None
        )

        thread = QThread(self)
        worker = FetchAudioWorker(
            uid, row, self.track_service, self._registry, self.cover_service,
            metadata_override=override,
            lyrics_service=self._lyrics_service,
        )
        worker.moveToThread(thread)

        thread.started.connect(worker.run)
        worker.finished.connect(self._on_download_worker_finished)
        worker.failed.connect(self._on_download_worker_failed)
        worker.done.connect(self._on_download_worker_done)
        worker.progress.connect(self.download_progress)
        own_worker(thread, worker, self._on_download_thread_stopped)

        # Claimed before the thread exists, so there is no window in which the
        # work has started but the slot still reads free. Everything from here
        # to `_on_download_thread_stopped` runs on the main thread — this slot
        # is called from QML, and the worker's signals cross back queued — so
        # the check above and this claim cannot be split by another caller.
        self._activity_attempts[uid] = self._activity_attempts.get(uid, 0) + 1
        self._activity_jobs[uid] = self._activity.job('download', surface='source',
            plugin_id=source.plugin_id, source=self._source, sensitive=(_state.query, self._query),
            title=row.get('title', ''), artist=row.get('artist', ''), attempt=self._activity_attempts[uid])
        self._downloading_uid = uid
        self._download_thread = thread
        self._download_worker = worker
        thread.start()
        # Last, so nothing handling it can observe a claim without a thread.
        self.downloading_changed.emit()

    def _activity_track(self, track_id):
        from app.activity.references import track_reference
        return track_reference(self.track_service, track_id)

    @Slot(int, int)
    def _on_download_worker_finished(self, uid: int, track_id: int) -> None:
        found = self._find_row(uid)
        if found is not None:
            state, result, row = found
            result["id"] = track_id
            state.ids[row] = int(track_id)
            if state is self._active:
                self._set_vectors(state.ids, state.uids)
                self.dataChanged.emit(self.index(row), self.index(row))
        job = self._activity_jobs.pop(uid, None)
        if job:
            job.finish(ok=True, outcome='completed', item=self._activity_track(track_id) if job.accepted else None)
        self.download_completed.emit(uid, track_id)

    @Slot(int, str)
    def _on_download_worker_failed(self, uid: int, error_message: str) -> None:
        job = self._activity_jobs.pop(uid, None)
        if job:
            job.sensitive += (self._query, *(state.query for state in self._states.values()))
            job.finish(outcome='failed', message=error_message, error_type=getattr(self._download_worker, 'error_type', 'DownloadError'))
        self.download_failed.emit(uid, error_message)

    @Slot(int)
    def _on_download_worker_done(self, uid: int) -> None:
        """This download is over. Its thread may not be — see `own_worker`."""
        job = self._activity_jobs.pop(uid, None)
        if job:
            job.finish(outcome='cancelled')
        self.download_finished.emit(uid)

    @Slot()
    def _on_download_thread_stopped(self) -> None:
        """The download's thread has gone. Release it, and free the slot.

        ``QThread.finished`` carries nothing to say which download ended, and
        does not need to: there is only ever one.

        Freeing the slot here rather than on the worker's ``done`` is what makes
        the limit mean what `downloadRow` says it means. ``done`` is emitted
        from inside ``run``, with the thread still alive — releasing there would
        let the next download start alongside a worker that has not finished
        unwinding. By ``finished`` the previous worker is genuinely gone, so no
        two of them are ever live at once, whatever they were doing.

        This is also where the references are dropped, which they may not be any
        earlier; see :mod:`app.viewmodels.worker_threads` for what goes wrong.
        """
        self._download_thread = None
        self._download_worker = None
        if self._downloading_uid >= 0:
            self._downloading_uid = -1
            self.downloading_changed.emit()

    def shutdown(self) -> None:
        """Ask a download or a request in flight to stop, before the window goes."""
        self._pending = None
        if self._download_worker is not None:
            self._download_worker.cancel()
        if self._request_worker is not None:
            self._request_worker.cancel()
