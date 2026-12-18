# The Nocturne dock shell

Phase 05 puts the real navigation rail, page stack and details panel in one Quilt dock. It is a development option. Ordinary launches still use the fixed layout, including on installations without the native modules.

## Try it on Linux

Use the [native toolchain](../native.md) and an activated Kroma environment. From the repository root, run

```sh
python scripts/build-quilt
python scripts/build-gui
python run.py --quilt-shell
```

Use the bundled Nocturne GUI. Close the player and run `python run.py` for the fixed version. The switch lasts one launch. Both versions read and write the same sidebar and window session keys. A missing dock import produces a diagnostic and loads the fixed row.

Try Ctrl+B, Ctrl+I, dragging either divider, and pulling in from the far right edge. Shrink the window to 940 × 600 and enlarge it again. Open an editor, move to another tab and return. Ctrl+F and Alt+Left/Right still use the window search and history controls. The row starts locked. Separate windows remain disabled.

For a disposable offscreen run, use `python scripts/smoke-quilt --shell`. It checks that the requested dock is visible in the compiled GUI. The ordinary smoke command without the flag still tests the fixed shell. Both also run the independent Quilt and theme probes. Add a PyInstaller directory as the last argument to check a portable build.

## Customize one layout (phase 06)

Choose **Customize Layout** in the title bar. Drag a panel tab into another strip to group them, or onto an edge to split them. Use the close button on Navigation or Details to hide it. Main always remains available, including as a tab. Choosing a page brings Main forward.

**Show Navigation** and **Show Details** open or raise the respective panel. **Reset Layout** stages the original expanded 240 px rail, Main and closed Details with a remembered width of 320 px. **Done** accepts the arrangement and locks it. **Cancel** restores the entry snapshot. Closing while editing also discards the draft. All these controls stay outside the dock.

In the original row the sidebars retain the phase 05 gestures. While editing and in a customized arrangement, Quilt sizes the splits proportionally and draws their dividers. Drag a divider even after Done. Ctrl+B hides or shows Navigation in this arrangement, and Ctrl+I toggles Details. Use Reset Layout followed by Done to return to the original gestures.

### Session and recovery

Nocturne stores one JSON string under the GUI-scoped session key `window.workspace`. Version 1 contains Quilt's public layout, the custom flag and remembered sidebar sizes and collapse state. The window still writes the four legacy sidebar keys for the fixed fallback. A valid workspace takes precedence on the next Quilt launch. No named preferences or Quilt autosave key are used.

[Workspace.js](../../../gui/nocturne/components/docking/Workspace.js) checks the versions, panel inventory, current tabs, split fractions and sidebar widths before restore. Navigation, Main and Details must occur once, either in the tree or explicitly closed. The music panels may occur once or be missing, which means closed, so a session from phase 06 still loads. Main must be in the tree. A missing or invalid workspace starts from the legacy sidebar keys and Quilt's reset layout. An ordinary launch without the switch ignores the workspace.

The window initializes the dock after registration. The dock coalesces settled changes for 300 ms before handing them to settingsVM, which has its own disk flush timer. It skips duplicate snapshots, active split drags and drafts. Closing saves settled changes before the window syncs the session. A crash before the timers fire can lose the newest change.

## Music panels (phase 07)

Queue, Lyrics and Artwork can each have a panel. Choose **Customize Layout**, then **Add Panel**. A new panel opens on the right, or in the right-hand tab group if there is one. Drag its tab to place it, then choose Done. Close it with its tab's close button while editing. The familiar row has none of them, and Reset Layout returns to it. The existing Details panel is the track information panel: it describes the selection, or the playing track when nothing is selected.

Phase 06 builds do not know the new IDs. Going back to one after saving a layout with a music panel starts from the familiar row.

### Who owns what

