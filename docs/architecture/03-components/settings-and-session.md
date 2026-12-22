# Settings and session — `app/settings/`, `app/session.py`

Read this if you are adding something that has to survive a restart.

**Prerequisites:** [Components](README.md) ·
[Persistence](../cross-cutting/persistence.md).

---

## Responsibility

Persist two very different kinds of thing, without the backend learning anything
about the second kind:

- **backend state and policy** — the queue, playback rules,
  export and backup preferences, the download permission;
- **whatever Nocturne wants to remember** — column widths, the accent, window
  geometry, which pane was open.

Across two documents with two lifetimes: `settings.json` for how you like it,
`session.json` for where you were.

---

## What it owns

```mermaid
flowchart TB
  qmlgui["GUI<br/><i>settingsVM.setValue(...)</i>"]
  backend["Backend<br/><i>view models, PlayerViewModel</i>"]

  subgraph pkg["app/settings/ + app/session.py"]
    svm["SettingsViewModel<br/><i>places every key inside gui.nocturne</i>"]
    store["SettingsStore<br/><i>strings, debounced, uninterpreted</i>"]
    facades["playback · backing_track · downloads · export<br/>backup · imports · lyrics · updates"]
    settingsfile["settings/file.py<br/><i>durable, atomic</i>"]
    sess["session.py<br/><i>disposable, in place</i>"]
    doc["settings/document.py<br/><i>one shape, both files</i>"]
  end

  durable[("&lt;vault&gt;/.data/settings.json")]
  disposable[("&lt;vault&gt;/.data/session.json")]

  qmlgui --> svm --> store
  backend --> facades --> store
  store --> settingsfile --> doc --> durable
  store --> sess --> doc --> disposable
```

| Module | Owns |
|---|---|
| `app/settings/document.py` | The shape both files share: `load()`, `save()`, and the integer-array collapse |
| `app/session.py` | `session.json` — the disposable half, and `SESSION_VERSION` |
| `app/settings/file.py` | `settings.json` — the durable half, and `SETTINGS_VERSION` |
| `app/settings/store.py` | `SettingsStore` — the router across both documents and all three scopes, dirty tracking, `flush()` |
| `app/settings/playback.py` | Listened threshold, history cap, whether the queue is remembered, shuffle, repeat, Autoplay, whether those lean toward what is liked, volume, output device |
| `app/settings/backing_track.py` | Instrumental policy, and the machine configuration for generating one |
| `app/settings/export.py` | Format and destination |
| `app/settings/backup.py` | Destination and scope |
| `app/settings/imports.py` | Whether imported rows leave the import list, and the two options the import card last committed |
| `app/settings/lyrics.py` | Whether this library's embedded lyric tags have been ported into the `lyrics` table yet |
| `app/settings/updates.py` | Whether to look for a newer release at launch, when that last happened, and which version was skipped |

---

## The store

**A key/value store the backend persists without interpreting.**

> Column widths, window geometry, which pane was open — all of it is the GUI's
> business, but somebody has to write it to disk, and only the backend knows
> where the vault is. So the backend stores strings. It does not know that
> `columns.queue` holds a column order, and **it must never grow code that
> does.**

### Two axes

**Which document** — how long the value is meant to last:

| Document | Holds | Reached through |
|---|---|---|
| `settings.json` | how you like it | `app_get`/`app_set`, `gui_get`/`gui_set` |
| `session.json` | where you were | `session_app_*`, `session_gui_*` |

**Which scope** — who owns the value:

| Scope | Who owns it | Written |
|---|---|---|
| `app` | the backend | on its own schedule, never as a side effect of a call from QML |
| `plugins.<id>` | the plugin host | `plugin_get` / `plugin_set` — whether a plugin is on, the user's agreement to its terms, its settings |
| `gui.nocturne` | Nocturne | through `settingsVM.setValue()` / `setSessionValue()` |

The scope has a name in it because interfaces used to be interchangeable, one
scope each. A vault from then may hold others. They sit inert: nothing reads
them, and every write keeps them as they are.

### The scope is also a boundary

It is **structural containment**, not a naming convention. `settingsVM.setValue()`
hands its key to `SettingsStore.gui_set()`, which descends into
`doc["gui"]["nocturne"]` and writes the key there. The path is a constant in
`app/settings/store.py` and never comes from QML.

