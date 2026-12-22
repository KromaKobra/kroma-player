# Import local files

Read this if you are changing how the user's own audio files become library
tracks. **This is the largest trace in the set** —
`app/viewmodels/import_view_model.py` is the biggest module in the repository and
has a state machine of its own.

**Prerequisites:** [Containers](../02-containers.md) ·
[import](../03-components/import.md) ·
[Threading](../cross-cutting/threading.md).

`gui/README.md` documents the import states from the UI side. This
document does not restate them.

---

## 1. Trigger

`gui/views/importing/ImportView.qml`:

```qml
onAccepted: importVM.analyzePaths(selectedFiles)     // files
onAccepted: importVM.analyzePaths([selectedFolder])  // a folder
onClicked:  importVM.beginImport(fallback, excluded) // the options card
onClicked:  importVM.stashAll()
```

and per row, `gui/components/tracks/TrackStatusCell.qml`:

```qml
importVM.stashTrack(Number(root.uid));
```

Two **side doors** skip straight past the scan:

| Call | For | Triggered from |
|---|---|---|
| `importFileAs(url, metadata)` | a file the caller has already identified — an online result the user pointed at | `gui/components/tracks/TrackTable.qml` |
| `importFromSource(key, text)` | whatever a plugin's import source resolves — a link, an id, a file of its own kind | `gui/views/importing/ImportView.qml` |

Both produce rows indistinguishable from matched ones thereafter.

---

## 2. The flow

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Analyzing: analyzePaths(urls)
    Analyzing --> Options: analysis_ready
    Analyzing --> Idle: cancelImport / failed
    Options --> Options: importPreview(fallback, excluded)
    Options --> Searching: beginImport(fallback, excluded)
    Options --> Idle: cancelImport
    Searching --> Results: search_completed
    Searching --> Idle: cancelImport / failed
    Results --> Stashing: stashTrack(uid) / stashAll()
    Stashing --> Stashing: next queued row
    Stashing --> Results: queue drained
    Stashing --> Results: abortStash
    Results --> [*]
```

Steps 1 and 4 are the long ones. `cancelImport()` abandons either — the worker
stops at its next file, its results are dropped, and the tab goes back to
whatever it was showing before that run began. **Nothing already in the model is
disturbed**, because a run that was cancelled never put anything there.

---

## 3. Sequence

```mermaid
sequenceDiagram
    participant QML as QML (main)
    participant VM as ImportViewModel (main)
    participant AW as ImportAnalyzeWorker (thread)
    participant SW as ImportSearchWorker (thread)
    participant PW as CoverPrefetchWorker (thread)
    participant ST as ImportStashWorker (thread)
    participant Disk as vault

    QML->>VM: analyzePaths(urls)
    VM->>AW: start
    AW->>AW: gather_media_files + probe each
    AW-->>VM: finished(ImportAnalysis)
    VM-->>QML: analysis_ready

    loop each control the user moves
        QML->>VM: importPreview(fallback, excluded)
        VM-->>QML: makeup
    end
    QML->>VM: beginImport(fallback, excluded)
    VM->>SW: start
    loop per candidate
        alt a plugin can identify
            SW->>SW: identify_file(...) — a plugin call
        else none enabled
            SW->>SW: row_from_probe(...) — skipped, no network
        end
        SW-->>VM: progress(i, n)
    end
    SW-->>VM: finished(results)
    VM->>VM: drop rows already listed; list the rest, hiding those in the library
    VM-->>QML: rows_appended, search_completed

    QML->>VM: stashAll()
    loop one row at a time
        VM->>PW: prefetch the NEXT row's artwork
        VM->>ST: stash this row
        ST->>ST: transcode → artwork → enrich → row → tag → move
        ST->>Disk: mix/<shard>/<ID>.opus
        ST-->>VM: finished(uid, trackId)
        VM-->>QML: stash_completed, and imported_removed if clearing
    end
