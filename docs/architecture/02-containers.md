# Level 2 — Containers

Read this if you want to know what the running application is actually made of,
and which parts of it are separate from which other parts.

**Prerequisites:** [Context](01-context.md).
**Next:** [Components](03-components/README.md), or a
[workflow](04-workflows/README.md).

---

## What "container" means here

C4's Level 2 assumes separately deployable units, and this is a single-process
desktop application. The level still earns its place, because the app has real
process and trust boundaries: a second Python interpreter it does not own,
plugins that each run in their own process, three data stores with different
durability guarantees, several child processes, and a D-Bus service that may not
exist at all.

So "container" here means: **a unit with its own lifecycle, its own failure
mode, and a boundary you have to cross deliberately.**

```mermaid
flowchart TB
  user(["The listener"])

  subgraph process["Backend process — Python 3.11 + Qt 6"]
    core["Backend<br/><i>view models, services, repositories,<br/>library core, queue, audio</i>"]
    qml["Nocturne<br/><i>QML files, shipped with the application</i>"]
    engine["QQmlApplicationEngine<br/><i>Qt Quick, one per run</i>"]
    media["Desktop media controls<br/><i>MPRIS or SMTC, optional</i>"]
  end

  subgraph vault["The vault — one portable folder"]
    audio[("mix/ and bt/<br/><i>Opus, named by track id</i>")]
    tracks[("tracks.db<br/><i>SQLite · durable · the library</i>")]
    covers[("covers.db<br/><i>SQLite · disposable cache</i>")]
    session[("session.json<br/><i>queue, history, window</i>")]
    settings[("settings.json<br/><i>every preference, and which plugins are on</i>")]
    vaultid[("vault.json<br/><i>this library's identity</i>")]
    models["models/<br/><i>user-supplied separation checkpoints</i>"]
  end

  config[("kord-config.json<br/><i>outside the vault — where the vault is</i>")]
  plugdir[("plugins/&lt;id&gt;/<br/><i>outside the vault — installed plugin code</i>")]

  subgraph children["Child processes"]
    ffmpeg(["ffmpeg / ffprobe<br/><i>per call</i>"])
    plugins(["Plugins<br/><i>one process each, JSON-RPC, started on demand</i>"])
    sidecar(["Separation sidecar<br/><i>the user's own interpreter</i>"])
  end

  shell(["Desktop shell"])
  audioserver(["PulseAudio / PipeWire"])
  backupdir[("Backup folder<br/><i>another drive</i>")]

  user --> engine
  engine <--> core
  engine -->|loads| qml

  core --> tracks
  core --> covers
  core --> session
  core --> audio
  core -.reads at startup.-> config
  core -.reads and writes.-> vaultid
  core -.lists.-> models

  core --> ffmpeg
  core <-->|"stdin / stdout"| plugins
  plugins -.run from.-> plugdir
  core -. "spawns, one at a time" .-> sidecar
  sidecar -.reads.-> models
  core --> audioserver
  media -.registers on.-> shell
  core <--> media
  core -. "scan, then apply" .-> backupdir
```

Everything below expands one box of that diagram.

---

## The backend process

**Responsibility.** Everything that is not drawing: the library, playback, the
queue, imports, artwork, search, backup, export, settings — and the plugin
host, which is the only part of it that ever reaches online.

**Technology.** Python 3.11 or later, PySide6 (Qt 6). A single
`QGuiApplication`, a single `QQmlApplicationEngine`, one SQLAlchemy `Session`
shared by every repository, and a handful of `QThread` workers that come and go.

**Lifecycle.** `app/main.py` is the entry point. It registers the QML types,
locates the vault, builds the service registry, gives the QML engine its image
providers and view models, loads the interface, starts desktop media controls,
and enters the Qt event loop. On the way out, `persist_app_state()` in
`app/bootstrap.py` writes what the backend owns.

**Internal shape.** A layer stack, plus subsystem packages that cut across it:

