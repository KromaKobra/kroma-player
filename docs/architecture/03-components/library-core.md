# Library core — `app/library/`

Read this if you are changing what a track list can show, how it loads, or how a
GUI declares one.

**Prerequisites:** [Components](README.md) ·
[Events and invalidation](../cross-cutting/events-and-invalidation.md).

---

## Responsibility

Give a GUI everything it needs to show tracks **without the backend knowing
anything about how they are shown.** No labels, no colours, no widths, no icons,
no renderers, no notion of a column. The backend says what exists; the GUI names
and draws it.

Four ideas hold this package up, and they are the four worth internalising before
changing anything in it:

1. **A GUI declares which track lists exist**, not the backend.
2. **Rows are ids until something paints them.**
3. **One cache, keyed by track id, serves every list.**
4. **The catalog is the single source of truth for what a track exposes.**

---

## What it owns

```mermaid
flowchart TB
  qmlfile["QML<br/><i>TrackQuery { sortField: &quot;artist&quot; }</i>"]

  subgraph pkg["app/library/"]
    fields["fields.py<br/><i>the catalog — no Qt</i>"]
    roles["roles.py<br/><i>the Qt adapter</i>"]
    ctx["context.py<br/><i>the one global</i>"]
    model["list_model.py<br/><i>TrackListModel</i>"]
    query["track_query.py<br/><i>TrackQuery</i>"]
    cache[("row_cache.py<br/><i>TrackRowCache — shared LRU</i>")]
    sel["selection.py<br/><i>pluggable selection store</i>"]
    rec["recording_match.py<br/><i>same recording? — no Qt, no session</i>"]
  end

  repo["TrackRepository"]
  bus["EventBus"]

  qmlfile -->|"instantiated by QML"| query
  query --> model
  model --> cache
  model --> roles
  model --> sel
  roles --> fields
  cache --> fields
  cache --> repo
  query --> ctx
  ctx -.installed by bootstrap.-> repo
  bus -.-> query
```

| Module | Owns |
|---|---|
| `fields.py` | `FIELDS` — the catalog. What exists, its type, its tier, whether it is sortable or filterable. **Imports no Qt** |
| `roles.py` | The mapping from field key to Qt role number. The only module that knows a field has a number |
| `row_cache.py` | `TrackRowCache` — one bounded LRU of rows, keyed by track id, filled a tier at a time |
| `list_model.py` | `TrackListModel` — the demand-driven `QAbstractListModel` every track list is |
| `track_query.py` | `TrackQuery` — the QML-instantiable subclass that resolves filters and sort into an id vector |
| `context.py` | `LibraryContext` and the module global that lets a QML-constructed object find its services. The types in `app/viewmodels/library_types.py` use it too |
| `selection.py` | `SelectionStore`, `InMemorySelection`, `QueueManagerSelection` |
| `recording_match.py` | When two descriptions of a song are the same **recording**. Pure — no Qt, no session, no network |

---

## Public surface

### To QML

```qml
import Kroma.Library 1.0

TrackQuery {
    id: browse
    filters: [{ field: "title", op: "contains", value: searchBox.text }]
    sortField: "artist"
    sortAscending: true
}
ListView { model: browse }
```

Registered by `_register_qml_types()` in `app/main.py` under
`Kroma.Library 1.0`. Properties: `filters`, `sortField`, `sortAscending`,
`count`, `totalDuration`. Slots: `refresh()`, `setVisibleRange()`, `uidAt()`,
`trackIdAt()`, `trackIds()`, and the selection slots. Roles are read **by name**
through `roleNames()`, never by number.

The full QML-facing surface is in `docs/VIEWMODELS.md` — this document covers what
happens after the call lands.

### To Python

| Symbol | For |
|---|---|
| `TrackListModel` | Subclass it for any list of tracks. `QueueViewModel`, `HistoryViewModel`, `SearchViewModel`, `PlaylistTracksViewModel` and `TrackQuery` all do |
| `set_library_context()` | Called once, from `create_service_registry()` |
| `library_context()` | Raises if bootstrap has not run |
| `clear_library_context()` | Test teardown only |
| `catalog()` | The catalog as plain dicts, handed to QML by `LibraryViewModel` |
| `field_exists()` | Key validation |

