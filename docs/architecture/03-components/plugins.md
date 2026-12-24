# Plugins — `app/plugins/`

Read this if you are changing how Kroma finds, starts, talks to or trusts a
plugin — or anything that reads or writes an external id.

**Prerequisites:** [Components](README.md) ·
[Threading](../cross-cutting/threading.md) ·
[ADR 0015](../decisions/0015-online-features-are-out-of-process-plugins.md).
Writing a plugin rather than changing the host? [Plugin API](../../PLUGIN_API.md).

---

## Responsibility

Everything Kroma does online happens in a plugin, in another process. This
package is Kroma's half of that: it discovers plugins and reads their manifests
without running them, installs and removes them, decides which are allowed to
run, starts and stops their processes, speaks the protocol, and turns their
answers into the provider calls the rest of the application makes. And it owns
the one map from a plugin's external-id kinds onto the library's columns —
through which every id a plugin returns is written, and nothing else.

---

## What it owns

```mermaid
flowchart TB
  subgraph callers["Callers — app/importer/, view models"]
    workers["workers<br/><i>FetchAudioWorker, IdentifyWorker, TrackSourceWorker…</i>"]
    vms["view models<br/><i>pluginsVM, the editors, importVM, sourceVM</i>"]
  end

  subgraph pkg["app/plugins/"]
    registry["providers.py<br/><i>ProviderRegistry · the six provider kinds</i>"]
    host["host.py<br/><i>PluginHost — records, consent, lifecycle</i>"]
    process["process.py<br/><i>PluginProcess — one child, JSON-RPC</i>"]
    manifest["manifest.py<br/><i>plugin.json, validated</i>"]
    installer["installer.py<br/><i>.kpp in and out</i>"]
    ids["external_ids.py<br/><i>kinds ↔ columns, and every id write</i>"]
    programs["programs.py · paths.py · icons.py"]
  end

  child(["the plugin — host_entry.py + kroma_plugin + its main.py"])
  db[("library database")]
  store[("settings.json — plugins scope")]

  workers --> registry
  vms --> registry
  vms --> host
  registry --> host
  host --> process
  host --> manifest
  host --> store
  process -->|"stdin / stdout"| child
  installer --> manifest
  workers -->|"rows"| ids
  ids --> db
```

| File | What it is |
|---|---|
| `app/plugins/manifest.py` | `parse()` and `load_manifest()`: a `PluginManifest` with its `IdKind`s, provider declarations, import sources, actions and settings. Everything refused is refused here, at install, where the author sees it |
| `app/plugins/host.py` | `PluginHost`. One `PluginRecord` per plugin found; enabled state, consent and settings in the settings store's `plugins` scope; lazy start, idle stop, crash backoff, startup-crash disabling; safe mode; the job list behind `pluginsVM.jobs` |
| `app/plugins/process.py` | `PluginProcess`: the child, a writer thread, a reader thread, a stderr thread, and `call()` — which blocks a *worker* thread until the answer, a cancel, a timeout or a crash |
| `app/plugins/host_entry.py` | The plugin's interpreter's first file. Imports nothing from `app`; puts the plugin, its `lib/` and the SDK on the path and runs `main.py`. In a release it also hides the folders Kroma's own packages leave in the shared `_internal`, which Python would import as empty packages |
| `sdk/python/kroma_plugin.py` | The plugin's end of the protocol. Shipped to plugins, not imported by Kroma |
| `app/plugins/providers.py` | The six provider kinds as Python objects, `ProviderRegistry` that hands them out in the user's order, and the translation between protocol rows and core rows |
| `app/plugins/external_ids.py` | The id map. The only module that names a column an id lives in |
| `app/plugins/installer.py` | `inspect()`, `install()`, `uninstall()`, `sweep_leftovers()` — `.kpp` zips, checked before anything is written |
| `app/plugins/programs.py` | Whether a program a plugin requires is installed, and how old it is |
| `app/plugins/paths.py` | Where plugin code, plugin data and per-request temp folders live |
| `app/plugins/icons.py` | `PluginIconProvider` — `image://plugin/<id>/<file>`, path-checked |
| `app/plugins/source_worker.py` | `TrackSourceWorker` — one page of one query to a track source, off the UI thread, tagged with the request it answers |

---

## The id map — `external_ids.py`

A plugin speaks of ids as `provider:kind` keys (`youtube:video`). The library
keeps them in columns it already had, and `_SLOTS` is the map:

| Entity | Key | Column | Unique | Identity | Tag |
|---|---|---|---|---|---|
| track | `youtube:video` | `tracks.youtube_id` | yes | yes | `YOUTUBEID` |
| track | `youtube:instrumental-video` | `tracks.instrumental_youtube_id` | no | no | |
| artist | `youtube:channel` | `artists.youtube_id` | yes | yes | |
| album | `youtube:release` | `albums.youtube_id` | yes | yes | |

No schema migration and no vault bump were needed for plugins, and a kind with
no slot is refused by the manifest. Adding a kind is adding a column and a row
here — the decision a migration deserves, made once, rather than a plugin
being able to make it.

Every write goes through `write()`, `clear()` or the services that call them,
and three rules hold for all of them:

1. **A provider never clears an id.** `write()` refuses an empty value. Only an
   explicit `clear()` — the editors, when the user empties a field — removes one.
2. **A unique id belongs to one row.** `conflict()` is asked first; a value
   another row holds is refused, never moved.
3. **Ingestion fills, never overwrites.** `fill_only=True` is what import and
   download pass, so a re-import of a track cannot replace the id it has.

Reading is `read()` for an ORM object, `columns()` + `read_row()` for a
`select`, and `lookup_values()` + `lookup()` / `lookup_rows()` for "which
library rows already have these ids" — a row's own ids first, then its
alternates, one query per kind however many values.

**What the user sees is a separate question.** Ids are always read and always
kept; whether a GUI is *shown* one depends on whether an enabled plugin declares
its kind. That filtering happens at paint time — `app/library/identity.py`
derives `externalIds`, `externalUrl` and `sourceLabel` from the raw ids and the
current declarations — so turning a plugin off hides its ids and turning it
back on brings them back, without anything having been written.

---

## The host — `host.py`

**A plugin is usable** when it was found, its manifest parsed and is compatible,
it is enabled in this vault, safe mode is off, and — if it has terms — the user
has agreed to the current text. `usable()` asks all of that; `active()` is the
cached list of usable manifests, cleared by any change and announced as
`plugins_changed` (forwarded to the event bus as `plugins.changed`).

**Discovery** reads the installed plugins folder, then `$KROMA_PLUGIN_DIR`
(development copies, loaded in place), then adds a `missing` record for any
plugin this vault has enabled that is not on this computer — so the user is told
rather than the feature silently vanishing. An installed folder whose name is
not its manifest's id is refused.

**Lifecycle.** Started on first use, under a per-plugin lock so two workers
asking at once start one process. `initialize` must answer within
`INITIALIZE_TIMEOUT`. Stopped after `IDLE_SECONDS` without a call, on disable,
on uninstall, and on shutdown — which `persist_app_state` in
`app/bootstrap.py` runs before anything else, and the updater runs before it
replaces the application.

**Crashes.** A plugin that dies fails every call in flight with
`PluginCrashed`. The next call restarts it, after a backoff of nothing the first
time and then doubling to a 30 s cap. Three failed starts in a row disable it,
with the reason recorded and shown. A successful call resets the count.

**Consent** is stored as the SHA-256 of the consent file and the time of
agreement, and flushed immediately. Changed text means not agreed. Checked
three times: here before starting, by `AudioSource.get` before sending, and by
the SDK before running an `audio.get` handler.

**Safe mode** — `--safe-mode` on the command line or `KROMA_SAFE_MODE` in the
environment — makes every plugin unusable for the session without changing a
setting. The escape hatch for a plugin that takes Kroma down with it.

**Processes are contained.** Each child gets its own process group (a new
session on POSIX, `CREATE_NEW_PROCESS_GROUP` and a kill-on-close Job Object on
Windows), so stopping a plugin also stops whatever it started, and Kroma dying
takes them all with it.

---

## Providers — `providers.py`

What the rest of the application calls. Each wraps one plugin and one manifest
declaration, and every method takes a `should_stop` that becomes a protocol
`cancel`:

| Kind | Class | Used by |
|---|---|---|
| Track sources | `TrackSourceProvider.rows()` | `TrackSourceWorker`, for `TrackSourceViewModel` |
| Identity | `IdentityProvider.identify_file()` / `identify_row()` / `identify_entity()` | `ImportSearchWorker`, `IdentifyWorker` |
| Metadata | `MetadataProvider.get()` / `album_tracks()` | `RefreshWorker`, `AlbumTracksWorker` |
| Artwork | `ArtworkProvider.get()`, through `first_artwork()` | enrichment, `RefreshWorker`, `IdentifyWorker` |
| Audio | `AudioSource.get()` | `fetch_audio()` in `app/importer/fetch.py` |
| Import sources | `ImportSourceProvider.resolve()` | `ImportSourceWorker` |