| Panel | View | Unsaved or selected state |
|---|---|---|
| Queue | The one QueueView, borrowed from its page | Its own selection, kept in the queue's model |
| Lyrics | The one [LyricsPane](../../../gui/nocturne/components/playback/LyricsPane.qml), borrowed from Now Playing | The lyric draft and the track it was opened on. A retime session stays in the view model |
| Artwork | Its own [ArtworkPane](../../../gui/nocturne/components/playback/ArtworkPane.qml), built when first seen and released when closed | None |
| Details | The one InfoPanel, as before | None |
| Main | Every page and editor | Metadata edits, held by the edit view models |

- Borrowing changes an item's visual parent, as phase 05 does for the sidebars. There is no second editor for a record and no second set of subscriptions. While Queue is docked its page shows a button that raises the panel, and choosing Queue in the rail or pressing Ctrl+2 raises it too. While Lyrics is docked, Now Playing shows Up Next.
- A lyric draft survives page changes, moving, tabbing, closing and a change of track. Under its header it then names the track it belongs to, and it saves to that track. Closing the application still discards it, as before.
- Every list on screen keeps its own selection. The details describe the one used last. Opening a panel does not count as using it. When that list goes away, the page's list or the track editor takes the details back. Escape and a press on the background clear every list on screen.
- Playback keys work from a music panel, because the dock passes them on to Main's key handler. Qt leaves the keyboard with a hidden item, so when a panel is closed or goes behind a tab the dock moves the focus to Main. Otherwise typing would continue in a draft nobody can see. Retime keys apply only while the lines are visible.

### What runs when

| | On screen | Behind a tab | Closed |
|---|---|---|---|
| Lyrics | Loads and follows the playhead | Nothing until it returns, then loads once | Same, unless Now Playing shows them |
| Lyric timeline | Crawls with the playhead | Still, then jumps to the current position | Still |
| Artwork | Requests each new cover | Holds the last cover, then requests the current one | Not built |
| Details | Reads the selected or playing track | Marks itself stale, then reads once | Same |
| Queue | Draws its rows | Its model follows the queue, which playback needs anyway. Its equalizer stops | Same |
| Home and History in Main | As before | Inactive, then refreshed | Main cannot be closed |

The view models already had an `active` flag with catch-up, so this needed no lifecycle support in Quilt. `panel.visible` and `panel.isOpen` were enough.

### What it costs

Median and range of five warm processes each, Kroma 8aa6a05 against this phase, alternating revisions and shells. Software renderer, 1440 × 900, 1200 tracks, Songs page, local Opus playing. [Raw data](panels.json), [script](../../../tests/nocturne_panels.py).

| Familiar row | Fixed before | Fixed after | Dock before | Dock after |
|---|---:|---:|---:|---:|
| Launch ms | 614 (607–636) | 612 (603–636) | 639 (636–651) | 639 (631–659) |
| Launch RSS MiB | 362.6 | 363.3 | 368.1 | 368.4 |
| Playing CPU % | 2.6 (1.7–2.9) | 2.4 (1.7–2.7) | 2.2 (1.8–2.7) | 1.4 (1.3–2.5) |
| Track change ms | 3.5 (3.3–4.1) | 3.7 (3.3–4.2) | 4.8 (4.3–4.8) | 4.7 (4.4–4.9) |

| Dock after | All closed | All visible | Hidden behind Main | Closed again |
|---|---:|---:|---:|---:|
| Playing CPU % | 1.2 (1.2–1.3) | 1.6 (1.4–1.7) | 1.4 (1.3–2.5) | 1.1 (1.1–1.7) |
| Frames in one second | 20 | 31 (30–35) | 20 | 20 |
| Track change ms | 4.5 (4.2–4.9) | 9.0 (8.6–10.7) | 4.6 (4.4–7.4) | 5.0 (4.5–5.1) |
| Objects in the window | 14224 | 14378 | 14378 | 14229 |

- The familiar arrangement shows no change outside the ranges, apart from under 1 MiB of memory. Its playback samples were taken right after startup and vary widely. The second table is steadier.
- Hidden panels cost what closed ones do. Visible ones add frames, for the lyrics and equalizer, and about 4.5 ms of work per track change.
- The object count stayed the same through ten cycles of opening and closing all three panels, in every run, and memory rose by 56–156 KiB. Subscriptions to the player, lyrics and queue did not grow either. Rows that a list has released stay subscribed until QML collects them. That also happens at 8aa6a05 on an ordinary track change, so the test collects before it counts.
- Track change is the time the announcement takes, not the time until the next frame. GPU rendering, longer sessions and larger queues are unmeasured.

