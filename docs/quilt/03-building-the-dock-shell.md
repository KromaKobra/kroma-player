# Building the dock shell

> **Historical.** Written when the interface was a replaceable package, compiled into one `.kpi` file with a `gui.json` manifest. All of that is gone: the QML in `gui/` ships as plain files ([ADR 0017](../architecture/decisions/0017-kroma-ships-one-interface.md)). The shell that was built is described in the [workspace guide](shell/README.md).

Read this when you are ready to change `gui/main.qml`. It walks the
change in the order you would make it, with the code for each part.

**Prerequisites:** [How the two fit together](01-how-the-two-fit.md) ·
[Vendoring Quilt](02-vendoring-quilt.md) (Quilt must already be importable).

---

## What is removed, what is added

Everything above `// ---- views` and below `// ---- player` in `main.qml`
that is about *routing, dialogs, shortcuts and session* stays exactly as it
is. Only the layout of the middle band changes.

| Today in `main.qml` | After |
|---|---|
| Two `SidebarSurface` items anchored to the left and right edges | Moved *inside* the navigation and details panels |
| `NavRail { anchors.left …; anchors.top: titleBar.bottom … }` | Inside `Q.DockPanel { panelId: "navigation" }`, filling it |
| `FocusScope { id: content; anchors.left: nav.right; anchors.right: infoPanel.left … }` | Inside `Q.DockPanel { panelId: "main" }`, filling it. Its children are untouched |
| `InfoPanel { anchors.right …; width: infoResize.displayedWidth }` | Inside `Q.DockPanel { panelId: "details" }`, filling it |
| `SidebarResizeHandle { id: infoResize … }` | **Deleted.** The split line between `main` and `details` does its job |
| `property bool infoOpen` (writable) + `infoWidth` | `infoOpen` becomes a read-only mirror of the details panel; `infoWidth` is gone (the layout remembers it) |
| `Binding { target: LiveResize; value: nav.moving \|\| infoResize.dragging … }` | `value: dock.resizing` |
| Session keys `window.infoOpen`, `window.infoWidth`, `window.sidebarWidth` | One key, `window.dockLayout` — see [5](05-layouts-and-windows.md#saving-the-layout) |

`TitleBar`, `PlayerBar`, `AmbientBackdrop`, the deselect `MouseArea`,
`ResizeGrips`, every dialog and every `Shortcut` keep their current code.

---

## Step 1 — imports

```qml
import QtQuick
import QtQuick.Controls
import QtQuick.Window
import Nocturne
import Quilt as Q          // new: always qualified, see 02-vendoring-quilt.md
import "components/artwork"
// … the rest unchanged
```

---

## Step 2 — the dock area

The `DockArea` takes exactly the rectangle the three regions shared: from the
bottom of the title bar to the top of the player bar, full width. Declare it
**after** the deselect `MouseArea` (so it is above it) and **before**
`TitleBar` (whose `z: 10` keeps it on top anyway).

```qml
Q.DockArea {
    id: dock
    objectName: "dockArea"
    anchors.left: parent.left
    anchors.right: parent.right
    anchors.top: titleBar.bottom
    anchors.bottom: player.top

    // Phase 2 of the rollout: rearranging in this window only.
    allowPopOut: false

    // The look — explained in 04-your-look-on-top.md. These lines are the
    // minimum that keeps the ambient backdrop visible: nothing Quilt paints is
    // opaque, and panels meet at a 1 px gap that PanelDividers draws as a
    // hairline, the way the sidebars meet the page today.
    style.background: "transparent"
    style.panel: "transparent"
    style.tabBar: "transparent"
    style.gap: 1
    style.radius: 0

    // The arrangement a first launch (or "Reset layout") gets. Sizes are
    // fractions of the row; `main` takes whatever is left. `details` is not
    // listed: it starts closed, as it does today, and its `area` hint puts it
    // along the right edge the first time it is opened.
    defaultLayout: ({
        row: [
            { tabs: ["navigation"], size: 0.19 },
            { tabs: ["main"] }
        ]
    })

    // … the three DockPanels from steps 3–5 …
}
```

Because the panels are declared as children of the `DockArea`, their QObject
parent is the area for their whole life, even while Quilt re-parents them
visually. That keeps `objectName` lookups such as
`window.findChild(QQuickItem, "infoPanel")` working in the tests.

The window's minimum size should also respect the panels' limits, as Quilt
recommends:

```qml
minimumWidth: Math.max(940, dock.minimumWidth)
minimumHeight: Math.max(600, titleBar.height + dock.minimumHeight + player.height)
```

---

## Step 3 — the navigation panel

### The panel

```qml
Q.DockPanel {
    id: navPanel
    panelId: "navigation"
    title: "Navigation"
    area: Q.Dock.Left

    // Pinned to the left edge: its collapse toggle lives in the title bar
    // (NavRail.headerHost), which assumes the rail starts at x = 0.
    movable: false
    floatable: false
    closable: false
    tabbable: false

    // Collapsing is a change of limits: min == max pins the width, and the
    // panel's weight is kept, so expanding returns to the width it had.
    minimumWidth: nav.collapsed ? nav.collapsedWidth : nav.minimumExpandedWidth
    maximumWidth: nav.collapsed ? nav.collapsedWidth
                                : Math.max(nav.minimumExpandedWidth, nav.maximumWidth)

    background: "transparent"

    SidebarSurface { anchors.fill: parent }

    NavRail {
        id: nav
        objectName: "navRail"
        anchors.fill: parent
        hosted: true                              // new, see below
        // Everything else exactly as today, minus the anchors and the
        // width plumbing:
        currentIndex: mainWindow.tabRootOf(mainWindow.viewIndex)
        libraryMode: Theme.prefs.libraryMode
        reducedMotion: Theme.prefs.reducedMotion
        collapsed: settingsVM.sessionValue("window.sidebarCollapsed", false)
        maximumWidth: 360
        onNavigated: function (index) { mainWindow.selectTab(index) }
        onLibraryNavigated: function (mode) { mainWindow.selectTab(4, mode) }
        pinModel: pinsVM
        // activePinType, activePinId, onPinActivated: unchanged
        drawSurface: false
        headerHost: titleBar
        headerHovered: titleBar.sidebarHovered
    }
}
```

`TitleBar.sidebarWidth: nav.width` keeps working: `nav` fills the panel, so
its width is the panel's.

### The `hosted` switch in `NavRail`

`gui/components/shell/NavRail.qml` sizes itself today
(`width: displayedWidth`) and carries its own drag edge, a
`SidebarResizeHandle`. Inside a dock both of those must stop, or the rail and
Quilt fight over the width. The change is small and keeps the standalone
behaviour as the default:

```qml
// NavRail.qml
property bool hosted: false   // a dock sizes the rail: no own width, edge or spring

width: hosted ? implicitWidth : displayedWidth   // anchors.fill wins when hosted

SidebarResizeHandle {
    id: resizeHandle
    enabled: !root.hosted
    visible: !root.hosted
    // … unchanged
}
```

`toggle()` keeps flipping `collapsed`, Ctrl+B keeps calling it, and the panel's
limits above turn that into a width. The labels' fade (`labelOpacity`, driven
by `width`) still works, because `width` still changes.