`ProviderRegistry` hands them out — enabled plugins only, in the order
`set_provider_order()` recorded per kind — and re-announces `changed` whenever
the host's set changes. `audio_source_for()` picks the first source that accepts
one of a row's ids; `audio_keys()` is the set of keys anything can fetch by,
which is what makes an import row `download` rather than `unavailable`.

A plugin sends and gets the core's own row, so nothing is translated.
`checked_row()` keeps what a row holds and only the ids of kinds the plugin
declares, and `sent_row()` picks what a plugin is told.
`returned_file()` refuses any path a plugin returns that is not inside the
folder it was given.

---

## Track sources

A plugin can declare a **track source** in `provides.trackSources`, with a title
and an icon: something that takes a query and answers with rows of recordings the library may or may not hold. The core knows nothing
about what is behind one — a catalogue across a network, a folder on a share,
a list the plugin keeps. It asks, shows the answer, marks the rows the library
already holds, and fetches a row in when told to. That is
`TrackSourceViewModel` in `app/viewmodels/track_source_view_model.py`, exposed
as `sourceVM`, and the page Nocturne draws for any source is
`gui/views/sources/SourceView.qml`.

**How a source is asked is the plugin's to say.** `TrackSourceDecl` carries it,
parsed from the manifest and refused at install when it makes no sense:

| Field | Default | Means |
|---|---|---|
| `minQuery` | 2 | Shorter queries are not sent |
| `pageSize` | 20 | Rows asked for at a time; `loadMore()` asks for the next |
| `maxRows` | 100 | The most a query is grown to; the last page asks only for what is left |
| `cacheSeconds` | 600 | How long an answer is reused for the same query; 0 never reuses one |
| `searchAsYouType` | false | Ask as the query changes, rather than only on `runSearch()` |

The defaults are what a source that says nothing gets — asked only when the
user submits, conservatively — and `sourceVM.sources` hands every field to the
GUI, so a page can say "type at least three characters" without guessing.
Nothing in the core assumes a network; a plugin with a network says so here.

**One request in flight.** Each carries a token; a newer one tells the running
worker to stop (the plugin is sent `cancel`), waits for its thread to go, and an
answer carrying any token but the latest is dropped — so a slow reply can never
land under newer text.

**Failure is a state, not a toast.** `state` is `idle searching results empty
error unavailable`, and `error` carries the plugin's own sentence. A plugin has
to *raise* when it cannot ask, rather than answer `[]`, or being offline reads
as "found nothing". A failed page keeps the rows already there and reports
`loadMoreError` beside them.

**A source that cannot be used is still listed.** `unavailableSources` comes
from `ProviderRegistry.unavailable_track_sources()`, which reads the manifests
of plugins that are off, waiting on their terms or crashed out,
with the host's reason (`PluginHost.unusable_reason()`) and whether the plugin
is switched on at all. Choosing one shows the reason instead of asking anything.

**Rows carry their own values.** A source row is not a `tracks` row, even when
the library holds the same recording: every field is served from the dict
`checked_row()` built, never from the row cache. `TrackService.find_owned()`
marks which library track each row already is — through `lookup_values()` in
`app/plugins/external_ids.py`, the one rule for "which ids name this
recording", which `reorder_from_release()` asks too. A row whose track is
deleted stays on the page and becomes fetchable again.

**Downloads run one at a time,** enforced in `downloadRow()`: every download
ends by writing through the one shared session, and two finishing together can
interleave their flushes. It refuses with a reason (`download_blocked`) when
nothing enabled can fetch the row or the plugin that could is waiting on its
terms. See [search-and-download](../04-workflows/search-and-download.md).
`sourceRow(uid)` hands a GUI the whole row, which is what pairing a local file
with it needs.

Each source keeps its own rows, query and selection, so moving between two
plugins' pages loses nothing. A source whose plugin goes away takes its rows
with it.

---

## Public surface

