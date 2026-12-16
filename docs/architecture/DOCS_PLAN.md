# Plan: Kroma Player architecture documentation

The working plan for a C4-structured documentation set. Its goal, stated once so
every decision below can be checked against it:

> A new contributor reads the top two levels and understands the shape of the
> application. They then read **one** workflow document and can add a feature to
> that workflow — without having read the other ten.

That second sentence is the demanding one. It is what makes this a set of
vertical slices with explicit edit points, rather than a package-by-package tour.

**Status:** complete. All seven phases are built; see
[docs/README.md](../README.md) for the index and `scripts/check-docs` for the
verification. The cold read (Phase 6) is recorded in §10 below.

---

## 1. What already exists

| Document | Lines | Covers | C4 equivalent |
|---|---|---|---|
| `README.md` | 358 | Features, install, dependencies, vault layout, packaging, a 20-line architecture tree | Fragments of L1, plus a directory listing |
| `docs/GUI_API.md` | 2,095 | The ViewModel↔QML contract: every VM, role, signal and property | **L3 for one boundary**, written for GUI authors |
| `gui/nocturne/README.md` | 391 | Nocturne's layout, keyboard map, import states, selection model | Component-level, one container |

`GUI_API.md` is thorough and is **not** to be duplicated. It documents the
contract's surface — what a GUI may call. The new set documents what happens
after the call lands, and links out to `GUI_API.md` for the surface itself.

### The gap

`GUI_API.md` tells you `importVM.startImport()` exists. Nothing in the repository
tells you it fans out into `ImportService` → `media_probe` → `transcode` →
`tagging` → `stash` → `TrackService` → `EventBus` → row-cache invalidation, which
of those run on a `QThread`, or what the worker-ownership rule is that keeps that
from crashing. Everything behind the ViewModel line is currently undocumented
outside of source comments.

Some of those source comments are excellent — `app/bootstrap.py`,
`app/main.py` and `app/viewmodels/worker_threads.py` all explain *why* at
length. Much of this project is promotion: lifting reasoning that is currently
discoverable only by reading the right file to somewhere a newcomer will find it
before they need it.

### Known defect to fix in passing

`README.md` links to `docs/changelog_roadmap.md`, which does not exist. Only
`docs/GUI_API.md` and `docs/v1.0-changelog.md` are present.

---

## 2. How C4 maps onto this application

C4's Level 2 assumes separately deployable units. This is a single-process
desktop application, so the level is interpreted — honestly, and it still earns
its place, because the app has real process and trust boundaries:

- **L1 Context** — the app, its user, and seven external systems.
- **L2 Containers** — the genuinely separate runtime units: the Python/Qt backend
  process, the **on-disk swappable GUI package**, three data stores, the vault
  filesystem, the **separation sidecar** (a different interpreter, a real child
  process), the yt-dlp/ffmpeg/deno child processes, and the MPRIS D-Bus service.
- **L3 Components** — per container. The backend decomposes by layer stack plus
  subsystem package; the GUI container decomposes into `views/`, `components/`
  and the `Nocturne` QML module.
- **L4 Code** — **not** exhaustive class diagrams. Reinterpreted as **vertical
  workflow traces**: one document per user action, followed from QML click to
  disk and back. This is the level that serves the goal at the top of this file.

**Prose/diagram balance**, as specified: L1–L2 roughly 70% diagram, L3 balanced,
L4 roughly 80% prose with one sequence diagram as the spine.

---

## 3. Diagram convention

**Mermaid `flowchart` with `subgraph` boundaries, hand-styled to imitate C4
notation.** Not Mermaid's native `C4Context`/`C4Container` blocks — those remain
experimental upstream, offer little layout control, and have rendered
inconsistently on GitHub.

House style, to be applied uniformly:

```mermaid
flowchart TB
  subgraph vault["Vault (filesystem)"]
    tracks[("tracks.db<br/><i>SQLite · durable</i>")]
    covers[("covers.db<br/><i>SQLite · disposable cache</i>")]
    guipkg["gui/&lt;name&gt;/<br/><i>QML, loaded at startup</i>"]
  end
  backend["Backend process<br/><i>Python 3.11 + Qt 6</i>"]
  backend --> tracks
  backend --> covers
  backend -.resolves.-> guipkg
```

Rules:

- Every node carries a **name** and an *italic technology or role line*.
- Solid arrow = a call or a write. Dotted arrow = resolution, discovery or an
  optional/absent-tolerant link.
- `[( )]` for data stores, `[ ]` for processes and components, `([ ])` for
  external systems, `subgraph` for a boundary.