### What the rail loses, and how to get it back

Two things the spring-driven rail does that the docked one, as written above,
does not:

1. **The width change is instant.** Quilt animates *structural* changes
   (drops, closes) but not a limit change, so collapse snaps instead of
   springing. Acceptable for a first version.
2. **Drag-to-collapse.** Today, releasing the edge below 156 px snaps the rail
   to 64 px. With `minimumWidth: 200` the split line simply stops at 200.

   You cannot fix this from Nocturne by lowering the minimum while a drag is
   in progress: Quilt snapshots every panel's limits in `beginResize`
   (`quilt/Quilt/DockArea.qml`) *before* it sets `resizing = true`, so a limit
   that depends on `dock.resizing` is read too late. The fix belongs in Quilt
   — a per-panel `collapsedWidth` and `collapseThreshold` honoured by the
   split-line drag, the same rule `SidebarResizeHandle` implements. It is the
   first item in [the upstream list](06-rollout-and-testing.md#changes-worth-making-upstream-in-quilt).

---

## Step 4 — the main panel

The router's page area moves in whole. Cut the `FocusScope { id: content … }`
block — its `Item { id: stack … }` with all sixteen views and the
`SizeWhileVisible` lines, and its `Keys.onPressed` handler — and paste it
inside:

```qml
Q.DockPanel {
    id: mainPanel
    panelId: "main"
    // The tab says where you are. Only visible if something is tabbed with it.
    title: mainWindow.viewLabels[mainWindow.viewIndex]
    closable: false
    floatable: false
    minimumWidth: 380          // the 380 the old sidebars reserved for content
    background: "transparent"

    FocusScope {
        id: content
        objectName: "contentArea"
        anchors.fill: parent    // replaces the four anchors to nav/infoPanel/titleBar/player
        focus: true

        Item {
            id: stack
            anchors.fill: parent
            // … HomeView, ActivityHistoryView, NowPlayingView, … unchanged …
        }

        readonly property bool retiming: typeof lyricVM !== "undefined"
                                         && lyricVM.is_retiming
        Keys.onPressed: function (event) { /* unchanged */ }
    }
}
```

Nothing inside changes, because nothing inside ever referred to the anchors:
pages are sized by `SizeWhileVisible` from `stack.width`/`stack.height`, and
every `onXRequested` handler already calls `mainWindow.*`.

### Focus

The transport keys live on `content` and fire only while focus is inside it,
as today. One difference: `content` is created first and re-parented into the
dock a moment later, and Qt does not always restore active focus across a
re-parent. Take it explicitly once the window is up:

```qml
Component.onCompleted: {
    navigationHistory.push(currentRoute())
    if (settingsVM.sessionValue("window.maximized", false))
        showMaximized()
    Qt.callLater(content.forceActiveFocus)      // new
}
```

`onSearchDismissed: content.forceActiveFocus()` on the title bar already does
the same after the search box, and keeps working.

### The deselect press

Pressing empty background clears the selection through the full-window
`MouseArea` behind everything. That still works: Quilt's stacks draw with
`Rectangle`s and observe presses with a passive `PointHandler`, and its
`SplitHandles` item uses a `containmentMask` that only accepts points over a
split line. A press on empty panel content falls through to the `MouseArea`
exactly as it does today. Presses on a tab strip are Quilt's (tabs, buttons,
double-click to maximize).

