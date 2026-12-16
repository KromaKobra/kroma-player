# Swap the GUI

Read this if you are changing how an interface is chosen or loaded — or if you
are writing one and want to know how yours gets found.

**Prerequisites:** [gui-package](../03-components/gui-package.md) ·
[Containers](../02-containers.md#the-gui-is-not-compiled-in).

For **writing** a package, the document is `docs/GUI_API.md`. This one is the
machinery around it.

---

## 1. Trigger

Three, and they are answered in different places.

| The user… | Reaches |
|---|---|
| drops a `.kpi` into `<vault>/.data/gui/` | nothing until the picker is opened — `available_guis()` mounts and reads it |
| picks one in Settings → Appearance | `guiVM.select(name)` in `gui/nocturne/views/settings/AppearanceTab.qml` |
| sets `KROMA_GUI_DIR` or `KROMA_GUI` | the resolver, at startup |

`guiVM.openGuiFolder()` opens the folder in the file manager, which is the
shortest route from "somebody sent me a GUI" to it being installed.

---

## 2. Sequence

```mermaid
sequenceDiagram
    actor User
    participant QML as Settings (QML)
    participant GVM as GuiViewModel
    participant Store as SettingsStore
    participant Main as app/main.py (next launch)
    participant Inst as installer
    participant Res as resolver
    participant Eng as QQmlApplicationEngine

    User->>QML: pick "yourgui"
    QML->>GVM: select("yourgui")
    GVM->>Store: selected_gui = "yourgui", flush()
    GVM-->>QML: restartRequired = true

    Note over User,Eng: next launch
    Main->>Inst: ensure_official_gui_installed()
    Inst->>Inst: compare build ids; replace nocturne.kpi only if it moved
    Main->>Res: resolve_gui(store.selected_gui)
    Res->>Res: KROMA_GUI_DIR → KROMA_GUI → session → official → shipped
    Res->>Res: mount at a scratch root, read records, unmount
    Res-->>Main: ResolvedGui(manifest, bundle_path, build_id, requested)
    Main->>Main: QML_DISK_CACHE_PATH = .cache/build_id
    Main->>Eng: mount at /kroma/gui/name/build_id
    Main->>Eng: addImportPath(qrc:root); load(qrc:root/entry)
    alt no root objects were created
        Main->>Eng: clearComponentCache()
        Main->>Eng: load the shipped bundle instead
    end
    Main->>Main: enable_for_root_objects(...)
```

---

## 3. Step by step

### Selecting

`GuiViewModel.select()` writes the preference and sets `restartRequired`.
Swapping live would mean tearing down and rebuilding the whole QML engine — and
detaching every `TrackQuery` on the way — for no gain, so it waits for a restart.

Almost every other property on `GuiViewModel` is `constant=True`, because the
loaded package cannot change mid-run.

`available()` lists candidates **including unloadable ones**, each carrying its
reason, so a picker can explain itself instead of hiding them. Building that list
mounts, reads and unmounts every `.kpi` in the folder — which is how a
third-party bundle dropped in there gets discovered. The official GUI sorts
first, and the shipped bundle is listed only when it is not already installed, so
it never appears twice.

### Installing, on every launch

`ensure_official_gui_installed()` keeps `<vault>/.data/gui/nocturne.kpi`
current. In a checkout it first recompiles `gui/nocturne.kpi` if the source tree
has moved on, which is what makes editing QML and restarting the whole
development loop.

| State | Action |
|---|---|
| a loose `nocturne/` folder is present | rename it to `nocturne.bak/`, once |
| the index's build id matches, and the file is that size and mtime | nothing to do |
| the file is there but the index cannot vouch for it | read its own `build.json`; if it matches, rewrite the index entry |
| anything else | copy to `.tmp`, `os.replace()`, rewrite the index, sweep orphaned caches |

**The build id is the whole comparison**, and it is a digest of the source rather
than a version string. That matters while developing the official GUI: a version
string would let edits in the source tree be shadowed by a same-version installed
copy that never refreshes. It also means an unchanged install costs two small
JSON reads rather than hashing 812 KB twice.

There is nothing to preserve on the way. A compiled bundle is read-only, so a GUI
cannot write inside its own package and no part of the installed file can be
somebody's edit — which is what allowed the old
edited/pristine/carry-across ladder, and the "no GUI update ever reached anyone
who had used the app" bug that came with it, to be deleted outright.

Returning `None` is never fatal — the resolver falls back to the shipped bundle
in place.

### Resolving

First one that loads wins:

| # | Source | For |
|---|---|---|
| 1 | `KROMA_GUI_DIR` | a GUI author working out of a checkout — the folder is compiled first |
| 2 | `KROMA_GUI` | an installed GUI, by name |
| 3 | `session.json` `"selected_gui"` | the user's choice |
| 4 | the official GUI, installed | the default |
| 5 | the official GUI, shipped in the application | the last resort |

Each candidate is mounted at a private resource root, read, and unmounted again —
so inspecting one cannot disturb a bundle that is already loaded. Its `build.json`
is checked against the `.kpi` format range, and its `gui.json` is validated by
`from_bytes()`, which raises for anything that would make the package
unloadable — invalid JSON, not an object, a non-integer `api_version`, a missing
`name`/`version`/`entry`, or an `entry` that is absolute, contains `..`, or is
not in the bundle.

Compatibility is checked **separately**, so incompatible packages can still be
listed with a reason distinguishing "update Kroma Player" from "this build no
longer supports that version".

Names from the environment and from `session.json` are **untrusted input**:
`is_valid_gui_name()` rejects anything that could escape the gui folder.

**Every step degrades rather than crashes.** A bundle that will not mount, a
broken manifest, a missing entry file or an incompatible version is logged and
stepped over.

### Loading

```python
mount(resolved.bundle_path, resolved.mount_root)   # /kroma/gui/<name>/<build_id>
engine.addImportPath(resolved.import_path)         # qrc:/kroma/gui/<name>/<build_id>
engine.load(resolved.entry_url)                    # …/main.qml
```

The mount root goes on the import path so a package can **ship its own QML
modules** — a folder with a `qmldir`, including a `pragma Singleton`.
`gui/nocturne/Nocturne/` is the worked example.

The build id is part of the root, so a rebuilt bundle can never collide with a
stale mount of its previous self inside one process — which is what makes it safe
for the picker to inspect a bundle that is currently running.

Before the engine exists, `QML_DISK_CACHE_PATH` is pointed at
`<vault>/.data/gui/.cache/<build_id>/`. Qt reads it when it first compiles
something, so afterwards is too late.

### The second fallback

Resolution only proves the manifest is valid; a package can still fail in QML. So
`main()` checks whether a window was actually created:

> A third-party GUI that fails to load must not leave the user with a dead
> application.

`_bundled_fallback()` returns `None` when the shipped bundle is what just failed,
so there is no loop.

### After loading

`enable_for_root_objects()` — because a GUI that drew its own title bar asked Qt
for a frameless window, which on Windows costs it snapping, taskbar minimising
and the rest, and **QML cannot reach the native handle** to get those back. See
[system-integration](../03-components/system-integration.md#the-native-window-repair).

Then MPRIS, which needs the window for `Raise()`.

---

## 4. What a GUI is handed

| | |
|---|---|
| **Context properties** | the twenty-one view models in `CONTEXT_PROPERTIES` — see [viewmodels](../03-components/viewmodels.md#the-contract) |
| **QML types** | `TrackQuery` under `Kroma.Library 1.0`, so a GUI declares its own lists |
| **Image providers** | `image://cover/<hash>` and `image://localart/<path>` |
| **Persistence** | `settingsVM`, namespaced under `gui.<package>.*` |

That is the entire surface. `docs/GUI_API.md` documents every property, slot,
signal and role in it.

**Adding a context property is a compatible change. Removing or renaming one
requires a `GUI_API_VERSION` bump.**

---

## 5. Where state lands

| Where | What |
|---|---|
| `session.json` `"selected_gui"` | the chosen package name |
| `settings.json` `gui.<package>` | that package's preferences — accent, sort orders, column widths |
| `session.json` `gui.<package>` | that package's session state — window size, which page was open |
| `<vault>/.data/gui/index.json` | per GUI: build id, version, api version, size, mtime, install time |
| `<vault>/.data/gui/.cache/<build_id>/` | compiled QML bytecode, swept when its build stops being installed |
| `<vault>/.data/gui/nocturne.bak/` | a pre-`.kpi` loose install, displaced once by the migration |

A package holds **no** user state, and now cannot: a `.kpi` is a read-only Qt
resource, so there is nowhere inside one to write. Both of the files above are
derived — deleting either costs one launch's worth of inspection or
recompilation, and neither is carried by a backup.

An uninstalled GUI's `gui.<name>` subtree **sits inert** rather than confusing its
successor. That is what the scoping is for.

---

## 6. Failure modes

| What happens | What the user sees |
|---|---|
| A `.kpi` is truncated or is not a resource | Listed with the reason; skipped by the resolver |
| Its `build.json` `format` is too new | Listed as *built by a newer Kroma Player*; skipped |
| Its `gui.json` is invalid | Listed with the reason; skipped by the resolver |
| Its `api_version` is too new | Listed as *needs a newer Kroma Player*; skipped |
| Its `api_version` is too old | Listed as *this build no longer supports that version*; skipped |
| Its `entry` file is not in the bundle | `GuiManifestError`; skipped |
| Its `entry` escapes the package | Rejected by `_validate_entry()` |
| Its name would escape `gui_root()` | Rejected by `is_valid_gui_name()` |
| It loads but throws in QML | **The shipped GUI loads instead**, with a warning |
| The shipped bundle is what failed | The app exits 1, naming the folder and `KROMA_GUI_DIR` |
| `KROMA_GUI_DIR` points nowhere | A warning; the next candidate is tried |
| `KROMA_GUI_DIR` will not compile | A warning; the next candidate is tried |
| A checkout's QML changed but `rcc` is missing | A warning; the app starts on the bundle already built |
| The user has a pre-`.kpi` `nocturne/` folder | Moved to `nocturne.bak/`, once, with a line in the log |
| The vault is read-only | Installation fails with a warning; the shipped bundle loads in place, uncached |

---

## 7. Where to change what

| I want to… | Do this |
|---|---|
| Develop a GUI without installing it | `KROMA_GUI_DIR=/path/to/your-gui python run.py` — it is compiled each launch |
| Compile one deliberately | `scripts/build-gui [name\|path]` |
| Stop the checkout auto-rebuilding | `KROMA_NO_GUI_BUILD=1 python run.py` |
| Load an installed one by name | `KROMA_GUI=name python run.py` |
| Add a manifest field | `GuiManifest` and `_parse()`. Optional with a default, or it breaks every existing package |
| Add something to the contract | A property or slot on a view model, plus `docs/GUI_API.md`. Additive means no version bump |
| Remove something from the contract | Bump `GUI_API_VERSION` in `app/versions.py`, and consider `MIN_GUI_API_VERSION` |
| Change the resolution order | `_candidates()` in `app/gui/resolver.py`. Keep the shipped bundle last and unconditional |
| Change what invalidates an install | `source_fingerprint()` in `app/gui/compiler.py`. Anything changing the bytes rcc writes must be in the digest, or an upgrade silently does not happen |
| Ship a second official GUI | `ensure_official_gui_installed()` already takes a `name`; the resolver's default step would need to become a list |

---

## 8. Tests

| File | What it pins |
|---|---|
| `tests/test_gui_bundle.py` | The fingerprint in both directions, compiling, mount independence, format rejection, and the install decision table |
| `tests/test_gui_packages.py` | That each shipped GUI compiles and then loads against the real backend, through `qrc:` |
| `tests/test_qml_type.py` | That a real engine on the offscreen platform loads QML and instantiates `TrackQuery` |
| `tests/test_wiring.py` | That every context property resolves |
| `tests/test_native_window.py` | The frameless repair |

The QML tests build a genuine `QQmlApplicationEngine` — `QT_QPA_PLATFORM=offscreen`
is set in `tests/conftest.py` before any Qt object exists, which is what makes
that possible without a display.
