# Live workspaces in Nocturne

Click to navigate. Drag to arrange.

Home opens on first launch. The title bar, left sidebar and player stay in place while you change the middle of the window. One tab there is always for browsing. The group it is in is the **main area**, and it is where the sidebar goes. Your layout returns on the next launch, with the same main area.

## Browse

* Click a sidebar destination to open it in the main browsing tab. If it is already open elsewhere, it comes to the front where you left it. Its outline flashes briefly and the pointer moves to its center if your desktop allows it. Clicking the page already visible in the browsing tab does nothing.
* Back and Forward sit at the top right of the main browsing tab. The title bar arrows, Alt+Left and Alt+Right, and the mouse Back and Forward buttons all navigate that tab, even when another panel has focus. The browsing tab has no ×, since something is always in it.
* The sidebar entry that is lit is the page in the main area. A small dot marks the others that are on screen.
* Links and editor requests open in the main browsing tab. For example, editing a track from a separate Queue panel leaves Queue in place with its selection and scroll position. Secondary panels have a close button and no history arrows.
* Ctrl+F focuses library search. Typing always goes to Search. Search comes to the front if it is open. Otherwise it opens in the main area, or in a new tab there when that holds unsaved edits.

## Keep a view in sight

Say you want Queue to stay while you look through albums. Either way works, and both give the same result:

* **Drag.** Click Queue in the sidebar, then drag its heading to the right edge. Two outlines show where Queue will land and which page comes back on the left, such as Albums. Let go to accept. You can also drag Queue straight from the sidebar to the edge while Albums is open.
* **Menu.** Right-click Queue's heading or focus it and press Shift+F10. Choose **Move to right**. From the sidebar, Ctrl+click Queue, or right click it and choose **Open beside**.

Queue now has a place of its own. Click Artists, then Albums: each opens in the main area and Queue stays. Close Queue with its × when you are done.

To take a move back, open **Workspaces** in the title bar and choose **Undo layout change**. Queue fills the window again with Albums behind it. If you have browsed on since, Undo puts the views back where they were and leaves the page you have got to.

Escape cancels a drag. When there is no room for a split, the outline and the menu say so, and **Move to new tab** still works.

## Move and close views

* Drag a heading or a sidebar entry, or a pinned record, to an edge of a view to split it, or to its center to add a tab. The outline shows where it will land before you let go.
* Ctrl+click in the sidebar opens beside the main area, or in a new tab there when a split would be too narrow. Middle-click opens a new tab in the main area. Right click or Shift+F10 has the same choices as a menu.
* Moving a page out of the main area leaves the page before it there. With nothing before it, that is Home, or the first of Songs, Albums, Artists and Playlists that is not open yet. When all of them are open, it is a short page of library links. A page that was never in the main area just moves.
* Several views can share a group as tabs. Icons beside the heading switch between them. When another tab covers the browsing tab, a solid house stands for it, named **Main browsing tab**. The heading's context menu lists the tabs by name as well, which is where most of them are when there is no room for icons.
* That menu has every move as a command: to each side of the main area, to a new tab, to another group, split, reorder, grow, shrink and half size. **Move to group** and the splits ask which group when there are several. Press Tab to go between them and Enter to choose. Escape cancels and changes nothing.
* With several views open, a short bar marks the heading of the one in use. Local actions such as clearing a selection apply there.
* The × closes just that view. The player and running jobs carry on. Closing a view with unsaved edits asks first.
* Artist, album and playlist menus can open a record in a panel of its own, up to eight.
* Ctrl+B collapses the sidebar. Ctrl+I opens Details. Ctrl+1 opens Lyrics. Ctrl-click either entry in navigation to open it beside the browsing tab.
* **Workspaces → Add panel** offers Details, Lyrics, Artwork and Queue. **Undo layout change** steps back through up to 20 changes for this run. **Reset layout** returns to Home. Neither rewinds playback or discards edits.

## Named workspaces

