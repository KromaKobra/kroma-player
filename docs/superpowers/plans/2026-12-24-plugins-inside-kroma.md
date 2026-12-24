# Plugins Inside Kroma Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Plugins that can add to, change or hide any part of Kroma, installed from a compiled and signed `.kpp`.

**Architecture:** A plugin is a folder with up to three parts: Python that runs inside Kroma, interface files that take the place of Kroma's, and today's background process. Kroma wraps functions before it builds its services and swaps interface files with a Qt URL interceptor. The original always stays underneath. A `.kpp` becomes a container of Kroma's own, holding bytecode and a signed header.

**Tech Stack:** Python 3.12 in releases (3.15 in the local `.venv`), PySide6 6.12.1, QML, pytest, PyInstaller, `openssl` for signing.

**Spec:** [the design](../specs/2026-12-24-plugins-inside-kroma-design.md). Read it first. This plan says how, and the design says why.

## Phases

| | Phase | Tasks | Done when |
|---|---|---|---|
| 1 | Clean break | 1–4 | Both official plugins work with one version number and one kind of row |
| 2 | Inside Kroma | 5–11 | A puppet on the player bar moves to the beat, and a broken one leaves Kroma running |
| 3 | The package | 12–17 | A signed, compiled puppet installs in a release build on Windows and Linux |
| 4 | Shortcuts | 18–20 | A plugin's page opens in a panel and a window, and survives a restart |

Stop after each phase so the owner can try it and commit. **Do not release between phases 1 and 3**, or users replace their plugins twice.

## Global Constraints

- **Never commit.** The owner commits everything. No AI attribution anywhere. Where the skills say "commit", run the checks and move on.
- Tests run offscreen. Never set `KROMA_TEST_ONSCREEN=1` without asking the owner.
- Run plain tests with `.venv/bin/python -m pytest -q -m "not gui"`, and GUI tests with `.venv/bin/python scripts/test-gui <files>`, which gives each file its own process.
- No new dependency, in Kroma or in a plugin.
- Kroma ships nothing for a particular plugin, and names none in its code.
- `PLUGIN_API_VERSION` is `15`, and a plugin's `api` must equal it.
- The refusal text is exactly: `Made for a different version of Kroma. Install a version made for this one.`
- With no plugin that runs inside Kroma, a launch does no extra work: no interceptor, no wrapping, no marker file.
- A plugin may never replace `views/settings/tabs/PluginsTab.qml` or `components/dialogs/ConsentDialog.qml`, or wrap anything in `app.plugins`.
- Paths in plugins and packages use `/` on every system.
- `kroma-player-plugins` below is the repository beside this one.
- After any change to docs, `scripts/check-docs --quiet` reports no problem that it did not report before. This plan names files that do not exist yet, so its own lines do not count.

## Review Focus

1. **A plugin folder with spaces or non-English letters in its path** (a Windows user name): its interface files still load. Pinned in Task 7.
2. **Two plugins wrap the same function and one of them fails**: the other still runs, and the original runs once. Pinned in Task 6.
3. **The plugins folder cannot be written** (full disk, read-only): Kroma still starts, plugins included. Pinned in Task 9.
4. **A plugin is updated or removed while its interface is on screen**: parts of it that load later still find their files. Pinned in Task 10.
5. **A Kroma update brings a new Python**: a compiled plugin is refused with a reason, and Kroma starts. Pinned in Task 15.

---

# Phase 1: Clean break

### Task 1: One version number

**Files:**
```
Modify: app/versions.py, app/plugins/manifest.py, app/plugins/installer.py, app/plugins/host.py
        app/viewmodels/plugins_view_model.py, gui/views/settings/tabs/PluginsTab.qml
        docs/architecture/cross-cutting/versioning.md, docs/architecture/03-components/plugins.md, docs/PLUGIN_API.md
Test:   tests/test_versions.py, tests/test_plugin_manifest.py, tests/test_plugin_install.py
        every fixture with "api": 13 or 14, and "api" in tests/fakes/providers.py
```

**Interfaces:**
- Produces: `PLUGIN_API_VERSION = 15`; `MADE_FOR_ANOTHER: str` in `app/plugins/manifest.py`. `parse` raises `PluginManifestError(MADE_FOR_ANOTHER)`, with no path in front.
- Removes: `MIN_PLUGIN_API_VERSION`, `KPP_FORMAT_VERSION`, `MIN_KPP_FORMAT_VERSION`, their keys in `version_report`, `is_compatible`, `incompatibility_reason`, `_read_record`, `KPP_RECORD`, and `compatible` in what `inspect` returns.

- [x] **Step 1: Write the failing tests**

```python
@pytest.mark.parametrize("api", [13, 14, 16])
def test_only_this_version_is_read(api):
    with pytest.raises(PluginManifestError) as refused:
        parse(json.dumps({"api": api}))          # refused before anything else is looked at
    assert str(refused.value) == MADE_FOR_ANOTHER

def test_an_old_installed_plugin_is_listed_with_the_reason(tmp_path, monkeypatch):
    # an installed folder "test.echo" whose manifest says api 14
    record = host.record("test.echo")
    assert record.manifest is None and record.error == MADE_FOR_ANOTHER
    assert host.unusable_reason("test.echo") == f"test.echo: {MADE_FOR_ANOTHER}"
```

In `tests/test_versions.py`, drop the plugin and `.kpp` rows of `CONTRACTS` and the two tests about the oldest supported API, and assert that `min_plugin_api`, `kpp_format` and `min_kpp_format` are not in the report.

- [x] **Step 2: Run them.** `.venv/bin/python -m pytest -q tests/test_versions.py tests/test_plugin_manifest.py tests/test_plugin_install.py` fails on the new tests.
- [x] **Step 3: Implement.** `parse` checks `api` right after "must contain a JSON object". The installer no longer reads `kpp.json`. In `unusable_reason`, a record with an error answers `f"{name}: {error}"` before the "is not installed" check. In the install dialog, remove the label and the `enabled` binding that read `compatible`. In the docs, remove the constants and functions that went.
- [x] **Step 4: Run the whole plain suite.** It passes.