So QML **cannot reach `app` at all** — not because a prefix makes its key fail
to match, but because no code path would put it there. Non-string and empty keys
are refused at the boundary. That is what stops QML turning a plugin on, or
recording agreement to its terms, through the generic settings channel — see
[plugins](plugins.md).

### Writes are debounced

A column drag emits a value per frame and none of them are worth a file write.
`SettingsStore` tracks a dirty flag **per document** and writes only the ones
that changed, on `flush()`; `SettingsViewModel` debounces by `FLUSH_DELAY_MS`
(750 ms), with one timer for both. Every setter compares before storing, so
writing the same value twice does not dirty the store.

`persist_app_state()` calls `flush()` on the way out.

### Reaching it from a QML singleton

`settingsVM` is a root-context property, and a QML `pragma Singleton` cannot see
the root context. The same store is therefore also registered as a QML singleton
type — `import Kroma.Settings 1.0` gives `SettingsStore` — by
`register_settings_singleton()` in `app/main.py`.

Two details of that registration are load-bearing, and both were found the hard
way:

- **It registers once per process.** Qt caches each compiled QML file against
  the type ids current when it was compiled, so a second registration invalidates
  every unit compiled before it. The symptom is not a complaint about the
  singleton — it is the *next* engine reporting `Theme.qml` as unavailable.
- **It registers a factory, not an instance.** Qt refuses to let one registered
  instance be reached from two engines, and the second engine to try gets a
  singleton with no methods. So each engine gets its own `SettingsViewModel` over
  **the one store**, which is the part that decides where a value lands.

---

## The typed façades

The store keeps strings and never interprets them, so **coercion and clamping
happen here, once, rather than at every reader.** Each façade is a thin set of
typed properties over the `app` scope of `settings.json`, with defaults and range
clamps.

They are eight separate modules for a consistent reason: *a settings module is
named for the feature it configures, and importing is not downloading, exporting
or backing up.*

### Why any of this is in `app` and not the GUI's scope

The recurring question, with a consistent answer: **none of it is presentation.**

> "How long must a track play before it counts as listened" changes what the
> queue *does*, and would still make sense if the frontend were a CLI — unlike a
> column width, which the GUI owns outright.

And for the generation settings, a duller reason:

> they are machine configuration (which interpreter, which model file, which
> device), and a GUI that stored them would lose them the moment the user
> switched interfaces.

The same argument covers where you last exported to and which parts of the vault
a backup includes: re-picking an external drive on every sync would be a small,
permanent irritation.

`UpdateSettings` is the least presentational of the lot. Two of its three keys
are not preferences at all: `updates_last_checked` is what implements the
once-a-day gate that keeps a shared-IP office inside GitHub's anonymous rate
limit, and `updates_skipped_version` is a decision the user made about a
particular release. Only `updates_check_on_launch` is a preference, and it
defaults **on** — the one contested default in the file, argued in
[ADR 0014](../decisions/0014-kroma-updates-itself.md).

`ImportSettings` is the one that looks most like presentation and is not:

> it is about what the import list *contains* rather than how it is drawn. The
> list, the six-state classifier and every count the header quotes belong to
> `ImportViewModel`, so a rule about which rows the list holds has to be decided
> next to the arithmetic that counts them.

### The `plugins` scope is shaped differently, on purpose

Every façade is a preference. What the plugin host keeps under `plugins.<id>` is
partly a **permission**, and the value of a permission depends entirely on
nothing else being able to grant it:

- **consent is recorded, not inferred** — `PluginHost.accept_consent()` writes
  the SHA-256 of the exact terms and the time, and nothing else does;
- **a plugin with terms is usable only when the recorded hash matches the terms
  it ships now** — a stored flag unlocks nothing on its own, and a changed
  character in the terms re-asks;
- **everything else reads as not agreed** — a missing key, a hand-edited value,
  a settings file the app could not read. Every failure mode fails closed.

It is also why it lives in the durable document and is flushed the moment it
changes: an agreement a deleted queue file could revoke would be re-asked on
nothing. And it lives in the **vault**, not beside the plugin's code, so a
library moved to another machine remembers what was on and what was agreed to.

One deliberate non-setting: `BackupOptions.delete_extras` is **not** stored.
Whether to delete files the library no longer has is the only irreversible action
in the backup feature, so it is chosen per run rather than remembered.

---

