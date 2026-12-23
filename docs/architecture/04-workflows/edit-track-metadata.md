# Edit a track's metadata

Read this if you are changing what the track editor can change, or what happens
when Save is pressed.

**Prerequisites:** [Containers](../02-containers.md) ·
[services](../03-components/services.md).

---

## 1. Trigger

**Edit…** in a track's menu ends in `editTrack()` in
`gui/components/shell/RouteScope.qml`. The editor opens over the page it was chosen on:
`load()` in `gui/components/shell/Editing.qml` puts the track in the model, and
`gui/components/editing/EditSheet.qml` draws it.

```qml
old.model.load(what.id)         // editVM.load(id), for a track
```

The Save button and Ctrl+S both end in `store()` in `Editing.qml`, for every kind of record:

```qml
model.save()
```

**One track at a time, by design.** The editor is where the per-track tools live,
and things like "detect this track's key" have no batch meaning; the context-menu
entry that opens it hides itself the moment more than one row is selected. Beside a
list, a click on another row or ‹ and › go on to the next track.

---

## 2. Sequence

```mermaid
sequenceDiagram
    participant QML as QML (main thread)
    participant VM as TrackEditViewModel
    participant TS as TrackService
    participant DB as tracks.db
    participant File as the Opus file
    participant Bus as EventBus

    QML->>VM: load(42)
    VM->>TS: get_track_by_id(42)
    VM->>VM: baseline snapshot + working copy
    VM-->>QML: track_changed

    QML->>VM: title = "…"    (working copy only)
    VM-->>QML: dirty_changed

    QML->>VM: save()
    VM->>VM: diff staged against baseline, parse each changed field
    alt a value will not parse
        VM-->>QML: error_occurred — nothing is written
    end
    alt the new recording id belongs to another track
        VM-->>QML: error_occurred — the whole save is held back
    end
    alt a different album is now primary
        VM->>VM: read its cover back as a picture block
    end
    VM->>TS: update_track_metadata(42, changes, picture_block)
    TS->>DB: apply, flush, write artist and album order, commit
    TS->>TS: sweep orphan artists, retire a replaced cover
    TS-->>Bus: track.updated
    TS->>File: retag  (best effort)
    TS-->>VM: MetadataUpdate(track, warning)
    VM->>VM: load(42) again — re-read rather than assume
    VM-->>QML: saved(42), and error_occurred if there was a warning
```

---

## 3. Step by step

### Staging

`load()` takes **two** copies: a baseline snapshot and a working copy. Every
field property reads and writes the working copy; `save()` sends only the keys
that actually differ.

> That is what makes `isDirty` cheap and exact, lets `revert()` be one
> assignment, and keeps the update from rewriting — and retagging — fields the
> user never touched.

### Parsing, and the difference between empty and invalid

`_PARSERS` names a normaliser per field — `normalize_date`, an id extractor, and
so on — or `None` for free text. On save:

- a **relationship string** stays a string even when empty, because the service
  reads `""` as "this track now has no artists";
- a normaliser that finds nothing **in text the user did type** is a rejection,
  not a request to clear the field:

> Saying so beats silently discarding a mistyped id or an unparseable date.

So `save()` emits `error_occurred` and writes nothing.

### Artists by id, not by name

If the GUI picked artists from the chip input, the ids are sent and the derived
string is dropped:

> Both describe the same set, but only the ids say *which* rows — and the service
> falls back to name resolution for the string, which is exactly the ambiguity
> the id path exists to avoid.

`get_or_create()` matches names exactly, so a track saved as "daft punk" mints a
second row beside "Daft Punk" and neither has the whole catalogue.

`TrackService` then restates the outcome as an `artists` string **for the tag
only**, because `_FIELD_TO_TAG` knows `artists` and not `artist_ids` — otherwise
the file's `ARTIST` comment would go on naming whoever it named before.

### Albums by ref, and which one is primary

A track can be on its original release and on three compilations. The editor
stages all of them as `[{"id", "name"}]`, in the track's own order, and the head
of that list is the album it **belongs to** — `track_albums.album_position == 0`,
the thing the model calls primary.