---

## Depends on

`TrackRepository` (through the context), `EventBus`, `parse_clauses()` from
`app/search/search_query.py`, and PySide6 — except `fields.py`, which
deliberately imports no Qt so the repository layer can describe the library
without depending on the toolkit that happens to draw it.

## Depended on by

Every track list in the application, plus `LibraryViewModel`, which publishes the
catalog and the filter vocabulary so a GUI can build its own lists.

---

## How it actually works

### 1. A GUI declares its lists

`TrackQuery` is registered with `qmlRegisterType`, so QML instantiates it. **This
is what stops the backend deciding which views the application has.** A GUI
wanting three browse panes, an album grid or an audiobook shelf declares three
`TrackQuery` objects and no backend change is needed.

The cost of being QML-instantiable is that it must be default-constructible —
QML cannot pass it a repository. Hence `context.py`:

> the services are parked here once, during bootstrap, and every `TrackQuery`
> that QML declares resolves through this module.

It is the only global in the package and it is deliberate. The alternative is
threading a service object through the whole QML tree, which would put backend
plumbing back into the thing this design exists to keep free of it.

**The first query is scheduled, not run.** When QML is constructing the object it
has not assigned `filters` or `sortField` yet, so querying in `__init__` would
read the whole library and then immediately re-read it. A zero-interval
`QTimer` fires once component creation has finished and before anything is
rendered, so the single query it runs sees the final property values. The same
timer coalesces `filters` and `sortField` set in one binding pass into one query
rather than three.

`QQmlParserStatus` would express this more directly and **does not work**:
PySide6 does not dispatch `classBegin`/`componentComplete` to Python types
registered with `qmlRegisterType`. They are simply never called. There is a
comment saying so, next to the timer.

### 2. Rows are ids until something paints them

```mermaid
sequenceDiagram
    participant View as ListView (paint)
    participant Model as TrackListModel
    participant Cache as TrackRowCache
    participant Repo as TrackRepository

    View->>Model: data(row 42, role "title")
    Model->>Cache: get(trackId, "title")
    Cache-->>Model: MISS
    Model->>Model: record the page and the key; start a 16 ms timer
    Model-->>View: None  (draw a placeholder)
    Note over View,Model: …more data() calls, all coalesced…
    Model->>Model: _flush()
    Model->>Cache: fetch(ids of the live pages, keys)
    Cache->>Repo: one SELECT per missing tier
    Repo-->>Cache: rows
    Model-->>View: dataChanged(rows, only the roles that tier could fill)
    View->>Model: data(row 42, role "title")
    Model->>Cache: get(...)
    Cache-->>Model: the value
```

**The mechanism is `data()` itself.** Qt calls it for exactly the rows and roles
it is about to draw, having already accounted for delegate height, viewport size,
cache buffer and scroll position. So a miss inside `data()` *is* the demand
signal: record it, return a placeholder, fill it on the next turn of the event
loop.

That is the whole answer to "how does the backend know whether the GUI shows 50
rows or 5". **It never asks and never guesses.** A GUI with tall delegates misses
five rows and fetches a page; a dense one misses fifty and fetches a page. The
number appears nowhere in the file.

Three rules hold it up:

| Rule | Why |
|---|---|
| **Never do I/O in `data()`** | It runs during paint, once per role per delegate. A synchronous read there is what makes a list stutter |
| **Never emit `dataChanged` from inside `data()`** | The flush is on a timer so the signal lands on a later turn, not re-entrantly mid-paint |
| **Read where the viewport *is*, not everywhere it has been** | See below |

The third is the subtle one. A miss is a demand, but **demand goes stale**:
dragging a scrollbar registers one for every page it crosses, and by the time the
flush runs the pointer is elsewhere entirely. Reading those costs a query and a
cache insertion each for rows nobody will ever see, and on a long list there are
enough of them to evict the page the user actually landed on — which is why the
stutter used to outlast the gesture.

`setVisibleRange()` is the fix, and it does two jobs:

- **Warm the pages under the viewport** slightly before they are painted.
- **Remember where the viewport is**, so `_live_pages()` can drop demand for
  pages outside a generous window (`WINDOW_PAGES` either side). A model no GUI
  has given a viewport to clamps nothing and behaves exactly as it always did —
  the slot stays genuinely optional.

It also distinguishes **reading from sweeping**, and does so from distance alone:
movement of less than a viewport is reading; anything further is a hand on the
scrollbar, a flick, or a jump. A sweep pushes the flush out to `SETTLE_MS` (four
frames), so the pages crossed are read once at the end instead of sixty times a
second on the way. That inference is deliberate — the alternative is a GUI
passing down a "scrolling fast" flag, which would put knowledge of gestures into
a model whose whole premise is that it infers demand rather than being told about
it.

`_request()` never restarts a timer that is already running, for the same reason:
while a sweep is being waited out that timer is set long, and the misses a sweep
generates by the hundred must not shorten it back to a frame.

### 3. One cache, keyed by id

Two properties follow from `TrackRowCache` being shared and id-keyed, and both
matter:

- **Keyed by track id, not row index.** Re-sorting or re-filtering swaps the id
  vector and repaints straight out of the cache, with **no new reads**. Nothing
  in the cache has to know a row moved.
- **Shared across lists.** A track visible in the queue, a search result and a
  playlist at the same time is read once, for all three.

Fields are fetched by **tier**:

| Tier | Where the value comes from | Cost |
|---|---|---|
| `ROW` | The model itself. Never read from the database | free |
| `SCALAR` | A column on `tracks` — the whole tier arrives in one `SELECT` | one query |
| `ARTISTS` | The `track_artists` join | one query |
| `GENRES` | The `track_genres` join | one query |

**A tier fills atomically**, which is what lets `get()` distinguish "not fetched
yet" from "fetched, and the column is NULL". `TIER_PROBE` holds one key per tier;
the presence of that key on a row proves the whole tier was loaded. The two
answers are very different to a list model: one means ask again, the other means
draw a blank. `MISS` is a distinct sentinel object precisely because `None` is a
legitimate value for most columns.

The same atomicity drives `_emit_changed()`. Roles are enumerated **from the
tier**, not from the keys that were asked for: a request for `title` also lands
`bpm`, and a delegate bound to it has to hear about that. Saying "all roles"
instead would re-fire `uid`, `trackId` and `isSelected` at every delegate on
screen, which re-runs selection lookups, the playing-row test, and on the import
list the whole of `importState`.

Conversely the *rows* are every row the flush covered, not just the ones this
fetch happened to fill. The cache is shared, so a row can be filled by a
different list between missing here and this flush — `fetch()` then reports it as
nothing to do, and filtering on that would leave the delegate showing its blank
permanently. **It is the miss that earns the repaint, not the read.**

`_mark_unresolved()` remembers ids that came back empty — a deleted track still
sitting in a stale id vector — so they are not re-requested on every paint,
forever.

`durations()` is deliberately **not** cached. It exists for list totals, which
read every id in a list at once, and filling the LRU with a whole library's rows
to add up one column would evict everything the user can actually see.

### 4. The catalog is the source of truth

`FIELDS` in `fields.py` is a tuple of `Field` records. Role numbers follow the
order they are declared in and are worked out at launch, so nothing may store
one.

Adding one entry gives you, with no other change: a Qt role, a role name QML can
bind, a cache tier, an entry in the catalog `LibraryViewModel` publishes, and —
if you mark it `sortable` or `filterable` — a sort and filter vocabulary.

The `ROW` tier is doing more work than it looks. Beyond identity and selection,
it covers **rows that are not library tracks at all**: web search results, import
candidates, and artist rows. Those have no `tracks` row to read, so the model
serves them from its own data through `row_value()` and `local_value()`.
`rowKind` is the discriminator and it is the only one — a delegate should branch
on it rather than inferring from a missing `trackId`, which is also true of an
undownloaded web result.

**QML never uses role numbers.** It reads roles by name via
`roleNames()`; one that hardcoded `Qt.UserRole + 15` would break silently the day
a field is inserted.

