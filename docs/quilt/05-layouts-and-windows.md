# Saving layouts and pop-out windows

> **Historical.** Written when the interface was a replaceable package, compiled into one `.kpi` file with a `gui.json` manifest. All of that is gone: the QML in `gui/` ships as plain files ([ADR 0017](../architecture/decisions/0017-kroma-ships-one-interface.md)). What was built is described in the [workspace guide](shell/README.md). It has no main panel and no tabs, and the saved format is another one.

Read this to make the arrangement survive a restart without breaking the
package's persistence rules, and to turn on pop-out windows that look like
Nocturne.

**Prerequisites:** [Building the dock shell](03-building-the-dock-shell.md) ·
[`settingsVM`](../VIEWMODELS.md#settingsvm--persistence) ·
[ADR 0009](../architecture/decisions/0009-preferences-and-session-state-are-separate-files.md).

---

## Saving the layout

### Why not Quilt's autosave

Quilt can save the layout by itself: set `autoSaveKey` on the main area and it
writes the JSON through QtCore `Settings` (QSettings), category
`QuiltLayouts`, half a second after every change. In Kroma Player that would
land in the platform settings store under the application's organization and
name (`kroma`/`kord`, set in `app/main.py`) — outside the vault, missing from
backups, and written by the GUI behind the backend's back.

That is precisely what ADR 0009 retired: Nocturne used to keep a QSettings
file of its own, and the decision was that **a GUI keeps no state of its
own; it persists through `settingsVM`**. So leave `autoSaveKey` empty (the
default — Quilt then never even creates its `Settings` object) and store the
layout yourself.

### Session, not settings

The `settingsVM` test is "session is where you were; settings is how you like
it". A panel arrangement is where you were: it sits beside window size and
maximized state, and a user who deletes `session.json` should get the default
layout back and lose nothing they would call a preference. So it goes in the
session store, under the package's own scope.

| Key | Value | Replaces |
|---|---|---|
| `window.dockLayout` | `JSON.stringify(dock.saveLayout())` — Quilt's layout JSON, as a string | `window.infoOpen`, `window.infoWidth`, `window.sidebarWidth` |
| `window.dockLayoutVersion` | an integer Nocturne owns | — |

A string rather than the object, so the value round-trips through the
backend's JSON store byte for byte.

### Writing it

In `onClosing`, beside the window geometry, before `settingsVM.sync()`:

```qml
settingsVM.setSessionValue("window.dockLayout", JSON.stringify(dock.saveLayout()))
settingsVM.setSessionValue("window.dockLayoutVersion", mainWindow.dockLayoutVersion)
```

The order with Quilt is safe: Quilt reacts to the same `closing` signal, but
only through `Qt.callLater`, and only then closes the pop-out windows. By the
time it does, Nocturne's handler has already captured them in the layout.

Saving only on close loses the arrangement in a crash. If that matters, also
save after each change, debounced the way Quilt's own autosave is:

```qml
Timer {
    id: layoutSave
    interval: 1000
    onTriggered: settingsVM.setSessionValue("window.dockLayout",
                                            JSON.stringify(dock.saveLayout()))
}
Connections {
    target: dock
    function onLayoutChanged() { layoutSave.restart() }
}
```

`layoutChanged` fires on the main area for every change in every window,
including the end of a split-line drag (not every frame of it).

### Restoring it

```qml
// main.qml
readonly property int dockLayoutVersion: 1

function restoreDockLayout() {
    if (settingsVM.sessionValue("window.dockLayoutVersion", 0) !== dockLayoutVersion)
        return                       // a different panel set: start from defaultLayout
    var saved = settingsVM.sessionValue("window.dockLayout", "")
    if (saved !== "" && !dock.restoreLayout(saved))
        console.warn("Nocturne: saved panel layout unreadable; using the default")
}

Component.onCompleted: {
    // … existing lines …
    Qt.callLater(restoreDockLayout)
}
```

**Why `Qt.callLater`.** The main `DockArea` creates its manager, registers
its panels and builds `defaultLayout` in its own `Component.onCompleted`.
`restoreLayout` returns `false` and does nothing if it runs before that (there
is no manager yet), and QML does not promise an order between the window's
completion handler and the area's. Deferring one event-loop turn guarantees
the dock exists; the window has not been exposed yet, so the default layout
is never drawn. (A cleaner fix is an upstream `savedLayout` property the area
reads at start-up instead of building the default — see
[the list](06-rollout-and-testing.md#changes-worth-making-upstream-in-quilt).)

### What restoring forgives, and the version number

Quilt's restore is forgiving on purpose (`quilt/docs/integration.md`, section
7): unknown panel ids are dropped, panels added since the save are placed by
their `area` hints, and invalid JSON or an unknown format version changes
nothing and returns `false`. That covers the common cases — adding a peeled-out
`queue` panel in a later release just makes it appear by its hint.

Two rules keep it working:

- **Panel ids are forever.** `navigation`, `main`, `details` (and any added
  later) are saved by id. Renaming one silently drops it from every saved
  layout. Treat them like a database column name.
- **Bump `dockLayoutVersion` when a saved layout would be *wrong*, not just
  incomplete** — for example when a view moves from the router into its own
  panel and old layouts would show the page twice-removed. Bumping it discards
  every saved arrangement once and starts from `defaultLayout`.

### Letting the user start over

Give "Reset panel layout" a home in Settings → Appearance, next to the other
window-level choices. `SettingsView` cannot see `dock` (it is another file),
so it asks, the way it already asks for backups:

```qml
// SettingsView.qml (and passed down from AppearanceTab the same way)
signal resetLayoutRequested()
```

```qml
// main.qml
SettingsView {
    onResetLayoutRequested: dock.resetLayout()     // defaultLayout + hints; closes pop-outs
    // …
}
```

---

## Pop-out windows

Pop-outs are the last phase of the rollout (see
[6](06-rollout-and-testing.md#the-phases)) because they are the only part
that touches the window manager. Until then the area has `allowPopOut: false`,
which removes the pop-out button, the menu item and tearing a tab off.

### What a pop-out is

Dragging a tab outside the window, or choosing **Pop Out**, makes Quilt create
a new window holding a second `DockArea` that shares the main one's manager.
The panel is re-parented into it, keeping all its state. Other panels can be
dragged into that window, and back. When its last panel leaves, the window
closes itself; when the user closes it, its panels go home (Quilt's default
`windowClosePolicy`). Pop-outs are saved and restored as part of the layout.

### Why the default pop-out is wrong for Nocturne

Quilt's default window is `DockWindow`, an `ApplicationWindow` whose `color`
is `manager.style.background` — which Nocturne set to `"transparent"`. A
window with a transparent colour and no alpha surface draws black on most
platforms, and there is no ambient backdrop and no dividers in it. So
Nocturne supplies its own window through `windowComponent`:

```qml
Q.DockArea {
    id: dock
    allowPopOut: true
    windowComponent: Component { PopoutWindow { } }
    // …
}
```

### `components/shell/PopoutWindow.qml`

```qml
import QtQuick
import QtQuick.Controls
import Nocturne
import Quilt as Q
import "../artwork"

// A pop-out window that looks like the rest of Nocturne: the blurred artwork
// behind, the same seams between panels. Quilt fills in `manager` and the
// window's dock area; everything else is ours.
Q.DockWindow {
    id: popout
    title: popout.dockArea.title + " — Kroma Player"
    color: Theme.bg
    width: 420
    height: 640

    background: Item {
        AmbientBackdrop {
            anchors.fill: parent
            hash: playerVM.current_track_cover_hash
            intensity: Theme.prefs.ambient ? 1.0 : 0.0
        }
        PanelDividers {
            dock: popout.dockArea
            anchors.fill: parent
        }
    }
}
```

`background` sits behind the window's content, which is where Quilt put the
dock area, so the ordering is the same as in the main window. `playerVM` is a
root-context property and is visible from any file the engine loads, so the
pop-out's backdrop follows the playing track too.

Pop-outs copy the main window's `palette` and `font` automatically. Nocturne
does not set either, so nothing changes there.

### Frameless pop-outs, and the Windows repair

The window above keeps the **native frame**. That is deliberate.

A frameless pop-out (`flags: Qt.Window | Qt.FramelessWindowHint` plus a small
title strip calling `startSystemMove()`) would match the main window better,
but on Windows it would lose snapping, taskbar minimise and real
maximise — the problems `app/gui/native_window.py` exists to repair. That
repair runs once, from `enable_for_root_objects()` in `app/main.py`, over the
windows that exist when the GUI has loaded. A pop-out created later is never
seen by it.

If frameless pop-outs become worth it, the backend change is small and
additive: a slot on a view model that hands a window to
`enable_native_frameless()`, which the pop-out calls from its own
`Component.onCompleted`. Until then, native frames are correct on every
platform.

### Platform behaviour

| Platform | Placement | Notes |
|---|---|---|
| Wayland (KDE, GNOME) | The compositor places pop-outs; saved positions are not restored, saved sizes are | Quilt never asks to activate a window on Wayland |
| Wayland, tiling (Hyprland, Sway) | The compositor *tiles* pop-outs | Add a window rule to float them. They share the main window's app id, `kroma-player` (`DESKTOP_FILE_NAME` in `app/main.py`), so match on the title suffix " — Kroma Player" instead |
| X11, Windows, macOS | Near the panel's previous place; saved positions restored | |

Every panel drag uses the platform's drag-and-drop, the only thing that
crosses windows on Wayland. That is why it works there at all, and why the
drag image is a snapshot rather than the live panel.

### What changes for content in a pop-out

Quilt lists these in `quilt/docs/integration.md`, section 11; for Nocturne
they mean:

- **Shortcuts.** A `Shortcut`'s default context is its own window. Ctrl+I,
  Ctrl+B and the Ctrl+1…6 tab shortcuts are declared in the main window, so
  they do nothing while a pop-out has focus. Add
  `context: Qt.ApplicationShortcut` to the ones that should work everywhere
  (Ctrl+I, Ctrl+F, the history pair).
- **Transport keys** (Space, arrows) live on the `content` focus scope in the
  `main` panel. Keep `main` non-floatable, as in step 4, so they always work
  in the main window and never travel.
- **Popups and dialogs** declared inside a panel open in whichever window the
  panel is in. `InfoPanel`'s own menus will follow it; `ConfirmDialog`s and
  toasts declared in `main.qml` stay in the main window, which is right for
  them.
- **Navigation requests** from a popped-out panel (`InfoPanel.onEditRequested`
  calling `mainWindow.editTrack()`) still navigate the main window. Raise it
  as part of the request (`raise` and `requestActivate` on `mainWindow`),
  or the edit happens out of sight.
- **`Window.window`** inside a moved panel names the pop-out, and updates when
  the panel moves. Two library components read it
  (`LibraryCollectionView` for the focused item, `LibraryCard` for
  visibility); both are in the `main` panel, which never floats, and both
  would behave correctly in a pop-out anyway, because they ask the window
  they are in.
- **Drag and drop.** Nocturne has no drag and drop today (there is no
  `DropArea` anywhere in the package), so there is nothing that would have to
  cross windows. If it is ever added, it needs `Drag.Automatic` — the same
  platform drag Quilt uses — to reach a pop-out.

---

## Where to go next

[Rollout, testing and risks](06-rollout-and-testing.md).
