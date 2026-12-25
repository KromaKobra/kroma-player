# Plugins — `app/plugins/`

Read this if you are changing how Kroma finds, starts, talks to or trusts a
plugin — or anything that reads or writes an external id.

**Prerequisites:** [Components](README.md) ·
[Threading](../cross-cutting/threading.md) ·
[ADR 0015](../decisions/0015-online-features-are-out-of-process-plugins.md) ·
[ADR 0025](../decisions/0025-plugins-run-inside-kroma.md).
Writing a plugin rather than changing the host? [Plugin API](../../PLUGIN_API.md).

---

## Responsibility

This package discovers plugins and reads their manifests without running them, installs
and removes them, and decides which are allowed to run. A plugin can have two parts, and
each has its own half of the package:

- **In the background**, a process of its own. Everything Kroma does online happens in
  one. This package starts and stops it, speaks the protocol, and turns its answers into
  the provider calls the rest of the application makes.
- **Inside Kroma**, code and interface files that change what Kroma does and looks like.
  See [Inside Kroma](#inside-kroma).

It also keeps every external id a plugin returns: `external_ids.py` is the only way to
one.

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
    installer["installer.py<br/><i>in, out, and at the next launch</i>"]
    package["package.py · signing.py<br/><i>reading a .kpp, and who vouches for it</i>"]
    inside["inside.py · functions.py · interface.py<br/><i>InsidePlugins — what runs inside Kroma</i>"]
    ids["external_ids.py<br/><i>every id write</i>"]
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
  inside --> host
  host --> manifest
  host --> store
  process -->|"stdin / stdout"| child
  installer --> package
  package --> manifest
  host --> installer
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
| `app/plugins/external_ids.py` | Where ids are kept, and the rules for writing one. The only module that names their tables |
| `sdk/python/kroma_package.py` | The other end of a `.kpp`: compiles a folder, writes the package and signs it. Used by `build-kpp` and `sign-kpp` in the plugins repository, not imported by Kroma |
| `app/plugins/parts.py` | `read_parts()`: what a plugin's folder holds, and `parts_of()`: the same from a package's list of files. `needs_restart()`: whether turning it on waits for the next launch |
| `app/plugins/inside.py` | `InsidePlugins`: loads the plugins that run inside Kroma, switches them off, and says what the next launch will change |
| `app/plugins/functions.py` | `wrap()`: a plugin's function around one of Kroma's |
| `app/plugins/interface.py` | `InterfaceStack`: a plugin's files in the place of those in `gui/` |
| `app/plugins/kroma_object.py` | `Kroma`: what a plugin's `activate(kroma)` is given |
| `app/plugins/launch_guard.py` | `LaunchGuard`: a note that a launch with plugins inside is under way, so that one that never finished is noticed |
| `app/plugins/package.py` | `open_package()` and `unpack()`: the `.kpp` format, with every name, size and hash checked. `built_for_problem()`: whether compiled code can run here |
| `app/plugins/signing.py` | `trust()`: who vouches for a package. `KROMA_KEYS`: the public keys Kroma trusts |
| `app/plugins/installer.py` | `inspect()`, `install()`, `uninstall()`, `sweep_leftovers()`. `finish_pending()` does what had to wait for a restart, and `read_note()` says what is known of an installed package |
| `app/plugins/programs.py` | Whether a program a plugin requires is installed, and how old it is |
| `app/plugins/paths.py` | Where plugin code, plugin data and per-request temp folders live |
| `app/plugins/icons.py` | `PluginIconProvider` — `image://plugin/<id>/<file>`, path-checked |
| `app/plugins/source_worker.py` | `TrackSourceWorker` — one page of one query to a track source, off the UI thread, tagged with the request it answers |

---

## External ids — `external_ids.py`

A plugin speaks of ids as `provider:kind` keys (`youtube:video`), and declares the kinds
it deals in. The library keeps them in one table for each entity (`track_external_ids`,
`artist_external_ids`, `album_external_ids`), as rows of `(owner, provider, kind, value)`.
Any kind can be declared, and a new one needs nothing from the core.

Every write goes through `write()`, `clear()` or the services that call them,
and three rules hold for all of them:

1. **A provider never clears an id.** `write()` refuses an empty value. Only an
   explicit `clear()` — the editors, when the user empties a field — removes one.
2. **A unique id belongs to one row.** `conflict()` is asked first; a value
   another row holds is refused, never moved.
3. **Ingestion fills, never overwrites.** `fill_only=True` is what import and
   download pass, so a re-import of a track cannot replace the id it has.

Reading is `read()` for one ORM object, `read_many()` for a list of rows,
`outer_join()` + `joined_pair()` inside a `select`, and `lookup_values()` + `lookup()` /
`lookup_rows()` for "which library rows already have these ids" — a row's own ids first,
then its alternates.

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

## Packages

A `.kpp` begins with `KROMAKPP` and two lengths, then a header, the signatures and the
contents. The header is JSON and holds the manifest, what the package was built for, and the
path, size and SHA-256 of every file. So the install screen needs nothing but the header,
and a signature over the header covers every file.

```mermaid
flowchart LR
  open["open_package()<br/><i>format, manifest, names, sizes</i>"]
  signed["trust()<br/><i>made, endorsed or nobody</i>"]
  ours{"a kroma. id<br/>without 'made'?"}
  built["built_for_problem()<br/><i>this Python, this Qt?</i>"]
  screen["the install screen"]
  unpack["unpack()<br/><i>every hash, in a staging folder</i>"]
  note["kpp.json<br/><i>trust and built_for</i>"]
  place["renamed into place<br/><i>or kept for the next launch</i>"]
  open --> signed --> ours -->|no| built --> screen --> unpack --> note --> place
  ours -->|yes| refused(["refused"])
```

- **What a package changes comes from its files and its manifest's `functions`**, through
  `parts_of()`, and not from what it says about itself.
- **`kpp.json`** is written into the plugin's folder by `install()`, over any that the package
  brought along. At every launch the host reads `built_for` from it, because an update of
  Kroma may come with another Python. The plugin is then listed with the reason, and none of
  its code is imported.
- **A plugin from `KROMA_PLUGIN_DIR`** has no package, and none of this applies to it.
- **Signatures are Ed25519**, checked in plain Python in about 2 ms. Kroma has only the
  public half of the key. One by a key it does not know counts for nothing. One by a key it
  does know has to fit, or the package was changed.

A frozen Kroma ships the whole standard library, in both of its executables, because nothing
at build time can see what a plugin will import. `scripts/smoke-plugin` runs a compiled
plugin inside every release build.

---

## Inside Kroma

A plugin with an `inside/` folder has code that Kroma imports, and one with an
`interface/` folder has files that take the place of Kroma's. `InsidePlugins` loads both
at launch, in this order, plugin by plugin in order of id:

```mermaid
flowchart LR
  prepare["prepare()<br/><i>import, wrap functions</i>"] --> services["Kroma builds<br/>its services"]
  services --> activate["activate()<br/><i>each plugin's activate(kroma)</i>"]
  activate --> attach["attach()<br/><i>compile and place files</i>"]
  attach --> window["the window loads"]
  window --> ready["window_ready()"]
```

- **Functions are wrapped before the services exist**, because a signal connected earlier
  keeps calling the original. `prepare()` is therefore called in the middle of
  `app/bootstrap.py`, and `activate()` at its end.
- **Interface files** go through `InterfaceStack`, a Qt URL interceptor. It is installed only
  when a plugin has something for it. Every `.qml` file is compiled by itself first, and a
  plugin with one that does not compile is left out.
- **A plugin that fails is left out whole**, with the reason as its problem in
  `PluginHost`. If the window still does not load, `window_failed()` takes every replaced
  file out and it is loaded once more.
- **Three errors in one session** switch off its functions, events, commands and pages. What its
  interface files drew stays on the screen, because taking it away would mean loading the
  window again.
- **A launch that never finished** is noticed by `LaunchGuard`. It writes `.starting` in the
  plugins folder before the first plugin's code runs, and removes it five seconds after the
  window is up. If a launch finds the note of another one, it leaves out every plugin that runs
  something in Kroma, and the window asks: **Try again** or **Turn off**. Plugins with only
  pages count, because a page that was open is opened again by every launch.

### Pages

A page that a plugin declares becomes one of the window's own, so everything that works with
pages works with it: panels, windows, history and saved workspaces.

```mermaid
flowchart LR
  vm["pluginsVM.pages<br/><i>and hiddenPages</i>"] --> set["Workspace.setPlugins()<br/><i>a number for this session</i>"]
  set --> dock["DockShell<br/><i>sidebar, layouts, routes</i>"]
  vm --> draw["PluginPages.qml<br/><i>draws each one</i>"]
  draw --> opened["pluginsVM.pageOpened()"]
```

- **A page is saved by its id**, `<plugin>/<page>`. Its number in a route is given when it is
  first seen and never to another page, but is a different one in the next session.
- **When its plugin goes off** `Workspace.exists()` is false for it, and `LiveRoutes` treats
  every panel that shows it like one whose album was deleted. A saved layout that names it
  still opens, with another page in its place.
- **A page's file is loaded from Python before the window draws it**, in
  `InsidePlugins.page_opened()`. Qt loads QML on a thread of its own, which asks
  `InterfaceStack`, which is Python. If the window needs a new file while Python holds its lock
  and waits for the window, both wait for good. Signals, timers and the user's clicks let go
  of the lock. `endInsertRows()`, `endRemoveRows()` and setting a QML property from Python do
  not. **Keep this in mind for any file of Kroma's that is loaded late.**
- **Nothing in this package holds the QML engine.** If something does, it outlives the
  window's parts when Kroma quits, and each of them logs an error.

### Menu commands

An action with `run` names a function in `inside/`. It is looked up when the plugin is
switched on, so one that is not there leaves the plugin out. `pluginsVM.runAction()` calls it
on the main thread, and an error in it counts like any other.

### What waits for a restart

`needs_restart()` reads it from the plugin: a file in `interface/`, a name in
`functions`, or `"restart": true`. Such a plugin is held as it is, on or off, until the
next launch. The others go on and off at once.

A plugin whose files are in use, also by a page that was opened, cannot be replaced or removed
on the spot either. The
installer keeps the new version beside it, and `finish_pending()` puts it in place at the
next launch, before any plugin is looked for.

**Restart now** closes the window as the user would, unsaved edits and all, and
`app/system/restart.py` starts Kroma again once it has quit.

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

**What runs inside Kroma runs on the main thread.** `InsidePlugins` brings events and
answers there before it calls a plugin with them. A wrapped function is the exception: it
runs wherever Kroma calls the original.

---

## Invariants

- Nothing in the core names an online service;
  `tests/test_no_online_services_in_core.py` scans the code for it.
- A plugin's background part never writes to the database, the vault or a tag.
- Whatever a plugin does wrong at launch, Kroma has a window, and the Plugins tab in it is
  Kroma's own.
- Off, a plugin leaves nothing behind but its data: no wrapped function, listener or file.
- An id is only ever cleared by a user, in an editor.
- A disabled or uninstalled plugin's ids, settings and consent stay in the vault.
- No provider call on the UI thread.
- Nothing of a package is run, or written outside its staging folder, before every check has
  passed.

---

## Where to change what

| I want to… | Do this |
|---|---|
| Support a new kind of external id | Nothing here: a plugin declares it in its manifest |
| Give plugins something new in `activate(kroma)` | `Kroma` in `app/plugins/kroma_object.py`, with whatever takes it back in `InsidePlugins`, and the table in `docs/PLUGIN_API.md`. It is a promise from then on |
| Change what waits for a restart | `needs_restart()` in `app/plugins/parts.py` |
| Add a provider kind | `PROVIDER_KINDS` in `app/plugins/manifest.py`, a class and a registry accessor in `app/plugins/providers.py`, a worker that calls it, and the protocol method in `docs/PLUGIN_API.md` and the SDK |
| Add a manifest field | Parse it in `app/plugins/manifest.py`, refuse what would fail later, and document it in `docs/PLUGIN_API.md`. A new *required* field is a `PLUGIN_API_VERSION` bump |
| Change how a track source may be asked | A field on `TrackSourceDecl` and its parse in `_provides()` in `app/plugins/manifest.py`, read in `_read_sources()` and `_policy()` in `TrackSourceViewModel`. Default it to what a source that says nothing should get |
| Change how a plugin is started | `default_command()` in `app/plugins/host.py`, and `app/plugins/host_entry.py`. Keep source and frozen seeing the same `sys.path` |
| Change crash handling | `_ensure_started()`, `_startup_failed()` and `_on_exit()` in `app/plugins/host.py` |
| Change what a `.kpp` may contain | `open_package()` and the limits in `app/plugins/package.py`, and what writes one, `sdk/python/kroma_package.py`. If the packages of before no longer open, that is a `PLUGIN_API_VERSION` bump |
| Trust another key, or replace one | `KROMA_KEYS` in `app/plugins/signing.py`. What an old key signed is then unsigned, and a `kroma.` plugin has to be signed again |
| Ship another Python | `RELEASE_PYTHON` in `app/versions.py`, the release workflow, and a new build of every plugin |
| Add something to the Plugins tab | `PluginsViewModel`, then `gui/views/settings/tabs/PluginsTab.qml` |

---

## Tests

| File | What it pins |
|---|---|
| `tests/test_plugin_manifest.py` | Schema, ids, the API number, namespacing, regexes, actions, settings |
| `tests/test_plugin_package.py` | The format there and back, hostile names, sizes and hashes, damage |
| `tests/test_plugin_compile.py`, `tests/test_plugin_signing.py` | What compiling leaves in, and signatures: the standard's own vectors, a change anywhere, another key |
| `tests/test_plugin_install.py` | What is refused leaves nothing behind, who vouches for a plugin, another Python, atomic upgrade and rollback, uninstall while running |
| `tests/test_settings_plugins.py` | The install screen and a plugin's row |
| `tests/test_smoke_mode.py` | The check that `scripts/smoke-plugin` makes of a release, from source |
| `tests/test_plugin_process.py` | Out-of-order and concurrent replies, cancel, timeout, crashes, backoff, three-strikes disabling, idle stop, stdout pollution, EOF, the main-thread guard, safe mode |
| `tests/test_plugin_consent.py` | The hash, changed terms asking again, the three gates, the settings scope a GUI cannot write |
| `tests/test_external_ids.py` | Fill-only, uniqueness, the tag mirror, never cleared by a provider |
| `tests/test_plugin_toggle_preserves_data.py` | Off, uninstalled, a user's afternoon, reinstalled — every id, portrait and tag unchanged |
| `tests/test_import_no_plugins.py` | A plain install imports a folder with its own artwork and offers nothing online |
| `tests/test_no_online_services_in_core.py` | The scan |
| `tests/test_plugin_parts.py`, `tests/test_plugin_functions.py`, `tests/test_plugin_interface.py` | What a folder says, going around each kind of function, files over files over files |
| `tests/test_plugin_inside.py` | The `kroma` object, turning on and off, errors, what is taken back |
| `tests/test_plugin_launch.py`, `tests/test_plugin_launch_guard.py` | Real launches: with a puppet, with broken plugins, after a launch that never finished |
| `tests/test_plugin_restart.py`, `tests/test_restart.py` | What waits, and starting again |
| `tests/test_track_sources.py` | The declared policy, supersede and cancel, late answers, errors, retry, pages and the cap, the cache, unavailable sources |
| `tests/test_download_cap.py`, `tests/test_web_search_rows.py`, `tests/test_web_status_cell.py`, `tests/test_import_from_web.py` | One download at a time; source rows served from their own data; the status cell; pairing a row with a local file |

Process tests run the real fixture plugin, `tests/fixtures/plugins/echo/`,
through the real `host_entry.py`, and carry the `plugin_process` marker. Those for the
part inside Kroma run `tests/fixtures/plugins/puppet/`. Most
other tests use the fake providers in `tests/fakes/providers.py`, which answer
from dictionaries with no process at all.