## The two files

`app/settings/document.py` is small and defensive, and both files go through it.

`load()` returns `{}` on **any** error, including a version mismatch. These are
convenience state and there is nothing worth recovering from a damaged one; the
cost of a bad read is that the window opens at its default size, or that a
preference is back at its default.

That is also the entire migration mechanism. `SESSION_VERSION` went to `2` when
the flat `settings` bag became the nested shape, and the old file was discarded
with no new code. The two documents deliberately do **not** share a version
constant — bumping the shape of one would otherwise silently discard the other.

`save()` collapses integer arrays onto one line, so a five-hundred-entry queue
does not produce a five-hundred-line file. It swallows write errors with a
warning: failing to save the queue must not take the app down on the way out.

The write differs by document, and that is the difference the split buys:

- **`settings.json` writes through `write_json_atomic()`** — a temporary file in
  the destination folder, then `os.replace()`. It carries the download consent
  record, the backup destination and the machine's separation configuration, and
  a torn write costs real state.
- **`session.json` writes in place** and swallows the error, which is right for
  state the app rebuilds by being used.

**One writer, one write path.** Everything in either document goes through
`SettingsStore`. A view model once kept its own copy of the session and saved
that, and the store's next flush wrote the old value back over it.

A `session.json` from 1.4.0 or older also holds `selected_gui`, the interface
that was chosen. Nothing reads it, and like any key the store does not know, it
is kept.

---

## Threading

Everything here runs on the **main thread**. `SettingsStore` is not thread-safe
and does not need to be: nothing on a worker thread reads or writes settings —
policy is read on the UI thread and passed into a worker as plain values.

---

## Invariants

| Invariant | Enforced by | Breaks how |
|---|---|---|
| The backend never interprets a `gui.*` value | Convention, stated in the module docstring | Presentation creeps back into the backend |
| QML cannot write the `app` or `plugins` scope | `SettingsStore.gui_set()` placing the key inside `gui.nocturne` | QML could turn a plugin on, or agree to its terms for the user |
| The two documents have independent lifetimes | Two files, two version constants, two dirty flags | A torn queue write revokes a plugin agreement |
| Coercion happens in the façade, not at the reader | The seven preference modules | Every reader gets to disagree about what `"3"` means |
| Consent fails closed on every malformed value | `PluginHost.has_consent()` comparing hashes | A hand-edited value counts as agreement |
| `document.load()` never raises | A bare `except` | A corrupt file stops the app starting |
| Unknown keys survive a write | `SettingsStore` holding whole documents and writing them back | A newer build's keys are wiped by an older one |
| Only one registration of the QML singleton per process | The guard in `register_settings_singleton()` | Every QML file compiled before the second registration stops loading |

---

## Where to change what

| I want to… | Do this |
|---|---|
| Add a backend preference to an existing feature | A key constant, a default, and a typed property in that feature's façade. Nothing else |
| Add a preference for a new feature | A new module in `app/settings/`, named for the feature. Construct it in `create_service_registry()` after `SettingsStore` |
| Expose it to QML | A property and a setter on the relevant view model, plus an entry in `docs/VIEWMODELS.md`. Do **not** route it through `settingsVM` — that channel is the GUI's own state |
| Add GUI state | Nothing. It is the GUI's — `settingsVM.setValue()` for a preference, `setSessionValue()` for where the user was |
| Change what is persisted at shutdown | `persist_app_state()` in `app/bootstrap.py`; for the queue, `app/queue/session.py` |
| Store a path outside the vault | An absolute path in a façade. `ExportSettings.directory` and `BackupSettings.directory` are the precedents, and both say why absolute is right |

Full recipe: [Add a settings toggle](../../guides/add-a-settings-toggle.md).

---

## Tests

| File | What it pins |
|---|---|
| `tests/test_settings_documents.py` | The split: which document a key lands in, that each survives the other's corruption, that no key a GUI supplies reaches the `app` scope, and that what older versions left is ignored and kept |
| `tests/test_settings_tabs.py` | Every façade: defaults, coercion, clamping, round-trip |
| `tests/test_plugin_consent.py` | Consent recorded as a hash, changed terms asking again, and a GUI unable to write the `plugins` scope |
| `tests/test_queue_session.py` | Queue and history persistence and restore |
| `tests/test_audio_device.py` | The saved output device, including when it has gone |