Default, Listening and Library Management are built in. Their main areas start on Home, Lyrics and Songs. Each workspace remembers where its main area is and what was in it. Browsing there does not count as a change to the layout. **Save as new workspace** creates a named copy. Rearranging it only changes the working session. Choose **Update** to replace a saved copy explicitly. Manage lets you rename, duplicate or delete copies. **Back to unsaved layout** returns to the most recent changed layout left behind when switching. Saved layouts hold the records that were open. They exclude drafts, playback and track selection. An editor with unsaved edits keeps them when you switch. Save edits before quitting.

A source page from a plugin comes back with its text but does not send the search again until you ask.

## Detached windows and recovery

Start with `python run.py --quilt-windows` to try native Lyrics and Artwork windows. Use the heading control to detach. Closing the secondary window returns its views. Starting without the flag brings them back into the canvas. Native window placement is left to Wayland where applicable. Other panel types remain docked pending desktop checks.

Use `python run.py --fixed-shell` for the deprecated recovery row. A failed Quilt import also selects that row. It reads the older sidebar keys and leaves the live workspace intact.

## Storage and rollback

Close Kroma before editing its files. Back up session.json and settings.json together. In Nocturne's GUI section, `window.workspace` and `window.workspace.unsaved` are separate session strings. The preference `workspaces` holds named items in settings.json. Nocturne now writes envelope version 2 and retains Quilt layout version 1. The old navigation panel becomes sidebar state. The old Main becomes the saved root destination when available, otherwise Home. A v1 layout never contained complete navigation history.

Beside the layout, `mainView` names the view in the main area. A layout saved before there was one gets it when it opens: Home if it is there, or else the first page for browsing, or else another page. Queue and the editors are not picked. If nothing fits, Home is added beside the rest, or as a tab when there is no room. An empty layout opens with Home. Older live builds ignore `mainView`, but cannot read a layout with the page of library links in it.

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

`tests/test_quilt_navigation.py` drives the shipped shell with real mouse and keyboard input. Start there when changing placement, history or the main area.

The [implementation notes](../implementation-notes.md) list every route, what was removed and what was kept.

| File | Owns |
|---|---|
| `shell/RouteScope.qml` | Commands, unsaved-edit questions, transport keys, loading a record into its model |
| `shell/LiveRoutes.qml` | Which panel shows a route, the browsing tab's history, and which page comes back when one leaves the main area |
| `shell/FixedRoutes.qml` | The same for the recovery row, one page at a time |
| `shell/PageCatalog.qml` | The pages themselves, one of each, drawn in whichever panel holds them |
| `docking/DockShell.qml` | The main area, placement and its preview, undo and session writes |
| `docking/PanelChrome.qml` | A heading, its arrows and menu, and its side of the question which group |
| `shell/PlaceDrag.qml` | Dragging a heading, sidebar entry or pin |
| `docking/BrowsePanel.qml` | An extra artist, album or playlist with a model of its own |
| `docking/Workspace.js` | Reading, checking and converting saved layouts, and finding a main area for one without |
| `docking/WorkspaceStore.qml` | The named workspaces preference |

Paths are under `gui/nocturne/components`. Quilt owns the trees, panel geometry and windows.

Offscreen tests cannot certify a compositor. On X11, Wayland and Windows, check cross-window drags, monitor removal, mixed scaling, native close, keyboard traversal, menus, dialogs, screen readers, reduced motion and high contrast.

## Historical pre-redesign Linux results on 2026-12-18

Kroma f3501e0 plus the phase 04 and 05 changes, Quilt b03f6a6 plus the phase 04 patch (since merged into Quilt as [72662a0](https://github.com/KromaKobra/quilt/commit/72662a0)). Fedora 45, x86-64, Python 3.15.3, Qt and PySide6 6.12.1, Fusion, software renderer, scale 1. The [comparison table](measurements.md) includes ranges and links to both sets of raw measurements.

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
