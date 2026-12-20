# Kroma Player documentation

**GUI migration.** Start with the [Quilt build guide](quilt/native.md) and [Nocturne workspace guide](quilt/shell/README.md). Older descriptions of the fixed shell and its geometry are obsolete and need revision during the GUI refactor.

Read this if you are about to work on the codebase and want to know where
anything is.

The set is organised in [C4](https://c4model.com/) levels, interpreted for a
single-process desktop application. Two things follow from that interpretation
and are worth knowing before you start:

- **Level 2 is not "microservices".** This app has real process and trust
  boundaries anyway — a swappable GUI package loaded from disk, plugins and a
  separation sidecar each running as their own process, three data stores,
  several child processes — and the container level is about those.
- **Level 4 is not class diagrams.** It is **vertical workflow traces**: one
  document per user action, followed from a QML click to disk and back. Those
  are the documents most contributors will actually read.

---

## I want to…

| …do this | …read this |
|---|---|
| Build and run it from source | [Build guide](building.md) |
| Understand what this application *is* | [Context](architecture/01-context.md) |
| See how the pieces fit and what talks to what | [Containers](architecture/02-containers.md) |
| Add a column to a track list | [Add a track column](guides/add-a-track-column.md) |
| Add a settings toggle | [Add a settings toggle](guides/add-a-settings-toggle.md) |
| Add a whole new feature | [Add a feature](guides/add-a-feature.md) |
| Add a new view model | [Add a ViewModel](guides/add-a-viewmodel.md) |
| Teach the importer a new source | [Add an import source](guides/add-an-import-source.md) |
| Write or install a GUI package | [GUI_API.md](GUI_API.md) · [The GUI package](architecture/03-components/gui-package.md) |
| Write a plugin | [PLUGIN_API.md](PLUGIN_API.md) · [Plugins](architecture/03-components/plugins.md) |
| Run a long job without crashing the app | [Threading](architecture/cross-cutting/threading.md) |
| Work out what an event carries | [Events and invalidation](architecture/cross-cutting/events-and-invalidation.md) |
| Add a service to the registry | [Dependency injection](architecture/cross-cutting/dependency-injection.md) |
| Change the database schema | [Data access](architecture/03-components/data-access.md) |
| Add or bump a version number | [Versioning](architecture/cross-cutting/versioning.md) |
| Understand why the app still works without ffmpeg | [Degradation](architecture/cross-cutting/degradation.md) |
| Write a test | [Testing](architecture/cross-cutting/testing.md) |
| Know why something was built the way it was | [Decisions](architecture/decisions/README.md) |

---

## The set

### Level 1 — Context

[**01-context.md**](architecture/01-context.md) — the application, its user, and
the seven external systems it touches, with what happens when each of them is
absent.

### Level 2 — Containers

[**02-containers.md**](architecture/02-containers.md) — the genuinely separate
runtime units: the backend process, the on-disk GUI package, the three data
stores, the vault filesystem, the separation sidecar, the child processes, and
the MPRIS service. Plus the startup ordering, several arrows of which are
load-bearing.

### Level 3 — Components

[**03-components/**](architecture/03-components/README.md) — one document per
subsystem, each under a fixed template: responsibility, what it owns, public
surface, dependencies, threading, invariants, where to change what, and which
tests cover it.

| | |
|---|---|
| [library-core](architecture/03-components/library-core.md) | The demand-driven track lists a GUI declares for itself |
| [viewmodels](architecture/03-components/viewmodels.md) | The twenty-one objects that *are* the GUI API |
| [services](architecture/03-components/services.md) | Business logic, and where events are emitted |
| [data-access](architecture/03-components/data-access.md) | Schema, repositories, and the single shared session |
| [artwork](architecture/03-components/artwork.md) | The content-addressed cover cache and its providers |
| [import](architecture/03-components/import.md) | Probe → identify → transcode → tag → stash, and fetching through a plugin |
| [plugins](architecture/03-components/plugins.md) | The plugin host, the protocol, the providers, and where external ids live |
| [search](architecture/03-components/search.md) | Database search, web search, and mixed-result ranking |
| [separation](architecture/03-components/separation.md) | Vocal removal in a sidecar interpreter |
| [backup-and-vault](architecture/03-components/backup-and-vault.md) | Vault identity, the two-pass backup, first-run setup |
| [export](architecture/03-components/export.md) | Copying audio back out under readable names |
| [settings-and-session](architecture/03-components/settings-and-session.md) | The uninterpreted store, and the six typed façades |
| [system-integration](architecture/03-components/system-integration.md) | MPRIS, the audio identity, native window repair |
| [gui-package](architecture/03-components/gui-package.md) | Discovery, manifest validation, install and resolution |

### Level 4 — Workflows

[**04-workflows/**](architecture/04-workflows/README.md) — one document per user
action. Trigger, sequence diagram with thread lanes, step-by-step prose, where
state lands, failure modes, where to change what, and which tests pin it.

| | |
|---|---|
| [render-a-track-list](architecture/04-workflows/render-a-track-list.md) | The hot path every contributor meets first |
| [play-a-track](architecture/04-workflows/play-a-track.md) | Double-click to sound, and what the queue does about it |
| [search-and-download](architecture/04-workflows/search-and-download.md) | Search the library, take a search to a plugin's source, and end up owning what it found |
| [import-local-files](architecture/04-workflows/import-local-files.md) | The largest trace in the set |
| [import-from-csv](architecture/04-workflows/import-from-csv.md) | Spreadsheet rows, identified and then fetched by a plugin |
| [edit-track-metadata](architecture/04-workflows/edit-track-metadata.md) | Staged edits, and the retag that follows |
| [artist-identity](architecture/04-workflows/artist-identity.md) | Identify, enrich, split, and credit order |
| [generate-an-instrumental](architecture/04-workflows/generate-an-instrumental.md) | Across the sidecar boundary and back |
| [back-up-the-vault](architecture/04-workflows/back-up-the-vault.md) | Scan, review, apply |
| [export-tracks](architecture/04-workflows/export-tracks.md) | Out of the vault, under names people can read |
| [swap-the-gui](architecture/04-workflows/swap-the-gui.md) | The application's most unusual property, end to end |
| [first-run-vault-setup](architecture/04-workflows/first-run-vault-setup.md) | Before the service registry exists |
| [update-the-application](architecture/04-workflows/update-the-application.md) | Kroma replacing itself, network to `execv` |

### Cross-cutting

[**cross-cutting/**](architecture/cross-cutting/) — the seven facts that every
other document links to rather than restating.

| | |
|---|---|
| [threading](architecture/cross-cutting/threading.md) | **The most important page in the set.** One worker-ownership rule |
| [events-and-invalidation](architecture/cross-cutting/events-and-invalidation.md) | The full catalogue the untyped bus cannot give you |
| [dependency-injection](architecture/cross-cutting/dependency-injection.md) | Construction order as a correctness constraint |
| [persistence](architecture/cross-cutting/persistence.md) | Four stores, and who owns what in each |
| [degradation](architecture/cross-cutting/degradation.md) | Condition → what still works |
| [versioning](architecture/cross-cutting/versioning.md) | Two kinds of version, and which ones can refuse to load |
| [testing](architecture/cross-cutting/testing.md) | Why the whole suite runs headless |

### Decisions

[**decisions/**](architecture/decisions/README.md) — short records of choices
whose reasoning would otherwise be lost to a refactor.

---

## Reading paths

**Completely new to the codebase** — [Context](architecture/01-context.md),
[Containers](architecture/02-containers.md),
[Threading](architecture/cross-cutting/threading.md), then the one workflow you
are about to touch. That is four documents, and it is enough.

**Writing a plugin** — [PLUGIN_API.md](PLUGIN_API.md) is the manifest and the
protocol, and is self-contained.
[ADR 0015](architecture/decisions/0015-online-features-are-out-of-process-plugins.md)
says why plugins are shaped the way they are.

**Writing a GUI package** — [GUI_API.md](GUI_API.md) is the contract and is
self-contained. [The GUI package](architecture/03-components/gui-package.md)
explains how yours gets found and loaded;
[render-a-track-list](architecture/04-workflows/render-a-track-list.md) explains
why your list only reads the rows it draws.

**Adding a backend feature** — [Containers](architecture/02-containers.md),
[Dependency injection](architecture/cross-cutting/dependency-injection.md),
[Threading](architecture/cross-cutting/threading.md), the component document for
whatever you are extending, then
[Add a feature](guides/add-a-feature.md).

**Debugging something that only happens sometimes** — it is almost always
[Threading](architecture/cross-cutting/threading.md).

---

## Also in `docs/`

- [**install.md**](install.md) — installing, updating and uninstalling, ffmpeg,
  and where files are kept. Written for users.
- [**building.md**](building.md) — running the app from a checkout.
- [**GUI_API.md**](GUI_API.md) — the versioned ViewModel↔QML contract. Every
  view model, role, signal and property a GUI package may use. Written for GUI
  authors; the architecture set links to it and never restates it.
- [**PLUGIN_API.md**](PLUGIN_API.md) — the plugin manifest, the JSON-RPC
  protocol and the SDK. Written for plugin authors, the same way.
- [**quilt/**](quilt/README.md) — a design guide for adopting the Quilt docking
  framework as Nocturne's panel layer: movable, tabbable, pop-out panels under
  Nocturne's own look. A plan, not a description of shipped code.
- [**changelog/v1.0.0.md**](changelog/v1.0.0.md) — release notes.
- [**architecture/DOCS_PLAN.md**](architecture/DOCS_PLAN.md) — the working plan
  this set was built from. Kept for the reasoning it records about *why* the set
  is shaped this way; it is not part of the published documentation and
  `scripts/check-docs` skips it.

And outside `docs/`:

- [**../README.md**](../README.md) — what the app is, for someone deciding
  whether to install it.
- [**../gui/nocturne/README.md**](../gui/nocturne/README.md) — the official
  GUI's own documentation: layout, keyboard map, import states, selection model.

---

## Keeping this honest

`scripts/check-docs` verifies that every path, symbol, link and diagram in here
still resolves, that every view model is documented, and that every event is
catalogued. Run it after any documentation change:

```bash
scripts/check-docs
```

See [CONVENTIONS.md](CONVENTIONS.md) for how these documents are written and
what the checker enforces.