Refs rather than the bare ids the artists get, and the reason is resolution:

> An artist chip that matched nothing falls back to the `artists` name string and
> the service creates the artist from it. Albums have no such fallback — `album`
> sets only the primary, so a newly-typed album in second place could never be
> created at all. And an album is resolved by name **and lead artist**, because
> two unrelated records really are both called "Greatest Hits".

`album_refs` also **replaces** the list where `album` adds to it.
`_apply_albums()` deliberately does not evict the compilations, because a tag
naming one record says nothing about the others. A chip field shows all of them,
so what is not in it was taken off on purpose — which is why the two keys exist
side by side and `album_refs` wins when a caller sends both.

`TrackService` then restates the primary's name as `album` **for the tag only**,
exactly as it does for `artist_ids` → `artists`: `_FIELD_TO_TAG` knows `album`
and not `album_refs`, and the file's `ALBUM` comment holds one name.

### Promoting an album moves the artwork

A track's artwork belongs to the album it is primary for. So a save that changes
the head of the list also re-points `cover_hash` **and rewrites the audio file's
embedded picture** — otherwise the album's own page would immediately flag it as
disagreeing with its own tracks, which is the mess this rule exists to prevent.

`artworkWillChange` is what `save()` in `Editing.qml` looks at before it saves, and the
window turns it into a confirmation. It is false unless there is genuinely something to
change to: a brand-new album has no cover yet, and an album whose cover the track
already carries is a no-op.

The bytes come from `master_bytes()` in `app/albums/unify.py` — public for this
caller — which prefers a file already carrying the picture over the cache:

> The cache is a re-encode of the original. Reaching for it first would quietly
> downgrade the artwork every time an album was promoted, and unify and this
> would embed different pictures for the same hash.

If it cannot be read back, `save()` emits `error_occurred` and writes **nothing**.
Committing the reorder and keeping the old cover would produce exactly the
inconsistency the change was made to fix.

### The one field that stays out of the file

`gain_db` — the track's level trim — is deliberately absent from
`_FIELD_TO_TAG`, and `_retag_file()` is what makes that free:

```python
if not tag_changes and not picture_block:
    return ""
```

A save that changed only the gain has nothing the map knows about, so the Opus
file is never opened at all. That is the point:

> The control is a slider. Someone dialling a level in by ear moves it dozens of
> times, and every one of those would otherwise be a read-modify-write of the
> audio file — a lot of writes for a value the library is perfectly capable of
> remembering on its own.

There is a second reason not to write it. The Vorbis comment that means this is
`R128_TRACK_GAIN`, and its meaning is "normalise this to −23 LUFS", not "this
sounds quiet to me". Players that honour it would apply the trim *again* on top
of ours, which is the one outcome a level control must not have.

The cost is that the value does not travel with an exported file. That is the
right trade: the trim is a listening preference about this library, and
`tests/test_track_edit.py` pins the no-write behaviour so it stays one.

### The id fields, and the conflict

The id fields are whatever the enabled plugins declare for tracks
(`externalIdFields`), staged by `IdStaging` in
`app/viewmodels/external_id_fields.py`. Every legacy kind is staged whether or
not a plugin declares it, and `save()` sends only the kinds the user
**changed** — so a rename saved with a plugin off cannot clear an id nobody can
see. Text the kind's parse rules do not recognise is refused, never read as a
request to clear the field.

A new id that another track already holds **refuses the whole save**:

> Two tracks sharing a recording id makes the library's own "you already have
> this" check ambiguous, so the whole save is held back — nothing is written,
> the staged edits stay put, and the user can correct the id and click Save
> again.

### The write

`TrackService.update_track_metadata()` — **database first, then the file's
tags**:

1. apply each change to the ORM object (`artist_ids`, `artists` and `genres` are
   relationship reassignments; everything else is `setattr`);
2. flush and `write_artist_order()` if artists were reassigned — the association
   rows have to exist before they can be numbered;
