# 0007. PyInstaller prunes Qt by module family, and `PySide6-Essentials` is a trap

**Status:** Accepted · **Date:** 2025-08
**Affects:** `kroma-player.spec`, `requirements.txt`

---

## Context

PyInstaller collects **the whole Qt runtime** regardless of which modules are
actually imported. Left alone, a release of this application is about **450 MB**,
of which `Qt6WebEngineCore.dll` is **195 MB on its own** — a browser engine for a
music player that never opens a web view.

Roughly half of what PySide6 installs is Qt the app never loads: 3D, Charts,
DataVisualization, Pdf, Location, Positioning, Sensors, VirtualKeyboard,
TextToSpeech, Scxml, StateMachine, RemoteObjects, Test, Sql.

The obvious fix is to install the smaller distribution. **`PySide6-Essentials`
does not work**, and the way it fails is the reason this is written down.

---

## Decision

**Install the full `PySide6` and prune the bundle in the spec**, by module
family:

```python
UNUSED_QT_MODULES = (
    "WebEngine", "WebView", "WebChannel",
    "3D", "Charts", "DataVisualization", "Graphs",
    "Pdf", "Location", "Positioning",
    "Sensors", "VirtualKeyboard", "TextToSpeech",
    "Scxml", "StateMachine", "RemoteObjects",
    "Test", "Sql",
)
```

`unused_qt()` filters both `a.binaries` and `a.datas` by matching the family name
against the collected path, handling `Qt6WebEngineCore.dll` and
`qml/QtQuick3D/…` alike. Qt's own UI translations and QtWebEngine's resource
packs — one of which is a 75 MB devtools debug file — are dropped wholesale.

Result: about **215 MB**.

---

## Consequences

**Do not switch to `PySide6-Essentials`.** From the README:

> QtMultimedia is in `PySide6-Addons`, and without it playback is gone and the Qt
> hook **fails so quietly that the build still succeeds** — producing a bundle
> with no `shiboken6`, no platform plugin and no QML at all.

That is the trap. It is not a build error; it is a build that finishes and then
does nothing when run, with no message pointing at the cause.

**Pruning is by family name, so it is conservative by construction.** A new Qt
module the app does not use is collected until someone adds its family to the
list — which is a size regression, not a broken build. The failure mode of the
list is the safe one.

**`Sql` is prunable because SQLAlchemy uses Python's `sqlite3`**, not QtSql.

**Build from a clean environment.** PyInstaller follows whatever it finds
installed, so anything extra in the development venv ends up in the bundle.

**onedir, not onefile.** From the spec:

> onefile re-extracts the whole bundle to a temp directory on every launch before
> the window can appear, and app/gui/installer.py then hashes the bundled GUI
> tree out of that temp copy each start. A folder pays neither cost.

That second cost came from [ADR 0001](0001-the-gui-is-loaded-from-disk.md) and
went away with it: since [ADR 0017](0017-kroma-ships-one-interface.md) nothing is
hashed at startup. The first one is reason enough, and there is now another. Qt
caches compiled QML by path, and under onefile every launch has a new path, so
every launch would compile the interface again.

**ffmpeg and deno are not bundled.** A release expects the user to install them.
A build *can* include its own by putting them in `vendor/` before building — and
**only `vendor/` is consulted, never the build machine's `PATH`**, so a release
does not silently vary by who built it.

**Two things to know when a frozen build misbehaves:** the spec sets
`console=False`, so tracebacks go nowhere — flip it to `True` and rebuild — and
`build/kroma-player/warn-kroma-player.txt` lists every module the analysis could
not resolve.

---

## Alternatives considered

**`PySide6-Essentials`.** See above. Silent failure.

**Ship the full 450 MB.** Defensible and unpleasant: `Qt6WebEngineCore.dll` alone
is nearly as large as the entire pruned bundle.

**Enumerate an allowlist of Qt modules instead of a blocklist.** Tighter, and its
failure mode is inverted: a module the app quietly depends on — a QML import
resolved at runtime, a platform plugin — goes missing and the build breaks at
run time on someone else's machine. The blocklist errs towards a larger bundle,
which is the right direction to err.

**Use PyInstaller's `excludes` rather than filtering `a.binaries`.** `excludes`
operates on Python module imports; the weight here is Qt's *native* libraries and
QML plugin trees, which are collected as data regardless.

**Ship as onefile for a tidier download.** Costs a full re-extraction and a full
GUI-tree digest on every launch, before the window appears. Zipping the folder
gives the same single artefact with neither cost.

---

## See also

- `kroma-player.spec` — the list and the filter
- `../../../README.md` — the build instructions
- [ADR 0017](0017-kroma-ships-one-interface.md) — how the interface is packaged
