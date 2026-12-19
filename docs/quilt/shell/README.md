# Live workspaces in Nocturne

Home opens on first launch. The title bar, left sidebar and player stay in place while you change the middle of the window. Closing every view leaves an empty canvas. Your layout, including an empty one, returns on the next launch.

## Open and move views

* Click a sidebar destination. If it is already open, it comes to the front wherever it is. If not, it fills an empty canvas, or replaces the visible view when there is one group. With several groups, each one offers a **Replace** button. Click one, or press Tab to move between them and Enter to choose. Escape cancels and changes nothing.
* Ctrl+click opens beside another view. When a split would be too narrow, the new view joins the group instead. Drag a destination, or a pinned record, to an edge to split or to the center to stack. Right click or Shift+F10 on a sidebar entry has the same choices as a menu.
* Drag a heading to move a view. The outline shows where it will land before you let go. A group shows an icon for each of its other views beside the heading. The three-dot menu has every move as a command: move to a group, split, reorder, grow, shrink, half size and close. It also lists the views in the group by name, which is where they are when there is no room for icons.
* With several views open, a short bar marks the heading of the one in use. Keyboard shortcuts and the title bar's arrows belong to it. It never decides what a sidebar click replaces.
* The × closes just that view. The player and running jobs carry on. Closing a view with unsaved edits asks first.
* Ctrl+B collapses the sidebar. Ctrl+I shows or hides Details. When Details is alone at the right edge, pull its divider toward the edge until the release hint appears. Move back or press Escape to cancel.
* Links go where you clicked them: an artist opened from an album takes that album's place, and Back in that heading returns to it. Each view has its own history, scrolling and selection. Artist, album and playlist menus can open a record in a panel of its own, up to eight.
* Ctrl+F focuses library search. Typing always goes to Search. Search comes to the front if it is open. Otherwise it replaces the only view, or joins the largest group when there are several, and never replaces unsaved edits.
* **Workspaces → Add panel** offers Details, Lyrics, Artwork and Queue. **Undo layout change** steps back through up to 20 changes for this run. **Reset layout** returns to Home. Neither rewinds playback or discards edits.

## Named workspaces

Default, Listening and Library Management are built in. **Save as new workspace** creates a named copy. Rearranging it only changes the working session. Choose **Update** to replace a saved copy explicitly. Manage lets you rename, duplicate or delete copies. **Back to unsaved layout** returns to the most recent changed layout left behind when switching. Saved layouts hold the records that were open. They exclude drafts, playback and track selection. An editor with unsaved edits keeps them when you switch. Save edits before quitting.

A source page from a plugin comes back with its text but does not send the search again until you ask.

## Detached windows and recovery

Start with `python run.py --quilt-windows` to try native Lyrics and Artwork windows. Use the heading control to detach. Closing the secondary window returns its views. Starting without the flag brings them back into the canvas. Native window placement is left to Wayland where applicable. Other panel types remain docked pending desktop checks.

Use `python run.py --fixed-shell` for the deprecated recovery row. A failed Quilt import also selects that row. It reads the older sidebar keys and leaves the live workspace intact.

## Storage and rollback

Close Kroma before editing its files. Back up session.json and settings.json together. In Nocturne's GUI section, `window.workspace` and `window.workspace.unsaved` are separate session strings. The preference `workspaces` holds named items in settings.json. Nocturne now writes envelope version 2 and retains Quilt layout version 1. The old navigation panel becomes sidebar state. The old Main becomes the saved root destination when available, otherwise Home. A v1 layout never contained complete navigation history.

Migration keeps the original strings under the same keys with a `.v1` suffix. An unreadable working session starts on Home and stays untouched until you change the layout, when it moves to `window.workspace.unread`. An unreadable list of named workspaces moves to `workspaces.unread` the first time you save one. One unreadable workspace in a good list stays in the list and can be deleted.

To go back to the older build, close Kroma and either restore both backed-up files or undo the migration by hand:

| File | Copy | Over |
|---|---|---|
| session.json | `window.workspace.v1` | `window.workspace` |
| session.json | `window.workspace.unsaved.v1` | `window.workspace.unsaved` |
| settings.json | `workspaces.v1` | `workspaces` |

Delete the original key when it has no `.v1` copy, since the older build cannot read it. Then delete the `.v1` keys, so that a later upgrade converts the layouts you have by then. Workspaces saved since the migration exist only in the newer format and are lost this way. Libraries, playlists, playback and other settings are not part of this.

## Development and verification

Follow the [native build guide](../native.md). The staged Quilt build is unchanged. Rebuild Nocturne after QML edits.