```mermaid
flowchart TB
  qml["gui/<br/><i>QML — Nocturne</i>"]
  vm["app/viewmodels/<br/><i>Qt objects — all that QML can call</i>"]
  lib["app/library/<br/><i>demand-driven track lists</i>"]
  svc["app/services/<br/><i>business logic, event emission</i>"]
  repo["app/repositories/<br/><i>SQLAlchemy queries</i>"]
  mdl["app/models/<br/><i>ORM entities — the schema</i>"]
  bus["app/events/<br/><i>EventBus — 26 lines, untyped</i>"]

  qml -->|"context properties<br/>and TrackQuery"| vm
  vm --> svc
  vm --> lib
  lib --> repo
  svc --> repo
  repo --> mdl
  svc -.emits.-> bus
  bus -.notifies.-> vm
  bus -.notifies.-> lib
```

The rule the stack obeys is that **calls go down and notifications come back
sideways**. A service never calls a view model; it emits on the bus, and whatever
cares has subscribed. That is what lets a track downloaded on a worker thread
appear in a playlist view nobody was looking at. See
[Events and invalidation](cross-cutting/events-and-invalidation.md).

Two things break the neat stack on purpose:

- **`app/library/` reaches its services through a module global.** `TrackQuery`
  is instantiated by QML, which cannot pass it a repository, so
  `set_library_context()` parks them in `app/library/context.py` during
  bootstrap. It is the only global in the library core and it is deliberate.
- **`BackupViewModel` depends on no service at all.** It works off the
  filesystem and takes its own consistent snapshot of the databases, so it
  neither needs nor may borrow the shared session.

---

## The interface ships with the application

```mermaid
flowchart LR
  subgraph app["The application's files — a checkout, or a release"]
    qml["gui/<br/><i>Nocturne, plain QML files</i>"]
    quiltrt["quilt-runtime/<br/><i>native Quilt modules</i>"]
  end

  main["app/main.py<br/><i>finds gui/ from its own location</i>"]
  engine["QQmlApplicationEngine"]
  cache[("Qt's cache folder<br/><i>compiled QML, made on first use</i>")]
  old["&lt;vault&gt;/.data/gui/<br/><i>left by 1.4.0 and older, never read</i>"]

  main -->|"loads gui/main.qml"| engine
  engine -->|reads| qml
  engine -->|imports| quiltrt
  engine -.saves.-> cache
  main ~~~ old
```

There is one interface, Nocturne, and it is part of the application. A checkout
and a release both load `gui/main.qml` from their own files. The vault, the
environment and the working directory have no say in it.

**It is the one part of startup that does not degrade.** A missing file or a
broken import means the installation is broken, and there is no second interface
to fall back to. Kroma logs the path and Qt's reason, and stops.

**Its preferences belong to the library.** They go through `settingsVM` into the
vault's `settings.json` and `session.json`, under `gui.nocturne`, so a vault
carried to another machine keeps its columns, theme and workspaces.

**Older versions kept interfaces in the vault.** Whatever they left in
`.data/gui/` stays there untouched. Nothing reads it, and new backups leave it
out.

Detail: [interface](03-components/interface.md). Why it is one interface and why
it is plain files:
[ADR 0017](decisions/0017-kroma-ships-one-interface.md). What the QML can call:
[VIEWMODELS.md](../VIEWMODELS.md).

---

## Two databases, deliberately

```mermaid
flowchart LR
  subgraph data["&lt;vault&gt;/.data/"]
    tracks[("tracks.db<br/><i>durable · the library</i>")]
    covers[("covers.db<br/><i>disposable · content-addressed</i>")]
  end

  tracks -->|"tracks.cover_hash<br/>artists.image_hash<br/>playlists.cover_hash"| covers
  opus[("mix/*.opus<br/><i>METADATA_BLOCK_PICTURE</i>")] -.rebuilds.-> covers
  plug(["a plugin"]) -.rebuilds portraits.-> covers
```

`tracks.db` is the library. Tracks, artists, genres, version types, playlists,
and the join tables between them. Losing it loses the library.

`covers.db` is a **content-addressed, disposable cache** of small AVIF
thumbnails, keyed by `(cover_hash, size)`. Deleting it costs nothing but a
rebuild, because album art's source of truth is the artwork embedded in each
Opus file.