3. `_apply_album_refs()` or `_apply_albums()`, **after** the artists: an album is
   resolved by name *and* lead artist, so it cannot be settled until the credits
   in this same edit have been;
4. commit;
5. `sweep_orphan_artists()` and `sweep_orphan_albums()` if either was reassigned;
6. retire the previous cover hash if it changed;
7. emit `track.updated`;
8. retag the Opus file — **best effort**.

Step 8 is best effort for a specific reason:

> On Windows the playing track's file is held open by the audio backend, so a
> save on the track you are listening to can be refused — that must not cost the
> user their edit, so the failure is reported alongside a successful result
> rather than raised.

That is what `MetadataUpdate(track, warning)` carries: a non-empty warning still
means **the database write succeeded**.

Step 5 is why editing does not accumulate debris:

> An artist the track just stopped crediting may now credit nothing at all.
> Nothing else ever deletes an artist row, so without this the list accretes
> debris from every edit — which is most of how the malformed names got there in
> the first place.

### Re-reading after the save

`save()` calls `load()` again rather than trusting its own staged values:

> normalisation means what was stored is often not what was typed
> (2021 → 20210000 → "2021"), and the fields should settle on the truth.

`saved` comes before the retag warning, if there is one. A page shows one message at a
time, and the warning is the one to read.

A change that comes from somewhere else goes through `_reload()` instead, which reads the
track again and keeps what is staged. It listens to `track.updated` and to the events of
albums and artists, as an album can lose the track from its own page.

---

## 4. Refreshing from the source

Saving a **new** recording id offers to fetch that recording's metadata and
artwork over the track's own, without fetching the audio again — when an enabled
plugin can (`canRefresh`). The same refresh is a button on the editor.

`refreshFromSource()` reads the id from the **baseline**, not the staged copy:

> the offer follows a save, so what is stored is what was just agreed to, and
> anything typed since is not what the user said yes to.

`RefreshWorker` asks the plugin's metadata provider (`metadata.get`) and walks
the artwork the answer lists, then the core's lyrics lookup. It needs no audio
source and no agreement to terms — reading what a recording is called is not
obtaining it.

`_on_refresh_fetched()` applies **only what the source actually gave**:

> A field it has nothing for is a field it knows nothing about, not a field it
> says is empty — blanking the tempo or the ISRC a user measured by hand would
> lose real work.

So the change set is `title`, `artists`, `album`, `release_date` where non-empty,
plus `cover_hash` and a `picture_block` if artwork came back; lyrics go through
`LyricsService`. **The tempo, key, ISRC, Spotify id and copyright are never
touched.**

The `picture_block` keyword and `cover_hash` inside `changes` on
`update_track_metadata()` exist for exactly this caller.

What was typed while it ran stays staged, over what the source gave. Nothing can be saved
until it is done, since it would write over that.

---

## 5. Importing an instrumental

`importInstrumental(url)` runs `InstrumentalImportWorker`, which transcodes the
chosen file into `bt/<shard>/<ID>.opus` via
`BackingTrackService.import_file()`.

It is refused unless the duration matches the mix within
`DURATION_TOLERANCE_SECONDS` — read off the **actual files**, because
`Track.duration_seconds` is an integer and carries up to a second of slop. A
mismatched instrumental would make the mid-playback toggle jump.

Success emits `backing_track.added`, which lights the toggle up on the player bar
if that track is playing.

`fetchInstrumental(text)` is the other way in, offered while
`canFetchInstrumental` — an enabled audio source that accepts the instrumental
kind. It parses *text* with that kind's rules and runs `InstrumentalFetchWorker`,
which asks the plugin for the audio (`audio.get` with `kind: "instrumental"`,
through the same consent gate as every other fetch) and hands the file to
`import_file(match_length=False)`. The length check is skipped because a
separate upload of an instrumental is rarely the mix's length to the frame. Only
once the file is in `bt/` is the instrumental id written — on the UI thread,
like every other write — and that one field settles in the editor without
disturbing anything else staged.

---

## 6. Where state lands

