# Level 1 — Context

Read this if you want to know what Kroma Player *is*, what it talks to, and what
it does when each of those things is not there.

**Prerequisites:** none. This is the top of the set.
**Next:** [Containers](02-containers.md).

---

## The system

Kroma Player is a **desktop music library manager and player**. One person, one
machine, one library. It imports the user's own files, stores everything as
Opus inside a single portable folder called a **vault**, and plays it back.
Anything online — searching a catalogue, fetching audio, identifying tracks —
is added by **plugins**, separate programs the user installs and turns on.

Two properties shape almost every decision below them:

- **It is built to run degraded.** Every external dependency is optional. Miss
  ffmpeg and you cannot transcode; have no plugin and nothing online is
  offered; miss the D-Bus session bus and the media keys go quiet. In none of
  those cases does the application fail to start, and in none does it fail to
  play music it already has. See [Degradation](cross-cutting/degradation.md) for
  the full matrix.
- **The core is a library, and online is someone else's process.** A plugin
  runs as its own program, talks JSON-RPC over a pipe, and never writes to the
  library — Kroma does every write. One with terms cannot be turned on until the
  user has agreed to them. See
  [ADR 0015](decisions/0015-online-features-are-out-of-process-plugins.md).

```mermaid
flowchart TB
  user(["The listener<br/><i>one person, one machine</i>"])

  kroma["Kroma Player<br/><i>Python 3.11 + Qt 6 desktop application</i>"]

  subgraph web["The internet"]
    svc(["Online services<br/><i>whatever the plugins speak to</i>"])
    lyr(["Lyric providers<br/><i>via syncedlyrics</i>"])
    gh(["GitHub<br/><i>releases, for updates</i>"])
  end

  subgraph machine["The machine"]
    plug(["Plugins<br/><i>child processes, JSON-RPC</i>"])
    progs(["Programs plugins need<br/><i>their children</i>"])
    ff(["ffmpeg / ffprobe<br/><i>child process</i>"])
    shell(["Desktop shell<br/><i>MPRIS over D-Bus</i>"])
    audio(["PulseAudio / PipeWire<br/><i>audio server</i>"])
    fs(["User filesystem<br/><i>the vault, and backup targets</i>"])
    sidecar(["User's Python<br/><i>PyTorch, for vocal removal</i>"])
  end

  user -- "searches, plays, imports, edits" --> kroma
  user -- "media keys, system media widget" --> shell

  kroma -- "asks: search, identify, fetch" --> plug
  plug --> svc
  plug -.-> progs
  kroma -- "fetches synced lyrics" --> lyr
  kroma -- "checks for a newer release" --> gh
  kroma -- "probes, transcodes, encodes" --> ff
  kroma -- "publishes state, receives commands" --> shell
  kroma -- "plays a named stream" --> audio
  kroma -- "owns the vault, writes backups" --> fs
  kroma -. "spawns for vocal removal" .-> sidecar
```

Everything inside the `Kroma Player` box is the subject of
[Level 2](02-containers.md).

---

## External dependencies

The third column is the one that matters. This application is deliberately built
so that no entry in it reads "the app does not start".

| System | Reached via | Used for | Without it |
|---|---|---|---|
| **Plugins** | child processes, JSON-RPC over stdio | Everything online: searching a catalogue, fetching audio, identifying files, artists and albums, artwork and metadata for them, importing from a link | Nothing online is offered — no source picker, no download, no matching. The library, playback and importing local files are unaffected, artwork included. Ids already in the library stay, and come back when the plugin does |
| **Programs a plugin needs** | the plugin's own child processes | Whatever that plugin says — the Fetch Audio Online plugin runs a downloader and a JavaScript runtime | That plugin's feature fails with the program's name; Settings → System lists it with an install command |
| **GitHub** | HTTPS | Checking for, and downloading, a newer Kroma Player | No update notices. Everything else is unaffected |
| **ffmpeg / ffprobe** | child process | Probing durations, transcoding imports to Opus, encoding MP3 exports, decoding and encoding around the separation model | No importing anything that is not already Opus, no fetched audio, no MP3 export, no generating instrumentals. Playing and browsing an existing library is untouched |
| **Lyric providers** | `syncedlyrics` | Fetching synced lyrics when a track arrives and on a metadata refresh | Tracks arrive with no `LYRICS` tag. The lyrics pane shows nothing for them and everything else proceeds |
| **Desktop shell** | MPRIS over D-Bus | Hardware media keys, the system media widget and lock screen, Bluetooth headset buttons via `mpris-proxy` | Registration is skipped with a debug line. There is no session bus on Windows, in a bare container, or under some sandboxes. Playback is completely unaffected — this is never fatal |
| **Audio server** | PulseAudio / PipeWire, through Qt Multimedia | Playback, and naming the stream so the mixer shows *Kroma Player* rather than `python3` | No sound. This is the one dependency the application genuinely cannot work around, and it is also the one that is always present on a desktop |
| **User filesystem** | direct | The vault — audio, both databases, the session, installed GUI packages — and any backup target | There is no library. The first-run setup window asks for a vault before anything else is built |
| **User's Python** | child process | Running a vocal-removal model to generate an instrumental | The backing-track tab is present and inert. PyTorch publishes no wheels for the interpreter this app runs on, and the right build depends on the user's accelerator, so the interpreter is theirs to configure — see `app/separation/__init__.py` |

**ffmpeg**, and every program a plugin lists, are ordinary programs the user
installs once, not Python packages, so freezing the application does not bring
them along. Settings → System reports whether each was found, backed by
`DependenciesViewModel` in `app/viewmodels/dependencies_view_model.py`. The
lookup order is in `app/utils/binaries.py`: a `vendor/` folder baked into the
build, then beside the executable, then `PATH`.