### Task 2: A smaller manifest

**Files:**
```
Modify: app/plugins/manifest.py, app/plugins/providers.py, app/plugins/host_entry.py
        app/viewmodels/plugins_view_model.py, docs/PLUGIN_API.md, docs/architecture/03-components/plugins.md
Test:   tests/test_plugin_manifest.py, tests/test_plugin_host_entry.py, tests/test_track_sources.py
        tests/fakes/providers.py, tests/fixtures/plugins/echo/plugin.json
```

**Interfaces:**
- Produces: `TrackSourceDecl.icon: str`, and `label` is now required. `provides_kind("importSources")` is true when `contributes.importSources` has entries.
- Removes: `backend` (`runtime`, `main`), `homepage`, `PageDecl`, `PluginManifest.pages`, `contributes.pages`, `provides.importSources`, ids written `<plugin>/<name>`, programs written as a bare name. `TrackSourceProvider` loses its `page` argument.

- [x] **Step 1: Write the failing tests.** One refusal each, matching on the quoted words: `provides.importSources` ("unknown provider kind"), a contributed id with a `/` ("without the plugin's name"), a program given as text ("must be an object"), a track source without a `label`. Then:

```python
def test_a_track_source_carries_its_own_title_and_icon():
    manifest = _parse(provides={"trackSources": [{"id": "search", "query": True, "label": "Fake Music", "icon": "globe"}]})
    source = TrackSourceProvider(None, manifest, manifest.track_sources[0])
    assert (source.label, source.icon) == ("Fake Music", "globe")
```

- [x] **Step 2: Run them and see them fail.**
- [x] **Step 3: Implement.** The entry file is always `main.py`, so `host_entry.py` stops reading the manifest. It runs `main.pyc` when there is no `main.py`, which Task 13 needs. Contributed ids are still stored as `<plugin>/<name>`.
- [x] **Step 4: Run the plain suite, `scripts/test-gui tests/test_settings_plugins.py tests/test_search_page_qml.py`, and `python scripts/smoke-plugin-host`.** All pass.

### Task 3: One kind of row

**Files:**
```
Modify: app/plugins/providers.py, tests/fixtures/plugins/echo/main.py, docs/PLUGIN_API.md
        docs/architecture/03-components/plugins.md, docs/architecture/04-workflows/search-and-download.md
        docstrings in app/viewmodels/import_view_model.py and app/services/track_service.py
Test:   tests/test_external_ids.py, tests/test_artist_order.py, tests/test_track_sources.py
        and every other test that builds a protocol row
```

**Interfaces:**
- Produces, in `app/plugins/providers.py`:

```python
def checked_row(row: Mapping[str, Any], manifest: PluginManifest) -> Dict[str, Any]
def checked_ids(ids: Any, manifest: PluginManifest, entity: str) -> Dict[str, Any]
def checked_entity(answer: Mapping[str, Any], manifest: PluginManifest, entity: str) -> Dict[str, Any]
def sent_row(row: Mapping[str, Any]) -> Dict[str, Any]
def sent_file(probed: Any) -> Dict[str, Any]
```

- On the wire, a row has Kroma's own keys: `title`, `artist` (text), `album`, `duration`, `release_date`, `external_ids` (`{"provider:kind": value}`), `alternate_ids` (`{"provider:kind": [values]}`), `artwork_urls`, `cover_url`, `artist_refs`, `album_ref`, and optionally `isrc`, `genres`, `bpm`, `musical_key`, `copyright_text`. A file has `path`, `name`, `title`, `artist`, `album`, `duration`, `release_date`, `external_ids`, `from_csv`.
- In requests and answers, the parameter `externalIds` becomes `external_ids`. All other parameter names stay.
- Removes: every function with `_protocol` in its name.

- [x] **Step 1: Write the failing tests.** `FAKE_MANIFEST` and `row` come from `tests/fakes/providers.py`.

```python
def test_a_plugins_row_is_kromas_row():
    sent = {"title": "Song", "artist": "Tyler, The Creator, B", "album": "Al", "duration": "201",
            "release_date": "2019", "external_ids": {"fake:video": "abcdefghijk", "evil:x": "1"},
            "alternate_ids": {"fake:video": ["zzzzzzzzzzz"]}, "artwork_urls": ["big", "small"],
            "artist_refs": [{"name": "B", "external_ids": {"fake:channel": "UC1", "evil:x": "1"}}, {"name": ""}],
            "album_ref": {"name": "Al", "external_ids": {"fake:release": "MPRE1"}}, "isrc": "X", "bpm": ""}
    assert checked_row(sent, FAKE_MANIFEST) == {
        "title": "Song", "artist": "Tyler, The Creator, B", "album": "Al", "duration": 201,
        "release_date": 20190000, "external_ids": {"fake:video": "abcdefghijk"},
        "alternate_ids": {"fake:video": ["zzzzzzzzzzz"]}, "artwork_urls": ["big", "small"],
        "cover_url": "small", "artist_refs": [{"name": "B", "external_ids": {"fake:channel": "UC1"}}],
        "album_ref": {"name": "Al", "external_ids": {"fake:release": "MPRE1"}},
        "source_path": None, "provider": "test.fake", "isrc": "X"}

@pytest.mark.parametrize("field", ["external_ids", "alternate_ids", "artist_refs", "album_ref", "artwork_urls"])
@pytest.mark.parametrize("junk", ["text", 7, ["a"], {"a": 1}, None])
def test_junk_in_a_row_is_dropped_and_never_raises(field, junk):
    checked_row({"title": "Song", field: junk}, FAKE_MANIFEST)

def test_a_row_sent_to_a_plugin_is_plain_json():
    json.dumps(sent_row({**row("Song", "A", video="abcdefghijk"), "source_path": Path("/x"), "uid": 4}))
```

- [x] **Step 2: Run them and see them fail.**
- [x] **Step 3: Implement**, and rewrite the tests that build protocol rows. Replace the `Row` and `Requests` sections of `docs/PLUGIN_API.md` with the keys above.
- [x] **Step 4: Run the plain suite.** It passes. `grep -rnE "(from|to)_protocol" app tests docs/architecture docs/PLUGIN_API.md` finds nothing.

