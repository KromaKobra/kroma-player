# Search the library, take a search to a source, and download

Read this if you are changing what happens between a keystroke in the search
box and a list of results — in the library, or on a plugin source's page — how
a row is marked as already-owned, or what happens when the download button is
pressed.

**Prerequisites:** [Containers](../02-containers.md) ·
[search](../03-components/search.md) ·
[plugins](../03-components/plugins.md) ·
[Threading](../cross-cutting/threading.md).

Everything beyond the library here is a plugin's: the track source that answers
a query and the audio source that fetches a download. The core assumes nothing
about either — how a source wants to be asked is in its manifest. With no
plugin enabled, Search is the library and nothing else, and there is nothing to
download.

**The search box always searches the library.** A plugin's source is not a mode
of the box — a switch can be left in the wrong position, and then the same
keystrokes search somewhere else. It is somewhere a search is *taken*: its own
page (`gui/nocturne/views/sources/SourceView.qml`, view 14), with a back arrow
and a history entry of its own.

---

## 1. Trigger

Typing anywhere is `typeSearch` in `gui/nocturne/main.qml`, which
always lands on the library — leaving a source's page if one was on screen. `gui/nocturne/views/search/SearchView.qml` then debounces for 120 ms:

```qml
var rest = searchVM.absorbShortcuts(String(text), false)   // bpm>120 → a chip
_startOver(rest)                                             // a new search resets kind and sort
root.query = rest
debounce.restart()                                           // → searchVM.query = root.query
```

A source is reached from the same page by its header button — one per entry in
`sourceVM.sources`, enabled once the text is as long as that source's
`minQuery` — by `Ctrl+Enter`, or by **Enter when the library found nothing**.
Each goes through `takeTo`, which records the library search
(`rememberSearch()`) and asks the window for view 14 with the text. The source
page's `restore` then does:

```qml
sourceVM.query = String(route.query || "")
sourceVM.setSource(key)            // with unanswered text, this asks it — cache first
```

And `gui/nocturne/components/tracks/TrackStatusCell.qml`, on the per-row action:

```qml
sourceVM.downloadRow(Number(root.uid));
```

---

## 2. Sequence

```mermaid
sequenceDiagram
    participant QML as QML (main thread)
    participant SVM as SearchViewModel
    participant SRC as TrackSourceViewModel
    participant SW as TrackSourceWorker (QThread)
    participant PH as PluginHost
    participant P as plugin process
    participant TS as TrackService
    participant FW as FetchAudioWorker (QThread)
    participant Disk as vault

    Note over QML,SVM: library — synchronous, every keystroke after 120 ms
    QML->>SVM: query = "…"
    Note over SVM: LibrarySearch: filters → index scan → tiers
    SVM-->>QML: modelReset, summary_changed

    Note over QML,SRC: a source — when its manifest says to ask
    QML->>SRC: setSource(key) / runSearch()
    SRC->>SW: start (token n, offset 0, pageSize)
    SW->>PH: trackSource.rows
    PH->>P: JSON-RPC request
    P-->>PH: rows
    PH-->>SW: core rows
    SW-->>SRC: finished(key, n, rows) — queued to main
    Note over SRC: dropped unless n is still the token it waits on
    SRC->>TS: find_owned(rows)
    Note over SRC: rows the library already has are marked owned
    SRC-->>QML: modelReset, result_count_changed

    QML->>SRC: downloadRow(uid)
    alt nothing can fetch it, or its terms are not agreed
        SRC-->>QML: download_blocked(uid, reason)
    else something already downloading
        SRC-->>QML: download_busy(uid)
    else
        SRC->>FW: start (with artist_refs override)
        FW->>PH: audio.get (consent checked again)
        PH->>P: JSON-RPC request, progress back
        P-->>FW: a file inside the temp folder it was given
        FW->>FW: Opus, lyrics, artwork, artist enrichment
        FW->>TS: create_track_with_relationships(...)
        FW->>Disk: tag, then move to mix/<shard>/<ID>.opus
        FW-->>SRC: finished(uid, trackId)
        SRC-->>QML: download_completed → the row is now owned
    end
```