Three consequences follow from one of them being throwaway, and they are why the
split is worth documenting rather than just noting:

- **Album art can always be rebuilt locally.** `ingest_opus()` reads it back out
  of the file.
- **An artist portrait cannot.** An artist is not a recording and has nothing on
  disk carrying its picture. What stands in is the artist's external id, which
  lives in the durable database and which the artist editor can re-fetch a
  portrait from through a plugin. So the cache is still rebuildable for
  portraits, but over the network and only with that plugin on — and a portrait
  set for an artist with *no* id is the one thing here that deleting `covers.db`
  genuinely loses.
- **Deciding a hash is dead means asking every table that names one.** Portraits,
  album covers and playlist covers share the store under one rule, so a hash can
  be live for one reason and dead for another. `_referenced_cover_hashes()` in
  `app/services/track_service.py` unions all three columns, and it is why
  `ArtistService` is constructed *after* `TrackService` and borrows it for the
  sweep: only the service that owns the store can judge a hash genuinely dead.

Both databases run `PRAGMA journal_mode=WAL`, which lets track lists read pages
while a download commits. That has a consequence for backup — copying a WAL
database as a file produces a snapshot missing every recent write, or a torn one
— handled by `app/backup/sqlite_copy.py`.

Detail: [data-access](03-components/data-access.md),
[artwork](03-components/artwork.md).

---

## The vault is the unit of portability

```
<vault>/                          audio, sharded by track id
    mix/<shard>/<ID>.opus         the recordings
    bt/<shard>/<ID>.opus          instrumentals, mirroring mix/ exactly
    .data/
        tracks.db                 the library
        covers.db                 the thumbnail cache
        loudness.db               how loud each song is, for the seek bar
        session.json              queue, history, window
        settings.json             preferences, the app's and Nocturne's
        vault.json                this library's identity and layout version
        gui/                      interfaces 1.4.0 and older installed; never read
        models/                   user-supplied separation checkpoints
        mpris-art/                PNG exports for mpris:artUrl
```

Audio is named **only by its track id** — `mix/0001-0100/002A.opus`. That is
convenient for a program and it has one large consequence: two unrelated vaults
have colliding filenames from top to bottom. Hence
`<vault>/.data/vault.json`, and hence a backup refusing a mismatched target
rather than warning about it. See
[ADR 0004](decisions/0004-vaults-carry-an-identity.md).

The layout helpers are in `app/utils/library_paths.py`; the vault's own identity
is in `app/backup/identity.py`; what a backup considers in scope is in
`app/backup/layout.py`.

### The one thing that cannot live inside the vault

Where the vault *is*. That goes in `kord-config.json`, in the per-user
application-data directory:

| Platform | Path |
|---|---|
| Windows | `%APPDATA%\kord\kord-config.json` |
| macOS | `~/Library/Application Support/kord/kord-config.json` |
| Linux | `~/.config/kord/kord-config.json` |

`kord_dir()` in `app/config/kord_config.py` derives that directory from
`QGuiApplication.applicationName()`, which is why `app/main.py` carries an
explicit warning against renaming `"kord"` to the display name. Renaming it moves
the config directory, orphans the stored vault path, and sends the user back
through vault setup with an apparently empty library. The human-readable name
belongs in the desktop entry and in `PULSE_PROP_OVERRIDE`, both of which are set
independently. See [ADR 0005](decisions/0005-applicationname-is-frozen.md).

If the recorded path is missing or the folder it names has gone, the app falls
back to `~/Music/venomvault` when that exists, and otherwise shows the
first-run setup window. That window is separate from Nocturne, because Nocturne
needs the backend, and the backend needs a vault. See
[first-run-vault-setup](04-workflows/first-run-vault-setup.md).

---

## The separation sidecar

A **real second interpreter**, configured by the user, running the vocal-removal
model in its own process.