---

## Step 5 — the details panel

```qml
Q.DockPanel {
    id: detailsPanel
    panelId: "details"
    title: "Details"
    area: Q.Dock.Right
    areaSize: 0.25
    openOnStart: false        // closed until asked for, like infoOpen's default today
    minimumWidth: 240
    maximumWidth: 520
    background: "transparent"

    SidebarSurface { anchors.fill: parent }

    InfoPanel {
        id: infoPanel
        objectName: "infoPanel"
        anchors.fill: parent
        open: detailsPanel.isOpen && detailsPanel.isCurrent   // no metadata reads while hidden
        drawSurface: false
        onEditRequested: function (id) { mainWindow.editTrack(id) }
    }
}
```

`InfoPanel` needs no change: it already takes `open` and `drawSurface` from
outside, and already stops reading metadata when `open` is false.

### `infoOpen` becomes a mirror

Four places write `mainWindow.infoOpen` today (`NowPlayingView.onDetailsRequested`,
`PlayerBar.onInfoToggled`, the Ctrl+I shortcut, the resize handle's commit).
The panel's `isOpen` is now the truth, and it is read-only, so turn the
property around and route the writes through Quilt:

```qml
readonly property bool infoOpen: detailsPanel.isOpen
function setInfoOpen(open) {
    if (open) dock.openPanel("details")
    else dock.closePanel("details")
}
```

```qml
NowPlayingView { onDetailsRequested: mainWindow.setInfoOpen(true) /* … */ }
PlayerBar      { infoOpen: mainWindow.infoOpen
                 onInfoToggled: mainWindow.setInfoOpen(!mainWindow.infoOpen) /* … */ }
Shortcut       { sequence: "Ctrl+I"; onActivated: mainWindow.setInfoOpen(!mainWindow.infoOpen) }
```

Closing from the tab strip's ✕, middle-click or the tab menu now does the same
thing as the player bar's button, because all of them end in Quilt's
`closePanel`. Reopening puts the panel back in the group it was closed from.

---

## Step 6 — live resize

`LiveResize.active` tells size-sensitive layers (cover walls, the lyric
column) to hold their layout while an edge moves. `DockArea` exposes the same
fact:

```qml
Binding {
    target: LiveResize
    property: "active"
    value: dock.resizing
}
```

`resizing` is declared on `DockArea` but not listed in Quilt's API reference
yet; add it there (see the
[upstream list](06-rollout-and-testing.md#changes-worth-making-upstream-in-quilt))
so it is a promise rather than an accident.

---

## Step 7 — session state

Delete the four `setSessionValue` lines for `infoOpen`, `infoWidth` and
`sidebarWidth` from `onClosing`; keep `sidebarCollapsed` (it is the rail's
state, not the layout's). Saving and restoring the layout itself is in
[5](05-layouts-and-windows.md#saving-the-layout).

---

## The result, in one picture

```
Window (frameless)                                    unchanged
├── AmbientBackdrop                                   unchanged
├── MouseArea (deselect)                              unchanged
├── QuiltTheme                                        NEW, non-visual (04)
├── PanelDividers  { anchors.fill: dock }             NEW, the seams (04)
├── Q.DockArea  id: dock                              NEW
│   ├── Q.DockPanel "navigation"  (pinned left)
│   │   ├── SidebarSurface                            moved in
│   │   └── NavRail { hosted: true }                  moved in, one new property
│   ├── Q.DockPanel "main"
│   │   └── FocusScope content → Item stack → 16 views   moved in, untouched
│   └── Q.DockPanel "details"
│       ├── SidebarSurface                            moved in
│       └── InfoPanel                                 moved in, untouched
├── TitleBar (z: 10)                                  unchanged
├── PlayerBar                                         unchanged
├── dialogs, toasts, shortcuts, Connections           unchanged (three writes re-routed)
└── ResizeGrips                                       unchanged
```

---

## Where to go next

[Your look on top](04-your-look-on-top.md): at this point it works, but the
tab strips are Quilt's grey and the panels have Quilt's font.
