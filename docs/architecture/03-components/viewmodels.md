# ViewModels — `app/viewmodels/`

Read this if you are adding, changing, or trying to find a view model. This
layer is everything Nocturne can call, so a change here usually comes with a
change under `gui/`.

**Prerequisites:** [Components](README.md) ·
[Dependency injection](../cross-cutting/dependency-injection.md).

The QML-facing surface — every property, slot, signal and role — is
`docs/VIEWMODELS.md`. This document is what happens after the call lands, and the
shapes those objects come in.

---

## Responsibility

Present backend state to QML, and turn QML calls into backend work. Nothing else:
a view model holds no business rules that would still make sense in a CLI (those
live in services or in `app/settings/`) and no SQL (that lives in repositories).

---

## What QML sees

`CONTEXT_PROPERTIES` in `app/main.py` maps the names QML uses to registry names:

| QML name | Class | Shape |
|---|---|---|
| `homeVM` | `HomeViewModel` | State object |
| `statsVM` | `StatsViewModel` | State object |
| `feedbackVM` | `FeedbackViewModel` | State object |
| `activityVM` | `ActivityViewModel` | State object |
| `playerVM` | `PlayerViewModel` | State object |
| `artworkPaletteVM` | `ArtworkPaletteViewModel` | State object |
| `loudnessVM` | `LoudnessViewModel` | State object |
| `levelingVM` | `VolumeLevelingViewModel` | State object |
| `queueVM` | `QueueViewModel` | Track list |
| `historyVM` | `HistoryViewModel` | Track list |
| `searchVM` | `SearchViewModel` | Track list |
| `sourceVM` | `TrackSourceViewModel` | Track list |
| `playlistTracksVM` | `PlaylistTracksViewModel` | Track list |
| `albumTracksVM` | `AlbumTracksViewModel` | Track list |
| `playlistsVM` | `PlaylistsViewModel` | Bespoke list |
| `artistsVM` | `ArtistsViewModel` | Bespoke list |
| `albumsVM` | `AlbumsViewModel` | Bespoke list |
| `importVM` | `ImportViewModel` | Bespoke list + state machine |
| `backingVM` | `BackingTrackViewModel` | Bespoke list + job runner |
| `editVM` | `TrackEditViewModel` | Editor |
| `artistVM` | `ArtistEditViewModel` | Open page |
| `artistEditVM` | `ArtistEditViewModel` | Editor |
| `albumVM` | `AlbumEditViewModel` | Open page |
| `albumEditVM` | `AlbumEditViewModel` | Editor |
| `playlistEditVM` | `PlaylistEditViewModel` | Editor |
| `sidebarVM` | `SidebarViewModel` | State object |
| `pinsVM` | `PinsViewModel` | State object |
| `lyricVM` | `LyricsViewModel` | State object |
| `lyricTimingVM` | `LyricsTimingViewModel` | State object, with a draft |
| `libraryVM` | `LibraryViewModel` | State object |
| `settingsVM` | `SettingsViewModel` | Store façade |
| `pluginsVM` | `PluginsViewModel` | State object, over the plugin host |
| `exportVM` | `ExportViewModel` | Job runner |
| `backupVM` | `BackupViewModel` | Job runner |
| `dependenciesVM` | `DependenciesViewModel` | State object |
| `updatesVM` | `UpdatesViewModel` | Job runner |

These names are internal. Renaming one means changing it here, in the QML that
uses it and in the documents, in one commit. There is no version to bump and
nobody outside the repository to warn.

`scripts/check-docs` fails if a name appears in `CONTEXT_PROPERTIES` and nowhere
under `docs/architecture/03-components/`, or nowhere in `docs/VIEWMODELS.md`,
which is what stops a view model being added without documentation.

---

## Five shapes

Almost every view model here is one of five things. Knowing which one you are
writing decides most of the rest.