```

Note the two threads running at once. That is deliberate and is the only place in
the app where it happens — see
[the prefetch](#the-one-worker-that-runs-beside-another).

---

## 4. Step by step

### Analyze

`ImportAnalyzeWorker` → `ImportService.analyze()` →
`gather_media_files()` and `probe_media_files()`.

Each file yields a `ProbedFile` carrying, in order of preference: an embedded
external id — read by the tag rules of the kinds the enabled plugins declare,
snapshotted on the UI thread and handed to the worker — a title and artist, or
nothing but the filename. **Reading is fully
best-effort** — an unreadable or corrupt file degrades to an empty `ProbedFile`,
so one bad file never aborts a 400-file import.

`ImportAnalysis` buckets the results, and those buckets are what the options card
draws.

### The options card

Two things decide which scanned files are imported: whether a file carrying
neither an id nor a title/artist is identified **by its file name** — a choice
the card only offers while a plugin can identify — and which
containers are wanted at all — importing a FLAC means a transcode, which is the
one thing in this flow that needs ffmpeg.

They are asked together, on one card, over a list of what the scan actually held.
`ImportAnalysis.selection()` is the rule and `ImportAnalysis.makeup()` is the
same rule counted rather than applied, so:

> the number under the list is the number the Import button acts on, because
> both come from the same call. The card adds nothing up.

`importPreview()` is pure and is called on every tick of a control.
`beginImport()` is the single commit point — it turns the answer into
`_candidates`, remembers it through `ImportSettings.set_import_options()`, and
starts the run. Remembering it *there* rather than as the controls move is what
stops a cancelled import changing the next one's defaults.

Nothing on the card is irreversible, which is why it is remembered at all: an
unwanted row is dropped from the import list, not from the library. That is the
distinction `BackupOptions.delete_extras` sits on the other side of.

**Cancelling goes through `cancelImport()`.** The scan is finished and holds a
candidate set nothing else on the page can reach, so a card that merely closed
would strand it and the next `analyzePaths()` would be refused.

`chooseMetadata()`, `file_type_required` and `beginSearch()` asked the same two
questions in sequence. They are still there, running through the same
`selection()`, but Nocturne no longer calls them. They were kept for interfaces
other people might have written, and since
[there is only one interface](../decisions/0017-kroma-ships-one-interface.md)
they can go.

### Identify — or not

With an identity provider enabled, `ImportSearchWorker` asks it about each
candidate (`identify_file()`), reporting progress, and each row comes back
`identify: "matched"` or `"unmatched"`. How the plugin matches — and what it
counts as too weak a match to report — is the plugin's, pinned by its own tests.

With none, the step is **skipped**: each row is built from its own probe by
`row_from_probe()` and marked `"skipped"`, and `lastRunIdentified` is false so
the completion toast says "Listed 12 files" rather than "Matched 0 of 12".

The worker touches **no Qt models and no database**, so it is fully thread-safe.

### Merging results into the list

**Every source adds to the list rather than replacing it**, so several folders — a
folder and a CSV, a hand-paired file and a pasted link — can be gathered up and
taken in one batch. Rows of either kind sit in the one list.

A row already listed is **skipped rather than added twice**. What makes two rows
the same is `_identities()`: the file they came from, any external id they
carry, or either. Most of that filtering happens *before* the identify step, so
a re-imported folder costs no network calls at all; the rest happens at the
merge, because a local file has no id to be compared by until a plugin gives it
one.

A row that is **in the library** is a separate question, answered by
`ImportSettings.clear_imported` (on by default):

> the list *shows* only rows that still have work in them. One a match finds is
> already there arrives hidden, and one that finishes importing goes off screen
> as it finishes, named by `imported_removed` on the way out so the GUI can tell
> that departure from a row the user threw out.

**It hides; it does not discard.** `_results` holds every row the page has
gathered for as long as the list lives, and `_visible` — an ascending
subsequence of indices into it — is what the model exposes. `_resync_visible()`
is the only place a row moves between the two, and it does so as real
`removeRows` / `insertRows`, so the GUI animates a hide exactly as it animated
the old destruction and animates a reveal as an ordinary arrival.

Three things turn on the rows being kept:

| | |
|---|---|
| the setting is reversible | turning it off over a gathered list gives every row back at its original index, rather than leaving a scan and a match run half destroyed by a switch in another tab |
| the count stays askable | `inDatabaseCount` and `stateCounts["inLibrary"]` count hidden rows, so a legend can say "3 in library" over a list showing none of them |
| a repeat is still a repeat | `_identities` reads `_results`, so a folder dragged in twice collides with rows that are off screen |

`lastInDatabaseCount` is still the **run's** figure, which is what the completion
toast quotes against `searchTotal`. `inDatabaseCount` is the list's.

The mapping is only ever an ascending subsequence because the import list is not
reorderable — there is no `moveRows` on this model — so nothing can shuffle
`_results` under it. `_remove_rows()` is the one genuine removal, and it deletes
from both.

### The six states

`_state()` is **the only place this decision is made**, and it asks the row and
nothing else:

```python
if result.get("id") is not None:          return STATE_IN_LIBRARY
if result.get("is_download"):
    return STATE_DOWNLOAD if self._fetchable(result) else STATE_UNAVAILABLE
