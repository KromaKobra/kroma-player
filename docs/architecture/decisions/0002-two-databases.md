# 0002. Two databases: one durable library, one disposable cache

**Status:** Accepted · **Date:** 2025-07
**Affects:** `app/artwork/`, `app/database/`, `app/services/track_service.py`,
`app/backup/`

---

## Context

Every track has a cover, and covers are large relative to the metadata that
describes them. A library of a thousand tracks is a few hundred kilobytes of
rows and, at the resolutions a list and a now-playing panel need, tens of
megabytes of images.

Those two things have completely different durability requirements. The metadata
is the library — lose it and the audio files are anonymous numbers. The
thumbnails are *derived*: the source of truth for album art is the artwork
embedded in each Opus file, so they can be regenerated at any time.

Putting them in one database means every backup, every copy and every corruption
treats them as equally precious.

---

## Decision

**Two SQLite files inside `.data/`:**

| | |
|---|---|
| `tracks.db` | **durable.** Tracks, artists, genres, version types, playlists, and the join tables |
| `covers.db` | **disposable.** Small AVIF thumbnails, content-addressed, keyed `(cover_hash, size)` |

`tracks.db` holds only the *hash* — `tracks.cover_hash`, `artists.image_hash`,
`playlists.cover_hash` — never the bytes.

---

## Consequences

**Deleting `covers.db` costs a rebuild and nothing else.** `ingest_opus()` reads
album art back out of the files.

**Except for artist portraits.** An artist is not a recording and has nothing on
disk carrying its picture. What stands in is `artists.youtube_id`, which lives in
the durable database and which the artist editor can re-fetch a portrait from. So
portraits are still rebuildable, but over the network — and **a portrait set for
an artist with no channel id is the one thing here that deleting `covers.db`
genuinely loses.**

**Content addressing dedupes across kinds.** Tracks sharing an album cover share
one stored thumbnail. Portraits live in the same table under the same rule, which
means **an artist whose picture is one of their album covers shares that row.**

**So deciding a hash is dead means asking every table that names one.**
`_referenced_cover_hashes()` unions all three columns before anything is deleted.
A sweep that looked only at `tracks` would delete artist portraits: the first
edit after setting one would take it with it. A hash can be live for one reason
and dead for another and must stay.

**And that forced a construction order.** `ArtistService` is built *after*
`TrackService` and routes portrait retirement through
`TrackService.vacuum_covers()`, because only the service that owns the store can
judge a hash genuinely dead — see
[Dependency injection](../cross-cutting/dependency-injection.md#2-artistservice-after-trackservice).

**Backup treats them identically anyway.** Both are snapshotted with
`sqlite3.Connection.backup()` and both are written last. A backup missing its
cover cache would be correct but would look broken on first open, and the cache
is small enough that copying it is cheaper than explaining why it is absent.

**Threading differs.** `covers.db` is written from import and download workers
and read from Qt's image-loading threads, so `CoverStore` opens **one connection
per thread** via `threading.local`. `tracks.db` is the single shared session.

---

## Alternatives considered

**One database.** Simpler, and wrong in the direction that matters: it makes the
disposable thing look precious. It would also put large blobs in the file every
list read touches.

**Thumbnails as files on disk, one per hash.** Rejected for three reasons: it
turns the cache into thousands of tiny files that are slow to copy and clutter
the vault; it makes the library less obviously portable; and SQLite handles many
small blobs efficiently. The one place files *are* needed is `mpris:artUrl`,
which must be a URL another process can open — hence `app/system/mpris_art.py`,
which is a cache of a cache and is excluded from backups.

**Blobs on the `tracks` row.** Ruled out by dedup: an album's twelve tracks would
carry twelve copies of one image, and an artist portrait would have nowhere to
live at all.

**No cache — decode from the Opus file on demand.** Each row read would mean
opening a file and decoding a full-resolution image during paint. That is exactly
what [render-a-track-list](../04-workflows/render-a-track-list.md) exists to
avoid.

---

## See also

- [artwork](../03-components/artwork.md) — the store, the service, the providers
- [data-access](../03-components/data-access.md) — `tracks.db`
- [services](../03-components/services.md#cover-retirement) — how a hash is retired
