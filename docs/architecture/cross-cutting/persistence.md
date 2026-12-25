# Persistence

Read this if you need to store something across restarts and want to know which
of the eight stores it belongs in, and who writes it.

**Prerequisites:** [Containers](../02-containers.md).

---

## Eight stores

```mermaid
flowchart TB
  subgraph outside["Per-user application data — outside the vault"]
    kord[("kord-config.json<br/><i>where the vault is</i>")]
  end

  subgraph vault["&lt;vault&gt;/.data/"]
    tracks[("tracks.db<br/><i>SQLite · durable · the library</i>")]
    covers[("covers.db<br/><i>SQLite · disposable · content-addressed</i>")]
    loudness[("loudness.db<br/><i>SQLite · disposable · how loud each song is</i>")]
    session[("session.json<br/><i>queue, history, window</i>")]
    settings[("settings.json<br/><i>every preference, the app's and Nocturne's</i>")]
    vaultid[("vault.json<br/><i>this library's identity</i>")]
  end

  kord -.names.-> vault
```

| Store | Written by | Durability | If it is lost |
|---|---|---|---|
| `tracks.db` | `app/repositories/` through one shared session | **Durable.** This is the library | The library is gone. Audio files remain, named only by ids nothing maps any more |
| `covers.db` | `CoverStore`, from several threads | **Disposable cache** | Album art rebuilds from the Opus files. Artist portraits rebuild over the network from the artist's external id, through a plugin with artist artwork, and a portrait for an artist with no external id is genuinely lost |
| `loudness.db` | `LoudnessStore`, from a few worker threads with a connection each | **Disposable cache** | Each song is measured again: for the seek bar the next time it plays with that set to **Bars**, and for volume leveling in the background while that is on. Backups leave it out |
| `session.json` | `SettingsStore.flush()`, debounced | Convenience | Queue, history, window geometry and which page was open go back to defaults. Preferences are untouched. Nothing about the library changes |
| `settings.json` | `SettingsStore.flush()`, debounced, written atomically | Convenience, but the expensive kind | Every preference goes back to its default: accent, sort orders, column widths, export format, the backup destination, the separation interpreter, and the download agreement — which is re-asked, because it fails closed |
| `kord-config.json` | `save_config()` | Convenience | The user is asked for their vault again on next launch |
| `vault.json` | `ensure_vault_id()`, once | **Durable, and the one thing that must not be regenerated** | The vault would invent a new id and refuse to sync with its own backups |

The ninth thing that persists is not a store at all: the **Opus files
themselves** carry their metadata as Vorbis comments, including the embedded
cover as a `METADATA_BLOCK_PICTURE`. That is why `covers.db` can be disposable
and why an exported library is still tagged.

Lyrics lean on that property rather than breaking it. They are in the files as
a `LYRICS` comment *and* in a `lyrics` table, because reading them per-track off
disk was stalling the UI and nothing could ask which tracks had any. The file
stays the carrier and the table is a cache with a schema — delete it and it
refills from the files, exactly as `covers.db` does. `LyricsService` is the only
writer and always writes the row before the file, so the two cannot land in the
wrong order. See
[ADR 0008](../decisions/0008-lyrics-are-mirrored-into-the-database.md).

---

## `kord-config.json` — the one file outside the vault

Everything Kroma writes lives inside the vault, which is what makes the library a
portable, self-contained directory. That leaves exactly one thing with nowhere to
go: **where the vault is.**

| Platform | Path |
|---|---|
| Windows | `%APPDATA%\kord\kord-config.json` |
| macOS | `~/Library/Application Support/kord/kord-config.json` |
| Linux | `~/.config/kord/kord-config.json` |

```json
{
  "vault_path": "/home/you/Music/venomvault",
  "version": 1
}
```

`app/config/kord_config.py` owns it. Three properties:

- **Unknown keys are preserved on write.** `save_config()` merges rather than
  replaces, so a newer build adding settings here will not have them wiped by an
  older one.
- **A corrupt config never stops the app from starting.** `load_config()` returns
  `{}` on any failure; the worst case is the user being asked for their vault
  again.
- **The directory name comes from `applicationName()`.** Which is why `"kord"` is
  frozen — see [ADR 0005](../decisions/0005-applicationname-is-frozen.md).

`get_vault_path()` deliberately does **not** validate the path. It may name a
folder that has since been moved or deleted, and deciding what to do about that
belongs to `ensure_vault_ready()`, not to a config reader.

---