### Task 4: The official plugins

**Files (in kroma-player-plugins):**
```
Modify: plugins/fetch-audio/{plugin.json,README.md}, plugins/vocal-remover/{plugin.json,README.md}
        plugins/fetch-audio/fetch_audio/{rows,handlers,identify,engine}.py
        scripts/build-kpp (no more kpp.json), docs/DEVELOPING.md
Test:   both plugins' tests
```

**Interfaces:**
- Produces, in `rows.py`: `ext(kind, value) -> dict` giving `{"youtube:video": value}` or `{}`; `find(ids, kind) -> str`. `FileInfo.from_protocol` becomes `FileInfo.from_file`.

- [x] **Step 1: Change the tests** to the new row shape and to `api` 15, version `2.0.0` for both, a track source with `"icon": "globe"`, and no `backend`, `homepage`, `contributes.pages` or `provides.importSources`. Run `python -m pytest plugins/fetch-audio/tests` and then the same for `vocal-remover`. They fail.
- [x] **Step 2: Change the plugins** until both pass.
- [x] **Step 3: Build and install for real.** `scripts/build-kpp`, then start Kroma with `XDG_CONFIG_HOME` pointing at an empty folder, install both files and check they are listed without a problem.
- [ ] **Step 4: Phase check, by the owner.** With both installed: search YouTube Music, download a track, identify a local file, and make a backing track. An old `.kpp` is refused with the text above, and an old installed plugin shows it in Settings.

---

# Phase 2: Inside Kroma

### Task 5: Reading what a plugin has

**Files:**
```
Create: app/plugins/parts.py
Modify: app/plugins/manifest.py, app/plugins/host.py
Test:   tests/test_plugin_parts.py
```

**Interfaces:**
- Produces:

```python
@dataclass(frozen=True)
class PluginParts:
    background: bool             # main.py or main.pyc
    inside: bool                 # inside/__init__.py or __init__.pyc
    interface: tuple[str, ...]   # "components/playback/PlayerBar.qml", sorted; no .qmlc, .jsc or dotfiles

def read_parts(directory: Path) -> PluginParts
def needs_restart(manifest: PluginManifest, parts: PluginParts) -> bool
```

- `PluginManifest.functions: Mapping[str, str]`, `PluginManifest.restart: bool`, `PluginRecord.parts: PluginParts`.
- `needs_restart` is true with any interface file, any function, or `"restart": true`.

- [ ] **Step 1: Write the failing tests** for `load_manifest` on a folder, one per rule:

| Folder | Result |
|---|---|
| only `inside/__init__.py` | loads, `background` is false |
| only `interface/components/playback/PlayerBar.qml` | loads |
| none of the three, and nothing under `contributes` | refused, "has nothing in it" |
| `provides` something but no `main.py` | refused, names `main.py` |
| `functions` but no `inside/` | refused, names `inside` |
| `functions` key `app.plugins.host:PluginHost.usable` | refused, "Kroma's own plugin code" |
| `functions` key not `app.…:name`, or value not `module:name` | refused, quotes it |
| `interface/views/settings/tabs/PluginsTab.qml` or `interface/components/dialogs/ConsentDialog.qml` | refused, names the file |

- [ ] **Step 2: Run, fail, implement, pass.** `.venv/bin/python -m pytest -q tests/test_plugin_parts.py tests/test_plugin_manifest.py`

### Task 6: Going around a function

**Files:**
```
Create: app/plugins/functions.py
Test:   tests/test_plugin_functions.py
```

**Interfaces:**
- Produces:

```python
class MissingFunction(Exception): ...          # its text names the function

class Wrapped:
    enabled: bool
    def undo(self) -> None                     # for tests; the application only switches off

def wrap(target: str, hook: Callable, report: Callable[[Exception], None]) -> Wrapped
```

- [ ] **Step 1: Write the failing tests**, over classes and a module made in the test:
  - a method, a `@Slot`, a `classmethod`, a `staticmethod`, a Python property and a Qt `Property` are each wrapped; a Qt `Property` keeps its notify signal and stays writable, and QML reads the new value on an object made before
  - a method inherited from a base class is wrapped on the class named, and the base keeps its own
  - a module function is replaced in every loaded `app` module that imported it by name
  - `enabled = False` calls only the original
  - `wrap("app.queue.queue_manager:QueueManager.no_such", …)` raises `MissingFunction` naming it
  - and these four, which fix what happens on a failure:

```python
def test_a_hook_that_fails_first_still_gives_the_originals_result():  # original ran once, error reported
def test_a_hook_that_fails_after_the_original_does_not_run_it_again():  # original ran once, its result returned
def test_an_error_of_the_originals_own_reaches_the_caller_and_is_not_reported():
def test_two_plugins_on_one_function_and_the_upper_one_fails():
    # calls == ["lower", "original"], result is the lower one's, one error reported
```

- [ ] **Step 2: Run them and see them fail.**
- [ ] **Step 3: Implement.** Copy `_slots`, `__name__` and `__doc__` to the wrapper. Make the new property with the old one's `getter`, which keeps everything else. The call itself:

```python
def call(*args, **kwargs):
    if not wrapped.enabled:
        return original(*args, **kwargs)
    ran = []                                   # (result, error) for each run of the original
    def once(*a, **k):
        try:
            result = original(*a, **k)
        except Exception as error:
            ran.append((None, error))
            raise
        ran.append((result, None))
        return result
    try:
        return hook(once, *args, **kwargs)
    except Exception as error:
        if ran and ran[-1][1] is error:
            raise                              # the original's own, passed on by the hook
        report(error)
        if not ran:
            return original(*args, **kwargs)
        result, failed = ran[-1]
        if failed is not None:
            raise failed
        return result
```

- [ ] **Step 4: Run them.** They pass.

### Task 7: Taking the place of an interface file

**Files:**
```
Create: app/plugins/interface.py
Test:   tests/test_plugin_interface.py (GUI: asks for qt_app)
```

