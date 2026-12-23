# Services — `app/services/`

Read this if you are changing what happens when a track, artist or playlist is
created, edited or deleted.

**Prerequisites:** [Components](README.md) ·
[Events and invalidation](../cross-cutting/events-and-invalidation.md).

---

## Responsibility

Business logic. Everything that is true about the domain regardless of what is
drawing it: resolving names to rows, keeping relationships consistent, deciding
what a delete takes with it, and **announcing every state change on the event
bus.**

Services are the only layer that emits. A repository does not, and a view model
must not.

---

## What it owns

```mermaid
flowchart TB
  vms["ViewModels"]

  subgraph svcs["app/services/"]
    bts["BackingTrackService<br/><i>instrumental availability</i>"]
    ts["TrackService<br/><i>the big one</i>"]
    as["ArtistService<br/><i>identity and repair</i>"]
    ps["PlaylistService<br/><i>thin, all events</i>"]
    is["ImportService<br/><i>analysis + shared collaborators</i>"]
    ais["AudioImportService<br/><i>path resolution, static</i>"]
  end

  repos["Repositories"]
  store[("covers.db")]
  fsys[("bt/*.opus")]
  bus["EventBus"]

  vms --> svcs
  bts -->|"needed to take an instrumental<br/>down with its track"| ts
  ts -->|"borrowed for the cover sweep"| as
  ts --> repos
  as --> repos
  ps --> repos
  is --> ts
  ts --> store
  bts --> fsys
  svcs -.emits.-> bus
```

| Service | Size | Character |
|---|---|---|
| `TrackService` | large | CRUD plus artist/genre resolution, cover retirement, file retagging and deletion |
| `ArtistService` | medium | Identity, conflict refusal, splitting, orphan sweeps |
| `PlaylistService` | small | A thin wrapper: repository call, event, log |
| `LyricsService` | small | The only writer of lyrics: the row, then the file tag |
| `BackingTrackService` | medium | Availability as filesystem state |
| `ImportService` | small | Local-file analysis, and the shared collaborators the import workers need |
| `AudioImportService` | tiny | Static path helpers over `app/utils/library_paths.py` |

---

## `TrackService`

### Creating a track

`create_track_with_relationships()` is the primary creation path — both a
plugin fetch and a local import end there through `finalize_and_stash()`. The
row's external ids go through the id map with `fill_only`, so a re-import can
fill a gap and never replace an id. It does
five things in a specific order:

```python
self.track_repo.session.add(track)            # attach early, so relationship
                                              # appends are tracked by autoflush
credited = self._resolve_artists(...)
track.artists.extend(credited)
track.genres.extend(self._resolve_genres(...))
self.track_repo.session.flush()               # association rows must exist
self._write_artist_order(track)               # before they can be numbered
created = self.track_repo.create_entry(track)
self.event_bus.emit('track.added', created)
```