- Sequence diagrams mark thread lanes explicitly wherever more than one thread
  is involved — this is the single most common source of newcomer error.

---

## 4. File manifest

```
docs/
  README.md                          # index + "I want to…" reading paths
  CONVENTIONS.md                     # how these docs are written and maintained
  architecture/
    DOCS_PLAN.md                     # this file
    01-context.md                    # L1
    02-containers.md                 # L2
    03-components/
      README.md                      # backend layer map + index
      library-core.md
      viewmodels.md
      services.md
      data-access.md
      artwork.md
      import-and-download.md
      search.md
      separation.md
      backup-and-vault.md
      export.md
      settings-and-session.md
      system-integration.md
      gui-package.md
    04-workflows/
      README.md
      render-a-track-list.md
      play-a-track.md
      search-and-download.md
      import-local-files.md
      import-from-csv.md
      edit-track-metadata.md
      artist-identity.md
      generate-an-instrumental.md
      back-up-the-vault.md
      export-tracks.md
      swap-the-gui.md
      first-run-vault-setup.md
    cross-cutting/
      threading.md
      events-and-invalidation.md
      dependency-injection.md
      persistence.md
      degradation.md
      testing.md
    decisions/
      README.md
      NNNN-*.md
  guides/
    add-a-feature.md
    add-a-track-column.md
    add-a-settings-toggle.md
    add-a-viewmodel.md
    add-an-import-source.md
  GUI_API.md                         # existing, unchanged
  v1.0-changelog.md                  # existing, unchanged
```

Twelve workflow documents rather than the eleven originally scoped: the CSV and
web-playlist import paths diverge enough from local-file import to be worth
separating.

---

## 5. Content specification

### 5.1 L1 — `01-context.md`

One context diagram, then a table of every external dependency: what it is used
for, and **what the app does when it is absent**. That second column matters
because this application is deliberately built to run degraded.

External systems to cover:

| System | Via | Used for |
|---|---|---|
| YouTube Music | `ytmusicapi` | Web search, artist channel and portrait lookup |
| YouTube (audio) | `yt-dlp` + `deno` | Downloading audio; deno satisfies the player challenge |
| ffmpeg / ffprobe | subprocess | Probing, transcoding to Opus, MP3 export, instrumental encode |
| Lyric providers | `syncedlyrics` | Synced lyric fetch |
| Desktop shell | MPRIS over D-Bus | Media keys, system media widget, Bluetooth headset buttons |
| Audio server | PulseAudio / PipeWire | Playback, and the named audio stream |
| User filesystem | direct | The vault, and any backup target |
| GitHub | HTTPS at download time | A component yt-dlp fetches when it runs |

Then three or four top-level user-journey sequence diagrams, kept at the level of
"user ↔ app ↔ outside world" with no internals:

1. Find a song on the web and end up owning it locally
2. Open the app and hear something (session restore → queue → playback)
3. Move the library to another drive (backup, and opening a backup as a vault)
4. Replace the interface with a different one

### 5.2 L2 — `02-containers.md`

The container diagram, then a short section per container: responsibility,
technology, lifecycle, and who talks to it how. The content worth writing
carefully, none of which is recorded anywhere today:

**The GUI is not compiled in.** It is resolved from
`<vault>/.data/gui/<name>/` at startup by `app/gui/resolver.py`, seeded there by
`app/gui/installer.py`, validated by `app/gui/manifest.py`, and if a third-party
package fails to load, `app/main.py` falls back to the copy inside the bundle so
the user is never left with a dead window. `KROMA_GUI_DIR` and `KROMA_GUI` steer
it during development. This is the application's most unusual architectural
property and gets the clearest diagram in the set.

**Two databases, deliberately.** `tracks.db` is durable and is the library.
`covers.db` is a content-addressed, disposable cache holding album art and artist
portraits. Document why they are separate, and what follows from one of them
being throwaway — including why `ArtistService` is constructed after
`TrackService` and borrows it for the cover sweep, since only the service that
owns the store can judge a hash genuinely dead.

**The vault is the unit of portability**, and the one thing that cannot live
inside it is where it is. That goes in `kord-config.json`, in the per-user
application-data directory, whose location `app/config/kord_config.py` derives
from `applicationName()` — which is why `app/main.py` carries an explicit warning
against renaming `"kord"` to the display name. Renaming it orphans the stored
vault path and sends the user back through vault setup with an apparently empty
library.

**The separation sidecar is a real second interpreter**, configured by the user,
running the vocal-removal model in its own process. Document the process
boundary, the protocol across it, and the shutdown obligation:
`persist_app_state()` stops it before the window dies, because a separation still
running after the window closed would hold the GPU with nowhere to deliver.