## `session.json`, `settings.json`, and the settings store

`SettingsStore` in `app/settings/store.py` is a key/value store **the backend
persists without interpreting**.

That is the design, stated in one sentence: presentation left the backend, but
somebody has to write it to disk, and only the backend knows where the vault is.
So the backend stores strings. It does not know that `columns.queue` holds a
column order, and **it must never grow code that does.**

### Two axes

**What kind of state** — the two documents:

| Document | Holds | Write |
|---|---|---|
| `settings.json` | *How you like it.* Every preference in the Settings tab, plus every look-and-feel choice | Atomic, through `write_json_atomic()` |
| `session.json` | *Where you were.* The queue, the history, the window, which page was open | In place, error swallowed |

They are separate files because they have separate blast radii. `load_session()`
returns `{}` on any error, so when they shared one file a torn write to the queue
also revoked the download agreement and forgot which drive backups went to.

Which document a key belongs in has the same shape of test as the `app`/`gui`
split below, asked the other way round: **session is where you were; settings is
how you like it.** A column width is a preference even though the GUI owns it;
the window's size is session state even though the GUI owns that too.

**Whose state it is** — the scope inside each document:

| Scope | Holds | Written by |
|---|---|---|
| `app` | Backend state: playback policy, export and backup preferences, the download permission (in `settings.json`); the queue and history (in `session.json`) | The backend, on its own schedule — never as a side effect of a call from QML |
| `gui.nocturne` | Whatever Nocturne wants to remember: column widths and the accent (in `settings.json`); window geometry and which pane was open (in `session.json`) | The GUI, through `settingsVM.setValue()` and `setSessionValue()` |

The scope is named because interfaces used to be interchangeable, one scope each.
Others in a vault from then sit inert: nothing reads them, and every write keeps
them.

This split is also a security boundary, and it is **structural** rather than a
naming convention. `settingsVM.setValue()` hands its key to
`SettingsStore.gui_set()`, which places the value at
`doc["gui"]["nocturne"][key]`, a path QML has no say in. QML cannot
reach `app` because **there is no code path that would put its key there**, not
because a prefix makes the resulting string fail to match. That is what stops
QML turning a plugin on, or agreeing to its terms, through the generic settings
channel; those live in the `plugins` scope, reachable only through the plugin
host, whose one consent path records a hash of the terms the user was shown.
See [plugins](../03-components/plugins.md).

Leaf keys stay **flat dotted strings**. Nesting on every dot would make
`columns.queue` — a key whose *value* is JSON — indistinguishable from a real
two-level path, and round-tripping it would need escaping rules. Nesting happens
only at the two boundaries that already exist.

### Writes are debounced

A column drag emits a value per frame and none of them are worth a file write on
their own. `SettingsStore` tracks a dirty flag **per document** and writes only
the ones that changed on `flush()`; `SettingsViewModel` additionally debounces by
`FLUSH_DELAY_MS` (750 ms), with one timer for both documents.

Every setter compares before storing, so writing the same value twice does not
dirty the store — which is what stops a volume drag restarting the timer on every
frame.

### The typed façades

The store keeps strings and never interprets them, so coercion and clamping
happen **once**, in small modules, rather than at every reader:

| Module | Owns |
|---|---|
| `app/settings/playback.py` | Listened threshold, history cap, whether the queue is remembered, shuffle, repeat, Autoplay, whether those lean toward what is liked, volume, output device |
| `app/settings/backing_track.py` | Instrumental enabled, missing-track behaviour, gain, and the machine configuration for generation (interpreter, model, device) |
| `app/settings/export.py` | Format and destination |
| `app/settings/backup.py` | Destination and which parts of the vault a run covers |
| `app/settings/imports.py` | Whether imported rows leave the import list |
| `app/settings/lyrics.py` | Whether this library's embedded lyric tags have been ported into the `lyrics` table yet |

Each is a thin typed accessor over the `app` scope of `settings.json`. They are separate modules for the
same reason: a settings module is named for the feature it configures, and
importing is not downloading, exporting or backing up.

**Why these live in `app` and not in a GUI's scope** is a recurring question
with a consistent answer: none of it is presentation. "How long must a track play
before it counts as listened" changes what the queue *does*, and would still make
sense if the frontend were a CLI — unlike a column width, which the GUI owns
outright. The generation settings are there for a duller reason: they are machine
configuration, and only the backend uses them.

### On disk

Both documents share one shape, so `app/settings/document.py` reads and writes
both.