```mermaid
flowchart TB
  subgraph tl["Track lists — subclass TrackListModel"]
    a["queueVM · historyVM · searchVM · sourceVM · playlistTracksVM · albumTracksVM"]
  end
  subgraph bl["Bespoke lists — QAbstractListModel of something else"]
    b["playlistsVM · artistsVM · albumsVM · importVM · backingVM"]
  end
  subgraph ed["Editors — one entity, staged"]
    c["editVM · artistEditVM · albumEditVM · playlistEditVM<br/>artistVM · albumVM, the open pages"]
  end
  subgraph jr["Job runners — worker + progress + cancel"]
    d["exportVM · backupVM · backingVM · updatesVM"]
  end
  subgraph so["State objects — properties over a service"]
    e["homeVM · statsVM · feedbackVM · activityVM · playerVM · artworkPaletteVM · loudnessVM · levelingVM · sidebarVM · pinsVM<br/>lyricVM · lyricTimingVM · libraryVM · dependenciesVM · pluginsVM"]
  end
  subgraph sf["Store façades"]
    f["settingsVM"]
  end
```

### Track lists

Subclass `TrackListModel` and get demand-driven loading, the shared row cache,
selection, `count` and `totalDuration` for free. They exist as named objects —
rather than as a `TrackQuery` QML declares — when the **backend owns the
list**: the queue and history are playback state, a search result is the outcome
of a call, an open playlist is a selection the backend made.

`QueueViewModel` states the distinction:

> The queue is one of the two lists the backend genuinely owns: it is playback
> state, not a screen. So unlike a library query, which a GUI declares for
> itself, this stays a named object.

What it is *not* any more is a bespoke model. It mirrors `QueueManager`'s
ordering into an id vector and lets the shared cache resolve the fields, so a
queue row costs the same as a search row and a track sitting in both is read
once.

`SearchViewModel` and `TrackSourceViewModel` are the instructive pair, because
between them they serve **rows that are not library tracks through the same
base class**. `SearchViewModel` searches the library: its tracks read through
the cache, while its artist, album and playlist rows are served from the
model's own data through `local_value()` and `row_value()`, because none is a
`tracks` row. Under the default `kind`, `all`, the list is tracks only and the
names ride beside it in `topMatches`; a page asks for rows of another kind by
setting `kind`, so it never receives a row it did not ask for. What a search
*means* is [search](search.md).

`TrackSourceViewModel` (`sourceVM`) is the same mechanism taken all the way: a
plugin source's rows are not in the library at all, so *every* field comes from
the row the plugin returned — even for a row the library holds, which still
shows what the source said. It keeps one state per source, the request token,
the answer cache and the one-at-a-time download slot; how a source is asked is
read off the plugin's manifest. See [plugins](plugins.md#track-sources).

They are separate on purpose. One answers from the library in milliseconds on
the UI thread and honours filters; the other answers in a plugin's own order,
seconds later, and honours none. A single model holding both had a page mode to
be left in, and once let a source method shadow the base class — which is the
trap to know about: a subclass of `TrackListModel` must not define a method or
attribute named like one of the base class's internals. A `_request()` for
source requests once replaced the row cache's own `_request()`, and every
library row stayed blank — with nothing raised, because the base only ever
calls it. `_cache` is the other name to stay away from.

### Bespoke lists

A `QAbstractListModel` of something that is not a track.

`ArtistsViewModel` and `PlaylistsViewModel` are both **reset-on-change** models
with no paging, and both say why:

> Artists are bounded by the size of the library rather than by anything a user
> types, so this is a plain reset-on-change model with no paging: one query fills
> it, and a mutation refills it. A track list has to answer for fifty thousand
> rows and does so by fetching only what is painted; an artist list answers for a
> few thousand at most, where the machinery would cost more than it saved.

`ImportViewModel` and `BackingTrackViewModel` are lists of **rows that are not
library entities at all** — import candidates and separation jobs — carrying
per-row state no track list has a place for. `ImportViewModel` reuses the shared
track-list roles anyway, so its rows render through the same delegate as web
search results.

### Editors

One entity, held open while the user changes it. They all work the same way and it
is worth copying exactly:

> `load()` takes a baseline snapshot and a working copy; every field property
> reads and writes the working copy, and `save()` sends only the keys that
> actually differ.

That is what makes `isDirty` cheap and exact, lets `revert()` be one assignment,
and keeps the update from rewriting — and retagging — fields the user never
touched. A save that is refused leaves the staged text intact for the user to
correct.

**Single-entity by design, not by omission.** `TrackEditViewModel`:

> the tab is where the per-track tools live, and things like "detect this track's
> key" or "pitch this track down two semitones" have no batch meaning.

And the same reasoning splits artists into two objects rather than one:

> a list is browsed, an entity is edited, and an editor holding a selection would
> have to answer what "the name" means for forty rows at once.