---

## The user's journeys

Four sequences, kept strictly at "user ↔ app ↔ outside world". No internals —
those begin at [Level 2](02-containers.md) and are traced properly in
[the workflow documents](04-workflows/README.md).

### 1. Find a song online and end up owning it locally

```mermaid
sequenceDiagram
    actor User
    participant Kroma as Kroma Player
    participant Plugin as A plugin
    participant Service as Its online service
    participant Disk as Vault

    User->>Kroma: install a plugin, turn it on
    alt it has terms
        Kroma-->>User: the terms, once
        User->>Kroma: agree
    end
    User->>Kroma: type a query
    Kroma->>Plugin: search
    Plugin->>Service: search
    Service-->>Plugin: results
    Plugin-->>Kroma: rows (title, artists and their ids, artwork URLs)
    Kroma-->>User: a list, each row marked already-owned or not

    User->>Kroma: download this one
    Kroma->>Plugin: fetch the audio, into this folder
    Plugin->>Service: fetch
    Plugin-->>Kroma: a file
    Kroma->>Plugin: the artists' portraits
    Kroma->>Disk: write the audio, the row, the ids, the artwork, the tags
    Kroma-->>User: the row is now owned, and the artists have faces
```

The artist half of that is not incidental. A download brings each credited
artist's id *and* their portrait in with the track, so a new library fills in
its own faces rather than accumulating blank circles — see
`app/importer/artist_enrichment.py` and
[artist-identity](04-workflows/artist-identity.md).

### 2. Open the app and hear something

```mermaid
sequenceDiagram
    actor User
    participant Kroma as Kroma Player
    participant Config as kord-config.json
    participant Disk as Vault
    participant Audio as Audio server

    User->>Kroma: launch
    Kroma->>Config: where is the vault?
    alt no vault recorded, and no default
        Kroma-->>User: setup window — open one, or create one
        User->>Kroma: a folder
    end
    Kroma->>Disk: open the databases, restore queue and history
    Kroma-->>User: the window, with the queue where it was left
    User->>Kroma: press play
    Kroma->>Disk: read the Opus file
    Kroma->>Audio: a stream named "Kroma Player"
    Audio-->>User: sound
```

History is restored as well as the queue, because history doubles as the
back-stack: without it the Previous button would be dead after every restart.

### 3. Move the library to another drive

```mermaid
sequenceDiagram
    actor User
    participant Kroma as Kroma Player
    participant Source as Vault
    participant Target as Backup folder

    User->>Kroma: back up, to this folder
    Kroma->>Source: read every file's size and mtime
    Kroma->>Target: read every file's size and mtime, and the manifest
    Kroma-->>User: "50 to add, 3 to update, 0 to delete — 210 MB"
    Note over Kroma,Target: nothing has been written yet
    User->>Kroma: go ahead
    Kroma->>Target: copy the differences, then the databases
    Kroma-->>User: done

    Note over User,Target: later, the original drive dies
    User->>Kroma: open this folder as my vault
    Kroma-->>User: the library, whole
```

Three things make that safe, and all three are in
[back-up-the-vault](04-workflows/back-up-the-vault.md):

- Nothing is written until the user has seen exactly what would be written.
- A vault carries an id, and a mismatch is **refused** rather than warned about.
  Every audio file is named only by its track id, so two unrelated libraries
  collide from top to bottom and a sync aimed at the wrong folder would overwrite
  it song for song with nothing looking wrong.
- A finished backup *is* a valid vault. There is no separate restore step and no
  code implementing one.

### 4. Replace the interface

```mermaid
sequenceDiagram
    actor User
    participant Kroma as Kroma Player
    participant Disk as Vault/.data/gui/

    User->>Disk: drop a .kpi bundle in
    User->>Kroma: Settings → this one
    Kroma->>Disk: mount it, read its gui.json
    Kroma-->>User: "loads next time you start"
    User->>Kroma: restart
    Kroma->>Disk: load that package
    alt it fails to load
        Kroma-->>User: the shipped interface instead, with a log line
    end
```

The interface is **not compiled into the application**. It is a `.kpi` bundle
resolved from inside the vault at startup, which is this application's most
unusual architectural property and gets the clearest diagram in
[Containers](02-containers.md#the-gui-is-not-compiled-in).

---

## What is deliberately not here

| Not present | Why |
|---|---|
| Any server, account or sync service | The library is a folder. Portability is achieved by copying it, and backup is a file diff |
| Shuffle and repeat *modes* | Shuffle is an action that builds a shuffled queue, not a state. MPRIS therefore does not advertise `LoopStatus` or `Shuffle`, and clients grey those buttons out — see `app/system/mpris.py` |
| Online code in the core | Every online feature is a plugin, in its own process, and none of it ships with Kroma — so a plain install has none of it, and a plugin's upstream can change without a Kroma release ([ADR 0015](decisions/0015-online-features-are-out-of-process-plugins.md)) |
| In-process plugins | A plugin that crashes, hangs or prints to stdout would take the application with it. A process boundary makes that the plugin's problem |
| Bundled ffmpeg, plugin programs or PyTorch | Ordinary programs a user installs once, and a plugin's may need updating faster than any release; PyTorch depends on the user's accelerator and pinning one build would be wrong for most people |

---

## Where to go next

- [**Containers**](02-containers.md) — what is inside the box, and the startup
  ordering that assembles it.
- [**Degradation**](cross-cutting/degradation.md) — the third column of the table
  above, in full.
- [**Decisions**](decisions/README.md) — the reasoning behind the choices this
  page states as facts.