### 5. Selection is pluggable

Row identity is always the **`uid`** — the per-row instance id — never the track
id. The same track can sit in a queue twice, and selecting one copy must not
select the other.

Most lists own their selection outright (`InMemorySelection`). The queue and
history do not: `QueueManager` has to drop a row's selection as it moves between
the two lists, so it is the owner and the models read through to it
(`QueueManagerSelection`). Rather than special-casing that in the model,
selection is a small protocol.

`refresh_selection()` exists because not every selection change comes through the
slots. The queue drops a row's selection inside `QueueManager` **as the row
leaves the list** — before the model is told anything happened — so a
before/after pair taken around the mutation would see no change at all. Hence the
remembered snapshot `_announced_selection`: whoever finished mutating calls
`refresh_selection()`, and the comparison still holds however long ago the store
actually changed. Call it *after* the closing `endRemoveRows`/`endResetModel`,
never inside the bracket, because a listener will read `rowCount()` back.

### 6. When two descriptions are the same recording

`recording_match.py` is the odd one out in this package — it has nothing to do
with lists — and it lives here because "is this the same recording" is a
question *about the library*, and `app/search`, `app/services` and
`app/viewmodels` have all had to ask it.

**An external id can name an upload, not a recording.** YouTube Music — what
the first plugin speaks to — mints a fresh video id for every release a track
appears on — the album's audio, the album's
music video, the single — so a library holds whichever one it downloaded from,
and an album read from the service can share none of its ids with the copies
already owned. Measured on a real 1951-track library, *Walkerworld* matched 2 of
its 10 tracks by id; the other eight are owned under the singles' uploads.

So the question gets asked a second way, and only ever second:

```python
Recording(key, duration, artists)          # recording_of(title, artist, duration)
same_recording(a, b)                       # key == key  ∧  |Δduration| ≤ 2  ∧  artists ∩ artists
```

Three tests, **all** required, each **failing closed** on missing data — an
untitled, untimed or uncredited row matches nothing rather than everything.

The rule is narrow because it was fitted to a real library by counting how many
pairs of *different* recordings each loosening would have called identical:

| Loosening | What it wrongly matched |
|---|---|
| drop the artist test | Faouzia *Hero* 175s → Alan Walker *Hero* 176s |
| strip every parenthetical | *Barcelona* 206s → *Barcelona (The Unborn Remix)* 207s |

Which is why `title_key()` removes **only** a `feat`/`with` parenthetical: which
side spells the credit out is not information about the song, whereas a remix or
version suffix is exactly what separates two recordings of near-equal length.
The ±2s tolerance is there because a library's duration comes from the file it
transcoded and the service's from the release — *the cure* is 297s owned against
298s published.

`best_match()` is the one comparison in the application that **resolves** an
ambiguity instead of refusing it. Everywhere else a tie is dropped, because the
cost of guessing is a wrong answer written down; here every candidate is a track
the library already holds, so any of them is a true answer to "do you have
this?" and refusing would be the only false one available. Lowest id, so the
same question asked twice gets the same track.

Who asks: `TrackService.find_owned()` — id first, recording second — which the
import list, the album importer and the web-search badge all read through.

---

## Threading

Everything in this package runs on the **main thread**, with one exception that
has to be handled explicitly.

`TrackQuery` subscribes to the event bus, and `EventBus.emit()` runs handlers on
whatever thread emitted — which for `track.added` from an import stash is a
worker thread. So the handlers do nothing but re-emit a Qt signal:

```python
_libraryChanged = Signal(str, int)

def _on_track_added(self, track) -> None:
    self._libraryChanged.emit("added", getattr(track, "id", 0) or 0)
```

