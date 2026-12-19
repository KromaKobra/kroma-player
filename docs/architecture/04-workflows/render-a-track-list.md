# Render a track list

Read this if rows are not appearing, are appearing blank, or are appearing too
slowly — or if you are adding something a list can show.

**Prerequisites:** [Containers](../02-containers.md) ·
[library-core](../03-components/library-core.md).

This is the hot path every contributor meets first, and everything else in the
application assumes it.

---

## 1. Trigger

A GUI **declares** a list. It is not handed one.

`gui/nocturne/views/LibraryView.qml`:

```qml
TrackQuery {
    id: libraryTracks
    sortField: Theme.prefs.librarySort
    sortAscending: Theme.prefs.librarySortAsc
}
```

and binds it as a model, in `gui/nocturne/components/TrackTable.qml`.

`gui/nocturne/views/ArtistView.qml` declares a second one filtered on
`artistId`, which is how an artist page exists without a backend list model of
its own.

Everything below is the same whether the list is a `TrackQuery`, the queue, a
playlist or a search result — all five are `TrackListModel` subclasses.

---

## 2. Sequence

```mermaid
sequenceDiagram
    participant QML as QML (main thread)
    participant TQ as TrackQuery
    participant M as TrackListModel
    participant C as TrackRowCache
    participant R as TrackRepository
    participant P as CoverImageProvider (Qt image thread)

    Note over QML,TQ: component creation
    QML->>TQ: construct
    TQ->>TQ: schedule refresh (zero-timer)
    QML->>TQ: sortField = "artist"
    QML->>TQ: filters = [...]
    Note over TQ: still one pending refresh, not three
    TQ->>R: query_ids(filters, sort, asc)
    R-->>TQ: [id, id, id, …]
    TQ->>M: set_ids(...)
    M-->>QML: modelReset, countChanged

    Note over QML,M: first paint
    QML->>M: data(row, "title")
    M->>C: get(id, "title")
    C-->>M: MISS
    M->>M: record page + key, start 16 ms timer
    M-->>QML: None → placeholder
    Note over QML,M: …dozens more data() calls, coalesced…
    M->>M: _flush()
    M->>C: fetch(ids of live pages, keys)
    C->>R: fetch_scalar_rows(ids)
    C->>R: fetch_artists(ids)
    R-->>C: rows
    M-->>QML: dataChanged(rows, roles of those tiers only)
    QML->>M: data(row, "title")
    M-->>QML: the value

    Note over QML,P: artwork, separately
    QML->>P: image://cover/<hash>
    P->>P: LRU hit, or read covers.db + decode AVIF
    P-->>QML: QImage
```

---

## 3. Step by step

### Construction

`TrackQuery.__init__()` resolves its `TrackRepository`, `TrackRowCache` and
`EventBus` through `library_context()` — the module global installed by
`create_service_registry()`. It subscribes to `track.added`, `track.updated` and
`track.deleted`, and then **schedules** the first query rather than running it.

That scheduling is the first thing that looks odd and is not:

> When QML is constructing the object it has not assigned `filters` or
> `sortField` yet, so querying here would read the whole library and then
> immediately re-read it. The zero-timer fires once component creation has
> finished and before anything is rendered, so the single query it runs sees the
> final property values.

`QQmlParserStatus` would express this directly and **does not work** — PySide6
never calls `classBegin`/`componentComplete` on Python types registered with
`qmlRegisterType`. There is a comment saying so; do not "fix" it.

### The id query

`_run_query()` parses the QML filter dicts through `parse_clauses()`, dropping
malformed entries, and calls `TrackRepository.query_ids()`.

