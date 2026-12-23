# Artwork — `app/artwork/`

Read this if you are changing how covers or artist portraits are produced,
stored, or drawn.

**Prerequisites:** [Components](README.md).

---

## Responsibility

Turn images into deduplicated thumbnails, store them, and serve them to QML fast
enough that scrolling stays smooth.

---

## What it owns

```mermaid
flowchart TB
  src(["source bytes<br/><i>a provider's artwork, an artist portrait</i>"])
  opusfile[("mix/*.opus<br/><i>METADATA_BLOCK_PICTURE</i>")]
  localfile[("a file being imported<br/><i>not in the library yet</i>")]

  subgraph pkg["app/artwork/"]
    ops["image_ops.py<br/><i>Pillow only — no Qt, no DB</i>"]
    svc["cover_service.py<br/><i>orchestration</i>"]
    store[("cover_store.py<br/><i>covers.db, thread-local connections</i>")]
    prov["cover_provider.py<br/><i>image://cover/&lt;hash&gt;</i>"]
    local["local_art_provider.py<br/><i>image://localart/&lt;path&gt;</i>"]
  end

  qmlimg["QML Image"]

  src --> svc
  opusfile --> svc
  svc --> ops
  svc --> store
  prov --> store
  qmlimg --> prov
  qmlimg --> local
  localfile --> local
```

| Module | Owns |
|---|---|
| `image_ops.py` | Square-crop, downscale, AVIF encode, content hash. **No Qt, no SQLAlchemy, no app imports** |
| `cover_store.py` | `covers.db` — a content-addressed SQLite blob cache keyed `(cover_hash, size)` |
| `cover_service.py` | The single entry point for populating the cache. Knows nothing about Qt or the database |
| `cover_provider.py` | `QQuickImageProvider` for `image://cover/<hash>` |
| `playlist_artwork.py` | Coalesced background generation and retirement of four-track playlist grids |
| `palette.py` | A cover's colours: `extract_palette()` for the accent and `extract_panel()` for the player. Pillow only. `artworkPaletteVM` runs both on a worker thread — see [its reference](../../VIEWMODELS.md) |
| `local_art_provider.py` | `QQuickImageProvider` for `image://localart/<path>` — art embedded in files not yet in the library |

Sizes are fixed tiers: `THUMB_SIZE` (128) for list rows, `LARGE_SIZE` (512) for
the now-playing panel, `ORIGINAL_SIZE` (800) as the cap on the embedded master.
The full-resolution master is never cached here.

---

## The design contract

**For album art, the source of truth is the artwork embedded in each Opus file.**
`covers.db` is therefore a *derived, disposable cache* that can be deleted and
rebuilt at any time — `ingest_opus()` is the rebuild.

**For an artist portrait there is no file to rebuild from.** An artist is not a
recording and has nothing on disk carrying its picture. What stands in is
the artist's external id (today `artists.youtube_id`, through the id map in
`app/plugins/external_ids.py`), which is durable and which the artist editor can
re-fetch the portrait from on demand while a plugin with artist artwork is
enabled. So the cache is still rebuildable for portraits, but over the network —
and **a portrait set for an artist with no external id is the one thing here
that deleting `covers.db` genuinely loses.**

