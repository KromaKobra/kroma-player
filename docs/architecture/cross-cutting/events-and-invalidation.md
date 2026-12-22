# Events and invalidation

Read this if you need to know what an event carries, who sends it, who listens,
or what has to happen when the library changes underneath a list.

**Prerequisites:** [Containers](../02-containers.md) · [Threading](threading.md).

---

## Why this page exists

`EventBus` in `app/events/event_bus.py` is a few lines and completely
untyped:

```python
def emit(self, event_type: str, *args, **kwargs) -> None:
    for handler in tuple(self._subscribers.get(event_type, ())):
        handler(*args, **kwargs)
```

There is no registry of event names, no schema for a payload, and no way to ask
the code what `track.updated` carries. Reading the emitters and the subscribers
and comparing them is the only way to find out — which is a research task, and
this page is the result of doing it once so nobody has to do it again.

`scripts/check-docs` fails if a new event name is emitted in `app/` and does not
appear on this page.

---

## Three properties of the bus, all consequential

**It is synchronous.** `emit()` is a plain loop. The handler runs *inside* the
call that emitted, before the emitter's next statement.

**It runs on whatever thread emitted.** A `track.added` emitted from an import
stash worker runs its subscribers on that worker thread. Anything touching a Qt
model must therefore bounce through a signal first — see
[the note below](#the-thread-a-handler-runs-on).

**Subscriptions are strong references.** The bus holds the bound method, which
holds the object. One that QML has destroyed would stay alive and be called with
its C++ side gone.

The bus itself has no unsubscribe-on-destroy and no weak references. Long-lived
subscribers — every view model in the registry — never unsubscribe because they
live as long as the process. Anything QML can create and destroy subscribes
through `Subscriptions(event_bus, self)` in `app/events/subscriptions.py`, which
drops its handlers when that object is destroyed. Such an object should also call
`empty_when_destroyed(self)` from `app/utils/qml_lifetime.py`, because PySide never
frees the Python half of an object QML created from a Python type.

`emit()` goes over a copy of the list, since a handler can lead to a subscriber
being destroyed.

---

## The catalogue

Nineteen event names, in six families. Payloads are positional arguments to
`emit()`.

### `track.*`

| Event | Payload | Emitted by |
|---|---|---|
| `track.added` | `Track` (the ORM object) | `TrackService.add_track()`, `TrackService.create_track_with_relationships()` |
| `track.updated` | `Track` (the ORM object, already updated) | `TrackService.update_track()`, `TrackService.update_track_metadata()` |
| `track.deleted` | `int` — the track id | `TrackService.delete_track()` |
| `track.opinion_changed` | `list[int]`, `str` — the songs whose opinion changed, and what it is now: `favorite`, `less` or empty | `TrackService.set_opinion()` |

Note the asymmetry: added and updated carry the **object**, deleted carries the
**id**. There is no object left to carry, and a handler that needed one would
have to have kept a reference to a deleted row.

**Subscribers:**

| Handler | Reacts to | What it does |
|---|---|---|
| `TrackQuery._on_track_added()` | added | Bounces to `_on_library_changed()`; the id vector is stale, so it invalidates the row and re-runs the query |
| `TrackQuery._on_track_updated()` | updated | Bounces to `_on_library_changed()`; calls `invalidate_track()` and repaints. **No re-query**, unless a filter names an `artistId` or `albumId`, which the edit may have changed |
| `TrackQuery._on_track_deleted()` | deleted | As for added: the id vector itself is stale |
| `QueueViewModel._on_track_deleted()` | deleted | Removes every row showing that track, with proper `beginRemoveRows` bracketing |
| `HistoryViewModel._on_track_deleted()` | deleted | The same |
| `QueueViewModel._on_renamed()` | `album`, `artist` and `playlist` updated and deleted | Looks up again what the album or playlist being played is called |
| `PlayerViewModel._on_track_deleted()` | deleted | If it was the playing track, loads the next queue row, or stops when there is none. It calls `QueueViewModel.drop_track()` first, which is safe to do twice, so it does not matter which of the two hears the event first |
| `SearchViewModel._on_track_deleted()` | deleted | Removes the row from **both** result states — database and web — because switching sources back must not resurrect it |
| `PlaylistTracksViewModel._on_track_deleted()` | deleted | Removes it from the open playlist's id vector |
| `PlaylistsViewModel._on_playlists_changed()` | deleted | Full reset. A deleted track cascades out of `playlist_tracks` at the database level, so cached counts and covers must be refreshed |
| `ArtistsViewModel._on_artists_changed()` | added, updated, deleted | Full reload. A track changing hands changes artist track counts, and a track being added or deleted can create or empty an artist outright |
| `SidebarViewModel._on_track_updated()` | updated | Recomputes the detail panel if the changed track is the one it is showing |
| `PlayerViewModel._on_track_updated()` | updated | Emits `current_track_changed` if it is the playing track. The ORM object it holds *is* the updated one — only the notify was missing, and renaming the track you are listening to has to reach the title bar |
| `TrackEditViewModel._on_track_deleted()` | deleted | Clears the editor if it was holding that track |
| `FeedbackViewModel._on_changed()` | opinion changed, deleted | Updates the opinions it holds, for the heart and the menus |
| `HomeViewModel._on_opinion()` | opinion changed | Builds Home again at once if it is showing. The listener asked for it, so it does not wait for the pointer to leave |
| `ShuffleLeaning.invalidate()` | all of these, and the `artist.*` pair | Reads what a shuffle leans toward again, a second after the last of them |

### `artist.*`

| Event | Payload | Emitted by |
|---|---|---|
| `artist.updated` | `Artist` (the ORM object) | `ArtistService.update()`; also `ArtistService.split()`, once per target artist |
| `artist.deleted` | `int` — the artist id | `ArtistService.sweep_orphans()`, once per genuinely removed row |

That "only when genuinely gone" is deliberate. A split where the user kept the
source among the targets leaves it very much alive, and telling the open editor
its artist had gone would close a page looking at a live row. `split()` re-reads
the row before announcing.

**Subscribers:**

| Handler | Reacts to | What it does |
|---|---|---|
| `ArtistsViewModel._on_artists_changed()` | both | Full reload of the artist list and its counts |
| `ArtistEditViewModel._on_artist_deleted()` | deleted | `clear()`, but only if the id matches the artist it is holding |
| `ArtistEditViewModel` | updated | Re-reads the artist it is holding and keeps what is staged |
| `LibraryArtist` | both | Re-reads, or becomes empty for good |
| `TrackQuery._on_collection_changed()` | both, and the `album.*` pair | Re-runs the query if a filter names an artist or an album. The model resets only if the result differs |
| `TrackRowCache.forget()`, wired in `app/bootstrap.py` | updated, and `album.updated` | A row quotes its artists and album by name, so the rows of that artist's or album's tracks are dropped and repainted in every list |

ArtistService.sweep_orphans emits artist.deleted once per removed id. Splitting
uses that sweep rather than emitting a duplicate deletion. The activity recorder
subscribes to track, album, artist and playlist deletions to tombstone identities.
Search already treats artist deletion as lazy name invalidation.

### `album.*`

An album is an ordered membership like a playlist, so its family reads like one —
with the difference that `album.updated` carries the ORM object, as `artist.*`
does, because an album is a thing you open and edit rather than an id a grid
counts.

| Event | Payload | Emitted by |
|---|---|---|
| `album.created` | `Album` | `AlbumService.split()` (the new sibling) |
| `album.updated` | `Album` | `AlbumService.update()`, `AlbumService.set_primary()`, `AlbumService.add_tracks()`, `AlbumService.remove_tracks()`, `AlbumService.apply_unified_cover()`, and `AlbumService.split()` for the source |
| `album.deleted` | `album_id` | `AlbumService.sweep_orphans()`, once per id |
| `album.reordered` | `album_id` | `AlbumService.set_order()` |

**Subscribers:**

| Handler | Reacts to | What it does |
|---|---|---|
| `AlbumsViewModel._on_albums_changed()` | all four, plus `track.added`, `track.updated`, `track.deleted` | Full model reset. Albums are few enough for that to be cheap, and a track's artwork changing can make an album's covers agree or stop agreeing without any album row being touched |
| `AlbumTracksViewModel._on_album_updated()` | `updated` | Re-reads the name and the membership if the event names the open album |
| `AlbumTracksViewModel._on_reordered()` | `reordered` | Reloads the running order |
| `AlbumTracksViewModel._on_album_deleted()` | `deleted` | Empties itself if the open album is the one that went |
| `AlbumEditViewModel` | `updated`, `deleted` | Re-reads its album and keeps what is staged, or clears itself |
| `LibraryAlbum` | `updated`, `deleted` | Re-reads, or becomes empty for good |
| `TrackQuery`, `TrackRowCache.forget()` | `updated` (the query also `deleted`) | As for `artist.*` above |

Two deliberate absences. There is no `album.split` or `album.unified`: every
subscriber would ask the same question of them — *is this the album I am
showing?* — and answer by re-reading, which is the argument this page already
makes for `lyrics.updated` covering three outcomes at once. A split emits
`album.created` plus `album.updated`; a unify emits `track.updated` per rewritten
track plus `album.updated`.

And unlike `ArtistService.sweep_orphans()` above, the album sweep **does** emit
per id. It is the same gap, noticed while writing the second copy of the code and
closed there rather than reproduced — an album editor open on a swept row is a
state the artist side only avoids by luck.

### `playlist.*`

Every one of these carries ids, never objects.

| Event | Payload | Emitted by |
|---|---|---|
| `playlist.created` | `playlist_id` | `PlaylistService.create_playlist()` |
| `playlist.updated` | `playlist_id` | `PlaylistService.rename_playlist()` |
| `playlist.deleted` | `playlist_id` | `PlaylistService.delete_playlist()` |
| `playlist.track_added` | `playlist_id, track_id` | `PlaylistService.add_track()`, `PlaylistService.add_tracks()` (once per track) |
| `playlist.track_removed` | `playlist_id, track_id` | `PlaylistService.remove_track()`, `PlaylistService.remove_tracks()` (once per track) |
| `playlist.reordered` | `playlist_id` | `PlaylistService.set_order()` |
| `playlist.cover_changed` | `playlist_id` | `PlaylistArtwork._finished()`, after publishing both generated cover tiers |

**Subscribers:**

| Handler | Reacts to | What it does |
|---|---|---|
| `PlaylistsViewModel._on_playlists_changed()` | the six mutation events, plus `track.deleted`, `track.updated` | Full model reset on the Qt thread; derived counts and covers stay current |
| `PlaylistsViewModel._on_cover_changed()` | `cover_changed` | Updates only the affected cover role with `dataChanged`, preserving delegates and selection |
| `PlaylistTracksViewModel._on_cover_changed()` | `cover_changed` | Refreshes the open playlist's header without rebuilding track rows |
| `PlaylistTracksViewModel._on_membership_changed()` | `track_added`, `track_removed` | Reloads the id vector if the event names the open playlist |
| `PlaylistTracksViewModel._on_reordered()` | `reordered` | Reloads the order |
| `PlaylistTracksViewModel._on_playlist_renamed()` | `updated` | Re-reads the name for the header |
| `PlaylistTracksViewModel._on_playlist_deleted()` | `deleted` | Empties itself if the open playlist is the one that went |

`reordered` exists separately from `updated` for a reason the grid cares about: a
playlist's artwork follows its leading tracks, so rearranging one changes how
it looks in the grid without its membership moving at all. Under four tracks the
first track supplies the cover; four or more use the first four in reading order.

### `backing_track.*`

| Event | Payload | Emitted by |
|---|---|---|
| `backing_track.added` | `track_id` | `BackingTrackService.mark_available()` |
| `backing_track.removed` | `track_id` | `BackingTrackService.mark_removed()` |

Both are emitted only on an actual transition — `mark_available()` on a track
already in the set returns without emitting.

**Subscriber:** `PlayerViewModel._on_backing_availability_changed()`, for both.
An instrumental appearing for the playing track has to light the toggle up
without the user touching anything; that is the whole payoff of generating one
while it plays.

Reached from three places: the separation worker finishing, the track editor
importing an instrumental file, and `TrackService.delete_track()`, which calls
`mark_removed()` because a deleted track takes its instrumental with it.

### `lyrics.*`

| Event | Payload | Emitted by |
|---|---|---|
| `lyrics.updated` | `int` — the track id | `LyricsService.save()`, `LyricsService.save_many()` (once per track), `LyricsService.delete()` |

One name for stored, replaced and removed alike, because every subscriber asks
the same question of it — *are these the lyrics I am showing?* — and answers it
by re-reading. A `lyrics.deleted` would carry no information the reload does not
already discover.

`save_many()` emits per track rather than one event carrying a list. The walk
that uses it writes two hundred rows at a time, and a batch payload would make
every subscriber unpack a list to find out it was not in it.

**Subscriber:** `LyricsViewModel._on_lyrics_updated()`, which reloads only when
the id is the track it is showing. That is what makes the mic button work with
no wiring of its own: the fetch writes through the service, the event comes
back, `has_lyrics` flips, and the view swaps Up Next for the words.

Reached from four places: a fetched track stashing what its lyric lookup found,
the track editor applying a refresh from a plugin, the mic button, and the one-off walk
that copies the embedded `LYRICS` tags into the table.

The event is emitted **after** both writes — the row and the file tag — so a
subscriber that reacts by re-reading always sees the finished state.

### `plugins.*`

| Event | Payload | Emitted by |
|---|---|---|
| `plugins.changed` | none | `PluginHost.plugins_changed`, forwarded by `app/bootstrap.py` — after discovery, install, uninstall, enabling, disabling, consent, and a plugin being disabled for crashing |

The one event that is not about the library. Nothing in the database changed;
what changed is which external-id kinds an enabled plugin *declares*, and so
which ids a GUI is shown. Ids are always read and always kept — turning a
plugin off hides its ids and turning it back on brings them back — so the
subscribers re-derive what they paint rather than re-reading anything.

**Subscribers:** `TrackQuery` (bounced onto its own signal, then
`refresh_identity_roles()`), and `ArtistsViewModel._on_plugins_changed()` and
`AlbumsViewModel._on_plugins_changed()`, which repaint their `externalIds` and
`isIdentified` roles. `SidebarViewModel` re-announces its info so
`externalLinks` is rebuilt. View models that hold the host itself —
`pluginsVM`, `dependenciesVM`, the `ProviderRegistry` — connect to the Qt
signal directly and do not need the bus.

---

## The thread a handler runs on

`emit()` calls handlers directly, so a handler runs on the thread that emitted.
For `track.added` from an import stash, that is a worker thread — and touching a
`QAbstractListModel` from there is undefined behaviour.

`TrackQuery` is the reference implementation of the fix:

```python
# Library changes arrive on whatever thread did the work, so they are
# bounced through a signal to land back on the UI thread before touching
# the model.
_libraryChanged = Signal(str, int)

def _on_track_added(self, track) -> None:
    self._libraryChanged.emit("added", getattr(track, "id", 0) or 0)
```

The handler does nothing but re-emit a Qt signal. Because the `TrackQuery` lives
on the main thread, that connection is queued and `_on_library_changed()` runs
there.

**If you add a bus subscriber that touches a Qt model, do the same.** Note also
that the handler above reads only the `id` off the ORM object — a `Track`
travelling between threads through the shared session is not something to walk
lazily on the far side.

---

## Invalidation: what a change costs

The shared `TrackRowCache` is keyed by **track id, not row index**, which is what
makes the invalidation rules cheap. Re-sorting or re-filtering swaps a query's id
vector and repaints straight out of the cache with no new reads.

```mermaid
flowchart TB
  svc["TrackService<br/><i>the write</i>"]
  bus["EventBus"]
  tq["TrackQuery<br/><i>id vector</i>"]
  cache[("TrackRowCache<br/><i>shared, id-keyed LRU</i>")]
  view["ListView<br/><i>repaint</i>"]

  svc -.emits.-> bus
  bus -.-> tq
  tq -->|"updated → invalidate_track(id)"| cache
  tq -->|"added / deleted → invalidate(id)<br/>then re-run the id query"| cache
  tq --> view
```

| Change | Id vector | Row cache | Cost |
|---|---|---|---|
| A track's metadata changed | unchanged — membership and order are the same | that one id dropped | One `dataChanged` over the rows showing it; the fields are re-read next paint |
| A track added or deleted | **stale** | that one id dropped | One id query per live `TrackQuery`, coalesced onto a zero-timer |
| A re-sort or re-filter | replaced | **untouched** | One id query. No row reads at all — this is the whole point of the id-keyed cache |
| A queue reorder | shifted | untouched | Surgical `beginMoveRows`, no reset, and the recorded viewport stays true |

The `updated` versus `added`/`deleted` distinction is made in
`TrackQuery._on_library_changed()` and is worth preserving in anything similar:
treating an update as a membership change costs a query per edit, on every open
list, for nothing. The exception is a query filtered by `artistId` or `albumId`.
An edit can move a track out of those, and they name one collection, so the query
is small.

A query re-run because the library changed resets the model only if the ids came
out different. A reset sends every view of the list back to its top, and most
changes are about tracks the list does not hold.

### Total duration

`TrackListModel` caches the summed duration of its id vector and invalidates it
whenever the vector changes — even if the count does not, because a queue edit can
swap one track for another and the total still changes. Read through
`_invalidate_total_duration()`.

Moving rows is the exception. `_move_vectors()` keeps the total, because the
tracks are the same ones. A drag is one move per row, so adding it up each time
froze the window for a second when 200 songs were dragged in a queue of 10,000.

Durations are deliberately **not** stored in the row cache. `TrackRowCache.durations()`
goes straight to the repository, because list totals read every id in a list at
once and filling the LRU with a whole library's rows to add up one column would
evict everything the user can actually see.

### The cover cache is invalidated differently

`covers.db` is content-addressed, so nothing invalidates a hash — a hash's
content cannot change. What happens instead is **retirement**: when a hash stops
being referenced, its rows are swept. That decision is not local, because
portraits, album covers and playlist covers share the store, so
`_referenced_cover_hashes()` in `app/services/track_service.py` unions the durable
artwork owners before deletion. The store also preserves hashes referenced by its
`playlist_covers` table. See [Artwork](../03-components/artwork.md).

---

## Adding an event

1. Emit it from the **service** that owns the write, immediately after the commit
   — never from a view model, and never from a repository. Services are the only
   layer that emits.
2. Name it `noun.verb_in_past_tense`, lowercase, matching the existing families.
   `scripts/check-docs` recognises event names by that shape.
3. Carry an **id** unless a subscriber genuinely needs the object and the emit is
   guaranteed to be on the main thread. Ids cannot go stale across a thread
   boundary and cannot be walked lazily into a detached-instance error.
4. Add a row to the catalogue above. The checker fails until you do.
5. If a subscriber touches a Qt model, bounce through a signal.

## Removing or renaming one

Grep for the literal string. There is no symbol to rename and no compiler to
catch a missed site, which is the cost of the bus being twenty-six lines. Check
the composed subscription lists specifically — `PlaylistsViewModel` and
`ArtistsViewModel` each subscribe one handler to a tuple of names, so a rename
that misses one of those is a subscription that silently stops firing.

---

## Where to change what

| I want to… | Do this |
|---|---|
| Make a new kind of list stay current | Subscribe to the `track.*` family and copy `TrackQuery`'s add/update/delete split — the update path must not re-query |
| React to a track being deleted anywhere | Subscribe `track.deleted`; there is exactly one emitter |
| Know when an artist row disappears | Subscribe to `artist.deleted`, including orphan sweeps |
| Make the bus typed | The whole surface is `subscribe`/`unsubscribe`/`emit` in `app/events/event_bus.py`, and the complete set of names is on this page. It is a small change and this catalogue is the specification for it |
| Stop a short-lived subscriber leaking | Subscribe through `Subscriptions(bus, self)`, as `TrackQuery` does |

---

## Tests

| File | What it pins |
|---|---|
| `tests/test_track_query.py` | That an update repaints without re-querying, and an add or delete re-queries |
| `tests/test_row_cache.py` | Tier filling, invalidation, and the miss/NULL distinction |
| `tests/test_playlist_ordering.py` | `playlist.reordered` and the order round-trip |
| `tests/test_artists.py`, `tests/test_artist_edit.py` | Artist events, including that a kept source is not announced as deleted |
| `tests/test_queue_removal.py`, `tests/test_import_remove.py` | Deletion propagating into the queue and the import list |
| `tests/test_lyrics_store.py`, `tests/test_lyrics_fetch.py` | `lyrics.updated` — one event per track, and that a fetch for another track leaves the showing one alone |


Activity journaling subscribes once to playlist.created, playlist.deleted,
playlist.track_added and playlist.track_removed. Deletion records the journal
reference before tombstoning. No queue mutation events are persisted. Committed
journal notifications refresh diagnostics; committed playback failures and
successful later plays invalidate Home. Rollbacks publish no success notification.