**One column, no row data.** That is what lets a list of 10 000 tracks be
structurally complete before a single field has been read. `_apply_sort()`
appends `Track.id` as a tiebreak in the same direction as the sort — see
[data-access](../03-components/data-access.md#the-filter-and-sort-compiler) for
why the direction matters.

A failed query is logged and **leaves the previous result in place** rather than
emptying the list.

`set_ids()` resets the model, clears the unresolved set and the pending pages,
and **clears the recorded viewport** — the old one described a different list, so
clamping against it would drop the very rows the GUI is about to ask for.

### Rows arriving

`data()` is called by Qt for exactly the rows and roles it is about to draw.

| Field tier | `data()` does |
|---|---|
| `ROW` | `row_value()` — identity, selection, and anything a non-library list serves itself |
| `SCALAR` / `ARTISTS` / `GENRES` | `local_value()` first (usually `MISS`), then the shared cache |

On a cache miss it records the page and the key, starts the flush timer, and
returns `None`. **No I/O, and no `dataChanged`.**

`_flush()` then:

1. drops demand for pages the viewport has left (`_live_pages()`);
2. adds one page in the direction of travel (`_with_prefetch()`);
3. asks the cache to `fetch()` the ids for the keys demanded;
4. records ids that came back empty, so they are not requested forever;
5. emits `dataChanged` over **every row the flush covered**, naming **only the
   roles those tiers could have filled**.

Both halves of step 5 are deliberate and both were bugs once. Rows: the cache is
shared, so a row can be filled by a *different* list between missing here and
this flush, and filtering on "what this fetch actually filled" would leave the
delegate showing its blank permanently — **it is the miss that earns the repaint,
not the read.** Roles: a page read can only have moved the tiers it touched, and
saying "all roles" re-fires `uid`, `trackId` and `isSelected` at every delegate on
screen.

### The cache

`TrackRowCache.fetch()` works out which **tiers** the requested keys need, and
queries only the tiers actually missing, only for the ids missing them. A tier
fills atomically, which is what lets `get()` distinguish "not fetched" from
"fetched, and NULL".

Keyed by track id, so it is shared across every list and survives a re-sort
untouched.

### Scrolling

`setVisibleRange()` is optional and does two jobs — warm the pages under the
viewport, and remember where the viewport is.

It also distinguishes **reading from sweeping** from distance alone: movement of
less than a viewport is reading; anything further is a drag, flick or jump, and
pushes the flush out to `SETTLE_MS`. That inference is deliberate — a GUI passing
down a "scrolling fast" flag would put knowledge of gestures into a model whose
whole premise is that it infers demand rather than being told about it.

### Artwork

Separate from the row data entirely. QML asks for
`image://cover/<hash>`, `CoverImageProvider.requestImage()` runs on a **Qt image
thread**, and the byte-bounded LRU is what stops that decode reading as scroll
lag — see [artwork](../03-components/artwork.md#the-provider-and-why-its-cache-is-bounded-by-bytes).

### Staying current

| Event | `TrackQuery` does |
|---|---|
| `track.updated` | `invalidate_track(id)` and repaint. Membership and order are unchanged — **no re-query** |
| `track.added`, `track.deleted` | invalidate that id, then re-run the id query |

Both handlers bounce through `_libraryChanged`, a Qt signal, because the bus
fires on whichever thread emitted — for an import stash, a worker thread.

---

## 4. Where state lands

**Nothing is written.** This is the one workflow that is purely a read.

| Held in | What |
|---|---|
| `TrackListModel._ids` / `_uids` | the ordered vector, in memory |
| `TrackRowCache` | up to `DEFAULT_CAPACITY` (4096) rows, LRU, shared by every list |
| `CoverImageProvider` LRU | up to `DEFAULT_LRU_BYTES` (48 MB) of decoded images |
| `Theme.prefs.librarySort` etc. | the GUI's own state, in `gui.nocturne.*` |

---

## 5. Failure modes

| What happens | What the user sees | Where |
|---|---|---|
| The id query raises | The previous result stays; nothing blanks | `_run_query()` logs and returns |
| A page fetch raises | Those rows stay blank and are re-requested on the next scroll | `TrackRowCache.fetch()` catches per tier |
| A track is in the vector but not the database | Blank row, requested once, then never again | `_mark_unresolved()` |
| A cover hash has no row in `covers.db` | The QML placeholder | The provider returns nothing |
| An AVIF decode fails | The QML placeholder | `_decode_to_qimage()` |
| `library_context()` not installed | **RuntimeError at construction** | Deliberate: a wiring bug should fail loudly, not produce a silently empty list |
| A `TrackQuery` declared in QML is destroyed | It stops listening and gives up its ids | Nothing to call. One held from Python needs `detach()` when its owner is done |

The one *performance* failure worth naming: if scrolling stutters, it is almost
always the cover LRU thrashing rather than the row cache. The decode holds the
GIL, and the thread it takes it from is the one running `data()`.

---

## 6. Where to change what

### Add a field a list can show

Append one `Field` to `FIELDS` in `app/library/fields.py`. Roles, role names, the
QML catalog and the cache all follow. **Only ever append** — declaration order
fixes the role numbers.

Full recipe, including the sortable and filterable cases:
[Add a track column](../../guides/add-a-track-column.md).

### Add a list of library tracks

Declare a `TrackQuery` in QML. **No backend change.** If it needs a filter the
vocabulary does not have, see
[search](../03-components/search.md#filters-one-vocabulary-hard-constraints).

### Add a list whose rows are not library tracks

Subclass `TrackListModel`, override `row_value()` and `local_value()`, and set
`rowKind`. `SearchViewModel` is the worked example — it serves library tracks,
web results and artist rows through one model.

### Make a list load differently

`PAGE_SIZE`, `FLUSH_MS`, `SETTLE_MS`, `WINDOW_PAGES` in
`app/library/list_model.py`. Every one of those is a trade already made once, and
the comments above them say what against. Measure with the `queries` fixture.

### Make a re-sort cheaper

It is already free of row reads. If a change makes it read rows, that is a
regression — assert the query count.

---

## 7. Tests

| File | What it pins |
|---|---|
| `tests/test_track_query.py` | The coalesced first query, filters, sort, and the add/update/delete split |
| `tests/test_row_cache.py` | Tier filling, chunking, eviction, invalidation, miss-versus-NULL |
| `tests/test_delegate_reuse.py` | That a page read names only the roles its tiers could have filled |
| `tests/test_scroll_tabs.py` | `setVisibleRange()`, the settle window, stale-page clamping |
| `tests/test_qml_type.py` | That a real QML engine can declare a `TrackQuery` |
| `tests/test_cover_cache.py`, `tests/test_cover_masks.py` | The artwork half |

The `queries` fixture exists largely for this workflow: several of its guarantees
are about *how many* queries something costs, and those are only testable by
counting.