**Interfaces:**
- Produces:

```python
@dataclass(frozen=True)
class Layer:
    plugin_id: str
    folder: Path                 # the plugin's own folder
    files: frozenset[str]        # PluginParts.interface

class InterfaceStack(QQmlAbstractUrlInterceptor):
    def __init__(self, gui: Path, layers: Sequence[Layer]) -> None      # lowest first
    def intercept(self, url: QUrl, kind) -> QUrl
    def drop(self, plugin_id: str) -> None
    def check(self, engine: QQmlEngine) -> dict[str, str]     # plugin id to reason; drops those, clears the cache
    # with no layers it only answers @kroma/, which is what a plugin's page needs (Task 19)

def missing_files(gui: Path, layer: Layer) -> list[str]       # paths with nothing at them in gui/
```

- [ ] **Step 1: Write the failing tests**, over a small `gui/` in `tmp_path`:
  - with plugins `a.one` and `b.two` on one file, the page draws b around a around Kroma's
  - `@kroma/` from the lowest plugin gives Kroma's own file, and also for a file that plugin does not replace
  - a replaced `.js` file and a replaced theme singleton take effect
  - `check` on a file that does not compile names its plugin, drops it whole, and leaves the other working
  - a file in a plugin's `pages/` reaches Kroma's parts through `@kroma/`: what is below that plugin if it replaces files, and what is on screen if it does not
  - the same with no layers, on an engine that has already loaded something
  - the first test again in folders named `Plug ins – Zoë #1` and `50% off`

- [ ] **Step 2: Run them and see them fail.**
- [ ] **Step 3: Implement.** Compare paths as `QUrl.toLocalFile` gives them, for `gui` too. The `/./` marks an original so that it is not swapped a second time. Without it Qt reports a cyclic dependency. In a layer, `home` is the plugin's folder and `root` its `interface/`, both in that form. This code passed the tests above in a trial.

```python
def _below(self, rel, top, original):
    for layer in reversed(self._layers[:top]):
        if rel in layer.files:
            return f"{layer.root}/{rel}"
    folder, _, name = rel.rpartition("/")
    return "/".join(part for part in (self._gui, folder, "." if original else "", name) if part)

def intercept(self, url, kind):
    path = url.toLocalFile()
    if "/@kroma/" in path:
        head, _, rel = path.partition("/@kroma/")
        top = next((i for i, layer in enumerate(self._layers) if f"{head}/".startswith(f"{layer.home}/")), None)
        if top is None:                        # asked by a plugin that replaces nothing
            return QUrl.fromLocalFile(self._below(rel, len(self._layers), False))
        return QUrl.fromLocalFile(self._below(rel, top, True))
    if path.startswith(f"{self._gui}/") and "/./" not in path:
        rel = path[len(self._gui) + 1:]
        found = self._below(rel, len(self._layers), False)
        if found != path:
            return QUrl.fromLocalFile(found)
    return url
```

`check` compiles each layer's `.qml` files with `QQmlComponent` and ends with `clearComponentCache`.

- [ ] **Step 4: Run them.** `.venv/bin/python scripts/test-gui tests/test_plugin_interface.py` passes.

### Task 8: Running a plugin's own code

**Files:**
```
Create: app/plugins/kroma_object.py, app/plugins/inside.py
Modify: app/plugins/host.py, app/viewmodels/plugins_view_model.py
Test:   tests/test_plugin_inside.py, tests/fixtures/plugins/puppet/ (new fixture)
```

**Interfaces:**
- Consumes: `read_parts`, `needs_restart`, `wrap`, `MissingFunction`, `Layer`, `InterfaceStack`, `missing_files`.
- Produces:

```python
class PluginSettings(QObject):                 # kroma.settings
    changed = Signal()
    def get(self, key: str, default: Any = None) -> Any

class Kroma:                                   # what activate(kroma) gets
    settings: PluginSettings; data_dir: Path; log: logging.Logger      # logger "plugin.<id>"
    def on(self, event: str, function: Callable) -> None
    def call(self, method: str, params: Mapping | None = None, done: Callable[[Any, str], None] | None = None) -> None
    def expose(self, obj: QObject) -> None
    def service(self, name: str) -> Any        # LookupError naming it, when there is none
    def on_window(self, function: Callable[[QObject], None]) -> None

class InsidePlugins(QObject):                  # service name "inside_plugins"
    changed = Signal()
    def __init__(self, host: PluginHost, gui: Path) -> None
    def prepare(self) -> None                  # import inside/, wrap functions; before the services
    def activate(self, registry) -> None       # call each activate; after the services
    def part(self, plugin_id: str) -> QObject | None
    def report(self, plugin_id: str, error: Exception) -> None         # from any thread
    def switch_off(self, plugin_id: str, reason: str) -> None
```

- `PluginHost.set_problem(plugin_id: str, reason: str) -> None` lasts for the session, survives `discover`, makes the plugin unusable and shows as its `error`.
- `pluginsVM.part(id)` gives QML the exposed object, or `null`.
- `done(result, error)` runs on the main thread, and `error` is `""` when it worked.

- [ ] **Step 1: Write the fixture.** `test.puppet`: `inside/__init__.py` with `activate` that exposes a `QObject` with an `int` property `beats`; `inside/hooks.py` wrapping `app.queue.queue_manager:QueueManager.advance`, which adds one to it; `interface/components/playback/PlayerBar.qml` drawing an `Item` with `objectName: "testPuppet"` over `Kroma.PlayerBar`, from a file in `pages/`.
- [ ] **Step 2: Write the failing tests:**
  - two plugins that both have an `inside/hooks.py` each run their own, and `from . import hooks` works
  - a wrap, an event listener and an exposed object all work after `prepare` and `activate`
  - an `activate` that raises, an import that fails, a function that is not in Kroma, and an interface path that is not in `gui/` each leave that plugin with no wrap, listener, object or layer, and with the reason as its problem, while a good plugin beside it still runs
  - a plugin that is off, or waiting on its terms, or in safe mode is never imported
  - `kroma.call` does not block the main thread and answers on it
  - three errors in a session switch off its functions and events and emit `plugin_crashed` once, also when they come from a worker thread
  - a listener is gone from the event bus after `switch_off`