The flush-then-number-then-commit sequence is explained in
[data-access](data-access.md#the-one-column-sqlalchemy-cannot-write). It is not
optional: `Track.artists` is a `secondary` relationship, which can read the
`position` column but can never write it.

### Resolving artists: two inputs, one job

`_resolve_artists()` prefers `refs` over `names`, and the reason is worth
knowing because it decides how good a new library's artist data is.

**`refs`** is the structured form — `[{"name", "external_ids", "image_hash"}]` —
as a plugin gave it, with the portrait hash added by `enrich_artist_refs()` on
the way in. It is preferred because **it has not been through a string**: no
separator to guess at, so a group whose name contains a comma survives, and each
artist arrives already carrying its id and its picture.

**`names`** is the comma-separated fallback, for hand edits, CSV rows, file
tags and fetched files that know only a string, none of which offer anything
better. It splits on a **bare comma and
nothing else**, deliberately:

> "/" would tear "AC/DC" in half every time it was written, and a wrong split is
> far more work to undo than a missed one.

Names that really are compound are taken apart on request by
`ArtistService.split()`, where the user confirms the result.

Both the channel id and the portrait hash are written under a **fill-a-gap,
never-overwrite** rule. An id already on the row was set by hand or confirmed
once already, and a passing search result is not grounds to overrule it. Nothing
is replaced, so no hash is ever retired on this path.

`_artists_by_id()` is the third input, used only by the editor. It exists because
the name path cannot tell "the artist I picked from the list" from "a new artist
who happens to be spelled almost like an existing one" — `get_or_create()`
matches names exactly, so a track saved as "daft punk" mints a second row beside
"Daft Punk" and neither has the whole catalogue. **An id says which row was meant
and cannot drift.**

### Editing a track

`update_track_metadata()` applies an edit **database first, then the file's
tags**, and the split matters:

> The database is the source of truth and commits first; retagging the Opus file
> is best effort. On Windows the playing track's file is held open by the audio
> backend, so a save on the track you are listening to can be refused — that must
> not cost the user their edit, so the failure is reported alongside a successful
> result rather than raised.

That is what `MetadataUpdate(track, warning)` is: a non-empty `warning` still
means the database write succeeded, and only the file's tags did not follow.

Four things happen after the commit, each guarding something:

| Step | Guards |
|---|---|
| `sweep_orphan_artists()` when artists were reassigned | An artist the track just stopped crediting may now credit nothing. Nothing else ever deletes an artist row, so without this the list accretes debris from every edit — which is most of how the malformed names got there in the first place |
| `_vacuum_cover_if_orphaned(previous_cover)` when the cover changed | A replaced cover's thumbnails |
| `event_bus.emit('track.updated', track)` | Every open list, the sidebar, the player bar, MPRIS |
| Restating `artist_ids` as an `artists` string | `_FIELD_TO_TAG` knows `artists` and not `artist_ids`, so an edit made by id would otherwise leave `ARTIST` in the Opus file naming whoever it named before |

The three keyword arguments — `extra_tags`, `picture_block`, and `cover_hash`
inside `changes` — exist for the one caller that knows more than a hand edit
does: refreshing a track's metadata from its source, through a plugin. Ids are
in `changes` too, as `external_ids` — a value writes one and an empty value
clears one, which only an edit the user made ever sends.

### Cover retirement

`covers.db` is content-addressed and shared, so a hash going unused by one track
says nothing about the rest of an album. Survivors have to be counted before
anything is deleted — and **"the survivors" is every table that names a hash**:

```sql
SELECT cover_hash FROM tracks    WHERE cover_hash IS NOT NULL
UNION SELECT image_hash FROM artists   WHERE image_hash IS NOT NULL
UNION SELECT cover_hash FROM playlists WHERE cover_hash IS NOT NULL
```

Artist portraits and playlist covers live in the same store under the same rule,
and a sweep that only looked at `tracks` would delete them: the first edit after
setting an artist's portrait would take the portrait with it. Being
content-addressed also means an artist whose picture happens to *be* an album
cover shares that row, so a hash can be live for one reason and dead for another
and must stay.

`vacuum_covers()` is the batch counterpart, for callers that retired several at
once — deleting a run of orphaned artists, say. One recount and at most one
sweep, rather than one of each per hash.

### Deleting a track

`delete_track()` removes, in order: the row, **both** audio files (the mix and
its counterpart under `bt/`), the availability-cache entry, and the cover
thumbnails if nothing else references the hash. Then it emits `track.deleted`.

Leaving the instrumental behind would orphan it: its only name is the track id
that no longer exists.

Playlist membership goes on its own, at the database level, through
`ON DELETE CASCADE`.

---

## `ArtistService`

An artist used to be a name on a track and nothing else. This service is what
makes one a thing you can open, correct and identify.

**Two rules shape the whole module:**

> **A conflict is refused, never resolved silently.** `artists.name` is UNIQUE and
> a channel id belongs to one artist, so a rename or an id that would collide is
> reported back by name rather than raising an `IntegrityError` at the user or
> quietly merging two artists they did not ask to merge.

> **Nothing is left orphaned.** Every operation that moves tracks between artists
> sweeps afterwards, so the row that has just been emptied out goes rather than
> lingering as debris. That accretion is most of how the malformed names arrived.

Results come back as `ArtistResult(artist, error)` rather than as exceptions,
because a refusal is a normal outcome the editor renders rather than a failure.

### `split()` — the one place a merge happens

`split()` is the answer to a row like `person1/person2`: the tracks are
re-credited to the real artists and the compound row goes.

Names that already exist are **reused rather than duplicated**, which quietly
gives this the merge case as well — splitting `person1/person2` in a library that
already knows `person1` folds into that artist and their catalogue comes out
whole. It is also why renaming into an existing name is refused: split is the
operation that is *allowed* to combine artists, because it is the one where the
user named the targets.

Two subtleties in the implementation:

- **The source is passed through when the user named it**, which means "keep this
  one as well". Removing it because it happens to be the row being split would
  delete an artist they asked to keep.
- **`artist.deleted` is only emitted if the row actually went.** `split()`
  re-reads it before announcing, because telling the open editor its artist had
  gone would close a page looking at a live row.

### `identify_sources()` and `resolve_external_id()`

Nobody knows their favourite artist's catalogue id. `identify_sources()` answers
"which of this artist's tracks carry an id", as rows an identity provider can
read — each credited to this artist by name, so the plugin can say which entry
carries that name. An empty result is the honest answer for an artist none of
whose tracks was ever identified, and the caller turns it into a refusal rather
than a silently useless lookup.

`resolve_external_id()` is the backfill path used while importing, and it
deliberately never *overwrites* an existing id, and skips when another artist
already holds it — which is how two similarly-named rows avoid ending up
claiming the same entry. Both rules are the id map's (`write()` in
`app/plugins/external_ids.py`), so every other path that writes an id keeps them
too.