| Where | What |
|---|---|
| `tracks.db` | the changed columns; `track_artists`/`track_genres` rewritten if reassigned, with `position`; `track_albums` rewritten if the album list was, with `album_position` — and each affected album's own `position` renumbered. **`gain_db` lands here and nowhere else** |
| `covers.db` | new thumbnails on an overwrite; the displaced hash retired if nothing else uses it |
| the Opus file | the Vorbis comments in `_FIELD_TO_TAG`, plus `LYRICS` and the picture block on an overwrite — and the picture block again when a different album became primary |
| `bt/<shard>/<ID>.opus` | an imported instrumental |
| event bus | `track.updated`; `backing_track.added` for an instrumental |

---

## 7. Failure modes

| What happens | What the user sees |
|---|---|
| A field will not parse | *"'…' is not a valid date"* — **nothing is written**, staged edits stay |
| The recording id belongs to another track | The whole save is refused, with the other track named |
| The track was deleted while open | *"That track is no longer in the library"*, and the editor clears — `track.deleted` also clears it independently |
| The file is open (Windows, playing) | Saved, with *"the audio file's own tags could not be updated — it may be in use."* **The edit is kept** |
| The refresh fails | `error_occurred` with the plugin's reason; nothing is written |
| The source has nothing to give | *"The source had nothing to refresh this track with"* |
| The plugin is turned off while the editor is open | Its id fields leave the editor; nothing staged for them is lost |
| An instrumental's duration does not match | Refused, with the difference |
| A rename collides with another artist | Refused by `ArtistService`, by name |
| A promoted album's cover cannot be read back | *"That artwork could not be read back to copy it"* — **nothing is written**, the staged chips stay as dragged |

---

## 8. Where to change what

### Add an editable field

1. `_PARSERS` and `_FIELD_LABELS` in
   `app/viewmodels/track_edit_view_model.py`. **`_FIELD_LABELS` is also what
   makes a field rejectable** — a field with no label there cannot fail to
   parse, which is how `gain_db` avoids having a legitimate `0.0` read as a
   parse failure and refuse the whole save;
2. a `Property` pair reading and writing the working copy;
3. `_FIELD_TO_TAG` in `app/services/track_service.py`, so the edit mirrors into
   the file — unless it should not, as with `gain_db` above;
4. the column, if the schema does not have it — see
   [data-access](../03-components/data-access.md#add-a-column-to-tracks);
5. `docs/VIEWMODELS.md`.

### Change what promoting an album does to the artwork

`_new_primary_album()` in `app/viewmodels/track_edit_view_model.py` decides
whether there is anything to do, and one answer serves both callers:
`artworkWillChange` asks it so the GUI can prompt, and `save()` asks it again so
the write matches what was agreed to. Keep it that way — two conditions would
eventually disagree, and the disagreement would be a modal that lies.

### Change what a refresh touches

The comprehension in `_on_refresh_fetched()`. **Keep the "only what the source
actually gave" rule** — that is what stops it blanking hand-entered work.

### Add a per-track tool

A slot on `TrackEditViewModel`. If it is slow, a worker in
`app/importer/import_workers.py` following the shape of
`InstrumentalImportWorker`, wired with `own_worker()`.

### Change what a save refuses

`save()` for the parse and conflict checks. Refusals emit `error_occurred` and
**write nothing** — a partial save is never the answer here.

### Make editing multi-track

It would be a different object. This one is single-entity deliberately; see
[viewmodels](../03-components/viewmodels.md#editors).

---

## 9. Tests

| File | What it pins |
|---|---|
| `tests/test_track_edit.py` | Staging, parse rejection, the id conflict, the retag warning, the refresh's field set, id fields with a plugin off |
| `tests/test_artist_chips.py` | Picking artists by id, and that the wrapper forwards the drag |
| `tests/test_album_chips.py` | The primary marker following a drag, and the staged refs |
| `tests/test_artist_order.py` | Credit order surviving an edit |
| `tests/test_instrumental_import.py` | The instrumental import and its duration check |
| `tests/test_cover_cache.py` | Hash retirement when a cover is replaced |
