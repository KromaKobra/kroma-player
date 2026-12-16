# Import — `app/importer/`

Read this if you are changing how audio gets into the library.

**Prerequisites:** [Components](README.md) ·
[Threading](../cross-cutting/threading.md) ·
[Degradation](../cross-cutting/degradation.md) ·
[plugins](plugins.md) for anything that reaches online.

---

## Responsibility

Turn something the user pointed at — a file, a folder, a CSV row, whatever a
plugin's import source resolved, an online search result — into a library
track: audio as Opus at its canonical path, a row in `tracks.db`, artwork in
`covers.db`, and tags in the file.

**Two ways in, one destination.**

| Path | The audio comes from | Entry point |
|---|---|---|
| **Stash** | a file already on the machine | `stash_imported_track()` |
| **Fetch** | a plugin's audio source | `fetch_and_stash()` |

Both converge on `finalize_and_stash()`, which is the only place a track row and
its file are created.

The importer itself knows no online service. Identifying a file, fetching
audio and fetching artwork are provider calls (see [plugins](plugins.md)), and
with no plugin enabled the first two simply do not happen: files are filed from
their own tags, and nothing is offered for download.

---

## What it owns

```mermaid
flowchart TB
  files(["local files"])
  csv(["a CSV"])
  plugsrc(["a plugin import source"])
  webres(["an online search result"])

  subgraph importer["app/importer/"]
    probe["media_probe.py<br/><i>scan + read tags + ids</i>"]
    csvmod["csv_import.py<br/><i>columns → candidates</i>"]
    trans["transcode.py<br/><i>ffmpeg → Opus</i>"]
    tag["tagging.py<br/><i>Vorbis comments + picture block</i>"]
    enrich["artist_enrichment.py<br/><i>portraits, before the write</i>"]
    fetch["fetch.py<br/><i>audio from a plugin</i>"]
    stash["stash.py<br/><i>the convergence point</i>"]
    workers["import_workers.py<br/><i>the QObject workers</i>"]
  end

  providers["ProviderRegistry<br/><i>identity · audio · artwork · import sources</i>"]
  ts["TrackService"]
  cs["CoverService"]
  vault[("mix/&lt;shard&gt;/&lt;ID&gt;.opus")]

  files --> probe
  csv --> csvmod
  probe -->|"identify, if a plugin can"| providers
  csvmod --> providers
  plugsrc --> providers
  webres --> fetch
  providers --> fetch
  fetch --> stash
  probe --> stash
  stash --> trans
  stash --> enrich
  stash --> tag
  stash --> ts
  stash --> cs
  stash --> vault
  workers -.drive.-> stash
  workers -.drive.-> probe
  workers -.drive.-> fetch
```

---

## The pipeline

```mermaid
flowchart LR
  scan["scan + probe<br/><i>disk</i>"] --> ident["identify<br/><i>a plugin, if any</i>"] --> tc["transcode to Opus<br/><i>ffmpeg</i>"] --> art["artwork<br/><i>URLs, a plugin, or the file</i>"] --> row["create the row<br/><i>DB</i>"] --> tagstep["tag the file"] --> mv["move into the vault"]
```