---

## 3. Step by step

### Searching the library

Setting `searchVM.query` runs the search at once, on the main thread, through
`LibrarySearch` — filters first as a hard set of ids, then the text scored on
the folded index inside it, then the order. A few milliseconds; see
[search](../03-components/search.md#budget). The rows are an id vector like
every other track list, and the row cache fills them as they are painted.

What comes back is more than rows, and the page reads all of it:

- `topMatches` — up to six artists, albums and playlists whose *name* was
  typed, drawn above the table and never in it;
- `kindCounts` — what each of the `All · Artists · Albums · Playlists` tabs
  would show; `kind` swaps the table for rows of one kind;
- `summary` — how many tracks, whether the tail is approximate ("Showing
  results for…"), and for filters: what each left out for want of a value,
  which pairs contradict each other, and what removing each would find.

**Filters make the answer tracks.** While any is set, `effectiveKind` is
`tracks` and the strip is empty: an artist cannot be "above 120 BPM".

A new search — text that neither extends nor trims what was there — resets
`kind` to `all` and the sort to natural (`_startOver` in the page). Refining
keeps both. Filters always persist, because they are visible chips.

### Taking a search to a source

`TrackSourceViewModel` (`sourceVM`) is a different object from the library
search, so the library's results are untouched by anything a source does. It
holds **one state per source**, each with its own ids, uids, rows and
selection; a source's page shows its state, and going Back shows the library
search as it was.

How a source is asked comes from its manifest: the shortest query it takes,
its page size and cap, how long an answer is reused, and whether to ask as the
text changes. Fetch-audio asks for two characters, pages of 20 up to 100, ten
minutes, and only on submit — but that is fetch-audio's, not the core's; see
[plugins](../03-components/plugins.md#track-sources).

Each request carries a **token**. A newer one cancels the worker in flight —
the plugin is sent `cancel` — and waits for its thread to go before starting,
and an answer carrying any token but the latest is dropped.

A failure is `state == "error"` with the plugin's own sentence in `error`,
drawn inline with *Try again*. `loadMore()` fetches the next page; a page that
fails leaves the rows already there and says so beside them.

A source an installed plugin would offer but cannot — off, waiting on its
terms, crashed out — is in `unavailableSources` with the reason, and choosing
it shows that reason (`state == "unavailable"`) instead of asking anything.

`TrackSourceWorker` touches no model and no database — the view model does the
post-processing on the main thread.

### A source's rows are not library tracks

They are what the plugin said, so they carry their own values — even a row the
library holds: fetchable fields come through `local_value()`, and the
`ROW`-tier ones the model can only answer itself — `coverUrl` — through
`row_value()`. A row the library does not hold has a null `trackId`. Their identity roles — `externalIds`, `externalUrl`,
`sourceLabel` — are derived from the row's ids and the enabled declarations,
the same way a library row's are.

Artist, album and playlist rows in a library search use **exactly the same
mechanism**, because they have the same shape of problem: none is a `tracks`
row. `rowKind` is the discriminator a delegate should branch on.

### Already-owned marking

After a source answers, `TrackService.find_owned()` decides, for every row at
once, which library track it already is. A row that has one is drawn as owned,
and its action becomes "play" rather than "download". See
[below](#change-how-already-owned-is-decided) for the two rules.

### The download

`downloadRow()` is where **the one-at-a-time limit is enforced**, and the
docstring is explicit that it belongs here rather than in the GUI:

> a dimmed button is a courtesy, and this method is the only way to reach
> `FetchAudioWorker` from search, so it is where the limit has to hold however
> the call arrives.

The reason is the shared session:

> every download ends by writing to the database through the one `Session` the
> whole application shares, and a SQLAlchemy session is not thread-safe. Two
> workers finishing at once can interleave their flushes: one commits the other's
> half-built track, `get_or_create` resolves the same artist twice, or the
> session raises mid-flush and a download that actually succeeded is reported as
> failed.

Three ways in, three answers, **in this order**:

| Condition | Answer | Why in this order |
|---|---|---|
| the row already downloading | silence | clicking twice means the user wants what is already happening |
| nothing can fetch it, or the plugin that can is waiting on its terms | `download_blocked(uid, reason)` | ahead of the busy check, because "turn a plugin on" stays the honest answer whether or not something else is running |
| something else downloading | `download_busy` | nothing starts |

The claim is made **before the thread exists**, so there is no window in which
the work has started but the slot still reads free — and `downloading_changed` is
emitted **last**, so nothing handling it can observe a claim without a thread.
`downloadingUid` is what a row's spinner reads, so it survives the delegate
being scrolled away and rebuilt.

### The `artist_refs` override

The search result row already knows every credited artist and their ids. A
fetch may only work out the primary's. So the row's `artist_refs` are handed to
the worker as a metadata override:

> It is sitting in memory either way, so handing it over costs nothing and
> identifies the whole credit rather than a third of it.

Added **only when non-empty**: `fetch_and_stash()` counts any non-empty value
as a win, and an empty *list* passes that test, so `[]` would erase what the
source did supply.

### Inside the worker

`fetch_and_stash()` in `app/importer/fetch.py`:

1. a temporary directory, under the plugins' own temp root;
2. `fetch_audio()` — the first enabled audio source that accepts one of the
   row's ids; `AudioSource.get()` checks consent **once more**, immediately
   before the request, and the SDK checks it a third time in the plugin;
3. the returned path checked to be inside the folder the plugin was given;
4. `ensure_opus()`;
5. the row the plugin described, then the caller's override where non-empty;
6. `lookup_lyrics()` — the core's lyrics search, shared with the editors;
7. `enrich_artist_refs()`, **after** the override, so a caller that knew better
   has already won;
8. a last cancellation check, then `finalize_and_stash()` — whose artwork
   comes from the row's URLs, then the plugin's artwork provider, then the
   file.

Exceptions are deliberately **let out**: both callers are workers that turn the
exception into a `failed` signal, so letting it out is what puts a real reason
in front of the user.

### Finalising

`finalize_and_stash()` ingests the cover, creates the row with artist and genre
resolution and its ids through the id map (filling gaps, never overwriting),
tags the Opus file, and moves it to `track_path(track_id)`. That is the same
function the local-file importer ends at — see
[import-local-files](import-local-files.md#6-finalise).

`track.added` fires, and every open `TrackQuery` re-runs its id query.

### The other way in: a whole album at once

A search result is one recording. An **album** is a set of them with an order,
and `importVM.findAlbumTracks(albumId)` is how the whole set arrives — pressed
from `gui/nocturne/views/library/AlbumView.qml` on an album that carries an id and while
a plugin that can list a release is enabled (`albumVM.canFindTracks`).

It takes a different route to the same list. `AlbumTracksWorker` asks the
plugin's metadata provider for the release's rows, already in the core shape,
so there is nothing to identify: they go **straight to `_on_search_finished`**,
and the merge, the already-owned marking, the dedupe and the counts all happen
exactly as they do for a folder. One request, not one per track.

A plugin can put the music-video id of a track in `alternate_ids` beside its
audio id, and **`_on_search_finished` asks the wider question** through
`ImportService.owned_track_ids()`: every id that names the row, and failing that
the recording itself. That second half is what carries an album, because most of
a record is typically owned from the *singles'* releases and shares no id with
the album at all. Three queries for the run, whatever its length.

Two consequences are particular to listing a whole record rather than a
selection:

- **`searchTotal` is not known when the run starts.** Every other source counts
  its candidates first; a release does not say how long it is until it has been
  read. The worker's `counted` signal supplies the figure before the rows, which
  is what lets the completion toast say "Matched 12 of 12".
- **Tracks already in the library are listed, not skipped.** That is the whole
  point — "you have nine of these twelve" is the answer the button exists to
  give. `clear_imported` still decides what is *shown*, and the hidden rows still
  hold the count `inDatabaseCount` draws. See
  [import-local-files](import-local-files.md#merging-results-into-the-list).

And when the answer is "you have all twelve", the record is told so.
`_evaluate_album_completeness()` hands `AlbumService.record_release_check()` the
release's length and which of its tracks the library owns, and the album's
`is_complete` follows — the flag a GUI draws a checkmark from. It runs twice off
one fetch: when the listing lands, and again from `_on_stash_stopped()` when the
import it prompted has drained.

It works from the **raw** listing rather than from the run's counters, and that
is load-bearing. `_without_matched()` drops rows already on the list, so a second
press of *Find tracks* merges almost nothing and every per-run figure collapses
— while the release is exactly as long as it ever was. See
[`albumsVM`](../../GUI_API.md#albumsvm--every-album) for what the flag asserts
and the membership change that clears it.

The same two inputs answer a second question. `AlbumService.split_owned()`
divides the owned ids by the album's own membership: the first half is what
completeness counts, and the **second half is tracks the library holds that this
record does not** — a song downloaded years ago off a single, recognised by
`find_owned()`'s recording rule rather than by any id the album shares. So
`_offer_album_claim()` emits `album_claim_offered` with the ids and their
titles, once per run.

Accepting calls back into `claimTracksForAlbum()`, which hands
`AlbumService.claim_tracks()` the listing this view model is still holding. It
is two existing calls in a fixed order: `add_tracks()`, which appends at an
`album_position` one past whatever the track already carries and so **never
makes this album primary**, then `reorder_from_release()`, which puts the
claimed tracks in their real slots and re-decides `is_complete` — repairing the
`clear_complete()` the first call made.

`albumVM.reorderFromSource()` runs the same worker for the other half of what
the id is worth — the running order — and writes it through
`AlbumService.reorder_from_release()`, which takes the release's *rows* rather
than bare ids: it matches by `lookup_values()` first and then, over what is left
on both sides, by exact casefolded title, which is what lets an album of local
rips be reordered at all. It ends in `album.reordered`, not in a download.

---

## 4. Where state lands

| Where | What |
|---|---|
| `tracks.db` | the `tracks` row with its ids, plus any new `artists` and `genres` rows and their join rows with `position` |
| `covers.db` | 128 and 512 thumbnails for the cover, and a portrait per newly-identified artist |
| `mix/<shard>/<ID>.opus` | the audio, tagged, with the AVIF master embedded |
| event bus | `track.added` |
| `session.json`, `settings.json` | nothing — search results are not persisted |

---

## 5. Failure modes

| What happens | What the user sees |
|---|---|
| No plugin enabled | No source button on the Search page, and no Download anywhere |
| A source's plugin is off, unconsented or crashed out | The source's page says why, with the way to Settings → Plugins. Nothing is asked |
| No network | `state` is `error` with the plugin's reason, drawn on the page with *Try again*; the library's results are untouched. A plugin has to raise for this rather than answer `[]`, or offline reads as "found nothing"; fetch-audio does |
| A slow answer to an old query | Dropped by its token; it never lands under newer text |
| A page of more results fails | The rows already there stay; `loadMoreError` is shown beside them |
| Nothing enabled can fetch the row | `download_blocked` with the reason, and the GUI offers Settings → Plugins. **No thread is started** |
| The plugin's terms not agreed to | The same — and if it got past the view model, `AudioSource.get()` and then the SDK refuse it |
| A program the plugin needs is missing | The plugin answers `-32001` with the program's name; the download fails saying which, and Settings → System lists it |
| The plugin crashes mid-download | The row fails; the next call restarts the plugin. Three failed starts turn it off with the reason |
| No ffmpeg | The fetched file cannot become Opus; the download fails with ffmpeg's own message |
| No artwork anywhere | The track is stashed **without artwork**, or with its file's own. Artwork never blocks a stash |
| Lyric lookup fails | No `LYRICS` tag. Nothing else changes |
| Artist enrichment fails | Artists arrive identified but faceless. Enrichment never fails a track |
| A second download is requested | `download_busy`; nothing starts |
| The app quits mid-download | The plugin is stopped, the temp directory goes with it. Nothing partial reaches the vault |

The last one is the payoff of doing all the slow work in a temporary directory:
there is no state to clean up.

---

## 6. Where to change what

### Change what a library search matches or how it orders

[search](../03-components/search.md#where-to-change-what) — `fold()`,
`SearchIndex`, `track_key()`. The page needs nothing new unless a new field is
shown.

### Change when a source is asked

The plugin decides, in its manifest — see
[plugins](../03-components/plugins.md#track-sources). On the page, `takeTo` and
`submitQuery` in `gui/nocturne/views/search/SearchView.qml` decide when a search
is taken there; in the core, `_submit()` and `_ask()` in
`app/viewmodels/track_source_view_model.py` apply the policy — the token, the
cache, the one request in flight.

### Change what a source returns

That is the plugin's answer. What the core does with a row is
`row_from_protocol()` in `app/plugins/providers.py`; everything downstream reads
the core dict by key, so adding a field means adding it to the protocol `Row`
([Plugin API](../../PLUGIN_API.md)) and there.

### Change how already-owned is decided

**`TrackService.find_owned()`** is the whole answer, and it is two rules in a
fixed order. The import list, the album importer and the search badge all read
through it, so anything changed there changes all three together — which is
the point of there being one.

| Order | Rule | Lives in |
|---|---|---|
| 1 | every id that names the row — its own, then its alternates | `lookup_values()`, `app/plugins/external_ids.py` |
| 2 | the **recording** — title, ±2s duration, shared artist | `same_recording()`, `app/library/recording_match.py` |

An id is evidence and a resemblance is a guess, so the guess never runs first and
never overrules. Pass 2 exists because an id names an *upload*: a catalogue may
mint one per release, and a library holds whichever release it fetched from.
See [library-core](../03-components/library-core.md#6-when-two-descriptions-are-the-same-recording)
for why that rule is exactly as loose as it is and no looser.

### Change what a claim does

`AlbumService.claim_tracks()` in `app/services/album_service.py` is the write,
and `AlbumService.split_owned()` beside it decides what is offered. The order of
the two calls inside `claim_tracks()` is the correctness argument, not a style:
`AlbumRepository.add_tracks()` clears the complete flag, and the reorder that
follows is what sets it again. Whether the offer is *made* is
`_offer_album_claim()` in `app/viewmodels/import_view_model.py`; the dialog it
raises is in `gui/nocturne/views/importing/ImportView.qml`.

### Allow concurrent downloads

Read the docstring on `downloadRow()` first. It would require each worker to
have its own session, which is a change to
[data-access](../03-components/data-access.md#the-single-shared-session), not to
this workflow.

### Change what metadata a download writes

`track_info_from_row()` and the override precedence in `fetch_and_stash()`, both
in `app/importer/fetch.py`. Remember the empty-list trap.

### Add another source

Write a plugin with a `trackSources` entry and a page. Nothing in `app/` changes — the protocol `Row` is the seam, and
nothing downstream knows which plugin produced a row.

---

## 7. Tests

| File | What it pins |
|---|---|
| `tests/test_search_page_qml.py` | The page: the box is the library, a source is a page you go to, Enter with nothing found |
| `tests/test_track_sources.py` | The declared policy, supersede and cancel, late answers dropped, errors, retry, pages and the cap, cache, unavailable sources |
| `tests/test_search_modes.py` | `kind`, the strip, and filters making the answer tracks |
| `tests/test_web_search_rows.py` | A source's rows served from the model's own data |
| `tests/test_web_status_cell.py` | Already-owned marking and the per-row action |
| `tests/test_download_cap.py` | One at a time, and the three answers in order |
| `tests/test_plugin_consent.py` | The three consent gates |
| `tests/test_artist_enrichment.py` | Portraits arriving with the track, and never failing it |
| `tests/test_album_tracklist.py` | The order a release listing writes |
| `tests/test_import_album.py` | The whole-album run: the id, the late denominator, the merge |
| `tests/test_album_page_actions.py` | Both menu rows, loaded for real, and their gate |