All of them subscribe to a deletion event and clear themselves if the entity they
hold goes away.

**A page and its editor are two objects.** `artistVM` and `albumVM` are the open
artist page and the open album page. `artistEditVM` and `albumEditVM` are the same
classes, held by the editor. So a page keeps its artist while another artist is
edited, and typing a new name does not change the page underneath before it is
saved. Only the editor's object ever has unsaved changes, so there are never two
unsaved versions of one record. The page hears about a save through the event bus,
as every list does.

Both album objects can start work on a release or its files, and both share one set
of the albums being worked on. The second one to ask is refused.

For any number of pages at once, `app/viewmodels/library_types.py` has read-only
counterparts that QML can create: `LibraryArtist`, `LibraryAlbum`, `AlbumTracks`
and `PlaylistTracks`. They leave editing out on purpose.

The record can still change underneath an editor. Then the editor re-reads
it as the new baseline and keeps the staged fields. A network fetch remembers
which record it was started for and writes there, whatever is open when it ends.

Which panel the editor is in, going from one record to the next and asking about
unsaved edits are the interface's: see `gui/components/shell/Editing.qml` and
[decision 0024](../decisions/0024-editing-happens-over-the-page.md). An editor's model has
to offer it `load()`, `revert()`, `save()`, `storedName`, `isDirty`, `canSave` and
`isSaving`, and an id that is not positive once the record is gone.

### Job runners

A worker on a `QThread`, progress signals, a cancel slot, and a `shutdown()`
called from `persist_app_state()`. `ExportViewModel` is the smallest complete
example; `BackupViewModel` adds a **phase** rather than a bare `isRunning`,
because it runs in two passes with the user in between:

```
idle → scanning → review → applying → done
             ↘ (error or cancel) ↩ idle
```

That pause at `review` is the safety property, not a nicety. Nothing is written
until somebody has read what would be written.