Everything up to and including `art` happens **inside a temporary directory**.
`row` onwards is `finalize_and_stash()`, and the line between them is the
cancellation boundary — see [below](#cancellation).

### 1. Probe

`probe_media_file()` wants three things from each local file before anything
else happens:

- an **external id**, if one is in the tags — read by the `readTags` and
  `tagScan` rules of the kinds the enabled plugins declare, which the import
  view model snapshots on the UI thread and hands to the worker; or
- a **title + artist** (and optionally album) to identify with; or
- failing both, the **file name**, used only when the user opts into the
  filename fallback — an option that only exists while a plugin can identify.

Reading is fully best-effort: any unreadable or corrupt file degrades to an empty
`ProbedFile` rather than raising, so **one bad file never aborts an import.**

`ProbedFile` is the currency of the whole flow, and a CSV row produces one too —
with `path is None`, because there is no local audio.

### 2. Identify — or not

With an identity provider enabled, `ImportSearchWorker` asks it about each file
(`identify_file()`), and each row comes back `identify: "matched"` or
`"unmatched"`. A file that already carries an id is asked about by that id. A
plugin's own tests pin what counts as a match; the core only records the answer.

With none, the step is **skipped**: every row is built from its own probe and
marked `"skipped"`. That is a third state rather than "unmatched" on purpose —
an unmatched row is amber, and a list of a hundred amber rows would describe a
search that never ran. A skipped row with a title and artist is simply ready to
import; one without is the one row that needs naming.

### 3. Transcode

Kroma stores every track as Opus, so any non-Opus import is converted by ffmpeg.
The source's own tags are intentionally dropped (`-map_metadata -1`); the
canonical metadata is written afterwards by `tag_opus_file()`. An Opus source is
copied rather than re-encoded.

### 4. Artwork

`stash_imported_track()` tries, in order, and stops at the first that yields a
picture:

1. the row's `artwork_urls`, best first, through `fetch_first()` — a plugin
   lists every size it knows, and the host walks them;
2. its `cover_url`, the small one a list draws;
3. **the picture embedded in the file itself**, through
   `read_embedded_art()` in `app/artwork/embedded.py` — which reads MP3, MP4,
   FLAC, Vorbis and Opus pictures alike.

The third is what a plain install relies on, and what an unmatched file used to
lose: before plugins, a file the match missed was stored with no cover even when
it carried one. `fetch_first()` logs a single warning when every URL misses,
rather than one per URL.

**A missing size is often a 404 with an image in its body.** So the walk keys
off `fetch_bytes()` returning `None` — it lets `urlopen` raise on 404 and
swallows it — and never off "some bytes came back".

### 5. Artist enrichment

`enrich_artist_refs()` fetches the portrait each incoming artist is entitled to
— through the enabled artwork providers, for artists whose refs carry an id —
and hands the refs back with an `image_hash` added, so `_resolve_artists()` can
store it in the same write that creates the artist.

**Why here and not inside `TrackService`.** `_resolve_artists()` is the tidier
seam — it already holds the `Artist` row — but it runs *mid-transaction*, with
the new `Track` already added to the session and autoflush live:

> A network call from there would hold an open SQLite transaction across a
> fifteen-second socket timeout and an AVIF encode, on the one `Session` the
> whole application shares — including the UI thread, which would be reading
> through it the entire time. Doing the network first and the write afterwards
> costs one extra query per track and cannot freeze anything.

**The memo is the database row itself** — an artist who already has a picture
is not asked about again — so it survives a restart and there is no cache to go
stale. **It never fails a track**: every error is swallowed and the refs come
back exactly as they arrived.

### 6. Finalize

`finalize_and_stash()`, in order: ingest the cover → create the track row with
artist and genre resolution, its ids written through the id map with
`fill_only` → tag the Opus file → move it to `track_path(track_id)`.

The row before the file, deliberately. See
[Persistence](../cross-cutting/persistence.md#durability-techniques-used-here) for
why the backup writer does the opposite.

---

## The fetch half

`fetch_and_stash()` in `app/importer/fetch.py`, in this order: a temp folder →
`fetch_audio()`, which asks the first enabled audio source that accepts one of
the row's ids → the returned path checked to be inside that folder →
`ensure_opus()` → the caller's overlay → the core lyrics lookup → artist
enrichment → the last stop check → `finalize_and_stash()`.

**Consent is checked again right here.** `AudioSource.get()` refuses to send
the request unless the user has agreed to the plugin's terms, whatever the view
model already checked — this is the line that must never run unguarded, however
the code around it is rearranged.

The metadata precedence when a caller supplies an override — a CSV row, or an
online result the user pointed at — is:

1. what the audio source said it fetched, as the base;
2. the caller's override, where non-empty;
3. `artist_refs` enrichment, **after** the override, so a caller that knew
   better — a search result knows every credited artist's id, where a fetch
   may know only the primary's — has already won.

Pass an override **only when non-empty**: the "any non-empty value wins" test lets
an empty *list* through, so `[]` would erase the refs the source supplied.

Exceptions are deliberately **let out** rather than swallowed — `NoAudioSource`,
the plugin's own error, a program it needs that is missing. Both callers are
QThread workers that turn the exception into a `failed` signal, so letting it
out is what puts a real reason in front of the user.

---

## The workers

`import_workers.py` holds them all, and the split tells you what runs where.

| Worker | Does | Touches |
|---|---|---|
| `ImportAnalyzeWorker` | scan + probe | disk only — fully thread-safe |
| `ImportSearchWorker` | identify each probed file, or build its row from the probe | a plugin, or nothing |
| `ImportStashWorker` | transcode + tag + persist one row | the shared `TrackService`, so **one at a time** |
| `FetchAudioWorker` | fetch and file one row | the same |
| `CoverPrefetchWorker` | fetch one row's artwork ahead of its stash | **nothing** — see below |
| `ImportSourceWorker` | ask a plugin's import source what a link or file holds | a plugin |
| `AlbumTracksWorker` | read a whole release's track list, in order | a plugin |
| `InstrumentalImportWorker`, `InstrumentalFetchWorker` | install a file, or a fetched one, as an existing track's instrumental | driven by the track editor |
| `RefreshWorker` | re-read one track, artist or album from its source | driven by the editors |
| `IdentifyWorker` | work an artist's or album's id out from its tracks | driven by the editors |

`AlbumTracksWorker` and `ImportSourceWorker` deliver **straight into
`_on_search_finished`**, the slot the identify worker feeds: a plugin that has
already returned every field has nothing left to identify, and routing its rows
through `ImportSearchWorker` would ask again once per row.

`CoverPrefetchWorker` is the one worker that runs *beside* another, and it is
allowed to because it is the one worker that writes nothing: it fetches bytes and
hands them back, touching no model, no database and no service. A stash spends
most of its time transcoding and encoding on the CPU, so the next row's artwork
can come down the wire during it for free.

All of them follow `own_worker()`. See
[Threading](../cross-cutting/threading.md).

### Cancellation

Every worker here is cancellable, and every provider call takes the worker's
`should_stop`, which becomes a protocol `cancel`. But **the stash workers stop
only where it is safe to.** From `StopCheck` in `app/importer/stash.py`:

> Everything before `finalize_and_stash` happens inside a temporary directory:
> the transcode, the artwork fetch, the metadata. Abandoning any of it leaves
> nothing behind. `finalize_and_stash` is the other side of that line. It creates
> the track row and *then* moves the audio into the vault, so an interruption
> between those two writes leaves the library holding a track whose file does not
> exist — which no later import would notice or repair.

So the last check is the one just before it, and **once past, a stash finishes
whatever the user has clicked.**

---

## CSV import

A CSV import is just another source of `ProbedFile` candidates — the same objects
the local-file importer produces — except the metadata comes from spreadsheet
columns and there is no local audio (`path is None`). Each row is identified
like a local file, then **fetched** rather than stashed, with the CSV metadata
applied over the source's. It is offered only while an audio source is enabled:
with none, every row would arrive unavailable.

`CSV_COLUMN_ALIASES` maps each canonical field to an ordered list of accepted
column names; the first alias present in the header wins. Matching is
case-insensitive and treats spaces and underscores as equivalent. **Id columns
come from the plugins**: each declared kind's `csvColumns` adds one, so the
core names no service's column.

A CSV must expose at least one of *title*, *artists* or a declared id column —
otherwise there is nothing to identify a row by, and `CsvColumnsMissingError` is
raised and surfaced as a popup naming the columns that would do.

Full trace: [import-from-csv](../04-workflows/import-from-csv.md).

---

## Threading summary

| Runs on | What |
|---|---|
| Main thread | `ImportViewModel`'s state machine, the model, all the counting, every id write |
| Analyze thread | scan + probe |
| Search thread | one identify per file, or none |
| Stash thread | one at a time — fetch or transcode, artwork, row, tag, move |
| Prefetch thread | beside a stash, fetching bytes only |

---

## Invariants

| Invariant | Enforced by | Breaks how |
|---|---|---|
| Audio is Opus by the time it reaches the vault | `ensure_opus()` | A file the player cannot open, named as if it could |
| The row is created before the file moves, with no stop between | `finalize_and_stash()` and `StopCheck` | A library row pointing at nothing, unnoticed and unrepaired |
| No audio is fetched without the plugin's terms agreed to | `AudioSource.get()`, the host, and the SDK | A fetch the user never agreed to |
| A plugin's file is only taken from the folder it was given | `returned_file()` | A plugin naming any file on disk as "the download" |
| An import never replaces an id a row already has | `fill_only` in the id map | A re-import silently re-pointing a track |
| A bad file degrades to an empty probe | `probe_media_file()` | One corrupt file aborts a 400-file import |
| Artwork failure never blocks a stash | `fetch_bytes()` returning `None` | A track refused because a picture 404'd |
| Enrichment never fails a track | `enrich_artist_refs()` swallowing everything | The same, for a portrait |
| Only one stash writes at a time | `ImportViewModel._pump_stash()` | Concurrent writers on the shared session |
| Source tags are dropped before retagging | `-map_metadata -1` | The importer's metadata mixed with whatever the source carried |

---

## Where to change what

| I want to… | Do this |
|---|---|
| Add a built-in import source | Produce `ProbedFile` objects and hand them to the existing flow. See [Add an import source](../../guides/add-an-import-source.md) |
| Add an online import source | Write it in a plugin, as an `importSources` contribution. See the [Plugin API](../../PLUGIN_API.md) |
| Accept another CSV column name | Add it to that field's list in `CSV_COLUMN_ALIASES` in `app/importer/csv_import.py`. Nothing else |
| Change what gets written into the Opus file | `tag_opus_file()` in `app/importer/tagging.py`, and `_FIELD_TO_TAG` in `app/services/track_service.py` so later edits mirror the same fields |
| Change the transcode | `_OPUS_BITRATE` and the argument list in `app/importer/transcode.py` |
| Change where artwork comes from | `stash_imported_track()` in `app/importer/stash.py`. Keep the file's own picture last, and always there |
| Change how a row is classified | `ImportViewModel._state()` — the one classifier, and what every count reads |
| Add a worker | Copy `ImportStashWorker`'s try/except/finally shape, subclass `CancellableWorker`, pass `should_stop` into every provider call, and pick your stop boundary deliberately |

---

## Tests

Over twenty files, because this is the largest subsystem and its states are the
easiest thing in the app to get subtly wrong. The list is in
[Testing](../cross-cutting/testing.md#import).

Start with `tests/test_import_states.py` for the classifier,
`tests/test_import_abort.py` for the cancellation boundary and
`tests/test_import_no_plugins.py` for the plain install.