```mermaid
flowchart LR
  vm["BackingTrackViewModel<br/><i>one job at a time</i>"]
  worker["SeparationWorker<br/><i>QThread</i>"]
  runner["SeparationRunner<br/><i>no Qt</i>"]
  child(["python separate.py<br/><i>the user's interpreter</i>"])
  ff(["ffmpeg"])
  bt[("bt/&lt;shard&gt;/&lt;ID&gt;.opus")]

  vm --> worker --> runner
  runner -->|"spawn, read stdout"| child
  runner --> ff
  runner --> bt
```

**Why a separate process at all.** PyTorch publishes no wheels for the Python
this app runs on, and even where it does, the right build depends on the user's
accelerator — a CUDA wheel, a ROCm wheel and a CPU wheel are three different
downloads of very different sizes. Pinning one would be wrong for most people. So
separation is delegated to an interpreter the user owns, the same arrangement
Kroma already has with ffmpeg. See
[ADR 0003](decisions/0003-separation-runs-in-a-sidecar.md).

**The protocol across the boundary** is one line-oriented vocabulary on stdout,
so the caller never has to parse a third party's log formatting:

```
KROMA_DEVICES cuda,cpu       the accelerators this environment can use
KROMA_BACKEND msst           the separation code found there, if any
KROMA_BACKEND_ERROR <text>   why there is none — not fatal to a probe
KROMA_STAGE <text>           human-readable phase, for the UI
KROMA_PROGRESS <0-100>       progress within the current file
KROMA_OUTPUT <path>          absolute path to the instrumental written
KROMA_ERROR <text>           fatal; the process exits non-zero after this
```

Everything else the child prints — and all of stderr, where the model libraries
log — is captured and logged, never parsed.
`app/separation/sidecar/separate.py` imports nothing from `app`, because it runs
under a different Python.

**The shutdown obligation.** `persist_app_state()` stops it *before* the window
dies. A separation still running after the window closed would hold the GPU with
nowhere to deliver its output. The same reasoning covers an export and a backup,
both of which write outside the vault, and a backup additionally holds a lock
file inside the backup that nothing else would clear.

Detail: [separation](03-components/separation.md). Trace:
[generate-an-instrumental](04-workflows/generate-an-instrumental.md).

---

## Plugins

```mermaid
flowchart LR
  workers["workers<br/><i>QThreads</i>"]
  registry["ProviderRegistry"]
  host["PluginHost<br/><i>records, consent, lifecycle</i>"]
  proc["PluginProcess<br/><i>reader, writer, stderr threads</i>"]
  child(["kroma-plugin-host &lt;dir&gt;<br/><i>or python -I -S host_entry.py</i>"])
  progs(["the programs it needs"])
  ids["external_ids.py<br/><i>every id write</i>"]
  db[("tracks.db")]

  workers --> registry --> host --> proc
  proc -->|"JSON-RPC, one message per line"| child
  child -.-> progs
  workers -->|"rows back"| ids --> db
```

**Responsibility.** Everything online: searching a catalogue, fetching audio,
identifying files and artists and albums, artwork and metadata, importing from a
link. Each plugin is its own process, started the first time something asks it
a question and stopped after five idle minutes.

**Why a separate process.** A plugin that crashes, hangs, leaks a thread, or
uses a library that prints to stdout would take the whole application with it
in-process. Across a pipe it takes only itself, and the next call restarts it.
It also means a release needs no interpreter for a plugin's dependencies: a
plugin vendors its pure-Python packages, and runs under an interpreter that sees
only the standard library, the SDK and its own folder. See
[ADR 0015](decisions/0015-online-features-are-out-of-process-plugins.md).

**The boundary is one-way for writes.** A plugin returns rows and files; it
never touches the database, the vault or a tag. Every id it returns is written by
the host, through `app/plugins/external_ids.py`, under rules no plugin can
bypass: never clear an id, never take another row's, fill a gap rather than
overwrite.

**Where it lives.** Plugin code is per machine — `plugins/<id>/` beside
`kord-config.json` — while which plugins are on, their settings and the user's
agreement to their terms live in the vault's `settings.json`, so a library moved
to another machine remembers them and says which are missing.

**The shutdown obligation.** `persist_app_state()` stops every plugin first,
before anything it might still be writing for can go. The updater does the same
before it replaces the application.

