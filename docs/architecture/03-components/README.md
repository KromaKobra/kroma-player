# Level 3 — Components

Read this if you want to know what lives where inside the backend process, and
which document covers the thing you are about to change.

**Prerequisites:** [Containers](../02-containers.md).

---

## The backend, by layer

```mermaid
flowchart TB
  subgraph gui["Interface — gui/"]
    qml["views/ · components/ · the App and Nocturne modules"]
  end

  subgraph presentation["Presentation — app/viewmodels/ + app/library/"]
    vms["ViewModels<br/><i>all that QML can call</i>"]
    core["Library core<br/><i>TrackQuery, TrackListModel, TrackRowCache</i>"]
  end

  subgraph domain["Domain — app/services/"]
    svc["TrackService · ArtistService · PlaylistService<br/>ImportService · BackingTrackService"]
  end

  subgraph data["Data — app/repositories/ + app/models/"]
    repos["Repositories"]
    models["ORM entities"]
  end

  subgraph subsystems["Subsystem packages — cut across the stack"]
    art["artwork"]
    imp["importer"]
    plg["plugins"]
    srch["search"]
    sep["separation"]
    bkp["backup + vault"]
    exp["exporter"]
    set["settings + session"]
    sys["system"]
    guipkg["gui"]
    aud["audio + queue"]
  end

  bus["events — EventBus"]

  qml -->|"context properties, TrackQuery"| vms
  qml --> core
  vms --> core
  vms --> svc
  vms --> subsystems
  core --> repos
  svc --> repos
  svc --> subsystems
  repos --> models
  svc -.emits.-> bus
  bus -.-> vms
  bus -.-> core
```

The rule the stack obeys: **calls go down, notifications come back sideways.** A
service never calls a view model. It emits on the bus, and whatever cares has
subscribed — which is what lets a track downloaded on a worker thread appear in a
playlist view nobody was looking at. See
[Events and invalidation](../cross-cutting/events-and-invalidation.md).

---

## The documents

Each follows the same template — **Responsibility · What it owns · Public
surface · Depends on · Depended on by · Threading · Invariants · Where to change
what · Tests** — at a length proportionate to how much of it is non-obvious.

### The two you should read first

| | |
|---|---|
| [**library-core**](library-core.md) | `app/library/` — the cleverest and least obvious part of the codebase. QML declares which track lists exist; rows are ids until something paints them; one shared cache serves every list |
| [**data-access**](data-access.md) | `app/database/`, `app/models/`, `app/repositories/` — the schema, the entity graph, migrations, and the single shared session |

### Presentation

| | |
|---|---|
| [**viewmodels**](viewmodels.md) | Every one of them, what each is for, and the shapes they come in |

### Domain

| | |
|---|---|
| [**services**](services.md) | `app/services/` — business logic, artist and genre resolution, and the only layer that emits events |

### Subsystems

| | |
|---|---|
| [**artwork**](artwork.md) | `app/artwork/` — the content-addressed cover cache, its two image providers, and hash retirement |
| [**import**](import.md) | `app/importer/` — probe, identify, transcode, tag, stash, and fetching audio through a plugin |
| [**plugins**](plugins.md) | `app/plugins/` — the plugin host, its processes and protocol, the providers, and the one map from external ids to columns |
| [**search**](search.md) | `app/search/` — library search: the folded index, relevance tiers, and the filter vocabulary |
| [**separation**](separation.md) | `app/separation/` — vocal removal across a process boundary |
| [**backup-and-vault**](backup-and-vault.md) | `app/backup/` + `app/vault/` + `app/config/` — where the library is, what it is, and how it is copied |
| [**export**](export.md) | `app/exporter/` — naming, formats, encode, tagging, workers |
| [**settings-and-session**](settings-and-session.md) | `app/settings/` + `app/session.py` — the uninterpreted store and six typed façades |
| [**system-integration**](system-integration.md) | `app/system/` + `app/gui/native_window.py` + `app/utils/` — MPRIS, the audio identity, child processes, binaries |
| [**interface**](interface.md) | `gui/` + `app/gui/` — how the window is found and loaded, and the QML types written in Python |

### Also part of the backend, documented elsewhere

| Package | Where |
|---|---|
| `app/queue/` | [play-a-track](../04-workflows/play-a-track.md) — the queue rules are a workflow concern, and `queue_manager.py`'s own docstring is the specification |
| `app/audio/` | [play-a-track](../04-workflows/play-a-track.md) — the two-deck backend exists for one feature and is best read beside it |
| `app/events/` | [Events and invalidation](../cross-cutting/events-and-invalidation.md) — the module is twenty-six lines; the catalogue is the document |
| `app/lyrics/` | Small enough to read directly, and layered like everything else: `parse.py` (is this LRC, and what are the lines), `tags.py` (reading the `LYRICS` comment out of an Opus file), `lookup.py` (the network search, shared by the download path and the mic button so they cannot drift), `editing.py` and `timing_draft.py` (what editing the words and the timings does to a document) and `workers.py`, the only Qt in the package. Every module here is read-only — writing goes through `LyricsService` in `app/services/`, which stores the row and then the file tag. See [ADR 0008](../decisions/0008-lyrics-are-mirrored-into-the-database.md) and [Find lyrics for a track](../04-workflows/find-lyrics-for-a-track.md) |

---

## Finding the right document

| I am changing… | Read |
|---|---|
| What a track exposes to a list | [library-core](library-core.md) |
| A database column or table | [data-access](data-access.md) |
| Anything QML can call | [viewmodels](viewmodels.md), then `docs/VIEWMODELS.md` |
| How the window is found, loaded or packaged | [interface](interface.md) |
| What happens when a track is created, edited or deleted | [services](services.md) |
| Album art or artist portraits | [artwork](artwork.md) |
| How files get into the library | [import](import.md) |
| Anything online, or an external id | [plugins](plugins.md) |
| What the search bar matches | [search](search.md) |
| Anything with a `QThread` in it | [Threading](../cross-cutting/threading.md) first |
| Where something is stored | [Persistence](../cross-cutting/persistence.md) |

If you know the user action rather than the code, start from
[Workflows](../04-workflows/README.md) instead — each of those names the
components it crosses.