All three run **one at a time**, and in each case that is a decision with a
reason — see [Threading](../cross-cutting/threading.md#concurrency-policy-per-subsystem).

`ExportViewModel` also demonstrates the session rule:

> The view model does the database work itself, on the UI thread, before handing
> off. That is one already-eager-loaded query, and it means the worker never
> touches the session.

### State objects and store façades

Properties over a service, with signals to notify. `PlayerViewModel` is by far
the largest and is really the playback controller;
[play-a-track](../04-workflows/play-a-track.md) covers it properly.

`LibraryViewModel` is the counterpart to the `TrackQuery` QML type: the type lets
QML declare a list, this object tells it what it can put in one, and where the
vault is. **Deliberately
absent**: labels, colours, widths, icons, renderers, and any notion of a column.

`PluginsViewModel` is QML's whole view of plugins, and its shape is the
point: nothing on it can mark a plugin as agreed to except `acceptConsent()`,
which QML is expected to call only after showing the text that
`consent_required` handed it. That is the one thing it trusts the interface to do,
and it is unavoidable: the terms have to be displayed by whatever is drawing the
screen. Everything else it exposes is a slot a plugin fills — import sources,
row actions resolved to a URL or a string, whether anything can fetch or
identify — so QML can draw plugin features without naming a plugin. See
[plugins](plugins.md).

`SettingsViewModel` places every key it is handed inside Nocturne's own
subtree, through `SettingsStore.gui_set()` — structural containment rather than a
string prefix, which is what makes it unable to reach the `app` or `plugins`
scopes, where the plugin agreements live. It carries two pairs, one per document: `value` /
`setValue` for durable preferences and `sessionValue` / `setSessionValue` for
where the user was.

---

## Depends on

Services, `app/settings/` façades, `app/library/`, the subsystem packages, and
the event bus. Constructed exclusively in `create_service_registry()` with their
collaborators passed in — **no view model calls `registry.get_service()`.**

## Depended on by

Nocturne, over the context-property boundary. And `MprisService`, which is
a second front-end onto `PlayerViewModel` spoken over D-Bus.

---

## Threading

Every view model lives on the main thread. Three interactions with other threads:

**Owning a worker.** Use `own_worker()`. Release references only in the
`on_stopped` slot, never on `done`. This is the single most common source of
crashes in this codebase and
[Threading](../cross-cutting/threading.md) is the page about it.

**Subscribing to the event bus.** Handlers run on whatever thread emitted. If the
handler touches a model, bounce through a Qt signal first, as `TrackQuery` does.

**Shutting down.** Anything that spawns a process or writes outside the vault
needs a `shutdown()` called from `persist_app_state()`. Currently six:
`backingVM`, `exportVM`, `backupVM`, `albumVM`, `lyricVM`, `updatesVM`.

`updatesVM` is last on purpose, after the settings store has been flushed. On
Linux it is where a confirmed update actually happens — `replace_appimage()`
calls `os.execv`, which unwinds nothing, so anything not already on disk at that
line is gone.

---

## Invariants

| Invariant | Why |
|---|---|
| Renaming anything QML reads changes `gui/` in the same commit | QML looks names up while it runs, so a missed one is a blank field and not an error at startup |
| QML never uses role numbers | It reads roles by name through `roleNames()`, and the numbers move when a field is added |
| A view model does not reach the registry | It is dependency injection, not a service locator |
| Long work goes on a worker | A synchronous network call in a slot freezes the window |
| A worker never touches the shared session | Snapshot on the UI thread, or serialise the writers |
| An editor stages | Otherwise `isDirty` is a guess and a save rewrites untouched fields |
| Selection is keyed by `uid` | The same track can appear twice in a queue |
| Nothing here interprets Nocturne's settings | `settingsVM` stores strings and must never grow code that knows what they mean |

---

## Where to change what

### Add a view model

Full recipe: [Add a ViewModel](../../guides/add-a-viewmodel.md). In summary —
pick one of the five shapes above, construct it in `create_service_registry()`
after its dependencies, register it, add it to `CONTEXT_PROPERTIES`, document it
here and in `docs/VIEWMODELS.md`, and add a case to `tests/test_wiring.py`.

### Add a property or slot to an existing one

Add it to `docs/VIEWMODELS.md` in the same commit. That file is where somebody
working in QML looks to learn that it exists and what it means.

### Add a long-running action

New worker in the subsystem's `workers.py`, `own_worker()` in the view model,
progress on a signal, and a cancel slot that sets a flag the worker polls at a
boundary where abandoning costs nothing.

### Add a list of something new

Decide first whether it is a track list. If its rows are tracks, subclass
`TrackListModel` — you get demand-loading, the shared cache and selection. If
they are not, and there are few of them, a reset-on-change
`QAbstractListModel` is the established answer and `ArtistsViewModel` is the
model to copy.

### Remove or rename something QML uses

Search `gui/` for the name, change both sides together, and update
`docs/VIEWMODELS.md`. `tests/test_nocturne_loads.py` catches a name that is read
while the window loads. One that is read later, from a dialog or a menu, needs a
look by hand.

---

## Tests

| File | What it pins |
|---|---|
| `tests/test_wiring.py` | Every context property resolves to a registered service |
| `tests/test_worker_threads.py` | The ownership wiring every job runner uses |
| `tests/test_queue_playback.py`, `tests/test_queue_policy.py`, `tests/test_queue_removal.py`, `tests/test_queue_dismiss.py` | `queueVM`, `historyVM`, `playerVM` |
| `tests/test_search_modes.py` | `searchVM` across every row kind |
| `tests/test_track_sources.py`, `tests/test_web_search_rows.py`, `tests/test_web_status_cell.py` | `sourceVM`: the declared policy, tokens, cache, and rows served from their own data |
| the fourteen `tests/test_import_*.py` files | `importVM` |
| `tests/test_track_edit.py`, `tests/test_artist_edit.py`, `tests/test_playlist_edit.py` | The track, artist and playlist editors |
| `tests/test_artists_grid.py`, `tests/test_artist_chips.py` | `artistsVM` |
| `tests/test_export.py`, `tests/test_backup.py` | `exportVM`, `backupVM` |
| `tests/test_updates_view_model.py` | `updatesVM` — the phase machine, the 24 h gate, and the three refusals |
| `tests/test_settings_tabs.py` | `settingsVM` and the façades behind it |
| `tests/test_plugin_consent.py`, `tests/test_plugin_install.py` | `pluginsVM`'s backend, and that consent cannot be reached any other way |
| `tests/test_instrumental_import.py` | `backingVM` |
| `tests/test_playlist_ordering.py` | `playlistsVM`, `playlistTracksVM` |
| `tests/test_album_ordering.py`, `tests/test_albums.py` | `albumsVM`, `albumVM`, `albumTracksVM` |