Detail: [plugins](03-components/plugins.md). Protocol:
[PLUGIN_API.md](../PLUGIN_API.md).

---

## Child processes

| Process | Spawned by | Lifetime | Notes |
|---|---|---|---|
| `ffmpeg` / `ffprobe` | `run_ffmpeg()` in `app/utils/proc.py` | one call | Every invocation goes through that one wrapper, which also passes the Windows flags that stop a console window flashing. Export runs it once per track, on demand, which is what made the flashing impossible to ignore |
| a plugin | `PluginProcess` in `app/plugins/process.py`, started by `PluginHost` | from first use until five idle minutes, a disable, or shutdown | See below. Its own children — the programs it needs — are in its process group and go with it |
| the separation sidecar | `SeparationRunner` | one job, minutes | See above |

---

## Desktop media controls

On Windows, `SmtcService` in `app/system/smtc.py` registers the main window
with System Media Transport Controls through PyWinRT. It forwards transport
commands and seeks to the player and publishes metadata, artwork and progress.

`MprisService` in `app/system/mpris.py` registers
`org.mpris.MediaPlayer2.kromaplayer` on the session bus. That registration is
what makes the hardware media keys reach the app — nothing delivers
`XF86AudioPlay` to an application directly; the shell grabs it and forwards the
intent to whichever MPRIS player is active. It is also what puts the track, its
artwork and a working scrubber into the system media widget and the lock screen,
and what lets `mpris-proxy` route Bluetooth headset buttons here.

It writes **no key handling and no playback logic**. Every method maps onto a
slot `PlayerViewModel` already has, and every property reads state the view model
already publishes to QML. It is a second front-end onto the same view model,
spoken over D-Bus instead of QML.

Both services remain inert until `app/main.py` starts the selected service.
Registration failures leave in-app playback available.

`mpris:artUrl` has to be a URL another process can open, and the cover store
holds AVIF blobs in SQLite, so `app/system/mpris_art.py` exports PNG files into
`.data/mpris-art/` — a cache of a cache, content-addressed like the store it
reads from, deletable at any time.

Detail: [system-integration](03-components/system-integration.md).

---

## Startup ordering

Several of these arrows are load-bearing. Each gets a sentence.

```mermaid
sequenceDiagram
    participant Main as app/main.py
    participant Vault as app/vault/
    participant Boot as app/bootstrap.py
    participant Lib as app/library/context.py
    participant Engine as QQmlApplicationEngine
    participant Media as Desktop media controls

    Note over Main: PULSE_PROP_OVERRIDE, before any Qt object exists
    Main->>Main: QGuiApplication, applicationName = "kord"
    Main->>Main: register the QML types
    Main->>Vault: ensure_vault_ready()
    Vault-->>Main: a vault path, or None → exit quietly
    Main->>Main: set_library_root(vault)
    Main->>Vault: open_problem(vault) — check, snapshot, migrate
    Vault-->>Main: "" , or a reason → back to the picker
    Main->>Main: ensure_vault_id(vault)
    Main->>Boot: create_service_registry()
    Boot->>Boot: databases, event bus, settings store, plugin host
    Boot->>Boot: repositories and services, in a specific order
    Boot->>Lib: set_library_context(...)
    Boot->>Boot: queue, restore queue and history
    Boot->>Boot: the view models
    Boot-->>Main: registry
    Main->>Main: point the settings singleton at its store
    Main->>Engine: create
    Main->>Engine: addImageProvider("cover"), ("localart"), ("plugin")
    Main->>Engine: setContextProperty for each of CONTEXT_PROPERTIES
    Main->>Engine: load gui/main.qml
    Engine-->>Main: a window, or nothing → log why and exit with 1
    Main->>Main: enable_for_root_objects(...)
    Main->>Media: start(root), catching MediaControlsUnavailable
    Main->>Main: app.exec()
```

Why each of the load-bearing ones is where it is:

- **`PULSE_PROP_OVERRIDE` before any `QGuiApplication`.** The PulseAudio client
  proplist is read once, when the connection is opened, and Qt Multimedia opens
  it lazily off the back of the application object. Setting it later has no
  effect, and the stream comes out labelled `python3` in the mixer. `_OVERRIDE`
  rather than `PULSE_PROP` because Qt Multimedia sets `application.name` itself
  from `applicationName()` — which is `"kord"` and must stay that way.