**Startup ordering**, as a sequence diagram: vault located → vault id ensured →
service registry built → QML types registered → engine created → image providers
added → context properties set → GUI loaded → MPRIS started. Several arrows are
load-bearing and each gets a sentence.

### 5.3 L3 — `03-components/`

Each document opens with a component diagram, then goes to prose under a fixed
template:

> **Responsibility** · **What it owns** · **Public surface** · **Depends on** ·
> **Depended on by** · **Threading** · **Invariants** · **Where to change what** ·
> **Tests that cover it**

The two highest-value documents, both covering wholly undocumented ground:

**`library-core.md`** — `app/library/` is the cleverest and least obvious part of
the codebase:

- `TrackQuery` is registered as a QML-instantiable type under `Kroma.Library 1.0`,
  so **a GUI declares which track lists exist**, not the backend. This is what
  stops the backend deciding which views the application has.
- It resolves its services through a module-global `LibraryContext`, installed
  once in `bootstrap.py` via `set_library_context()`.
- One shared `TrackRowCache` serves every list, so a track visible in the queue,
  a search result and a playlist simultaneously is read once.
- `list_model.py` coalesces changes and exposes `flush_now()` (line 616)
  specifically so tests can drive the flush without an event loop — which is why
  the whole test suite runs headless.

Gets a data-flow diagram and a full page of prose.

**`data-access.md`** — schema, an ER diagram of the `Track`/`Artist`/`Genre`/
`Playlist` graph, repository responsibilities, and the **single shared SQLAlchemy
session**: who uses it, and who may not. `BackupViewModel` deliberately depends
on no service and takes its own consistent snapshot of the databases, so it
neither needs nor may borrow the shared session. Also: how schema changes are
handled in practice, which recent commits demonstrate (`track artist ordering
saved in schema`, with `tests/test_artist_migration.py` alongside).

Remaining L3 documents follow the same template at proportionate length.
`app/exporter/` (7 modules) gets its own document rather than being folded into a
workflow, since it has real internal structure — naming, formats, encode, tagging
and workers.

### 5.4 L4 — `04-workflows/`

The layer that carries the goal. One document per user action, fixed template:

1. **Trigger** — the QML file and handler that starts it
2. **Sequence diagram** — QML → VM → service → repository/worker → disk, with
   thread lanes marked
3. **Step-by-step prose** — for each hop: the file, the function, what it does,
   what it returns, what it emits
4. **Where state lands** — database rows, files on disk, settings keys, event-bus
   emissions
5. **Failure modes** — cancellation, missing external dependency, partial write;
   and what the user sees in each case
6. **Where to change what** — concrete edit points for the three most likely
   feature requests against this workflow
7. **Tests** — which of the 53 test files pin this behaviour

Section 6 is what makes a single document sufficient on its own, and it is the
section to write last for each file, once the trace is fully understood.

Notes on individual traces:

- **`render-a-track-list.md`** and **`play-a-track.md`** are written first. They
  are the hot paths every contributor meets, and everything else assumes them.
- **`import-local-files.md`** and **`search-and-download.md`** are the largest.
  `import_view_model.py` is 2,084 lines — the biggest module in the repository —
  and has a state machine of its own that warrants a Mermaid `stateDiagram`.
  `gui/nocturne/README.md` already documents the import states from the UI side;
  the trace links to it rather than restating it.
- **`artist-identity.md`** covers the newest subsystem — identification,
  enrichment, splitting a badly-credited artist, and the ordering now persisted
  in the schema.

### 5.5 Cross-cutting — written *before* L3 and L4

Every component and workflow document links here. Writing these first prevents
six divergent restatements of the threading rule.

**`threading.md`** — the single worker-thread ownership rule.
`app/viewmodels/worker_threads.py` already carries an outstanding ~60-line
docstring explaining the Qt race: `finished` is emitted *before* the thread
flushes its deferred deletes, so a view model dropping its last worker reference
in a slot queued off `finished` can delete the C++ object from the wrong thread
while the worker thread is a few instructions from deleting it itself. Two
threads, one object. The symptom was reported as "the import crashes when you
look away", because the main thread only wins that race when nothing is being
drawn. This document promotes that reasoning to a first-class page, adds a
diagram, and makes `own_worker()` (line 72) the mandated pattern for every long
job. **The most important single page in the set for preventing new-contributor
crashes.**

**`events-and-invalidation.md`** — `EventBus` is 26 lines and untyped
(`emit(event_type, *args, **kwargs)`), so the code cannot tell you what an event
carries. The document supplies what the code does not: a full catalogue of every
event name, its payload, its emitters and its subscribers. The name space is
tractable — a sweep of `app/` finds sixteen, in four families:

```
track.added        track.updated      track.deleted
artist.updated     artist.deleted
playlist.created   playlist.updated   playlist.deleted   playlist.reordered
playlist.track_added                  playlist.track_removed
backing_track.added                   backing_track.removed
```

plus a few emitted through composed names. Each gets payload, emitter,
subscribers, and the invalidation it triggers in the row cache. Constructing this
table is a research task in its own right and is budgeted accordingly.

**`dependency-injection.md`** — `create_service_registry()` in `app/bootstrap.py`
is 250 lines in which **construction order is a correctness constraint**, not a
style choice:

- `BackingTrackService` before `TrackService`, so deleting a track takes its
  instrumental with it
- `ArtistService` after `TrackService`, because portraits share the
  content-addressed cover store and only the owner of that store can decide a
  hash is dead
- Settings before the view models, because the backend's own playback policy
  lives in the settings store
- Queue and history restored before the view models are constructed, so they see
  populated lists on first render — history included, because it doubles as the
  back-stack and without it Previous is dead after every restart

A dependency graph, plus an explicit "if you add a service, here is where it goes
and why".

**`persistence.md`** — the four stores (`tracks.db`, `covers.db`,
`session.json`, `settings.json`, `kord-config.json`), the scoped `SettingsStore` that lets a
GUI persist arbitrary state the backend never interprets, and the division of
labour in `persist_app_state()`: the backend saves what it owns rather than
relying on the GUI to ask, because the previous arrangement hung queue
persistence off a GUI's window-closing handler and a GUI that did not call it
silently stopped saving.

**`degradation.md`** — a matrix of condition → what still works. No ffmpeg, no
deno, no D-Bus session bus, no separation interpreter, downloads switched off.
Downloading is a *permission* rather than a preference — off until the user
agrees to the terms — and that distinction belongs here.

**`testing.md`** — the headless convention and why it holds:
`QT_QPA_PLATFORM=offscreen` set before any Qt application exists, and
`KROMA_TESTING=1`, which turns "fall back to the configured vault" into a hard
error so an unset library root can never quietly resolve to the developer's real
music library. Plus the 1,200-track synthetic fixture in `tests/conftest.py`, and
a table of which test file to extend for which kind of change.

### 5.6 ADRs — `decisions/`

Short, one decision each, harvested from reasoning that currently exists only as
source comments and would otherwise be lost to a refactor:

1. The GUI is loaded from disk, not compiled in
2. Two databases: one durable library, one disposable cache
3. Separation runs in a sidecar interpreter
4. Vaults carry an identity, so a mismatched backup is refused rather than warned
   about — because every audio file is named only by its track id, two unrelated
   libraries have colliding filenames throughout, and a sync aimed at the wrong
   folder would overwrite song for song with nothing looking wrong
5. `applicationName` is frozen at `"kord"`
6. MPRIS deliberately does not advertise shuffle or repeat
7. PyInstaller prunes Qt by module family — and `PySide6-Essentials` is a trap,
   because QtMultimedia is in Addons and without it the Qt hook fails so quietly
   that the build still succeeds

---

## 6. Writing conventions

To be recorded in `docs/CONVENTIONS.md` and enforced by the checker in §7.

- **Never cite line numbers in prose.** Cite `path/to/file.py` and symbol names.
  Line numbers rot silently; paths and symbols rot loudly and are checkable.
  (This plan cites a few line numbers because it is a scoping document with a
  finite life, not part of the published set.)
- Every document opens with a one-sentence "read this if you are…" and a
  prerequisites line linking upward to its parent level.
- Every L3 and L4 document ends with **"Where to change what"**. This is the
  section that makes local understanding sufficient.
- Diagrams are inline Mermaid. No external tooling, no generated images, no
  build step.
- Prose matches the voice already in the codebase. The comments in
  `bootstrap.py`, `main.py` and `worker_threads.py` explain why rather than what,
  and the documentation should read as continuous with them rather than as a
  different register bolted on.
- Documents are linked, not nested-by-duplication. A fact lives in exactly one
  place and is linked from everywhere else that needs it.

---

## 7. Verification — `scripts/check-docs`

Documentation that drifts is worse than none, so the checker ships **with** the
docs, from Phase 0, not afterwards. It verifies:

1. Every `path/to/file` referenced in `docs/` exists on disk
2. Every symbol cited as `` `name()` `` resolves to a `def name` or `class name`
3. Every internal Markdown link resolves
4. Every ` ```mermaid ` block parses
5. Every ViewModel in `CONTEXT_PROPERTIES` (`app/main.py`) appears in the
   component documentation — this catches a new VM added without docs
6. Every event name emitted in `app/` appears in the event catalogue

Runnable locally and in CI. Cheap to build, and it is the thing that keeps this
set alive past its first month.

---

## 8. Phases

| Phase | Deliverable | Rationale |
|---|---|---|
| **0** | `docs/README.md` index, `CONVENTIONS.md`, `scripts/check-docs`, fix the `changelog_roadmap.md` link | Conventions before content; verification before volume |
| **1** | `01-context.md`, `02-containers.md` | The big-picture half of the goal. Two files, highest leverage in the set |
| **2** | The six `cross-cutting/` documents | Everything downstream links here; writing them first prevents divergent restatements |
| **3** | The thirteen `03-components/` documents | `library-core.md`, `data-access.md`, `import-and-download.md` first |
| **4** | The twelve `04-workflows/` documents | `render-a-track-list` and `play-a-track` first, then in order of how often each is likely to be extended |
| **5** | `guides/` recipes and the ADRs | Distillations of Phases 3–4, so they come last and stay short |
| **6** | Cold-read verification pass | See below |

Phases 1–2 alone are a coherent deliverable if a checkpoint is wanted before
committing to the full set.

### Phase 6: the cold read

The only test that matters. Pick two plausible features — one narrow (a new
track-list column), one cross-cutting (a new import source) — and implement them
following **only** the documentation, noting every point where source code had to
be consulted instead. Each such point is a defect in the docs, and gets fixed
before the set is called done.

---

## 9. Scope decisions on record

| Decision | Choice |
|---|---|
| Diagram syntax | Mermaid `flowchart` + `subgraph`, hand-styled as C4. Not native `C4Context`/`C4Container` |
| L4 coverage | All workflows in this pass — twelve, after splitting CSV import out of local-file import |
| Output format | Markdown in the repository only. No published site; diagrams render natively on GitHub |
| `GUI_API.md` | Unchanged. Linked to, never restated |

---

## 10. Phase 6: the cold read, as it went

Two features were implemented on paper following **only** the documentation, and
every point where the source had to be consulted instead was treated as a defect
and fixed.

### Narrow — add a new track-list column

Followed `docs/guides/add-a-track-column.md`. **One defect.**

| Finding | Fix |
|---|---|
| The guide claimed appending one `Field` was sufficient for a `SCALAR` column. Verified: `fetch_scalar_rows()` derives its column list from `SCALAR_FIELDS`, so it genuinely is. **Not a defect** | — |
| The guide did not say that the `type` string is not free-form. `LibraryViewModel.operatorsFor()` derives a field's operator vocabulary from it, so a novel type string silently offers the wrong comparisons in a GUI's filter builder | Added the constraint and the list of valid spellings |

### Cross-cutting — add a new import source

Followed `docs/guides/add-an-import-source.md`. **Three defects, all in the one
code example**, and all of the kind that would have produced a broken feature
rather than a compile error:

| Finding | Fix |
|---|---|
| The example called `_without_listed()` before `_start_search()`. `_start_search()` already calls it, and it returns a `(kept, skipped)` **tuple** — so the example double-filtered and passed a tuple where a list was expected | Pass the parsed list unfiltered; documented that `_start_search()` filters and reports for you |
| The example emitted `_busy_message()` after `_can_start()` returned `False`. `_can_start()` emits it itself | Removed, and documented that it complains for you |
| The example never called `_set_download_mode(True)`. `_on_search_finished()` stamps `is_download` from `_download_mode`, so rows from a download-shaped source would have classified as stash candidates with no audio behind them | Added, with the reason, plus `_reset_flow_state()` and the `_candidates` assignment that `analyzeCsv()` also does |

### Incidental findings

Fixed while verifying, not from the two features:

- `docs/architecture/03-components/README.md` claimed `LyricsService` is used at
  download time. It is **unused** — nothing imports it; the download and
  metadata-refresh paths call `syncedlyrics` directly through `_lookup_lyrics()`.
- Two test descriptions were vague enough to mislead
  (`tests/test_download_cap.py`, `tests/test_wiring.py`), and one understated
  what `tests/test_worker_threads.py` does — it runs the cycle many times over
  because a regression there *dies* rather than failing.
- `next()` also stops playback when the queue empties; the trace omitted it.

### What the checker caught that a reader would not have

Building `scripts/check-docs` first paid for itself immediately: six broken
anchors in the existing `docs/GUI_API.md`, one unbalanced Mermaid diagram, one
symbol that did not exist, and the `changelog_roadmap.md` link this plan already
knew about. All fixed.