| To QML | Through |
|---|---|
| The plugin list, install, enable, consent, settings, order, actions, jobs, the upgrade notice | `pluginsVM` — `PluginsViewModel` in `app/viewmodels/plugins_view_model.py` |
| Which programs are needed and found | `dependenciesVM.programs` |
| Plugin pictures | `image://plugin/<id>/<file>` |
| Track sources, their rows and downloads | `sourceVM` — `TrackSourceViewModel` |
| Id fields in the editors | `externalIdFields`, `setExternalId()` on each editor; see `app/viewmodels/external_id_fields.py` |

The full member list is in [VIEWMODELS.md](../../VIEWMODELS.md).

---

## Threading

`PluginProcess.call()` **blocks**, so it raises `MainThreadCall` if called from
the UI thread. Every provider call is made from a worker (see
[Threading](../cross-cutting/threading.md)); the view models only start workers
and apply what comes back. The process's own reader, writer and stderr threads
are plain Python threads that never touch Qt. `PluginHost` signals are emitted
from whichever thread caused them and are delivered queued to the UI.

---

## Invariants

- Nothing outside `app/plugins/external_ids.py` names an id column or a
  service; `tests/test_no_youtube_in_core.py` scans the code for it.
- A plugin never writes to the database, the vault or a tag.
- An id is only ever cleared by a user, in an editor.
- A disabled or uninstalled plugin's ids, settings and consent stay in the vault.
- No provider call on the UI thread.

---

## Where to change what

| I want to… | Do this |
|---|---|
| Support a new kind of external id | A column (and migration) for it, then a `Slot` in `_SLOTS` in `app/plugins/external_ids.py`. Nothing else in the core changes |
| Add a provider kind | `PROVIDER_KINDS` in `app/plugins/manifest.py`, a class and a registry accessor in `app/plugins/providers.py`, a worker that calls it, and the protocol method in `docs/PLUGIN_API.md` and the SDK |
| Add a manifest field | Parse it in `app/plugins/manifest.py`, refuse what would fail later, and document it in `docs/PLUGIN_API.md`. A new *required* field is a `PLUGIN_API_VERSION` bump |
| Change how a track source may be asked | A field on `TrackSourceDecl` and its parse in `_provides()` in `app/plugins/manifest.py`, read in `_read_sources()` and `_policy()` in `TrackSourceViewModel`. Default it to what a source that says nothing should get |
| Change how a plugin is started | `default_command()` in `app/plugins/host.py`, and `app/plugins/host_entry.py`. Keep source and frozen seeing the same `sys.path` |
| Change crash handling | `_ensure_started()`, `_startup_failed()` and `_on_exit()` in `app/plugins/host.py` |
| Change what a `.kpp` may contain | `inspect()` and its limits in `app/plugins/installer.py` |
| Add something to the Plugins tab | `PluginsViewModel`, then `gui/views/settings/tabs/PluginsTab.qml` |

---

## Tests

| File | What it pins |
|---|---|
| `tests/test_plugin_manifest.py` | Schema, ids, the API range, namespacing, kinds with no column, regexes, actions, settings |
| `tests/test_plugin_install.py` | Hostile zips refused before anything is written, limits, atomic upgrade and rollback, uninstall while running |
| `tests/test_plugin_process.py` | Out-of-order and concurrent replies, cancel, timeout, crashes, backoff, three-strikes disabling, idle stop, stdout pollution, EOF, the main-thread guard, safe mode |
| `tests/test_plugin_consent.py` | The hash, changed terms asking again, the three gates, the settings scope a GUI cannot write |
| `tests/test_external_ids.py` | The map, fill-only, uniqueness, the tag mirror, never cleared by a provider |
| `tests/test_plugin_toggle_preserves_data.py` | Off, uninstalled, a user's afternoon, reinstalled — every id, portrait and tag unchanged |
| `tests/test_import_no_plugins.py` | A plain install imports a folder with its own artwork and offers nothing online |
| `tests/test_no_youtube_in_core.py` | The scan |
| `tests/test_track_sources.py` | The declared policy, supersede and cancel, late answers, errors, retry, pages and the cap, the cache, unavailable sources |
| `tests/test_download_cap.py`, `tests/test_web_search_rows.py`, `tests/test_web_status_cell.py`, `tests/test_import_from_web.py` | One download at a time; source rows served from their own data; the status cell; pairing a row with a local file |

Process tests run the real fixture plugin, `tests/fixtures/plugins/echo/`,
through the real `host_entry.py`, and carry the `plugin_process` marker. Most
other tests use the fake providers in `tests/fakes/providers.py`, which answer
from dictionaries with no process at all.