- **The QML types before the vault.** The setup window builds the first QML
  engine in the process, and a type registered after any engine has existed is
  not reliably picked up. See `_register_qml_types()`.
- **The vault before the backend.** The databases and the artwork cache live
  inside it, so nothing below can be built until it is known. If the user closes
  the setup window without choosing one, there is no library to open and the
  process exits with 0.
- **`open_problem()` before the registry.** It is the last moment the answer is
  still useful. A vault with a newer layout or a newer database than this build
  understands is refused and the picker reappears with the reason — the only
  place the app declines to open something it could have opened, and it earns it:
  the alternative is writing into a layout it does not know. Migrations run in
  the same call, after a snapshot of the database. `set_library_root()` comes
  first because a migration may reach the vault through the path helpers.
- **`ensure_vault_id()` eagerly, not when the first backup runs.** An id assigned
  now is inherited by every copy of the vault made afterwards, which is what lets
  a backup and its source recognise each other. Two copies both made before the
  id existed would each invent a different one and then refuse to sync.
- **`set_library_context()` inside the registry build, before the interface
  loads.** A `TrackQuery` resolves its repository, row cache and event bus
  through that module global at construction time, and the interface constructs
  them as it loads.
- **Image providers before the interface loads.** A QML `Image` with
  `source: "image://cover/<hash>"` resolves at component creation.
- **`enable_for_root_objects()` after the window exists.** Nocturne draws its
  own title bar, so it asks Qt for a frameless window, which on Windows costs it
  snapping, taskbar minimising and the rest. QML cannot reach the native handle
  to get those back, so the backend does it — see `app/gui/native_window.py`.
- **Desktop controls last.** SMTC needs the native window handle and MPRIS
  needs the window for `Raise()`. Both are available once QML has loaded.

The construction order *inside* `create_service_registry()` is a correctness
constraint of its own and is documented separately in
[Dependency injection](cross-cutting/dependency-injection.md).

---

## Shutdown

`app.aboutToQuit` stops the registered media controls before calling
`persist_app_state(registry)`.

`persist_app_state()` stops everything Kroma started before it writes what it
owns:

1. The plugin host's `shutdown()` — every plugin process. Their pending calls
   fail first, so a worker blocked on one wakes now and can finish before the
   objects it reports to are torn down; then `searchVM.shutdown()` asks a
   download in flight to stop.
2. `backing_track_view_model.shutdown()` — stop the sidecar. It is a child
   interpreter Kroma started, and closing the window must not leave it holding
   the GPU with nowhere to deliver.
3. `export_view_model.shutdown()` — it writes into a folder outside the vault.
4. `backup_view_model.shutdown()` — likewise, and it holds a lock file inside the
   backup that nothing else will clear.
5. An album unify and the lyric tag port, which write inside the vault.
6. Write the queue and history track ids, then `flush()` the settings store.
7. Last, the updater — on Linux a confirmed update happens here, and `execv`
   unwinds nothing, so everything above has to have been written first.

The backend persists what it *owns* rather than relying on the interface to call
in on the way out. The previous arrangement hung queue persistence off the
window-closing handler, so an interface that did not call it silently stopped
saving the queue. See [Persistence](cross-cutting/persistence.md).

---

## Where to go next

| | |
|---|---|
| The layers inside the backend, one at a time | [Components](03-components/README.md) |
| A user action followed end to end | [Workflows](04-workflows/README.md) |
| The construction order and why it is a constraint | [Dependency injection](cross-cutting/dependency-injection.md) |
| What every store holds and who owns it | [Persistence](cross-cutting/persistence.md) |
| Why any of this was chosen | [Decisions](decisions/README.md) |

## Listening store

`.data/activity.db` holds local listening history independently of tracks.db.
PlaybackTracker finalizes the open play and joins ActivityWriter for up to two
seconds after job shutdown and before settings flush or an updater exec.