**Thumbnails are keyed by the content hash of their source bytes**, so tracks
sharing an album cover share a single stored thumbnail. Portraits live in the
same table under the same rule, which means an artist whose picture *is* one of
their album covers shares that row — and is why deciding a hash is dead means
asking every table that names one. See
[services](services.md#cover-retirement).

---

## Playlist artwork

`PlaylistService` resolves custom artwork first. Otherwise, playlists with fewer
than four tracks use the first track's cover, including its absence. Larger
playlists use the first four tracks in top-left, top-right, bottom-left,
bottom-right order. Missing artwork leaves a neutral tile in that position.

`PlaylistArtwork` keys each grid by a versioned recipe of its ordered source
hashes, sharing identical grids across playlists and restarts. A single worker
decodes/crops sources once and encodes 128px and 512px AVIF tiers using Pillow;
the encoder is limited to two threads. Requests coalesce per playlist. The Qt
thread rechecks the current order before atomically publishing the tiers and
their `playlist_covers` reference in `covers.db`, then emits
`playlist.cover_changed`. Existing art stays visible while a replacement is
generated. Tail edits cost no encoding. Failed sources can retry on a later read.

Generated art stays out of `Playlist.cover_hash`, which remains a custom override.
Replacing a generated reference deletes the old grid only when neither another
generated playlist nor a durable artwork owner uses it. Library-wide cover sweeps
also respect these generated references. Deleting the cache rebuilds grids on demand.

## Why AVIF, and why one SQLite file

**AVIF for every encoded artifact**, both the master embedded into the Opus file
and the cached thumbnails. It gives markedly smaller files than JPEG at the same
perceptual quality, which keeps the cache tiny and portable.

The cost of that choice surfaces exactly once, at the edge: almost nothing
outside this app reads AVIF, so `app/exporter/tagging.py` re-encodes to JPEG for
an exported MP3, and `app/system/mpris_art.py` exports PNG for `mpris:artUrl`.
Both are documented where they happen.

**One SQLite file rather than one image file per thumbnail:**

- keeps the library portable — the whole cache is one file inside `.data/`;
- avoids a "cache dump" of thousands of tiny files that are slow to copy and
  clutter the filesystem;
- SQLite handles many small blobs efficiently.

---

## Two ingest paths

| Method | Used at | Produces |
|---|---|---|
| `ingest_source()` | download and import time, holding freshly fetched bytes | the canonical AVIF master (for embedding) **and** the cache thumbnails, in one pass |
| `ingest_opus()` | the backfill, reading art already embedded in an existing file | only the thumbnails |

Both return a stable `cover_hash` the caller persists on the row. `CoverService`
deliberately knows nothing about Qt or the database — callers pass bytes or a
path and get a hash back.

---

## The provider, and why its cache is bounded by bytes

QML requests artwork with `source: "image://cover/<hash>"`. Qt resolves that by
calling `requestImage()`, and because the provider is registered with
`ForceAsynchronousImageLoading`, **on a worker thread** — so AVIF decoding never
blocks the render thread.

Three layers of caching sit under a scrolling list:

1. A bounded in-memory LRU of decoded `QImage` objects in the provider.
2. Qt's own `QPixmapCache`, via `cache: true` on the QML `Image`, which reuses
   decoded pixmaps across delegates sharing a cover URL — which, thanks to
   dedup, is every track on the same album.
3. `sourceSize` on the QML `Image`, capping decode resolution per tier.

**The LRU is bounded by bytes, not by entries, and that distinction is the whole
reason scrolling a long list used to stutter.** A count-bounded cache only helps
if the count exceeds the number of distinct covers in the library; below that it
never converges, and a pass over the list evicts the front of itself before it
reaches the back. Measured on a 781-track library with 667 distinct covers
against the old 256-entry bound: roughly **60% of rows missed on every sweep,
permanently**, each miss costing a SQLite read plus a ~0.9 ms Pillow decode.

And that cost lands on the UI thread even though it is not run there:

> `ForceAsynchronousImageLoading` puts `requestImage` on a Qt worker thread, but
> this is Python — it holds the GIL for the decode, and the thread it is taking
> it from is the one running the list's `data()` calls and QML bindings. A cache
> that cannot converge therefore reads as scroll lag, not as slow artwork.

A byte budget also makes the bound mean the same thing across tiers: a
`THUMB_SIZE` cover decodes to 64 KB and a `LARGE_SIZE` one to 1 MB, so sixteen of
the latter cost what an entire mid-sized library's thumbnail set does.
`DEFAULT_LRU_BYTES` is 48 MB.

`LocalArtImageProvider` serves the same purpose for files being imported, which
have no hash because they are not in the library yet. Mutagen reads the embedded
picture and Pillow decodes it; **any failure silently returns a 1×1 transparent
pixel** so the QML placeholder shows instead. The path may use forward slashes on
all platforms — Windows paths are converted before being stored in the model.

---

## Threading

The most thread-exposed package in the app, and the only one that plans for it
explicitly.

| Who | Thread | Doing |
|---|---|---|
| `CoverImageProvider.requestImage()` | Qt image-loading threads | reading and decoding |
| `CoverService.ingest_source()` | import and download workers | encoding and writing |
| `TrackService.vacuum_covers()` | main thread | deleting |

SQLite connections cannot be shared across threads, so `CoverStore` gives **each
thread its own connection** via `threading.local`, and runs WAL so readers and
the writer proceed concurrently.

`image_ops.py` is pure and has no state, so it is safe anywhere.

---

## Invariants

| Invariant | Enforced by | Breaks how |
|---|---|---|
| `covers.db` is disposable | Nothing in it is a source of truth | — |
| A hash is retired only after counting tracks, artists **and** playlists | `_referenced_cover_hashes()` in `app/services/track_service.py` | Editing a track deletes an artist's portrait |
| The provider's LRU is byte-bounded | `DEFAULT_LRU_BYTES` | Scroll lag on any library with more distinct covers than the entry bound |
| Each thread has its own SQLite connection | `CoverStore._conn()` and `threading.local` | SQLite raises, or corrupts |
| A failed decode returns a placeholder, never raises | Both providers | A broken image takes a paint down with it |
| White text is readable on the player in any cover's colours | `extract_panel()` keeps the cover's hues and sets the brightness itself | A pale cover hides the buttons and the song's name |
| `image_ops` imports nothing from the app | Convention, stated in its docstring | It stops being trivially testable |

---

## Where to change what

| I want to… | Do this |
|---|---|
| Add a size tier | `THUMB_SIZE`/`LARGE_SIZE` in `app/artwork/__init__.py`, `_TIER_SIZES` in `app/artwork/cover_service.py`, and `_tier_for()` in `app/artwork/cover_provider.py`. Existing rows are keyed by size, so a new tier fills on demand and old ones are untouched |
| Change encode quality | `THUMB_QUALITY`, `LARGE_QUALITY`, `MASTER_QUALITY` in `app/artwork/image_ops.py`. Existing cached rows keep their old quality until the hash is re-ingested |
| Change the format | `image_ops.py` is the only place that encodes. Remember the two edges that convert out of it: `app/exporter/tagging.py` (JPEG for MP3) and `app/system/mpris_art.py` (PNG for D-Bus) |
| Give something else a picture | Add the hash column, and **add it to the union in `_referenced_cover_hashes()`** — otherwise the first unrelated edit deletes it |
| Tune the provider cache | `DEFAULT_LRU_BYTES`. Measure with a library that has more distinct covers than the bound, or the result means nothing |
| Rebuild the cache | `CoverService.ingest_opus()` per track. There is no batch entry point today; a backfill would be a worker |

---

## Tests

| File | What it pins |
|---|---|
| `tests/test_cover_cache.py` | The store, dedup, retirement across all three referencing tables |
| `tests/test_artwork_palette.py` | Both sets of colours, their contrast, and a quick change of covers |
| `tests/test_cover_masks.py` | Square-crop and tier sizing |
| `tests/test_cover_prefetch.py` | The prefetch worker that runs beside a stash |
| `tests/test_artist_artwork.py` | Portraits sharing the store with album art |

`tests/conftest.py` stubs the network fetch by default — see
[Testing](../cross-cutting/testing.md#no_cover_network) for why that one is
autouse and what happens without it.
