# Dependency injection

Read this if you are adding a service or a view model, or wondering why moving a
line in `app/bootstrap.py` broke something unrelated.

**Prerequisites:** [Containers](../02-containers.md).

---

## The mechanism

`ServiceRegistry` in `app/bootstrap.py` is a dictionary with three methods:

```python
registry.register(name, service)
registry.get_service(name)     # None if absent
registry.has_service(name)
```

No container framework, no decorators, no lazy resolution, no cycles. Everything
is constructed eagerly, once, in one function —
`create_service_registry()` — and handed its collaborators as constructor
arguments. `get_service()` is used for lookup only at the edges: `app/main.py`
pulling out the resolved GUI, the cover provider and the view models, and
`persist_app_state()` finding the three things that must be shut down.

That is the whole framework. What is worth documenting is not the mechanism but
the **order**.

---

## Construction order is a correctness constraint

Not a style choice. Five orderings in `create_service_registry()` are
load-bearing, and each of them was arrived at by something going wrong.

```mermaid
flowchart TB
  db[("DatabaseManager<br/><i>engine, schema, one Session</i>")]
  bus["EventBus"]
  covers[("CoverStore / CoverService / CoverImageProvider")]
  repos["Repositories<br/><i>TrackRepository, ArtistRepository,<br/>GenreRepository, PlaylistRepository</i>"]

  bts["BackingTrackService"]
  ts["TrackService"]
  pls["PlaylistService"]
  as["ArtistService"]

  host["PluginHost → ProviderRegistry<br/><i>after the settings store: it reads the plugins scope</i>"]
  imports["ImportService"]
  rowcache[("TrackRowCache")]
  ctx["set_library_context()"]
  audio["QtMultimediaBackend"]
  gui["GUI: install, then resolve"]
  store["SettingsStore + six typed façades"]
  queue["QueueManager<br/><i>then restore queue and history</i>"]
  vms["Twenty-one ViewModels"]

  db --> repos
  bus --> bts
  bts -->|"so a deleted track<br/>loses its instrumental"| ts
  covers --> ts
  repos --> ts
  ts -->|"borrowed for<br/>the cover sweep"| as
  repos --> pls
  ts --> imports
  repos --> rowcache
  rowcache --> ctx
  bus --> ctx
  gui --> store
  store -->|"playback policy<br/>lives in the store"| queue
  store -->|"which plugins are on,<br/>and agreed to"| host
  host --> vms
  ts -->|"resolve saved ids"| queue
  queue --> vms
  store --> vms
  as --> vms
  audio --> vms
  imports --> vms
```

### 1. `BackingTrackService` before `TrackService`

`TrackService` needs it to take a deleted track's instrumental down with it.
`delete_track()` calls `backing_service.mark_removed(track_id)` after removing
both audio files — the mix and its counterpart under `bt/`. Leaving the
instrumental behind would orphan it: its only name is the track id that no longer
exists.

The dependency is passed as an untyped keyword argument (`backing_service=`) to
avoid an import cycle, and it is optional — `TrackService` works without one, it
just leaves stale entries in an availability cache.

### 2. `ArtistService` after `TrackService`

Because it borrows it for the cover sweep. Artist portraits share the
content-addressed cover store with album art, so **only the service that owns
that store can decide a hash is genuinely dead**. `ArtistService._retire_hashes()`
routes through `TrackService.vacuum_covers()` rather than reaching into the store
itself:

> the store is shared with album art, so a portrait's hash may still be very much
> alive as some album's cover.

Reverse the order and `ArtistService` either gets no cover service — silently
leaking every replaced portrait — or grows its own opinion about liveness and
starts deleting other people's album covers.

### 3. Settings before the view models

The backend's own playback policy lives in the settings store. `PlaybackSettings`
supplies the initial volume, the audio output device, the listened threshold, the
history cap and the persisted-queue limit; `BackingTrackSettings` supplies the
instrumental gain. `PlayerViewModel` pushes all of those to the audio backend in
its constructor, so that the **first** track to play comes out at the saved
volume, through the chosen device, rather than at whatever the output defaults
to.

`SettingsStore` itself is constructed after the GUI is resolved, because a GUI's
keys are namespaced under its package name.

### 4. Queue and history restored before the view models

`QueueManager` is filled from the saved id lists *before* `QueueViewModel` and
`HistoryViewModel` exist, so they see populated lists on first render rather than
an empty list that fills in a frame later.

**History included**, and that is the part worth stating: history doubles as the
back-stack. `previous()` pulls `history[0]` back into the queue, so without a
restored history the Previous button would be dead after every restart.

Restoring is cheap because a queue entry is just an id — the row cache fills in
the rest when something paints it — so a five-hundred-track queue costs one
query:

```python
existing = {t.id for t in track_service.get_tracks_by_ids(ids)}
return [{"id": tid} for tid in ids if tid in existing]
```

Ids that no longer resolve are dropped silently, which is how a queue survives
tracks being deleted between sessions.

### 5. The library context before `qmlRegisterType`

`set_library_context()` is called inside `create_service_registry()`;
`_register_qml_types()` is called by `app/main.py` afterwards, with a comment
saying why:

> Types a GUI can declare for itself. Registered after the registry is built so
> the library context they resolve through is already installed.