- [ ] **Step 3: Run them and see them fail.**
- [ ] **Step 4: Implement.** Load `inside/` as a package named `inside:<id with . as />`, with `spec_from_file_location` and its folder as the search location. Go through plugins in order of id, so the last is the outermost wrap and the top layer. `report` only counts and logs on the calling thread. Switching off goes through a queued signal.
- [ ] **Step 5: Run them.** They pass.

### Task 9: Starting Kroma with plugins inside

**Files:**
```
Create: app/plugins/launch_guard.py
Modify: app/bootstrap.py, app/main.py, app/smoke.py, app/plugins/{inside,paths}.py
Test:   tests/test_plugin_launch_guard.py, tests/test_plugin_launch.py (GUI)
```

**Interfaces:**
- Produces:

```python
class LaunchGuard:                             # the file is plugins_root() / ".starting"
    def failed(self) -> list[str]              # ids that were on when a launch never finished
    def begin(self, plugin_ids: Sequence[str]) -> None
    def good(self) -> None

# InsidePlugins gains:
def __init__(self, host, gui, guard: LaunchGuard) -> None
held_back: list[str]                           # what guard.failed() said, for this launch
def attach(self, engine) -> None               # after the import paths are set
def window_failed(self, engine) -> bool        # True when it is worth loading again
def window_ready(self, window: QObject) -> None

# app/main.py
def _load_nocturne(engine, inside: InsidePlugins | None = None) -> bool
```

- [ ] **Step 1: Write the failing tests**
  - `LaunchGuard`: a file with a dead process id gives its plugins; with a living one it gives `[]`, and `begin` and `good` leave the file alone; with this process's own id it gives its plugins, because a restart can keep the id; so does a file older than two minutes, because ids are used again after the computer restarts; a damaged file gives `[]`; `begin` and `good` never raise when the folder cannot be written
  - with plugins held back, nothing inside Kroma is imported, and the file stays until someone decides
  - `test_plugin_launch.py`, one engine per test: the puppet is on the player bar and a wrapped `advance` reaches it; with no plugin inside, no interceptor is added and no file is written; a plugin that breaks the window by a bad `.js` file is left out with a reason, and the window still loads; a function given to `kroma.on_window` gets the window
- [ ] **Step 2: Run them and see them fail.**
- [ ] **Step 3: Implement.** In `create_service_registry`, build `InsidePlugins` and call `prepare` right after the provider registry, and `activate` as the last thing. `_load_nocturne` sets both import paths, attaches, then loads. If that fails and `window_failed` says so, it loads once more **with the same engine**: `window_failed` takes the interceptor off, clears the component cache, and calls `set_problem` for every plugin that replaced a file. A second engine does not work, because the first one deletes the image providers. The check for a living process is `_pid_alive` in `app/plugins/paths.py`: drop its underscore and use it. Never use `os.kill` for this on Windows, where it ends the process. Call `good` 5 seconds after the window is up and on `aboutToQuit`.
- [ ] **Step 4: Run them,** then `scripts/test-gui tests/test_quilt_shell.py tests/test_smoke_mode.py` and the plain suite. All pass.

### Task 10: Restarting when it is needed

**Files:**
```
Create: app/system/restart.py
Modify: app/plugins/{inside,host,installer}.py, app/viewmodels/plugins_view_model.py, app/main.py
        gui/main.qml, gui/views/settings/tabs/PluginsTab.qml
Test:   tests/test_plugin_restart.py, tests/test_restart.py, tests/test_settings_plugins.py
```

**Interfaces:**
- Produces:

```python
InsidePlugins.pending(plugin_id: str) -> str   # "", "on", "off", "update" or "remove"
PluginHost.hold(plugin_id: str, usable: bool | None) -> None      # overrides the switch; None lets go
installer.install(path, *, stop=None, later: bool = False) -> PluginManifest
installer.uninstall(plugin_id, *, stop=None, later: bool = False) -> bool
installer.pending(plugin_id: str) -> str       # "", "update" or "remove"
installer.finish_pending() -> None             # at launch, before the host looks at the folder

# app/system/restart.py
def restart_command(argv: Sequence[str], environ: Mapping[str, str]) -> tuple[list[str], dict[str, str]]
def request() -> None
def restart_if_requested() -> None             # does not return if a restart was asked for
```

- `pluginsVM.plugins` rows gain `restart` (one of the texts below, or `""`) and `alsoChanges` (`[{"part", "plugins"}]`). `pluginsVM` gains `restart()`, `heldBack` (names), `tryAgain()` and `turnOffHeldBack()`.

Which switch does what:

| Plugin | Turned on or off | Updated or removed |
|---|---|---|
| Needs a restart (Task 5) | `pending`, and `hold` keeps all of it as it was at launch | `later=True` |
| Has `inside/` that ran, and nothing that needs a restart | at once: `activate` again, or `switch_off` | `later=True` |
| Has neither | as today | as today |

- [ ] **Step 1: Write the failing tests**
  - each cell of that table, and that turning a plugin off and on again clears `pending`
  - after turning the puppet off and starting again, nothing of it is left: no layer, wrap, listener, object or marker file
  - `later=True` leaves the installed folder untouched until `finish_pending`, which then replaces or removes it, also after two updates in a row; a file read from the old folder in between is still there
  - `restart_command`: from source it runs the same interpreter and script; in an AppImage it runs `$APPIMAGE`; frozen it runs the executable; `--safe-mode` and `--reset-layout` are dropped; the environment comes from `handoff_environment`
  - Settings shows the texts, exactly: `Restart Kroma to turn this on.`, `Restart Kroma to turn this off.`, `Restart Kroma to finish updating this.`, `Restart Kroma to finish removing this.`, `Also changes PlayerBar: Night Player`
  - after a launch that never finished, Settings shows `Kroma did not finish starting last time, so these plugins were left out: Test Puppet`, with **Try again** and **Turn off**