named = bool(result.get("title") and result.get("artist"))
if identify == IDENTIFY_SKIPPED:          return STATE_STASH if named else STATE_NEEDS_METADATA
if identify != IDENTIFY_UNMATCHED:        return STATE_STASH
return STATE_TAGS_ONLY if named else STATE_NEEDS_METADATA
```

Three things about that are load-bearing.

**`_fetchable()` asks the plugins, not the row alone.** A download row is
`download` when some enabled audio source accepts one of its ids, and
`unavailable` otherwise — so turning a plugin on or off re-classifies the list
in place, which `_on_providers_changed()` announces.

**It asks the row, not the run.** `_download_mode` describes the run that is or
was going on, and **rows outlive runs** — a list built across two imports would
otherwise have its older half judged by the newer half's mode.

**Order matters.** Being in the library comes first because it is the end of
every path: whatever a row was, once it has an id there is nothing left to say
about it. After that the row's *kind* splits the tree, because a missing match
means something different on each side — a local file still has its own audio and
can be filed from its own tags, while a row that had only an id has nothing left
at all.

`is_download` is the flag that splits the tree, and it says **what happens to the
row rather than who sent it**:

> A local file is *stashed* — it is already on the machine and only has to be
> transcoded and filed. A CSV row and a plugin's import-source row are
> *fetched*, because nothing but metadata and ids is known about them. Where a downloaded row came from
> stops mattering the moment it is in the list.

It is exposed as the `isDownload` role so the row draws itself from the same fact
the saving code reads.

### Stashing

`stashAll()` fills an internal queue and `_pump_stash()` runs it **one at a
time** — concurrent writers on the single shared session are the constraint, the
same one documented on `downloadRow()`.

`ImportStashWorker` → `stash_imported_track()`:

1. check the source still exists;
2. a temporary directory;
3. `ensure_opus()` — a copy if it is already Opus, an ffmpeg transcode otherwise;
4. artwork: the prefetched bytes if there are any, else the row's
   `artwork_urls` best first through `fetch_first()`, else its `cover_url`, else
   **the picture embedded in the file itself** (`read_embedded_art()`);
5. build `track_info`, including `enrich_artist_refs()`;
6. `finalize_and_stash()`.

Step 4 ends at the file on purpose. A plugin lists the largest artwork it knows
first, which is why the URLs lead; but a file that nothing identified — and with
no plugin, that is every file — still carries its own cover, and before plugins
such a file was stored with none.

### 6. Finalise

`finalize_and_stash()` is the convergence point this workflow shares with
[search-and-download](search-and-download.md):

```
ingest cover → create the row → tag the Opus file → move into the vault
```

`track.added` fires and every open `TrackQuery` re-runs its id query.

### The one worker that runs beside another

`CoverPrefetchWorker` fetches the **next** row's artwork while the current one is
being stashed. It is allowed to run concurrently because it is the one worker
that **writes nothing** — it fetches bytes and hands them back, touching no
model, no database and no service.

> What it buys is the overlap the serial queue otherwise gives up — a stash
> spends most of its time transcoding and encoding on the CPU, so the next row's
> artwork can come down the wire during it for free.

`_invalidate_prefetch()` drops bytes fetched for a row that has since changed or
gone.

---

## 5. Where state lands

| Where | What |
|---|---|
| `tracks.db` | one `tracks` row per stash, plus any new `artists`/`genres` and their join rows with `position` |
| `covers.db` | 128 and 512 thumbnails, plus a portrait per newly-identified artist |
| `mix/<shard>/<ID>.opus` | the transcoded, tagged audio |
| event bus | `track.added` per stash |
| `clear_imported_rows` | in `settings.json`, `app` scope |
| `import_filename_fallback`, `import_excluded_formats` | in `settings.json`, `app` scope, written by `beginImport()` and by nothing else |

The import list itself is **not persisted**. Closing the app loses it, and that
is intentional — a candidate row references a file path that may not be there
next time.

---

## 6. Failure modes

| What happens | What the user sees |
|---|---|
| One file is corrupt | An empty `ProbedFile`. The other 399 import normally |
| No ffmpeg, non-Opus files selected | The file-type menu still offers Opus-only; a transcode attempt fails with ffmpeg's own message |
| No network | Every match fails; rows land as `tagsOnly` or `needsMetadata` and can still be imported from their own tags |
| A weak match | Reported **not found**, not attached to the wrong recording |
| No thumbnail tier resolves | Stashed without artwork |
| The source file vanished between the scan and the stash | `FileNotFoundError` → `stash_failed` for that row; the queue continues |
| `cancelImport()` during analyze or search | The worker stops at its next file, results are dropped, the tab reverts. Nothing in the model moves |
| `abortStash()` during a stash | The **current row finishes**; the rest of the queue is dropped |
| The app quits mid-stash | The temp directory goes with the process |

That "the current row finishes" is the important one, and `StopCheck` explains
why:

> `finalize_and_stash` creates the track row and *then* moves the audio into the
> vault, so an interruption between those two writes leaves the library holding a
> track whose file does not exist — which no later import would notice or repair.
> So the last check is the one just before it, and once past, a stash finishes
> whatever the user has clicked.

---

## 7. Where to change what

### Add an import source

Produce `ProbedFile` objects and hand them to the existing flow. Full recipe:
[Add an import source](../../guides/add-an-import-source.md).

### Add a row state

`_state()` in `app/viewmodels/import_view_model.py` and nowhere else, plus a
`STATE_*` constant. Then `_is_stashable()` if it can be saved, `_count_states()`
for the header figures, and the GUI's legend. **Keep the ordering rule**: library
membership first, then row kind.

### Change what the options card offers

`ImportAnalysis.selection()` for what an option *does*, and
`ImportAnalysis.makeup()` for what the card says about it — in that order, and
never only the second. A figure the card draws that `selection()` does not
produce is a figure the run can contradict.

Then `beginImport()` to carry the new argument, `ImportSettings` if it should be
remembered, and `ImportOptionsDialog.qml` for the control. A per-format row is a
`CheckRow`; anything that is one answer for the whole scan is a `ToggleSwitch`
under **MATCHING**.

### Change what makes two rows the same

`_identities()`. It returns a set, so a row matches if *any* identity collides.

### Change when a row leaves the screen

`_is_hidden()` states the rule and `_resync_visible()` performs it; every caller
goes through the second. Departures are announced with `imported_removed` so the
GUI can tell them from a manual removal. To change when a row leaves the **list**
rather than the screen, it is `_remove_rows()` — the only thing that deletes.

### Change the artwork preference

Step 4 of `stash_imported_track()`, and `_THUMBNAIL_TIERS` in
`app/importer/stash.py`. Read the 404-placeholder note before touching the tier
walk.

### Change the transcode

`ensure_opus()` in `app/importer/transcode.py`. Every ffmpeg call goes through
`run_ffmpeg()`.

### Let stashes run concurrently

Read the session constraint first. The prefetch worker is the shape of a thing
that *can* run beside a stash: it writes nothing.

---

## 8. Tests

Twenty-one files. The most useful four when changing this flow:

| File | What it pins |
|---|---|
| `tests/test_import_states.py` | `_state()` — the classifier, in isolation |
| `tests/test_import_abort.py` | That the current stash finishes and the queue drops |
| `tests/test_import_mixed_list.py` | Stash and download rows coexisting in one list |
| `tests/test_import_options.py` | `selection()` and `makeup()` agreeing, and the two menus still reaching the same sets |

And the rest: `tests/test_import_options_card.py`,
`tests/test_import_progress.py`, `tests/test_import_button.py`,
`tests/test_import_cancel.py`, `tests/test_import_append.py`,
`tests/test_import_remove.py`, `tests/test_import_clear.py`,
`tests/test_import_unmatched.py`, `tests/test_import_from_source.py`,
`tests/test_import_from_web.py`, `tests/test_import_album.py`,
`tests/test_import_skeleton.py`, `tests/test_cover_prefetch.py`,
`tests/test_instrumental_import.py`, `tests/test_download_cap.py`,
`tests/test_import_no_plugins.py`, `tests/test_csv_import.py`.

`tests/conftest.py`'s `no_cover_network` fixture is autouse specifically because
of this flow — see
[Testing](../cross-cutting/testing.md#no_cover_network).