It also has a deadline on the other side: **before the `QQmlApplicationEngine`
is created.** An engine that exists when a type or singleton is registered does
not reliably see it, and the failure points somewhere else entirely — Nocturne's
`Theme` imports `Kroma.Settings` and dies with *Cannot assign object of type
"QtObject" to property of type "QObject\*"*, so the window never opens and the
log blames a line that has not changed. Image providers are the opposite: they
are added to an engine, so they come after it.

A `TrackQuery` is instantiated **by QML**, so it cannot be handed a repository.
It reaches `library_context()` in its constructor, and QML can construct one the
moment the type is registered. `library_context()` raises rather than returning
`None` when nothing is installed, because a wiring bug should fail loudly rather
than produce a silently empty list.

This module global is the only one in the library core. The alternative is
threading a service object through every GUI's QML tree, which would put backend
plumbing back into the thing the design is trying to keep free of it.

---

## The things that depend on nothing

Three registrations deliberately take no collaborators, and each absence means
something.

**`BackupViewModel`** takes only `BackupSettings` and the application version. It
works off the filesystem and takes its own consistent snapshot of the databases
via `snapshot_database()`, so it neither needs nor **may** borrow the shared
session — a backup runs on a worker thread for minutes at a time. The version is
read off `QCoreApplication.applicationVersion()` rather than imported from
`app.main`, which imports this module.

**`DependenciesViewModel`** takes only the plugin host, to ask which programs the
enabled plugins need. A release does not ship ffmpeg or any of those, so the
answer comes from the machine, not from the app.

**`ProviderRegistry`** takes only the plugin host. It holds no database access
and no Qt state beyond its `changed` signal, so it is safe to share with worker
threads — which is exactly what `SearchViewModel`, `ImportViewModel` and the
three editors all do. The host itself is built right after the settings store,
because which plugins are on and agreed to is stored there.

---

## Optional dependencies and what absence means

Several constructors accept `None`, and in each case the meaning is documented at
the call rather than left to the reader:

| Dependency | Absent means |
|---|---|
| `TrackService(cover_store=None)` | No cover retirement. Everything else works |
| `TrackService(backing_service=None)` | A deleted track's instrumental is not dropped from the availability cache |
| `finalize_and_stash(cover_service=None)` | The track is stashed without artwork. The download still succeeds |
| `enrich_artist_refs(registry=None)` | Artists arrive identified but faceless. A no-op, never an error |
| a view model's `registry=None` | No plugin capabilities at all: nothing online offered, every id field hidden — the plain install, reached without a host |
| `media_controls` | `SmtcService` on Windows and `MprisService` elsewhere. Both wait for the main window before registration |

Consent is the counter-example and is deliberately **not** optional anywhere:
`AudioSource.get()` asks the host before every fetch, whatever the caller
already checked, so no call site can be written that forgets to — see
[plugins](../03-components/plugins.md).

---

## Where to change what

### Adding a service

1. Construct it in `create_service_registry()`, **after everything it depends on
   and before everything that depends on it**. If either constraint is not
   obvious from the types, write the sentence saying why — every non-obvious
   ordering in that function already carries one.
2. `registry.register('snake_case_name', service)`.
3. If a view model needs it, pass it as a constructor argument. Do not have the
   view model call `get_service()`; the registry is not a service locator and
   nothing outside `app/main.py` and `persist_app_state()` treats it as one.
4. If it emits, give it the `event_bus` and add its events to
   [the catalogue](events-and-invalidation.md).
5. If it spawns a process or writes outside the vault, give it a `shutdown()` and
   call it from `persist_app_state()`.

### Adding a view model

See [Add a ViewModel](../../guides/add-a-viewmodel.md) for the full recipe. The
registry half is:

1. Construct it near the bottom of `create_service_registry()`, after the
   services and after the settings.
2. `registry.register('my_view_model', vm)`.
3. Add `"myVM": "my_view_model"` to `CONTEXT_PROPERTIES` in `app/main.py`.
4. Document it under `docs/architecture/03-components/` — `scripts/check-docs`
   fails until you do — and add it to `docs/GUI_API.md`.

Adding an entry to `CONTEXT_PROPERTIES` is a **compatible** change. Removing or
renaming one requires a `GUI_API_VERSION` bump in `app/gui/gui_paths.py`.

### Changing construction order

Read the five sections above first. If the line you are moving has a comment
above it, that comment is the reason it is where it is.

---

## Testing the wiring

`tests/test_wiring.py` builds the **actual** DI graph against a temporary vault
and drives the list models the way the GUI does:

> This is the test that catches a constructor signature drifting out of step with
> bootstrap — the kind of break that otherwise only shows up when the window
> fails to open.

No QML and no window. A `QCoreApplication` is enough for `QObject` and `QTimer`,
and the models expose `flush_now()` so a test never has to spin an event loop.

The library context is installed by a fixture rather than by bootstrap in most
tests:

```python
@pytest.fixture
def library(repo, cache, event_bus):
    """Install the library context, as bootstrap would."""
    set_library_context(LibraryContext(repository=repo, row_cache=cache, event_bus=event_bus))
    yield ...
    clear_library_context()
```

`clear_library_context()` exists for exactly that teardown. See
[Testing](testing.md).