`settings.json`:

```json
{
  "version": 1,
  "app": {
    "volume": 0.2,
    "export_format": "opus",
    "backup_directory": "/mnt/backup",
    "downloads_allowed": true,
    "downloads_agreement_version": 1
  },
  "gui": {
    "nocturne": {
      "accent": "aurora",
      "themeMode": "system",
      "librarySort": "stashedDate",
      "columns.queue": "{\"v\":1,\"order\":[],\"widths\":{}}"
    }
  }
}
```

`session.json`:

```json
{
  "version": 2,
  "app": {
    "queue_state": {"version": 1, "songs": [{"id": 42, "via": "context"}], "…": "…"},
    "queue_entries": [{"id": 42, "via": "context"}],
    "queue_track_ids": [42],
    "history_entries": [{"id": 41, "via": "context"}],
    "history_track_ids": [41]
  },
  "gui": {
    "nocturne": {
      "window.width": 1280,
      "window.height": 800,
      "navIndex": 5
    }
  }
}
```

`save_session()` collapses integer arrays onto one line, so a five-hundred-entry
queue does not produce a five-hundred-line file. `load()` returns `{}` on any
error at all, including a version mismatch — which is also the whole of the
migration story: bumping a version constant discards the old file. The two
documents deliberately do not share one, or bumping the shape of either would
silently discard the other.

---

## Who saves the queue, and why it is not the GUI

`persist_app_state()` in `app/bootstrap.py` writes the queue and the history on
`aboutToQuit`. The docstring says why it is shaped that way:

> Deliberately not something the GUI has to ask for: the old arrangement hung
> queue persistence off a GUI's window-closing handler, so a GUI that did not
> call it silently stopped saving the queue.

**The backend persists what it owns.** A GUI persists what *it* owns, through
`settingsVM`, and cannot break anything else by forgetting to.

`save_queue()` and `restore_queue()` in `app/queue/session.py` do the work, in two
forms:

- **`queue_state` is the whole queue**: the album or playlist, its order, what has
  been heard, what was added by hand and what Autoplay found. `app/queue/snapshot.py` lays it out and
  refuses one that does not add up.
- **The lists are for earlier versions**, which know nothing else. The queue's are
  capped by `PlaybackSettings.persisted_queue_limit` and the history's by
  `max_history_size`. Songs that Autoplay has lined up are left out, because an
  earlier version would take them for part of the album.

The lists also settle which is newer. An earlier version rewrites them and leaves
`queue_state` alone, so when the two name different tracks the lists win. They are
the fallback for a damaged `queue_state` too.

`rememberQueue` in Settings is that same limit read as on or off, where 0 has
always meant "do not save the queue".

History is saved as well as the queue because it is the back-stack the Previous
button pops from; a session that restored only the queue would come back unable
to step backwards.

---

## `vault.json` — identity

```json
{"version": 1, "vault_id": "…", "created_at": 1725148800,
 "vault_version": 1, "last_opened_by": "1.0.1"}
```

`version` is this document's format; `vault_version` is the layout of the vault
around it, stamped and checked by `app/vault/vault_version.py` before anything in
the vault is opened. Every key here goes through `update_document()`, which
merges rather than replaces — the id and the stamp are written at different
moments by different modules, and neither may drop the other. See
[versioning](versioning.md).

Written once by `ensure_vault_id()`, from `app/main.py`, **eagerly** — before the
service registry is built and long before any backup runs. An id assigned now is
inherited by every copy of the vault made afterwards, which is what lets a backup
and its source recognise each other. Two copies both made before the id existed
would each invent a different one and then refuse to sync.

A file rather than a column in `tracks.db`, and `app/backup/identity.py` is
explicit that the original reason has lapsed but the file is still right:

> When this was written `app.database.schema` was `create_all()` and nothing
> else, so a new column could not reach a database that already existed; there is
> a migration step now, so the constraint has lifted, but the file is still the
> better home. The id has to be readable *before* deciding whether a folder is a
> library worth opening — which is exactly the moment its database has not been
> opened yet.

Written with `write_json_atomic()`. Copying a vault copies its id, and that is
precisely what makes two copies the same library rather than two libraries that
happen to look alike. See
[ADR 0004](../decisions/0004-vaults-carry-an-identity.md).

---

## Durability techniques used here

Four, applied consistently, each answering "what does an interruption leave
behind?"