### `sweep_orphans()` and `_retire_hashes()`

`_retire_hashes()` routes through `TrackService.vacuum_covers()` rather than
touching the store, and says why:

> the decision is not this service's to make: the store is shared with album art,
> so a portrait's hash may still be very much alive as some album's cover.

That is the constraint behind `ArtistService` being constructed after
`TrackService` — see
[Dependency injection](../cross-cutting/dependency-injection.md#2-artistservice-after-trackservice).

Note the gap documented in
[the event catalogue](../cross-cutting/events-and-invalidation.md#artist):
`sweep_orphans()` deletes rows without emitting `artist.deleted` per artist.

---

## `PlaylistService`

Deliberately thin: repository call, event, log. Its value is that **every state
change is announced**, so the playlist grid and the open playlist stay in sync
without polling. The six events it emits are in
[the catalogue](../cross-cutting/events-and-invalidation.md#playlist).

`reordered` is separate from `updated` because a playlist's artwork follows its
leading tracks, so rearranging can change its appearance without changing membership.
Artwork reads delegate to `PlaylistArtwork` for cached background grid generation;
its `playlist.cover_changed` event updates the header and grid when encoding finishes.
See [playlist artwork](artwork.md#playlist-artwork).

---

## `LyricsService`

Thin like `PlaylistService`, and for the same payoff: it is the **only** thing
that writes lyrics, so `lyrics.updated` has exactly one emitter and a panel
showing a track's words needs no polling to stay current. Five kinds of writer reach it —
a download stashing what its lookup found, the track editor applying a
refresh from a plugin, a search from the Lyrics panel, its two editors, and the one-off walk
that copies existing `LYRICS` tags into the table — and each of them is one call.

It writes **twice**, and the order is the invariant:

```python
self.repository.set(track_id, content, source)   # the row, committed
if _mirrors_to_file(source, write_tag):
    self._write_tag(track_id, content)           # then the file's LYRICS tag
self.event_bus.emit("lyrics.updated", track_id)
```

Lyrics live in the file as well as in the table — see
[ADR 0008](../decisions/0008-lyrics-are-mirrored-into-the-database.md) — and this
is the single place the two are kept in step. Row first, so a failure leaves the
table right and the file stale rather than the other way round; the file write is
best effort and never changes what `save()` returns, because the table is what
the app reads.

Three details are load-bearing:

- **`save()` treats empty content as a no-op, not a delete.** Every caller
  arrives holding whatever a lookup or a tag read returned, and "nothing was
  found" must not wipe lyrics that are already there. `delete()` exists for
  actually removing them, and clears the tag too.
- **A write only reaches the file when it needs to.** `_mirrors_to_file()` reads
  `source`: text that came *out of* a file tag is already in that file, so the
  walk and the lazy fallback write no files at all. The stash overrides it, being
  the one case where the inference is wrong — its audio is still in a temp
  directory and gets its whole block written moments later.
- **`save_many()` commits once and emits per track.** It is what the walk writes
  through, two hundred rows at a time; a batch-shaped event would make every
  subscriber unpack a list to find out it was not in it.

`estimated()` says which lines of a track have a time that `carry_times()` made up. It is kept
in memory until anything else is saved for that track, and only *Edit timings* asks.

Why the lyrics *package* (`app/lyrics/`) is not where this lives: that package is
pure and read-only — parsing, tag reading, the network lookup — and this writes
the library. See
[Find lyrics for a track](../04-workflows/find-lyrics-for-a-track.md).

---

## `BackingTrackService`

Every track *may* have an instrumental at `bt/<shard>/<ID>.opus`. The tree mirrors
`mix/` exactly — same shard math, same local id — so a track's instrumental is
found by id alone with no extra bookkeeping.

**Availability is filesystem state, not a database column**, and the reasoning is
a period piece worth reading:

> There is no migration system (`app.database.schema` is `create_all` and nothing
> else, and `create_all` silently ignores a missing column on an existing table),
> so a `Track.has_backing_track` flag would work on a fresh vault and raise on
> every existing one.

There *is* a migration system now — see
[data-access](data-access.md#schema-evolution) — so that constraint has lifted.
The design still stands on its own: the file is the truth, and a column would be
a second place for it to be wrong. An in-memory set is filled by one directory
scan on first use and kept current by `mark_available()` / `mark_removed()` from
the two things that write to `bt/`, and **`has()` re-checks the disk whenever the
cache says no**, so a stale entry costs one failed open rather than a wrong
answer.

**Durations must match exactly** or the mid-playback toggle is not seamless.
`Track.duration_seconds` is an integer column written from `int(length)`, so it
carries up to a second of slop and is useless here; every comparison in this
module reads the float length off the actual file, within
`DURATION_TOLERANCE_SECONDS` (0.05 s). The one exception is
`import_file(match_length=False)`, which `InstrumentalFetchWorker` uses for an
instrumental a plugin fetched: a separate upload is rarely the mix's length, and
refusing those would refuse nearly all of them.

---

## `ImportService`

Bridges the import UI and `app/importer/`. It owns the **analysis** step — scan
local paths, probe each file, bucket them by what identity information is
available — and the "already imported" lookup used to flag rows the library
already has. Which ids a file's tags can carry is not its to know: the import
view model hands it the enabled plugins' tag rules for each scan.

It holds **no Qt state and is safe to call from a worker thread**, which is what
lets `ImportAnalyzeWorker` call it directly.

`ImportAnalysis` is the bucketing result: total, with-an-external-id,
with-title-artist, without-metadata, and the file-type counts that drive the
import menus.

---

## Threading

Services run on whichever thread called them. In practice:

- **Main thread** for everything a view model does directly.
- **Worker threads** for `TrackService.create_track_with_relationships()`, called
  from the stash and fetch workers. That is safe **only because the view
  models run those workers one at a time** — the session is shared and single.
- `BackingTrackService` methods are called from both.

A service emitting an event emits it on the calling thread. Subscribers that
touch Qt models must bounce through a signal. See
[Threading](../cross-cutting/threading.md).

---

## Invariants

| Invariant | Enforced by | Breaks how |
|---|---|---|
| Only services emit | Convention | Events fire from places that do not know whether the write committed |
| Every artist assignment is followed by an order write | Convention | Credit order silently reverts to library-insertion order |
| An external id is filled, never overwritten | `_resolve_artists()`, `resolve_external_id()`, `external_ids.write()` | A passing search result overrules a hand-confirmed id |
| A name conflict is refused | `ArtistService.update()` | Two artists merge without anyone asking |
| Every reassignment sweeps | `sweep_orphan_artists()` | Debris rows accumulate; this is how the malformed names arrived |
| A cover hash is retired only after counting all three tables | `_referenced_cover_hashes()` | Editing a track deletes an artist's portrait |
| A retag failure is a warning, not an exception | `_retag_file()` | The user loses an edit because Windows had the file open |
| A deleted track loses its instrumental | `delete_track()` | An orphaned file named after a track id that no longer exists |
| Instrumental duration matches the mix exactly, unless fetched | `duration_matches()` | The mid-playback toggle jumps |

---

## Where to change what

| I want to… | Do this |
|---|---|
| Add a field an edit can change | Add it to `_FIELD_TO_TAG` in `app/services/track_service.py` so the edit mirrors into the file, and to `_PARSERS` in `app/viewmodels/track_edit_view_model.py`. See [data-access](data-access.md#add-a-column-to-tracks) for the schema half |
| Change what a delete takes with it | `TrackService.delete_track()`. Anything named by the track id belongs there |
| Add an artist repair operation | `ArtistService`, returning `ArtistResult`. Refuse conflicts, sweep afterwards, and announce only deletions that happened |
| Add a service | See [Dependency injection](../cross-cutting/dependency-injection.md#adding-a-service). Construction order is a correctness constraint here |
| Emit a new event | Emit from the service that owns the write, immediately after the commit, carrying an id. Add it to [the catalogue](../cross-cutting/events-and-invalidation.md) — the checker fails until you do |
| Make something safe to call from a worker | Give it no Qt state and no shared-session writes, as `ImportService` has |

---

## Tests

| File | What it pins |
|---|---|
| `tests/test_artists.py` | Rename, conflict refusal, split, merge-by-split, orphan sweep |
| `tests/test_artist_order.py` | Credit order through creation and editing |
| `tests/test_artist_identify.py` | `identify_sources()` and the id backfill rules |
| `tests/test_artist_artwork.py` | Portraits sharing the cover store, and retirement |
| `tests/test_track_edit.py` | Staged edits, the retag warning, the refresh from a source, id fields with a plugin off |
| `tests/test_playlist_ordering.py` | `PlaylistService` and position bookkeeping |
| `tests/test_instrumental_import.py` | `BackingTrackService.import_file()` and duration matching |
| `tests/test_cover_cache.py` | Hash retirement across all three referencing tables |