- [ ] **Step 2: Run them and see them fail.**
- [ ] **Step 3: Implement.** **Restart now** closes the main window, so the question about unsaved edits is still asked, and cancelling it cancels the restart. Once the window has closed, call `request` and quit. `main` calls `restart_if_requested` after the event loop ends, when `persist_app_state` has run: `os.execve` on Linux, a detached `subprocess.Popen` on Windows. **Try again** removes the marker and restarts.
- [ ] **Step 4: Run them.** They pass, with the plain suite.

### Task 11: The puppet, and writing it down

**Files:**
```
Create (kroma-player-plugins): plugins/beat-puppet/
Create: docs/architecture/decisions/0025-plugins-run-inside-kroma.md
Modify: docs/PLUGIN_API.md, docs/architecture/03-components/plugins.md, docs/systems/plugins.md
        docs/architecture/decisions/{README,0015-…,0017-…}.md
Test:   plugins/beat-puppet/tests/
```

- [ ] **Step 1: Write the plugin.** Id `kroma.beat-puppet`. In `activate`, find the players with `kroma.service("audio_backend").findChildren(QMediaPlayer)`. There are two, and they swap when vocals are switched, so listen to both. Give each a `QAudioBufferOutput`, or use the one it already has. A beat is a buffer whose average level, over every 16th sample, is more than 1.4 times the average of the last 43, and at least 250 ms after the last beat. Expose a `QObject` with a `beat` signal. The QML puppet bounces on it, and rests when nothing plays.
- [ ] **Step 2: Test the beat finder** on made-up buffers: a click every 500 ms gives a beat every 500 ms, silence gives none, and a steady tone gives none after the first.
- [ ] **Step 3: Write the docs.** ADR 0025 records that plugins run inside Kroma and may add, change and hide but not delete. It amends ADR 0015 and ADR 0017, which each get a line pointing to it. PLUGIN_API.md gains the folder, `functions`, `interface/`, `@kroma/`, the `kroma` object, the restart rules and a warning not to assign to Kroma's classes. Fix what the design calls out of date.
- [ ] **Step 4: Phase check, by the owner.** `KROMA_PLUGIN_DIR=../kroma-player-plugins/plugins/beat-puppet .venv/bin/python run.py`, turn it on, press **Restart now**, and play something. Then break its `PlayerBar.qml` and start again: Kroma opens without the puppet and Settings says why.

---

# Phase 3: The package

### Task 12: The container

**Files:**
```
Create: sdk/python/kroma_package.py (writes), app/plugins/package.py (reads)
Test:   tests/test_plugin_package.py
```

**Interfaces:**
- The file: `b"KROMAKPP"`, header length and signatures length as unsigned 32-bit big-endian, the header (UTF-8 JSON), the signatures (JSON list), then every file's bytes in header order as one zlib stream.
- The header: `{"manifest": {…}, "built_for": {"python": "3.12", "qt": "6.12"}, "files": [{"path", "size", "sha256", "exec"?}]}`. `built_for` is `{}` for a package with source, and has no `qt` without QML. `plugin.json` is not among the files.
- Produces:

```python
# sdk/python/kroma_package.py
def package_files(folder: Path) -> list[str]                  # moved here from build-kpp
def write_package(folder: Path, target: Path, built_for: Mapping[str, str] = {}) -> Path
def read_header(path: Path) -> bytes
def add_signature(path: Path, signature: Mapping[str, str]) -> None

# app/plugins/package.py
class PackageError(Exception): ...
@dataclass(frozen=True)
class Package:
    path: Path; header: bytes; manifest: PluginManifest; built_for: Mapping[str, str]
    files: tuple[PackageFile, ...]; signatures: tuple[Mapping[str, str], ...]
def open_package(path: Path) -> Package                       # reads the header only
def unpack(package: Package, target: Path) -> None            # writes plugin.json too
```

- [ ] **Step 1: Write the failing tests**
  - what `write_package` writes, `open_package` and `unpack` read back, executable bit included
  - a zip, today's `.kpp`, is refused with `MADE_FOR_ANOTHER`; any other file with `Not a Kroma plugin package`
  - every hostile name in `tests/test_plugin_install.py` is refused before anything is written
  - a file with a wrong hash, a size that does not match, a stream that ends early or goes on too long, and a header over 4 MB are each refused; the limits in `installer.py` still hold
- [ ] **Step 2: Run, fail, implement, pass.** Move the name checks and limits from the installer. Unpack as a stream that never holds more than one file's declared size.

### Task 13: Compiling

**Files:**
```
Modify: sdk/python/kroma_package.py, app/versions.py
        kroma-player-plugins: scripts/build-kpp, docs/DEVELOPING.md
Test:   tests/test_plugin_compile.py, tests/test_versions.py
```

**Interfaces:**
- Produces: `RELEASE_PYTHON = "3.12"` in `app/versions.py`, and

```python
def compile_folder(source: Path, target: Path, *, python: str, qmlcachegen: str) -> dict[str, str]   # built_for
```

- [ ] **Step 1: Write the failing tests**, compiling the puppet with this interpreter and the `.venv`'s `pyside6-qmlcachegen`:
  - no `.py` is left, and every `.qml` and `.js` is empty with a `.qmlc` or `.jsc` beside it
  - no docstring of the plugin's own, and no path of the build folder, is anywhere in the package's unpacked bytes
  - files under `lib/` keep their docstrings, since packages may read them
  - the compiled puppet loads in the test from Task 9
  - the compiled echo plugin answers through `host_entry.py`
  - `RELEASE_PYTHON` equals every `python-version` in `.github/workflows/release.yml`
- [ ] **Step 2: Run them and see them fail.**
- [ ] **Step 3: Implement.** Python with `py_compile.compile(…, dfile=<path in the plugin>, invalidation_mode=UNCHECKED_HASH)`, `optimize=2` for the plugin's own code and `0` under `lib/`, run by the interpreter named in `python`. This also drops `assert`, so say that in the guide. QML and JS with `qmlcachegen --only-bytecode`, run from the plugin's folder with relative paths.
- [ ] **Step 4: Change `build-kpp`.** It compiles by default, with `$KPP_PYTHON` or `python3.12`. If there is none, it stops and says `Kroma's releases run Python 3.12. Install it, set $KPP_PYTHON, or use --with-source.` `--with-source` packs the source instead.
- [ ] **Step 5: Run everything.** On Fedora the owner installs it once: `sudo dnf install python3.12`.