No shared control was swapped for a Quilt one. The panels reuse existing Nocturne controls, so there was nothing to gain, and the row and album delegates are unchanged.

Added panels raise the window's minimum size, up to the size of the screen. Past that they are squeezed below their own minimum, and their buttons can be clipped.

## Ownership and constraints

- [main.qml](../../../gui/nocturne/main.qml) keeps the title bar and native grips, backdrop, full-height sidebar surfaces and dividers, transport, dialogs, toasts, shortcuts and session writes. One loader creates either [FixedShell.qml](../../../gui/nocturne/components/shell/FixedShell.qml) or [DockShell.qml](../../../gui/nocturne/components/docking/DockShell.qml). Each exposes three visual parents. There is one copy of each view. The content focus scope takes keyboard focus after the loader creates its own scope.
- [MainPanel.qml](../../../gui/nocturne/components/shell/MainPanel.qml) owns the router, NavigationHistory, page instances, column layouts, dirty-editor checks and transport key handlers. Signals request global dialogs, backup, details and errors. The window forwards navigation calls used by existing controls and automation. No new host property or API level is needed. Nocturne and the host use API 18.
- The dock uses stable IDs nav, main and details. Outside editing, all three panels disallow moving and closing via chrome. Floating is always disabled. The window can still open or park details through the public API. Closed details stay instantiated. A closed panel may initially measure 0 × 0 in Quilt. It occupies zero row width in both layouts.
- In the default row both edges use the [phase 04 gestures](../docking.md). The left grip is visually above the row, where the stack clip cannot cut off half its hit area. A stationary click on its page side still clears selection. The right grip remains reachable when details are parked. The dock uses equal minimum and maximum side extents and owns all panel geometry. The main panel reserves 380 px. The right constraint uses the rail's requested extent to avoid a geometry feedback loop. During a rapid shrink, details yield space while the spring settles. Window minimums use the expanded side minima and external chrome so a wide saved preference cannot pin the window open.
- LiveResize follows both grips, their springs and the dock's public resizing state. The shell disables Quilt split grab width and layout interpolation. QuiltBridge.shell suppresses the extra divider paint under the window's continuous material. The separate smoke probe scopes its style to its own dock so a shared engine keeps the application's theme.

## Reproduce the checks

Use the offscreen test defaults. Run the same tests with and without the environment variable. The helper checks which shell actually loaded in the real-window fixtures. Isolated component tests still exercise their own harnesses.

```bash
KROMA_TEST_QUILT_SHELL=1 python -m pytest -q tests/test_{sidebar,sidebar_elastic,right_sidebar,live_resize,tab_navigation,grid_reflow,track_selection_qml,grid_selection_qml,title_bar,sidebar_header,sidebar_pins,scroll_tabs,library_collection_behavior,queue_dismiss}.py
python -m pytest -q tests/test_quilt_theme.py tests/test_quilt_docking.py tests/test_quilt_shell.py tests/test_quilt_music_panels.py tests/test_gui_packages.py tests/test_smoke_mode.py
CAPTURE=panels.json KROMA_TEST_QUILT_SHELL=1 QT_QUICK_BACKEND=software python -m pytest -q tests/nocturne_panels.py
sh tests/capture-nocturne.sh
KROMA_TEST_QUILT_SHELL=1 sh tests/capture-nocturne.sh
```

The [phase 01 method](../baseline/README.md) describes media preparation, renderer limitations and timing boundaries. Keep the two printed temporary directories separate. Compare the three PNGs for each process with the reference PNGs. Each capture also writes geometry, palette, frame intervals, model work and retained object counts to metrics.json. The playback check requires advancing media time, the original track and no pause or restart during navigation and resize.

## Linux results on 2026-12-18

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
