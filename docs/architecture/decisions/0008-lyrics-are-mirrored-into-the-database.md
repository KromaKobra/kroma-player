# 0008. Lyrics are mirrored into the database, and the file stays the carrier

**Status:** Accepted · **Date:** 2026-09
**Affects:** `app/models/track.py`, `app/repositories/lyrics_repository.py`,
`app/services/lyrics_service.py`, `app/lyrics/`, `app/importer/tagging.py`,
`app/viewmodels/lyrics_view_model.py`

## Context

Every piece of a track's metadata is in two places: a row in `tracks.db` and a
Vorbis comment in the Opus file. That redundancy is load-bearing. It is why
[ADR 0002](0002-two-databases.md) can call `covers.db` disposable — the artwork
is embedded in the files and the cache rebuilds from them — and it is why
`docs/architecture/cross-cutting/persistence.md` describes the files themselves
as "the fifth thing that persists".

Lyrics were the exception, in the direction that hurt. They lived **only** as a
`LYRICS` comment inside each file, with no row anywhere. Three things followed:

**Reading them cost a file open on the UI thread.** `LyricsViewModel` opened the
playing track's file with mutagen every time the track changed while the tab was
open. On a slow or sleeping drive that is a visible stall, for a panel meant to
be glanceable.

**Nothing could ask a question about them.** "Which tracks have lyrics" was not
answerable without walking the library file by file, so nothing did — no filter,
no column, no way to find the gaps.

**Nothing could serve them cheaply to anything else.** Any future consumer — a
search over lyrics, a column, an export report — would have paid the same
per-file cost.

The trigger was wanting a mic button in Now Playing that finds lyrics for a
track that arrived without any, which is every track imported from local files.

## Decision

**Lyrics are stored in both places, with distinct roles.**

- **The `lyrics` table is the read path.** `TrackLyrics` in
  `app/models/track.py` — one row per track, `track_id` as both the foreign key
  and the primary key, `ON DELETE CASCADE`. Every read in the app goes here, and
  it is a primary-key lookup on a session already held.
- **The Opus file remains the carrier.** `tag_opus_file()` still writes
  `LYRICS`, and the redundancy property above is preserved intact. The table is
  a *cache with a schema*, not a replacement.
- **One writer, one order.** `LyricsService.save()` commits the row, then writes
  the file's tag through `update_opus_tags()` — a merge, so nothing else in the
  block is disturbed. Nothing else writes lyrics anywhere; `app/lyrics/` is
  read-only throughout.
- **The table is filled from the files, once.** `LyricsTagSweepWorker` walks
  every track with no row on first use of the tab, and a lazy per-track fallback
  in `LyricsViewModel` catches anything it missed. Both are pure reads.

`synced` is deliberately not a column: whether a document is LRC is derivable
from the document, and a stored flag is a second copy of a fact that can
disagree with the first. `source` *is* a column, because "did this come from a
file tag or from a search" is not derivable — and it doubles as the answer to
"does the file already have this text", which is what `_mirrors_to_file()` reads
to decide whether a write needs to reach disk at all.

Adding the table needed no schema migration. `create_schema()` calls
`Base.metadata.create_all()` on every open, which creates any table that does
not exist yet — `MIGRATIONS` is for columns on tables that already exist. The
migration this needed was a **data** migration, and that is the walk.
`tests/test_lyrics_store.py` pins the claim against a database built before the
table existed.

## Consequences

**Good.**

- Reading lyrics is a primary-key lookup. No file open, no UI stall, no work
  proportional to where the audio lives.
- The library can be asked which tracks have lyrics —
  `track_ids_without_lyrics()` is the first user of that, and a filter or a
  column would be the next.
- **The table is disposable.** Delete it and the walk rebuilds it from the
  files, exactly as `covers.db` rebuilds from the embedded artwork. That is the
  whole reason for keeping the tag: it makes the new store a cache rather than a
  second original.
- A file copied out of the vault by hand still carries its words, as it always
  did.

**The cost: two copies of a mutable value.** That is normally a synchronisation
problem, and pretending otherwise would be dishonest. What contains it:

- **One writer.** Every path goes through `LyricsService.save()`. There is no
  second way to write lyrics, and `app/lyrics/tags.py` deliberately offers only
  a reader so one cannot be added by accident.
- **One direction, one order.** The row commits first, the file second. A
  failure therefore leaves the table correct and the file stale — recoverable,
  and invisible to the app, which reads the table. The reverse order would leave
  a file carrying words the library never heard of, which the walk would then
  never pick up because that track already has a row.
- **The file write is best effort.** On Windows the audio backend holds the
  playing track's file open, and the playing track is exactly what the mic
  button targets, so a refused retag is ordinary. It is logged, not raised, and
  never costs the caller the row.
- **Conflicts resolve toward the table.** A file whose tag was edited by another
  program is not re-read once a row exists. The walk only ever looks at tracks
  with no row.

**Also true.** Two writes per save instead of one, and the exporter still
re-applies lyrics from the database rather than trusting the copy it just made —
consistent with the rule already at the top of `app/exporter/export.py`, that the
database is what gets written.

## Alternatives

**Leave lyrics in the files and read them off a background thread.** Fixes the
stall and nothing else. "Which tracks have lyrics" is still a full library walk,
and the answer still is not available to anything but the one panel.

**Move lyrics into the database and stop writing the tag.** This was implemented
first and then reversed. It is a smaller amount of code — one writer, one copy,
no synchronisation question at all — but it makes lyrics the single field in the
library that does not travel with its audio, and it makes the new table an
*original* rather than a cache, so losing it loses data. Keeping the tag costs
one extra write and buys back both properties.

**A `lyrics` column on `tracks`.** Simpler, and it would have needed a migration
rather than nothing. It also puts a potentially large text blob on the row that
every list read touches, for a field almost nothing reads — a separate table
keeps `SELECT` on `tracks` the size it was.

**Sidecar `.lrc` files beside the audio.** Conventional and readable by other
players, but it doubles the file count in the vault, gives the backup differ
twice as much to walk, and does nothing for queryability. The exporter writing
one on request is a reasonable future addition; the library storing them that way
is not.