**Write to `.part`, then `os.replace()`.** Every file the exporter and the backup
writer produce. A cancel, a crash or a drive pulled out mid-run leaves the
destination holding only finished files, and the next run sweeps stray `.part`s.

**Database last.** `apply_plan()` in `app/backup/apply.py` copies audio first and
the databases last. The other order leaves a backup whose database confidently
describes tracks whose files were never written — broken in the silent way, and
nothing later notices or repairs it. Audio the database has not caught up with is
harmless: the files are inert, and the next sync writes the database that names
them.

**The row before the file, and no stop between them.** The importer does the
opposite, for the same reason from the other side:
`finalize_and_stash()` creates the track row and *then* moves the audio into the
vault, so `StopCheck` is polled immediately before it and not after. See
[Threading](threading.md#cancellation).

**`sqlite3.Connection.backup()` rather than a file copy.** Both databases run
`PRAGMA journal_mode=WAL`, under which committed transactions live in a `-wal`
sidecar until something checkpoints them. Copying the file produces a database
missing every recent write, or a torn one — and it would look fine, and open, and
be wrong, with nothing saying so. `app/backup/sqlite_copy.py` handles this,
including removing any stale `-wal`/`-shm` beside the destination: left there,
SQLite would treat the old WAL as belonging to the new database and recover it
over the top, turning a good backup into a corrupt one at the moment it is
opened.

---

## Where to change what

| I want to store… | Put it in |
|---|---|
| A fact about a track, artist or playlist | `tracks.db`, via a model change plus a migration — see [Data access](../03-components/data-access.md) |
| A derived image | `covers.db`, through `CoverService`. Nothing else may write to it |
| Backend policy: something that changes what the app *does* | A typed façade over the `app` scope. New feature → new module in `app/settings/` |
| GUI state: something about how things *look* | Nothing. It is the GUI's, through `settingsVM.setValue()`, and the backend must not learn what the key means |
| GUI state: where the user *was* | Also the GUI's, through `settingsVM.setSessionValue()` |
| Where a file outside the vault is | A typed façade over the `app` scope, as an absolute path — `ExportSettings.directory` and `BackupSettings.directory` are the precedents |
| Something a *new* vault must carry | Its own file under `.data/`, following `app/backup/identity.py`, and add it to `DATA_FILES` in `app/backup/layout.py` so backups carry it |

Two things deliberately are **not** stored, and both are decisions:

- **Backing-track availability.** It is filesystem state — the presence of
  `bt/<shard>/<ID>.opus` — held in an in-memory set filled by one directory scan.
  `BackingTrackService.has()` re-checks the disk whenever the cache says no, so a
  stale entry costs one failed open rather than a wrong answer.
- **`BackupOptions.delete_extras`.** Whether to delete files the library no
  longer has is the only irreversible action in the backup feature, so it is
  chosen per run rather than remembered.

---

## Tests

| File | What it pins |
|---|---|
| `tests/test_settings_documents.py` | The split itself: which document a key lands in, that the two survive each other's corruption, and that no key a GUI supplies reaches the `app` scope |
| `tests/test_settings_tabs.py` | The typed façades and their defaults |
| `tests/test_queue_session.py` | The queue across a restart: whole, damaged, and changed by an earlier version in between |
| `tests/test_queue_rules.py` | That a restored queue goes on exactly as the original would have |
| `tests/test_backup.py` | Manifest round-trip, the WAL snapshot, and `.part` sweeping |
| `tests/test_plugin_consent.py` | That a plugin's consent fails closed, and a GUI cannot reach the `plugins` scope |
| `tests/test_artist_migration.py` | A schema migration against a database that predates the column |

## Activity history

The eighth store is `.data/activity.db`, owned by ActivityWriter on its own thread.
It stores stable items, timestamped plays, lifetime item and daily totals, and what
Home suggested. It is local, independently clearable, versioned, and included in SQLite backup snapshots.
See [activity](../03-components/activity.md).


It also holds journal events and temporary playback failure markers.
Diagnostics has a separate switch and clear action. The backup's history option
(default on) controls the whole activity.db snapshot, including diagnostics.
Excluding it leaves an existing backup's older copy unchanged. See the activity
component document for retention, clearing and privacy behavior.


It keeps retained usage intervals and lifetime daily open/focus/
launch counters. Session format 2 adds allowlisted queue_entries/history_entries
alongside legacy id vectors. Listening-history JSON export is a separate user
operation with a consistent read snapshot and atomic replacement; it is not a
backup restore format and excludes diagnostic rows.
