# The GUI package — `app/gui/`

Read this if you are changing how an interface is compiled, found, validated,
installed or chosen.

**Prerequisites:** [Components](README.md) ·
[Containers](../02-containers.md#the-gui-is-not-compiled-in).

For **writing** a GUI package, the document you want is `docs/GUI_API.md`. This
one is about the machinery that loads yours.

---

## Responsibility

Kroma Player's interface is a **swappable package loaded from the vault at
startup**, not code compiled into the application. A package is a single
compiled file — a `.kpi`, *Kroma Player Interface* — and this package owns
building one, mounting one, keeping the vault's copy current, and choosing which
one runs.

See [ADR 0001](../decisions/0001-the-gui-is-loaded-from-disk.md) for why the
interface is replaceable at all, and
[ADR 0010](../decisions/0010-guis-ship-as-compiled-kpi-bundles.md) for why it
ships compiled.

---

## What it owns

```mermaid
flowchart TB
  source["gui/nocturne/<br/><i>QML source, checkout only</i>"]
  shipped["gui/nocturne.kpi<br/>+ nocturne.kpi.json"]

  subgraph pkg["app/gui/"]
    paths["gui_paths.py<br/><i>where everything lives</i>"]
    compiler["compiler.py<br/><i>source tree to bundle</i>"]
    bundleMod["bundle.py<br/><i>mount, read, unmount</i>"]
    manifest["manifest.py<br/><i>gui.json parsing and validation</i>"]
    installer["installer.py<br/><i>keep the vault current</i>"]
    resolver["resolver.py<br/><i>which one loads</i>"]
    native["native_window.py<br/><i>documented in system-integration</i>"]
  end

  installed[("&lt;vault&gt;/.data/gui/&lt;name&gt;.kpi<br/>index.json · .cache/")]
  engine["QQmlApplicationEngine"]
  vm["GuiViewModel"]

  source --> compiler --> shipped --> installer --> installed
  installed --> resolver --> bundleMod --> engine
  resolver --> manifest
  resolver --> vm
```

| Module | Owns |
|---|---|
| `gui_paths.py` | Where bundles, the index and the caches live; re-exports the API version constants |
| `compiler.py` | `rcc` invocation, the build id, the build record |
| `bundle.py` | The only code that touches `QResource` — mounting, reading, unmounting |
| `manifest.py` | `gui.json` parsing, validation, and compatibility |
| `installer.py` | The index, the staleness decision, the atomic replace, the cache sweep |
| `resolver.py` | The resolution order, and listing what is available |
| `native_window.py` | Windows frameless repair — see [system-integration](system-integration.md#the-native-window-repair) |

---

## The bundle

A `.kpi` is the output of `rcc --binary` at prefix `/`, containing the source
tree verbatim plus the compiler's `build.json`. 81 files and 812 KB of Nocturne
compile to 418 KB in about 50 ms.

**Prefix `/` is what makes it mount-point agnostic.** The same bytes register
anywhere in the resource tree, so `mount()` puts every bundle at

```
/kroma/gui/<name>/<build_id>
```

and the QML engine loads `qrc:/kroma/gui/<name>/<build_id>/main.qml` with the
same root on its import path.

**The build id is in the mount root on purpose.** The settings picker inspects
candidate bundles while a GUI is loaded, so one process mounts bundles at more
than one root at a time — and a rebuilt bundle must never be able to collide
with a stale mount of its previous self. Qt permits the same file mounted at two
roots and `unregisterResource(path, root)` removes exactly one of them, which is
what makes `read_records()` safe to call against a file that is currently
running.

### The build id

```
build_id = sha256( KPI_FORMAT_VERSION
                 || for each source file, sorted: relpath \0 bytes \0
                 || qt_major.minor || rcc_options )[:16]
```

`digest_of()` folds paths in as well as contents so **a rename registers as a
change**, uses forward slashes so the result is stable across platforms, and
records a missing file as such rather than skipping it — a deleted file is a
change, and skipping it would make it look like the file never existed.

Qt's major.minor is in there because both the resource format and the `.qmlc`
bytecode cache are tied to the Qt the bundle was built against, so a Qt upgrade
has to produce a new bundle rather than reuse a stale cache. The `rcc` options
are in there because they change the bytes.

**This is the only staleness check there is.** Nothing compares trees, and no
version string is consulted, which is what makes editing the official GUI
without bumping its version work.

---

## The manifest

```json
{
  "name": "nocturne",
  "title": "Nocturne",
  "version": "2.38.0",
  "api_version": 2,
  "entry": "main.qml",
  "author": "…",
  "description": "…",
  "homepage": "…"
}
```

Two entry points into the same validation:

- `from_bytes(data, files)` — a manifest read out of a mounted bundle. The entry
  point is checked against the bundle's **file list**.
- `load_manifest(directory)` — a manifest read out of a source tree, which is
  what the compiler and `$KROMA_GUI_DIR` use. The entry point is checked against
  the directory.

Both raise `GuiManifestError` for anything that would make the package
unloadable: unreadable, invalid JSON, not an object, `api_version` not an
integer, `name`/`version`/`entry` not non-empty strings, or an `entry` that is
absolute, contains `..`, or is not in the package.

**Compatibility is deliberately not checked there.** `is_compatible` is a
property on the result, so incompatible GUIs can still be *listed* with a reason
— `incompatibility_reason()` produces the sentence a settings picker shows,
distinguishing "needs a newer Kroma Player" from "targets a version this build no
longer supports".

### Versioning

| Constant | Means |
|---|---|
| `GUI_API_VERSION` | what this build provides |
| `MIN_GUI_API_VERSION` | the oldest contract this build still loads |

Both live in `app/versions.py` and are re-exported from `gui_paths.py`. Bumped
whenever the ViewModel surface changes in a way that could break an existing GUI
— a property or slot removed or renamed, a signal signature changed, a role name
dropped. **Purely additive changes do not bump it.**

A GUI's own `version` is on a separate clock and never gates loading;
`version_tuple()` parses it for ordering only, sorting non-numeric segments as 0
so a nonsense version never compares greater than a real one. See
[versioning](../cross-cutting/versioning.md).

`format` in `build.json` is a third contract, checked by
`bundle.format_problem()`: the container has to be readable before anything
inside it can be.

### Names are untrusted input

GUI names arrive from the environment and from `session.json`, so
`is_valid_gui_name()` rejects anything that could escape the gui folder: empty,
`.`, `..`, untrimmed whitespace, or containing `/`, `\`, `:` or a null byte.

---

## Resolution

**First one that loads wins:**

| # | Source | For |
|---|---|---|
| 1 | `KROMA_GUI_DIR` | a GUI author working out of a checkout — the folder is compiled, then loaded |
| 2 | `KROMA_GUI` | an installed GUI, by name |
| 3 | the `selected_gui` key in `session.json` | the user's choice in Settings |
| 4 | the official GUI, installed in the vault | the default |
| 5 | the official GUI, shipped in the application | the last resort |

**Every step degrades rather than crashes.** A bundle that will not mount, a
broken manifest, a missing entry file, an unreadable build record or an
incompatible API version is skipped with a log line and the next candidate is
tried. The app therefore always starts, even if the only thing it can start with
is the bundle inside its own installation.

`_candidates()` drops repeats while preserving order — the common case is the
session preference already being the official GUI.

`requested_gui_name()` records what the user *asked for* before any fallback, so
`ResolvedGui.is_fallback` can tell them they did not get it.

Nothing here mounts a bundle for keeps: `inspect_bundle()` mounts at a private
root, reads, and unmounts. `app/main.py` mounts the winner at the root it will
be loaded from.

### The second fallback, in `app/main.py`

Resolution only proves the bundle is readable and the manifest is valid. A
package can still fail in QML, so `main()` checks whether a window was actually
created and, if not, clears the component cache and loads the shipped bundle:

> A third-party GUI that fails to load must not leave the user with a dead
> application.

`_bundled_fallback()` returns `None` when the shipped bundle is what just
failed, so there is no loop.

---

## Installation

`ensure_official_gui_installed()` keeps `<vault>/.data/gui/<name>.kpi` current.
The vault layout it maintains:

```
<vault>/.data/gui/
    nocturne.kpi              the compiled interface — the whole package
    index.json                {"version":1,"guis":{"<name>":{build_id, version,
                               api_version, size, mtime_ns, installed_at}}}
    .cache/<build_id>/        QML_DISK_CACHE_PATH → .qmlc bytecode
```

The decision, in order:

| State | Action |
|---|---|
| a loose `<name>/` folder is present | rename it to `<name>.bak/`, once — nothing loads a directory now |
| running from a checkout, source digest moved | recompile `gui/<name>.kpi` |
| the index's build id matches the shipped one, and the file is still that size and mtime | nothing to do |
| the file is there but the index cannot vouch for it | read its own `build.json`; if it matches, just rewrite the index entry |
| anything else | copy to `<name>.kpi.tmp`, `os.replace()` into place, rewrite the index, sweep orphaned caches |

**This is the whole cost of an unchanged install: two small JSON reads.** The
arrangement it replaced read every byte of both trees on every launch — 812 KB
twice — and needed an edited/pristine ladder on top of that to avoid clobbering
hand edits in a folder users were invited to fork.

Returning `None` is never fatal: the resolver falls back to loading the shipped
bundle in place.

### What went away, and why it could

The old installer carried across every file the target held that the bundle did
not ship, because a GUI wrote its own state inside its own package folder and an
update that reset the accent colour would be worse than never updating. That
whole mechanism — the install record, the user-modified check, the carry-across,
and the legacy-file sweep — is gone, because **a Qt resource is read-only**. There is nowhere inside a package to write, so there is nothing to
preserve and nothing to mistake for a user's edit. Those keys already moved to
`settings.json` and `session.json` under `gui.nocturne`, reached from QML through
`import Kroma.Settings 1.0`.

The one thing kept from it is setting a directory aside, for the single
migration in the table above.

### The compiled-QML cache

`_enable_qml_disk_cache()` in `app/main.py` points `QML_DISK_CACHE_PATH` at
`.cache/<build_id>/` before the engine is constructed — Qt reads it when it
first compiles something, so afterwards is too late. Keyed by build id because
Qt validates a cache entry against the URL it was compiled from, and a rebuilt
bundle mounts at a new URL; `sweep_caches()` deletes any folder whose build id no
longer appears in the index.

---

## The development loop

Editing the official GUI has to stay as cheap as editing loose files, so a
checkout rebuilds itself:

```
scripts/build-gui [name|path]     deliberately, e.g. before packaging
python run.py                     automatically, if the source digest moved
KROMA_NO_GUI_BUILD=1 python run.py   don't
```

`_rebuild_from_source()` only ever fires when `gui/<name>/` exists, which is
never true in a frozen build — so a release takes the copy path unconditionally
and never goes looking for `rcc`. A checkout that cannot compile still starts, on
whatever bundle is already there.

`find_rcc()` looks in order: `$KROMA_RCC`, `pyside6-rcc` or `rcc` on `PATH`, the
pip wheel's `PySide6/Qt/libexec/rcc`, then `qtpaths --query QT_INSTALL_LIBEXECS`.
On a Nix shell it is in qtbase's `libexec`, which `flake.nix` puts on `PATH`.

---

## `GuiViewModel`

Exposes discovery and selection to QML. Almost every property is `constant=True`
— the loaded package cannot change mid-run — and `select()` writes the preference
and sets `restartRequired`, because swapping a GUI means tearing down and
rebuilding the whole QML engine and there is no gain in doing that live.

`available()` lists candidates **including unloadable ones**, each carrying its
reason, so a picker can explain itself instead of hiding them. Each entry carries
its `bundle` path and `buildId`.

`available_guis()` mounts, reads and unmounts every `.kpi` in the folder — which
is also how a third-party bundle dropped in there gets discovered. It sorts the
official GUI first, and lists the shipped bundle only when it is not already
installed, so the picker never shows it twice. Called when the picker is opened,
not at startup, where only the one bundle being loaded is ever touched.

---

## Threading

All main thread. Installation happens during `create_service_registry()`, before
the engine exists. For an unchanged install that is two JSON reads; in a checkout
with edited QML it is those plus one `rcc` run, around 50 ms.

---

## Invariants

| Invariant | Enforced by | Breaks how |
|---|---|---|
| The app always starts if any bundle is loadable | The five-step resolution plus the QML fallback | A dead window |
| A GUI name cannot escape `gui_root()` | `is_valid_gui_name()` | Path traversal from `session.json` or the environment |
| An entry path is relative and inside the package | `_validate_entry()` | The same, through a `qrc:` URL |
| Unmounting one root leaves other mounts intact | `bundle.unmount()` taking both path and root | The running GUI loses its QML when the picker is opened |
| A rebuilt bundle never collides with a stale mount | The build id in the mount root | QML resolves against the previous build |
| An edit to the source always reaches the user | Paths and contents both in the build id | A rename ships as a no-op |
| An unchanged install costs no writes | The index's build id plus size and mtime | 400 KB copied on every launch |
| Compatibility is judged, not enforced, at load | `is_compatible` on the result | Incompatible GUIs vanish from the picker with no explanation |
| Additive contract changes do not bump the version | Convention | Every GUI is declared incompatible for no reason |
| A frozen build never invokes a compiler | `_rebuild_from_source()` requires a source folder | A release that fails to start without Qt's dev tools |

---

## Where to change what

| I want to… | Do this |
|---|---|
| Add a manifest field | `GuiManifest` and `_parse()`. Optional with a default, or it is a breaking change to every existing package |
| Add a build-record field | `build_record()` in `app/gui/compiler.py`. Adding one does not need a `KPI_FORMAT_VERSION` bump; requiring it does |
| Change the resolution order | `_candidates()` in `app/gui/resolver.py`. Keep the shipped bundle last and unconditional |
| Change the API version | `GUI_API_VERSION` in `app/versions.py` for a breaking change; `MIN_GUI_API_VERSION` only when compatibility genuinely cannot be maintained. Update `docs/GUI_API.md` in the same commit |
| Change what invalidates an install | `source_fingerprint()`. Anything that changes the bytes rcc writes has to be in the digest, or an upgrade silently does not happen |
| Change the compression | `RCC_COMPRESS_ALGO` / `RCC_COMPRESS_LEVEL`. They are folded into the build id, so every bundle rebuilds — which is correct |
| Ship a second official GUI | `OFFICIAL_GUI_NAME` is a single name today. `ensure_official_gui_installed()` already takes a `name`; the resolver's default step would need to become a list |
| Let a GUI be switched without a restart | `GuiViewModel.select()`. It would mean tearing down the engine, dropping every `TrackQuery` (calling `detach()` on each), unmounting the old bundle and rebuilding — the current answer is that the restart is cheaper |

---

## Tests

| File | What it pins |
|---|---|
| `tests/test_gui_bundle.py` | The fingerprint in both directions, compiling, the two-mount independence, format rejection, and the install/no-op/replace/sweep/migrate decisions |
| `tests/test_gui_packages.py` | That each shipped GUI compiles and then loads against the real backend, through `qrc:` |
| `tests/test_versions.py` | That every contract range is valid and a GUI at each edge of it gets the right verdict |
| `tests/test_qml_type.py` | That a real engine on the offscreen platform can load QML and instantiate `TrackQuery` |
| `tests/test_native_window.py` | The frameless repair |
