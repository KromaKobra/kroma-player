# How Quilt and Nocturne fit together

Read this before changing anything: it is the model the other documents assume.

**Prerequisites:** [README](README.md).

---

## Who owns what

Quilt started as the answer to one question, *where the panels go*. Since the
[theme migration](theme-migration.md) the GUI is a Quilt application: Quilt
owns the window, the dock and every standard control, and Nocturne is the Quilt
theme it wears. Drawing the music, talking to the view models and routing
between pages are still Kroma's.

| Concern | Owner | Notes |
|---|---|---|
| The window and its title bar | **Quilt** (`C.ApplicationWindow`, `C.TitleBar`) | `gui/main.qml`; the native frame repair stays in `app/gui/native_window.py` |
| Panel arrangement: split, tab, resize, maximize, pop out | **Quilt** (`DockArea`, `DockPanel`) | Kroma's dock shell is `components/docking/DockShell.qml` |
| The split lines between panels, and their limits | **Quilt** (`SplitHandles`, `LayoutTree.js`) | The navigation rail stays outside the dock and uses `gui/components/controls/ElasticResizeHandle.qml` |
| Saving and restoring the arrangement | **Quilt** produces/consumes the JSON; **Kroma** stores it through `settingsVM` | See [5](05-layouts-and-windows.md#saving-the-layout) |
| Buttons, fields, menus, tooltips, scroll bars, icons | **Quilt** (`Quilt.Controls`, `Quilt.Style`) | Kroma has no controls of its own that duplicate them |
| Colours, fonts, sizes, timings, glyphs, how each kind of part looks | **Nocturne**, a Quilt theme (`gui/Nocturne/`) | Its [guide](../../gui/Nocturne/README.md) says where to change what |
| The listener's choices: mode, accent, following the artwork, ambient, reduced motion | **Kroma** (`gui/App/Appearance.qml`) | Hands Nocturne to Quilt's `S.Theme`, one way |
| The player bar | **Kroma** (`components/playback/PlayerBar.qml`) | The window's footer, outside the `DockArea` |
| Which page is showing, history, tabs-inside-tabs, editors | **Kroma** (`RouteScope`, `LiveRoutes`, `NavigationHistory`) | |
| Everything a view draws, every view model it talks to | **Kroma** | Built from Quilt's controls and parts, in Quilt's roles |

The rule that keeps this clean: **Quilt never imports Nocturne, and Kroma's
components never import Nocturne either.** Components read Quilt's roles
through `S.ThemeScope.instance` and name a kind of part or a text style for
anything only Nocturne draws. Only `App/Appearance.qml` imports the theme, so
the GUI loads under any other Quilt theme; `tests/test_theme_guards.py` checks
it under Soft and Bauhaus.

```mermaid
flowchart TB
  subgraph pkg["gui/"]
    main["main.qml<br/><i>C.ApplicationWindow, dock shell, player bar</i>"]
    appearance["App/Appearance<br/><i>the listener's choices</i>"]
    views["views/ and components/<br/><i>read S.ThemeScope.instance</i>"]
    noct["Nocturne/<br/><i>the Quilt theme</i>"]
  end
  subgraph quilt["Quilt (native modules)"]
    dock["Quilt<br/><i>DockArea, DockPanel</i>"]
    style["Quilt.Style, Quilt.Controls<br/><i>Theme, parts, controls, icons</i>"]
  end
  main --> dock
  main --> views
  appearance --> noct
  appearance --> style
  views --> style
  dock --> style
```

---

## How Quilt works, in the five facts that matter here

The full design is in `quilt/docs/architecture.md`; these are the parts that
change how you write Nocturne's shell.

1. **A panel is created once and re-parented, never recreated.** When the user
   drags a panel somewhere else, even into another window, Quilt only changes
   the panel's `parent`. Every view inside keeps its scroll position, its
   loaded model, its running animation and its bindings. This is why the same
   "every view stays alive" design Nocturne already relies on keeps working.
2. **Quilt owns each panel's `visible`, `parent` and geometry.** Nothing in
   Nocturne may bind or set those on a `DockPanel`. Content inside uses
   `anchors.fill: parent`. To show, hide or move a panel you call
   `openPanel(id)`, `closePanel(id)` or the panel's own `open`/`close`.
3. **Sizes are weights plus limits.** Each panel's share of its row or column
   is a fraction from 0 to 1, clamped by the panel's `minimumWidth`,
   `maximumWidth`, `minimumHeight`, `maximumHeight`. Limits are read inside the
   layout binding, so **changing a limit re-lays out the window** — the trick
   the collapsible navigation rail uses (see
   [3](03-building-the-dock-shell.md#step-3--the-navigation-panel)).
4. **Every tab group has a tab strip.** A group of panels shows tabs; a panel
   with `tabbable: false` shows a plain title bar instead. Both are
   `Theme.tabHeight` tall (32 px by default) and are how the user grabs a panel
   to move it. There is no headerless mode today — see
   [4](04-your-look-on-top.md#the-tab-strip-question).
5. **There is one `Theme` per application.** `Quilt.Style`'s `Theme` is a
   singleton, and Nocturne is the spec it is given. A subtree can wear another
   spec with `S.ThemeScope.spec`, which is how the sidebars get their tinted
   material (see [theme.md](theme.md)).

---

## What becomes a panel

"Keep the GUI the same" decides most of this. A region becomes a panel only if
moving or resizing it is something a user could want; window chrome stays put.

| Region today | Becomes | Restrictions | Why |
|---|---|---|---|
| `TitleBar` | **stays outside** the dock | — | It is the frameless window's drag region (`startSystemMove`), hosts search and history, and must span the window |
| `PlayerBar` | **stays outside** the dock | — | Transport is always visible and always full width; a movable transport is a different product |
| `AmbientCanvas` | **stays behind** the dock | — | The dock is transparent over it, so the blurred artwork still shows through every panel |
| `NavRail` | panel `navigation`, `area: Dock.Left` | `tabbable: false`, `movable: false`, `floatable: false`, `closable: false` | Its collapse toggle is re-parented into the title bar (`headerHost`), which assumes the rail is at the left edge. Resizable only |
| the view stack (`FocusScope` `content`) | panel `main`, centre | `closable: false`, `floatable: false` | The router lives here; see below |
| `InfoPanel` | panel `details`, `area: Dock.Right` | none in phase 2 | The panel users most want to move, stack under, or put on another monitor |

That is three panels — enough to replace both spring-driven sidebars with real
split lines, let the details panel go anywhere, and lay the groundwork for
more. More panels come later by **peeling views out of the router**, below.

### Why the router stays

`navigate()` in `gui/main.qml` is the heart of Nocturne. It decides
which of sixteen views is visible, keeps per-tab state (`tabTops`), drives the
slide direction, guards editors with unsaved changes and records every move in
`NavigationHistory`. All of that assumes **one** page area showing **one**
view at a time.

Turning every view into its own Quilt panel would mean rewriting that model
into "which panels are open", and it would collide with a constraint the
backend imposes: the profile and editor views share single view models
(`editVM`, `artistVM`, `albumVM`, `playlistTracksVM`). Two artist panels cannot
show two artists, because there is only one `artistVM`.

So the first version moves the whole view stack into one panel, unchanged, and
the router does not know anything happened. `SizeWhileVisible` keeps sizing
every page from the stack's width and height, which now come from the panel.

### Peeling a view out later

Some views do not depend on the router and are worth having side by side with
whatever page is open. The clean candidates, because each reads its own view
model and has no entity to load:

| View | Panel id | Why it works as a panel |
|---|---|---|
| `QueueView` | `queue` | `queueVM`/`historyVM` are global; the queue next to the library is the classic music-app layout |
| Lyrics (the right half of `NowPlayingView`) | `lyrics` | Reads `lyricVM` and the playhead only |
| `ActivityHistoryView` | `history` | Reads its own history model |

Peeling one out is mechanical:

1. Move the view's declaration out of the stack and into its own `DockPanel`.
   Drop its `opacity`, `visible`, `transform` and `SizeWhileVisible` lines;
   give it `anchors.fill: parent`. Keep `active: panel.isOpen && panel.isCurrent`
   so it still stops reading rows while hidden.
2. In the router, make the view's index open the panel instead of switching
   the stack: in `go()`/`navigate()`, `if (route.view === 1) { dock.openPanel("queue"); return }`.
3. Remove the index from the rail's notion of "current page" (the rail lights
   tabs by `viewIndex`; a panel that is open alongside is not "current").

A view lives in exactly one place. It is either in the router's stack or in a
panel, never both: the views are single instances on purpose, because each
keeps its state alive.

---

## What does not change

This was the promise when the work began. The first two entries describe the
package system that [ADR 0017](../architecture/decisions/0017-kroma-ships-one-interface.md) later removed.

- **The GUI API.** No view model, role, signal or property is added or
  removed. `api_version` in `gui.json` stays 18.
- **The package format.** Quilt is more QML files in the same folder; the
  compiler in app/gui/compiler.py bundles every file under the source tree
  already (see [2](02-vendoring-quilt.md#how-it-gets-into-the-kpi)).
- **The backend.** No Python changes are required. One optional one is
  discussed for pop-outs on Windows in
  [5](05-layouts-and-windows.md#frameless-pop-outs-and-the-windows-repair).
- **Every view and component** under `views/` and `components/`, except
  `NavRail`, which gains a small "hosted" switch so the dock, not its own
  spring, decides its width (see
  [3](03-building-the-dock-shell.md#step-3--the-navigation-panel)).

---

## Where to go next

[Vendoring Quilt into the package](02-vendoring-quilt.md).
