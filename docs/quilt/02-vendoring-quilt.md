# Vendoring Quilt into the package

> **Obsolete.** Quilt is now a set of native modules, and the interface ships as plain QML files rather than one `.kpi` ([ADR 0017](../architecture/decisions/0017-kroma-ships-one-interface.md)). Follow the [build guide](native.md).

Read this to get Quilt importable from Nocturne, compiled into
`gui/nocturne.kpi`, and kept up to date.

**Prerequisites:** [How the two fit together](01-how-the-two-fit.md) ·
[the interface](../architecture/03-components/interface.md).

---

## Requirements check

| Quilt needs | Kroma Player has | OK? |
|---|---|---|
| Qt 6.8 or newer | Qt 6.12 (the `qt_version` recorded in `gui/nocturne.kpi.json`) | Yes. `requirements.txt` still says `PySide6>=6.7.0`; raise it to `>=6.8` in the same change, since a 6.7 install would load the package and then fail on Quilt's imports |
| `QtQuick`, `QtQuick.Controls`, `QtQuick.Shapes` | All in `qtdeclarative`, shipped by PySide6 and listed in `flake.nix` | Yes |
| `QtCore` QML module (`Settings`) | Shipped by PySide6 | Yes — imported by Quilt's `DockManager.qml` even when autosave is off |
| No C++ | Kroma loads QML from a resource bundle | Yes — Quilt is pure QML |

Nothing about Quilt needs the backend to register anything, so there is **no
Python change** in this step.

---

## What to copy

Quilt is four modules in one folder. Nocturne needs two of them.

```
quilt/Quilt/                    copy?   why
├── qmldir, Dock*.qml,           yes     the docking module (`import Quilt`)
│   SplitHandles.qml,
│   LayoutTree.js
├── Style/                      yes     the theme, icons, menus; docking imports it
├── Controls/                   no      value controls and property grid; docking never imports them
├── Params/                     no      parameter engine; nothing here needs it
└── **/CMakeLists.txt           no      only for C++ hosts; dead weight in a .kpi
```

Quilt's own docs promise that "an application that only wants docking can
delete `Quilt/Controls/` and `Quilt/Params/`", and `Quilt/qmldir` imports only
`Quilt.Style`, so the cut is clean.

The result inside the package, next to Nocturne's own module:

```
gui/
├── gui.json
├── main.qml
├── Nocturne/            Nocturne's design tokens and primitives (unchanged)
├── Quilt/               ← new: docking module
│   ├── qmldir
│   ├── Dock.qml  DockArea.qml  DockManager.qml  DockPanel.qml
│   ├── DockStack.qml  DockStyle.qml  DockWindow.qml  SplitHandles.qml
│   ├── LayoutTree.js
│   ├── VENDORED          ← new: which Quilt commit this is (see below)
│   └── Style/
│       ├── qmldir
│       └── Theme.qml  ThemeSpec.qml  Skins.qml  Surface.qml  TabFace.qml  …
├── components/
└── views/
```

The folder **must** be called `Quilt` and sit at the package root: the folder
name is the module name, and only the package root is on the import path.

---

## How it gets into the `.kpi`

Nothing to configure. relative_files() in app/gui/compiler.py collects
every file under the source tree, so the new folder is folded into the bundle
on the next build, and its contents change the `build_id` — which is what
makes the installed copy in the vault refresh. At load time the bundle is
mounted at `qrc:/kroma/gui/<build_id>/` and that root is handed to
`addImportPath()` (`app/main.py`), exactly as it already is for `import Nocturne`.

To see it working without starting the whole app:

```bash
scripts/build-gui                 # rebuild gui/nocturne.kpi
KROMA_GUI_DIR=gui/nocturne python run.py   # compile-and-load from the checkout
```

Budget: the copied files are about 5,400 lines and 240 KB of QML and JS (the
docking module plus `Style/`), most of it comments. They compress to roughly
70 KB, so the bundle grows from about 418 KB to about 490 KB.

---

## Name collisions

This is the one thing in this step that can silently go wrong.

`Quilt/qmldir` contains `import Quilt.Style`, so **`import Quilt` also brings
in every `Quilt.Style` type**: `Theme`, `Icon`, `Menu`, `MenuItem`,
`MenuSeparator`, `Action`, `ToolTip`, `Tip`, `Surface` and the rest. In QML the
last import wins for an unqualified name, so in a file that has