```sh
python scripts/build-gui
python scripts/smoke-quilt --shell
KROMA_LIVE_CAPTURES=/tmp/live python -m pytest -q tests/test_quilt_shell.py
python -m pytest -q tests/test_quilt_*.py tests/test_tab_navigation.py tests/test_gui_bundle.py tests/test_gui_packages.py tests/test_smoke_mode.py
python -m pytest -q
```

`tests/test_quilt_navigation.py` drives the shipped shell with real mouse and keyboard input. Start there when changing placement, history or the chooser.

The [implementation notes](../implementation-notes.md) list every route, what was removed and what was kept.

| File | Owns |
|---|---|
| `shell/RouteScope.qml` | Commands, unsaved-edit questions, transport keys, loading a record into its model |
| `shell/LiveRoutes.qml` | Which panel shows a route, and each panel's history |
| `shell/FixedRoutes.qml` | The same for the recovery row, one page at a time |
| `shell/PageCatalog.qml` | The pages themselves, one of each, drawn in whichever panel holds them |
| `docking/DockShell.qml` | Placement, the chooser, undo and session writes |
| `docking/PanelChrome.qml` | A heading, its menu and its side of the chooser |
| `shell/PlaceDrag.qml` | Dragging a heading, sidebar entry or pin |
| `docking/BrowsePanel.qml` | An extra artist, album or playlist with a model of its own |
| `docking/Workspace.js` | Reading, checking and converting saved layouts |
| `docking/WorkspaceStore.qml` | The named workspaces preference |

Paths are under `gui/nocturne/components`. Quilt owns the trees, panel geometry and windows.

Offscreen tests cannot certify a compositor. On X11, Wayland and Windows, check cross-window drags, monitor removal, mixed scaling, native close, keyboard traversal, menus, dialogs, screen readers, reduced motion and high contrast.

## Historical pre-redesign Linux results on 2026-12-18

Kroma f3501e0 plus the phase 04 and 05 changes, Quilt b03f6a6 plus the [phase 04 patch](../../../packaging/quilt/docking.patch). Fedora 45, x86-64, Python 3.15.3, Qt and PySide6 6.12.1, Fusion, software renderer, scale 1. The [comparison table](measurements.md) includes ranges and links to both sets of raw measurements.

I alternated shells in pairs of cold and warm processes. The table uses five pairs per shell after the loader focus and width fixes. Early development runs are excluded. Some runs overlapped other tests or packaging. The left-margin click fix landed during measurement. The capture drags the right divider and never clicks that margin. A stopped capture batch resumed with the matching warm cache. Filesystem cache and machine load were uncontrolled.

### Appearance

All 60 frames matched the phase 01 visible dimensions and accent values. The locked window had the same title, player and sidebar boundaries at all three sizes. The closed details host started at zero height as well as zero width. The following differences remained in a pixel comparison with the [reference frames](../baseline/README.md).

- Dark Songs at 1280 × 780 differed only in the 42-pixel-wide thumbnail column. Image readiness varied on both shells.
- Artwork Albums at 1440 × 900 and light Albums at 940 × 600 showed small differences in the playing progress indicator and the rasterization of individual characters in album and artist labels. The largest changed area by pixel count inside the dock was 397 pixels on the artwork page and 682 on the light page. Inspection showed the same text and card placement. Quilt rounds split positions during resize. The precise cause of the variable glyph pixels is unverified.
- Outside those regions, the sidebar gradients, seams, title bar and controls matched. The software backend cannot verify full blur or masked covers.

### Performance and playback

The original phase 01 launch medians were 761 ms cold and 619 ms warm. The current fixed row took 756 and 620 ms. Quilt took 805 and 657 ms, about 50 and 37 ms more than the fixed row. Launch RSS rose by 4.6–4.9 MiB. The new path loads the native dock and theme, Qt Quick Shapes and QML Core. The default path skips these dock imports. The measurements include initial layout and first paint, so they cannot assign the cost to individual modules.

During dragging, Quilt's median p95 interval was 23.0 ms cold and 23.1 ms warm. The fixed row measured 22.3 and 22.6 ms, with overlapping ranges. Phase 01 measured 21.6 ms for both. Both current layouts had one column change during each drag, none afterward, no additional grid delegates or cover calls during drag and at most two gaps over 25 ms. No repeated idle frame source appeared. There was one details view with the same 127 descendants after ten close/reopen cycles. Longer-term retention remains unmeasured.

Playback advanced 1.98–2.02 seconds in each two-second sample across both layouts. The same track kept playing through navigation, scrolling and resize. This checks transport continuity with a local silent Opus file. It cannot detect audible glitches or prove network playback. The added launch and memory cost is a reason to keep the candidate opt-in while evaluating the real desktop renderer.