`TrackQuery` lives on the main thread, so that connection is queued and
`_on_library_changed()` runs there. See
[Events and invalidation](../cross-cutting/events-and-invalidation.md#the-thread-a-handler-runs-on).

`flush_now()` runs the pending fetch immediately rather than waiting for the
timer. It exists so tests can drive the flush without an event loop — which is
why the whole suite runs headless — and it is also how a caller would force a
synchronous read.

---

## Invariants

| Invariant | Enforced by | Breaks how |
|---|---|---|
| Nothing stores a role number | Convention: QML reads roles by name | Numbers follow the order of `FIELDS`, so a stored one names another field after the next change |
| No I/O inside `data()` | Convention | Lists stutter |
| No `dataChanged` inside `data()` | The flush timer | Re-entrant paint |
| A tier fills atomically | `_fetch_tier()` merging a whole tier at once | `get()` can no longer tell a miss from a NULL |
| The library context is installed before any `TrackQuery` exists | `library_context()` raises | A silently empty list, which is worse |
| A query QML destroyed stops listening and holds nothing | `Subscriptions` and `empty_when_destroyed()`, both called in its constructor | The bus keeps calling a dead object, and PySide keeps its id vector until the application exits |
| Selection is keyed by `uid` | `selection.py` throughout | Selecting one copy of a queued track selects the other |
| `refresh_selection()` is called outside the `begin*`/`end*` bracket | Convention, and a docstring | A listener reads `rowCount()` mid-transaction |
| A missing title, duration or credit matches **nothing** | `same_recording()`, by testing each | "Unknown" becomes a wildcard, and one untimed row matches every other |
| Only a `(feat. …)` parenthetical is stripped from a title | `_CREDIT_SUFFIX` | A song matches its own remix — measured at *Barcelona* 206s to *Barcelona (The Unborn Remix)* 207s |

---

## Where to change what

### Add a field a track exposes

Append one `Field` to `FIELDS` in `app/library/fields.py`. That is the whole
change — roles, role names, the QML catalog and the cache all follow from it.

- `SCALAR` needs the `tracks` column passed as `column=`.
- A new joined tier needs a `Tier` member, a branch in
  `TrackRowCache._fetch_tier()`, and a fetch method on `TrackRepository`.
- `sortable=True` needs `_apply_sort()` to handle it — string columns are lowered
  automatically; anything needing a join needs an aliased one, as `artist` has.
- `filterable=True` needs a spec in `_FIELD_LIST` in
  `app/search/search_query.py` and a branch in `clause_expr()` in
  `app/repositories/track_filters.py`.

Full recipe: [Add a track column](../../guides/add-a-track-column.md).

### Add a list whose rows are not library tracks

Subclass `TrackListModel`, override `row_value()` for the `ROW`-tier fields and
`local_value()` for fetchable fields you can answer yourself, and set `rowKind`.
`SearchViewModel` is the worked example — it serves web results and artist rows
through exactly this mechanism.

### Change how much is read ahead

`PAGE_SIZE`, `WINDOW_PAGES` and `_with_prefetch()` in
`app/library/list_model.py`. Measure with the `queries` fixture; every constant
there is a trade already made once.

### Change the coalescing behaviour

`FLUSH_MS` and `SETTLE_MS`. Read the comments above them first — `SETTLE_MS` has
to comfortably outlast the gap between pointer moves during a drag (8–16 ms) so
it never fires mid-gesture, and stay short enough that letting go does not read
as a delay.

### Change what a re-sort costs

Nothing, ideally. A re-sort must swap the id vector and read no rows. If you
change `set_ids()`, assert the query count.

---

## Tests

| File | What it pins |
|---|---|
| `tests/test_row_cache.py` | Tier filling, eviction, invalidation, and the miss/NULL distinction |
| `tests/test_track_query.py` | Filters, sort, the coalesced first query, and the add/update/delete split |
| `tests/test_qml_type.py` | That `TrackQuery` is instantiable from real QML under `Kroma.Library 1.0` |
| `tests/test_delegate_reuse.py` | That a page read names only the roles its tiers could have filled |
| `tests/test_scroll_tabs.py` | `setVisibleRange()`, the settle window, and stale-page clamping |
| `tests/test_recording_match.py` | The recording rule — the title normalisation, the tolerance, and the two loosenings measured to produce real errors |

The `queries` fixture in `tests/conftest.py` exists largely for this package:
several of its guarantees are about *how many* queries something costs, and those
are only testable by counting.