### Task 14: Signing

**Files:**
```
Create: app/plugins/signing.py; kroma-player-plugins: scripts/sign-kpp
Test:   tests/test_plugin_signing.py
```

**Interfaces:**
- A signature: `{"key": <first 16 hex digits of the public key>, "role": "made" | "endorsed", "signature": <base64>}`, over `b"kroma-kpp " + role + b"\n" + header`.
- Produces:

```python
KROMA_KEYS: tuple[str, ...]                    # public keys, in hex
class Tampered(Exception): ...
def verify(public_key: bytes, message: bytes, signature: bytes) -> bool
def trust(header: bytes, signatures: Sequence[Mapping[str, str]], keys: Sequence[str] = KROMA_KEYS) -> str
    # "made", "endorsed" or ""; "made" wins
```

- [ ] **Step 1: Write the failing tests**
  - `verify` on tests 1 and 2 of RFC 8032 section 7.1, and false for a changed message, a changed signature, and keys and signatures of the wrong length
  - `trust` with a throwaway key made by `openssl` in the test: each role, both roles, none, and an unknown key (which counts as none)
  - a known key whose signature does not fit raises `Tampered`, and so does one moved from "endorsed" to "made"
- [ ] **Step 2: Run, fail, implement, pass.** Verification only, as RFC 8032 section 6 describes it, with the standard library.
- [ ] **Step 3: Write `sign-kpp`:** `scripts/sign-kpp FILE (--made | --endorsed)`. It signs with `openssl pkeyutl -sign -rawin` and the key named in `$KROMA_SIGNING_KEY`, then adds the signature with `add_signature`. It refuses a key that lies inside a Git repository.
- [ ] **Step 4: Owner, once.** Make the key, keep a copy somewhere safe, and put the printed public half in `KROMA_KEYS`:

```bash
mkdir -p ~/.config/kroma-signing && openssl genpkey -algorithm ed25519 -out ~/.config/kroma-signing/key.pem
chmod 600 ~/.config/kroma-signing/key.pem
openssl pkey -in ~/.config/kroma-signing/key.pem -pubout -outform DER | tail -c 32 | od -An -tx1 | tr -d ' \n'
```

### Task 15: Installing the new file

**Files:**
```
Modify: app/plugins/{installer,package,host}.py, app/viewmodels/plugins_view_model.py
        gui/views/settings/tabs/PluginsTab.qml
Test:   tests/test_plugin_install.py, tests/test_settings_plugins.py, tests/test_plugin_toggle_preserves_data.py
```

**Interfaces:**
- Consumes: `open_package`, `unpack`, `trust`, `Tampered`, `read_parts`, `needs_restart`.
- Produces: `built_for_problem(built_for: Mapping[str, str]) -> str` in `app/plugins/package.py`. The installer writes `kpp.json` (`{"built_for", "trust"}`) into the installed folder, and `PluginRecord.trust: str` comes from it. `pluginsVM.inspect` and the rows of `pluginsVM.plugins` gain `trust`; `inspect` also gains `parts` (`["PlayerBar"]`), `functions` (`["QueueManager.advance"]`) and `restart` (bool).

- [ ] **Step 1: Write the failing tests**
  - an id starting with `kroma.` without a "made" signature is refused: `Only Kroma can sign plugins whose id starts with "kroma."`; the same folder through `KROMA_PLUGIN_DIR` loads
  - a changed package is refused: `This plugin was changed after it was signed.`
  - built for another Python, or another Qt when it has QML, is refused: `Needs a build for this version of Kroma.`
  - an installed plugin whose `kpp.json` names another Python shows that text in Settings, none of it is imported, and Kroma starts
  - the install dialog shows, for an unsigned puppet: `Not checked by Kroma`, `1 part of the interface: PlayerBar`, `1 function: QueueManager.advance` and `Starts after a restart`; for a signed one `Made by Kroma` or `Endorsed by Kroma` in place of the warning
  - a plugin's row in Settings says the same three words
- [ ] **Step 2: Run them and see them fail.**
- [ ] **Step 3: Implement,** with the dialog laid out as sketched in the design. Terms, needed programs and "It says it" stay.
- [ ] **Step 4: Run them, the plain suite and `scripts/test-gui tests/test_settings_plugins.py`.** All pass.

### Task 16: Release builds

**Files:**
```
Create: scripts/smoke-plugin
Modify: kroma-player.spec, app/smoke.py, .github/workflows/release.yml
Test:   tests/test_smoke_mode.py, tests/test_apprun.py
```

**Interfaces:**
- Produces: `--smoke-plugin=<file.kpp>`, a `plugin: Path | None` field on `SmokeArgs`, and a stage named `plugin`.

- [ ] **Step 1: Write the failing tests:** the argument is read; a smoke run from source with the compiled puppet passes the stage; one with a broken puppet fails it; `AppRun` keeps `qmlc-read` in its default.
- [ ] **Step 2: Implement the stage.** Before the registry is built it installs the file and turns it on in the throwaway vault. After the window loads it checks that `testPuppet` is there and that a wrapped `advance` reached it.
- [ ] **Step 3: Ship the whole standard library** in Kroma's own executable, with the list the plugin host already uses.
- [ ] **Step 4: Write `scripts/smoke-plugin dist/kroma-player`.** It compiles and packs the puppet fixture with the Python that runs it, points `XDG_CONFIG_HOME` and `APPDATA` at an empty folder, and runs the smoke test. Add it after the plugin host's smoke test in both release jobs.
- [ ] **Step 5: Check.** `python scripts/smoke-plugin` from source passes here. The frozen Windows and Linux runs happen in the release workflow, so ask the owner to push a branch and start it. Until those are green, Windows and release builds are **not** verified.

### Task 17: The official plugins, signed