```qml
import QtQuick.Controls
import Nocturne
import Quilt          // don't
```

`Theme` now means Quilt's theme, `Icon` Quilt's icon and `Menu` Quilt's menu —
and every `Theme.accent` in that file quietly reads Quilt's blue instead of
Nocturne's aurora. No error is printed.

**Rule: import Quilt qualified, and only in shell files.**

```qml
import QtQuick
import QtQuick.Controls
import Nocturne                    // Theme, Icon, IconButton … stay Nocturne's
import Quilt as Q                  // Q.DockArea, Q.DockPanel, Q.Dock
import Quilt.Style as QS           // QS.Theme, QS.ThemeSpec — only where you style Quilt
```

| Name | Means, with the rule above |
|---|---|
| `Theme` | Nocturne's tokens |
| `QS.Theme` | Quilt's tokens (what docking draws with) |
| `Q.DockArea`, `Q.DockPanel`, `Q.Dock.Left` | Quilt docking |
| `Menu`, `ToolTip` | Qt Quick Controls' (unchanged) |

Only three files ever import Quilt: `main.qml`, the theme bridge
`components/shell/QuiltTheme.qml`, and (when pop-outs are on)
`components/shell/PopoutWindow.qml`. A grep for `import Quilt$` should find
nothing; add it to review habits, or to a test (see
[6](06-rollout-and-testing.md#tests-to-add)).

Quilt's *own* files import `Quilt.Style` unqualified, which is fine: imports
are per file, and nothing in Quilt's folder imports `Nocturne`.

---

## Keeping the copy in sync

Quilt is your own repository and will keep moving. Treat the vendored copy as
a pinned dependency, not a fork.

**Record what was copied.** `Quilt/VENDORED` is a two-line text file:

```
quilt 13e5d53 (2026-11-17)
copied: Quilt/*.qml Quilt/*.js Quilt/qmldir Quilt/Style/   (Controls/ Params/ CMakeLists.txt omitted)
```

**Copy with a script, not by hand**, so the omissions are the same every time.
A `sync-quilt` script in `scripts/`, along these lines (shell, like its siblings):

```bash
#!/usr/bin/env bash
# Copy Quilt's docking and Style modules into the Nocturne package.
set -euo pipefail
src="${1:-$HOME/Projects/code/quilt}"
dst="gui/Quilt"
rev="$(git -C "$src" rev-parse --short HEAD)"
git -C "$src" diff --quiet || { echo "quilt has uncommitted changes" >&2; exit 1; }
rm -rf "$dst"
mkdir -p "$dst/Style"
cp "$src"/Quilt/{qmldir,*.qml,*.js} "$dst/"
cp "$src"/Quilt/Style/{qmldir,*.qml,*.js} "$dst/Style/"
printf 'quilt %s (%s)\ncopied: Quilt/*.qml Quilt/*.js Quilt/qmldir Quilt/Style/\n' \
  "$rev" "$(git -C "$src" log -1 --format=%cs)" > "$dst/VENDORED"
echo "vendored quilt $rev"
```

It refuses a dirty Quilt checkout so the recorded commit always describes the
bytes. Run Quilt's own `run-tests.sh` in the Quilt repo before syncing; the
vendored copy is not re-tested here.

**Never edit the vendored files in place.** A change Nocturne needs from Quilt
(see the list in [6](06-rollout-and-testing.md#changes-worth-making-upstream-in-quilt))
goes into the Quilt repository first, is tested there, and arrives by sync.
Edits made here are overwritten by the next sync and are invisible to Quilt's
test suite.

**Alternative: a git submodule.** Pointing a submodule at the Quilt repo and
symlinking would be tidier on paper, but `rglob` follows the package
directory, a `.kpi` must contain real files, and Nix builds of this repo would
need the submodule fetched. The copy-plus-`VENDORED` file is simpler and is
what the package format expects.

---

## Licensing

The vendored files ship to users inside every `.kpi`. Whatever licence the
Quilt repository carries has to be compatible with Kroma Player's, and its
notice should travel with the copy — add the licence file to the sync script's
`cp` list once Quilt has one. (At the reviewed commit the Quilt repository has
no `LICENSE` file; since you own both, decide this before the first release
that includes it.)

---

## Where to go next

[Building the dock shell](03-building-the-dock-shell.md).
