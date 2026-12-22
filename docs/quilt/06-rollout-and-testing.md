# Rollout, testing and risks

> **Historical.** Written when the interface was a replaceable package, compiled into one `.kpi` file with a `gui.json` manifest. All of that is gone: the QML in `gui/` ships as plain files ([ADR 0017](../architecture/decisions/0017-kroma-ships-one-interface.md)). What shipped is recorded in the [implementation notes](implementation-notes.md).

Read this to plan the change as a sequence of shippable steps, to know which
tests move and which to add, and to see every sharp edge in one place.

**Prerequisites:** documents [1](01-how-the-two-fit.md) to
[5](05-layouts-and-windows.md) · [Testing](../architecture/cross-cutting/testing.md).

---

## The phases

Each phase ships on its own, leaves the app fully working, and has an exit
test that says it is done. Nocturne's `version` in `gui.json` moves with each
(a minor bump; `api_version` never moves).

### Phase 0 — vendored, unused

- Copy Quilt in with the sync script ([2](02-vendoring-quilt.md#keeping-the-copy-in-sync)).
- Raise `PySide6>=6.8` in `requirements.txt`.
- No QML file imports it yet.

**Exit:** scripts/build-gui builds; the app starts from the rebuilt bundle;
the existing suite passes unchanged; the import-hygiene test below passes.

### Phase 1 — the same window, built from panels

- `QuiltTheme` and `PanelDividers` ([4](04-your-look-on-top.md)).
- The dock with `navigation`, `main` and `details`
  ([3](03-building-the-dock-shell.md)), `allowPopOut: false`.
- `navigation` pinned; `details` movable inside the window (beside, below or
  tabbed with `main`).
- Layout persistence through `settingsVM`
  ([5](05-layouts-and-windows.md#saving-the-layout)).
- **Migrating the old keys, once.** A user upgrading has
  `window.infoOpen`/`window.infoWidth` and no `window.dockLayout`. In
  `restoreDockLayout`, when nothing is saved: if the old `window.infoOpen`
  was true, `dock.openPanel("details")`; then `removeSession` the three old
  keys. The old width is dropped (Quilt has no "set this panel to N px"; the
  `areaSize` hint gives a quarter of the window). The rail's collapsed state
  keeps its own key and needs nothing.

**Exit:** side by side with the previous build at the same window size, the
default arrangement differs only by the tab strips; collapsing and expanding
the rail, opening and closing details from the player bar, Ctrl+I, the strip's
✕ all agree; a rearranged layout survives a restart; reduced motion removes
Quilt's animations too.

### Phase 2 — locked by default

- Upstream in Quilt: `DockStyle.showTabs` and per-stack strip height
  ([4](04-your-look-on-top.md#the-tab-strip-question)); sync.
- Nocturne: a session-only `layoutEditing` toggle, bound to
  `style.showTabs`, with a control in the title bar or rail footer and
  Ctrl+Shift+L.

**Exit:** with editing off, a screenshot of the default arrangement matches
the pre-Quilt build; split lines still drag; with editing on, every panel can
be grabbed.

### Phase 3 — more panels

- Peel `QueueView`, then lyrics, out of the router
  ([1](01-how-the-two-fit.md#peeling-a-view-out-later)).
- Bump `dockLayoutVersion` if old layouts would be wrong, not merely
  incomplete.

**Exit:** queue beside library, lyrics beside anything, each keeps its
scroll position across moves; the router's history never lists a page that is
now a panel.

### Phase 4 — pop-outs

- `PopoutWindow` and `allowPopOut: true`
  ([5](05-layouts-and-windows.md#pop-out-windows)).
- `context: Qt.ApplicationShortcut` on the shortcuts that should work from a
  pop-out.
- Optionally a slot for frameless pop-outs on Windows.

**Exit:** a popped-out details panel follows the playing track, survives a
restart (size everywhere, position where the platform allows), and comes home
when its window is closed.

---

## Testing

### What runs where

Kroma's suite runs offscreen (`tests/conftest.py` forces
`QT_QPA_PLATFORM=offscreen`), and must stay that way. Two consequences for
Quilt:

- **Panel drags cannot be tested offscreen.** Every Quilt drag is a platform
  drag-and-drop (`Drag.Automatic`), and the offscreen platform has no drag
  loop. Test the *outcome* of a drag through Quilt's API instead —
  `openPanel(id)`, `closePanel(id)`, `restoreLayout(json)`, `saveLayout` —
  which run the same tree functions a drop does.
- **Split-line drags can.** They are ordinary pointer handlers on the
  `SplitHandles` item; synthesised mouse presses and moves reach them
  offscreen like any other drag in the existing tests.

Quilt's own behaviour (tree operations, hit-testing, split lines, styles) is
covered by its suite: run `./run-tests.sh` in the Quilt repository before
every sync. Kroma's tests cover only the integration.

### On-screen, and only with permission

The project rule (`CLAUDE.md`) allows `KROMA_TEST_ONSCREEN=1` only for bugs
involving the window manager or compositor, and asks first because it opens
windows on the desktop. Phase 4 is the one place that applies: pop-out
placement on Wayland and X11, tearing a tab off outside the window, tiling
rules on Hyprland, and the Windows frame. Those are manual-checklist items
(Quilt's `quilt/docs/testing.md` has one) or on-screen tests run on request,
not part of the default suite.

### Existing tests that will change

These reach into the shell by `objectName` or by the properties that phase 1
replaces. Objects keep their names (`navRail`, `infoPanel`, `contentArea`),
and `findChild` still finds them because a panel's QObject parent never
changes — so most assertions survive. What moves is **geometry and the
resize handle**:

| Test | Couples to | What changes |
|---|---|---|
| `tests/test_right_sidebar.py` | `infoResizeHandle`, `infoWidth`, `infoOpen`, `infoPanel` geometry | The handle is gone; width comes from the layout; `infoOpen` is read-only. Rewrite around `openPanel`/`closePanel` and the panel's width limits (240–520) |
| `tests/test_sidebar.py` | `navRail`, `contentArea`, `sidebarWidth` | Rail width now comes from panel limits; content's left edge is the rail's right edge plus the 1 px seam |
| `tests/test_title_bar.py` | `navigationSurface`, `detailsSurface`, `sidebarWidth` | The two window-level surfaces are gone (they live inside panels); the title bar's sidebar region still follows `nav.width` |
| `tests/test_live_resize.py` | `navRail`, `contentArea` | `LiveResize.active` now follows `dock.resizing`; drive it with a split-line drag |
| `tests/test_library_display_options.py` | `infoOpen`, `infoWidth` | Set state through `setInfoOpen(open)` instead of writing the property |
| `tests/test_sidebar_header.py`, `tests/test_column_sort.py`, `tests/test_songs_header.py`, `tests/test_tab_navigation.py`, `tests/test_scroll_tabs.py` | `navRail` | Probably nothing — they use the rail, not its geometry. Run them first |

### Tests to add

| Test | Pins |
|---|---|
| **Import hygiene** (no Qt needed) | No `.qml` under `gui/` outside `Quilt/` contains an unqualified `import Quilt` or `import Quilt.Style`; only `main.qml` and `components/shell/` import Quilt at all |
| **Default arrangement** | First launch: `navigation` and `main` open, `details` closed; `saveLayout().main` is a row of the two |
| **Details round trip** | Player bar toggle, Ctrl+I and `closePanel("details")` all flip `mainWindow.infoOpen`; reopening returns it to the group it left |
| **Rail collapse** | `nav.toggle()` pins the panel at 64 px; toggling back restores the previous width exactly (the weight is kept) |
| **Persistence** | A layout written to `window.dockLayout` is restored on the next load; an unknown panel id in it is ignored; a mismatched `dockLayoutVersion` falls back to the default; invalid JSON logs and falls back |
| **Old-key migration** | `window.infoOpen: true` with no `window.dockLayout` opens `details` once, and the old keys are removed |
| **Theme bridge** | Changing `Theme.prefs.accent` changes `dock.style.accent`; switching to light flips `QS.Theme.dark`; `reducedMotion` zeroes `QS.Theme.durationLayout` |
| **Live resize** | A split-line drag sets `LiveResize.active` for its duration and clears it on release |

The `main.qml`-loading tests already have a pattern for this (an engine with
the package's directory on the import path, then `engine.load(main.qml)`; see
`tests/test_artists_grid.py`). The vendored `Quilt/` folder is inside that
directory, so no test needs an extra import path.

---

## Risks and sharp edges

| Risk | Effect | Mitigation |
|---|---|---|
| Unqualified `import Quilt` in a Nocturne file | `Theme`, `Icon`, `Menu` silently become Quilt's; colours go wrong with no error | Qualified imports only; the hygiene test |
| Something binds a `DockPanel`'s `visible`, `parent`, `x`/`y`/`width`/`height` | Fights Quilt; panels vanish or jump | Content uses `anchors.fill: parent`; state goes through `open`/`close` |
| Panel id renamed | That panel drops out of every saved layout | Ids are forever; bump `dockLayoutVersion` deliberately instead |
| `restoreLayout` called before the main area completes | Returns `false`; the saved layout is ignored | `Qt.callLater`, or the upstream `savedLayout` property |
| Quilt's autosave switched on by mistake | A second, QSettings-backed copy of state outside the vault (ADR 0009) | Leave `autoSaveKey` empty; mention it in review |
| Opaque colour anywhere in Quilt's chrome | The ambient backdrop disappears behind it | Transparent `background`, `panel`, `tabBar`; check with ambient on |
| Default pop-out window | Black window (transparent `color`), no backdrop | Always supply `PopoutWindow` before enabling pop-outs |
| Frameless pop-out on Windows | Loses snapping, taskbar minimise, real maximise | Native frames for pop-outs until that slot exists |
| Main-window `Shortcut`s in a pop-out | Ctrl+I and friends do nothing there | `context: Qt.ApplicationShortcut` where it should work everywhere |
| Two views wanting one view model | Two artist panels would show the same artist | Only peel out views with their own models; editors and profiles stay in the router |
| Vendored copy edited in place | Lost at the next sync, never covered by Quilt's tests | All changes upstream first |
| Qt below 6.8 | Load failure on Quilt's imports | `requirements.txt` floor; the bundle's `qt_version` |
| Tab strips change the look (phase 1) | Visible 32 px headings on rail, page and details | Phase 2's locked mode |

---

## Changes worth making upstream in Quilt

Everything above works with Quilt as it is at `13e5d53`, except where it says
otherwise. These additions, made in the Quilt repository and synced, remove
the workarounds. They are general — any panel-based app wants them — so they
belong in Quilt rather than in a Nocturne fork of it.

| # | Addition | Removes | Size |
|---|---|---|---|
| 1 | **Collapsible panels:** `DockPanel.collapsedWidth`/`collapsedHeight` and `collapseThreshold`, honoured by the split-line drag (release past the threshold snaps to the collapsed size, as `SidebarResizeHandle` does) and by a `collapsed` property | The rail's lost drag-to-collapse ([3](03-building-the-dock-shell.md#what-the-rail-loses-and-how-to-get-it-back)) | Medium: `LayoutTree.js` limits plus `endResize` |
| 2 | **`DockStyle.showTabs`**, with strip height decided per stack (`showTabs` or more than one panel) | Strips in a locked layout ([4](04-your-look-on-top.md#the-tab-strip-question)) | Medium: `DockStack.qml`, and `LayoutTree.js` reading strip height per stack in limits and hit-testing |
| 3 | **Document `DockArea.resizing` and `DockArea.geometry`** in the API reference, or add `DockStyle.divider` and draw seams in Quilt | Relying on undocumented properties for `LiveResize` and `PanelDividers` | Small |
| 4 | **`DockArea.savedLayout`**: a layout the main area restores in place of `defaultLayout` at start-up | The `Qt.callLater` restore | Small: one branch beside `loadSaved` in `DockArea.qml` |
| 5 | **Animate limit changes** for one layout period, as structural changes are | The instant rail collapse | Small |
| 6 | **`DockArea.setPanelExtent(id, px)`**: set a panel's size along its split | Dropping the old `infoWidth` on migration; programmatic "make details 320 px" | Small: weights from pixels, the inverse of `distribute` |

---

## Where to go next

Back to the [README](README.md), or straight to
[phase 0](#phase-0--vendored-unused).