**Files:**
```
Modify: docs/PLUGIN_API.md, docs/architecture/03-components/plugins.md, docs/systems/plugins.md
        kroma-player-plugins: README.md, docs/DEVELOPING.md
```

- [ ] **Step 1: Build all three** with `scripts/build-kpp`. The owner signs them with `scripts/sign-kpp dist/<file> --made`.
- [ ] **Step 2: Write the docs:** the container, compiling, what stays readable, `--with-source`, signing, and the four refusals with what to do about each.
- [ ] **Step 3: Phase check, by the owner.** On Windows and Linux, in a release build: install the three signed files and use each. Then change one byte in a copy and see it refused. From here on, Kroma can be released.

---

# Phase 4: Shortcuts

### Task 18: Declaring pages and hidden pages

**Files:**
```
Modify: app/plugins/manifest.py, app/viewmodels/plugins_view_model.py
Test:   tests/test_plugin_manifest.py, tests/test_plugin_pages.py
```

**Interfaces:**
- The manifest: `contributes.pages: [{"id", "title", "icon", "section", "file"}]`, where `section` is `Library`, `Now playing` or `Tools` (the default), `icon` is a name from Kroma's own icons, and `file` is a `.qml` under `pages/`. `"hides": {"pages": ["import"]}`.
- Produces: `HIDEABLE_PAGES: tuple[str, ...]` in `app/plugins/manifest.py`; `pluginsVM.pages` (`[{id, title, icon, section, url}]`) and `pluginsVM.hiddenPages` (`[id]`), with one signal `pages_changed` that fires only when either value differs. A page's id is `<plugin>/<name>`.

- [ ] **Step 1: Write the failing tests:** a page file that is missing or outside `pages/`, an unknown section, hiding `settings` and hiding an unknown page are refused; `HIDEABLE_PAGES` equals the pages in `Workspace.sections` without `settings` (read with `tests/js_library.py`); starting a plugin's background process does not fire `pages_changed`, and turning the plugin off does.
- [ ] **Step 2: Run, fail, implement, pass.**

### Task 19: Pages in the window

**Files:**
```
Create: gui/components/shell/PluginPages.qml
Modify: gui/components/docking/{Workspace.js,Layouts.js,Panels.js,DockShell.qml,PagesMenu.qml}
        gui/components/shell/{PageCatalog,NavRail,LiveRoutes}.qml, app/plugins/inside.py
Test:   tests/test_layouts.py, tests/test_plugin_pages_qml.py (GUI)
```

**Interfaces:**
- Produces, in `Workspace.js`: `setPlugins(pages, hidden)`, `listed()` (the sections to show), `exists(page)`. In `Panels.js`: `remembers(page)`, true for `remembered` and for any id with a `/`.

- [ ] **Step 1: Write the failing tests**
  - `test_layouts.py`: with a plugin page set, a saved layout showing it is valid and keeps its panel; after `setPlugins([], [])` the same layout opens with another page in that panel; adding and removing pages never moves the number of any other page
  - in the window: the page is in the sidebar, opens in a panel and in a window of its own, sits beside a second plugin's page, and is back after a restart of the window; it uses a part of Kroma through `@kroma/`; turning its plugin off puts another page in its panel at once and it is not reachable with Back; a second plugin's page keeps its state meanwhile; `import` hidden is gone from the sidebar and from the menu of pages, and opening it from an album still works
  - `Session.navIndex` never holds a plugin page's number
  - updating or removing a plugin after one of its pages was open waits for a restart, because Qt keeps the old page
- [ ] **Step 2: Run them and see them fail.**
- [ ] **Step 3: Implement.** `setPlugins` adds new pages to the end of `routes`, `titles` and `icons` and never takes one out, so numbers hold for the session. `exists` says which are there now, and replaces the check in `Layouts.known` and in `LiveRoutes.exists`. `DockShell` calls `setPlugins` before it reads the saved session and on `pages_changed`, then uses `retreat(id, true)` for panels whose page is gone. `PluginPages.qml` keeps a `ListModel` in step by id, so one page's change does not rebuild the others, and draws each page like the ones in `PageCatalog.qml`. `InsidePlugins` adds the `InterfaceStack`, with no layers if need be, before the first plugin page is listed. That works on a running engine.
- [ ] **Step 4: Run them, with** `scripts/test-gui tests/test_quilt_docking.py tests/test_quilt_navigation.py tests/test_quilt_shell.py tests/test_quilt_workspaces.py tests/test_tab_navigation.py`. All pass.

### Task 20: Menu commands, and the end

**Files:**
```
Modify: app/plugins/{manifest,inside}.py, app/viewmodels/plugins_view_model.py
        gui/components/tracks/TrackTable.qml
        docs/PLUGIN_API.md, docs/VIEWMODELS.md, docs/architecture/03-components/plugins.md, docs/systems/plugins.md
Test:   tests/test_plugin_actions.py
```

**Interfaces:**
- An action has exactly one of `openUrl`, `copy` and `run`. `run` is `"module:function"` in `inside/`, called as `function(kroma, item)` with `item = {"context": "track", "id": 42}`.
- Produces: `pluginsVM.runAction(action_id: str, context: str, item_id: int)`. `actionsFor` gives such an action the kind `run`.

- [ ] **Step 1: Write the failing tests:** `run` without `inside/` is refused; the command shows for any track in the library, also one with no online id, and not for a row that is not in it; choosing it calls the function once with the item; one that raises is counted like any other error; it is gone from the menu as soon as the plugin is off.
- [ ] **Step 2: Run, fail, implement, pass.** `actionsFor` returns early for a row without ids today, and must not for `run`.
- [ ] **Step 3: Finish the docs,** and add a page and a command to the examples in PLUGIN_API.md.
- [ ] **Step 4: Run everything:** the plain suite, `scripts/test-gui`, `scripts/check-docs --quiet`, `scripts/smoke-plugin-host`, `scripts/smoke-plugin`, and the tests in `kroma-player-plugins`.
- [ ] **Step 5: Phase check, by the owner.** Give the puppet a page, open it in a panel and in a window, and restart Kroma.
