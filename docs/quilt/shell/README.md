# The Nocturne dock shell

Quilt is the default Nocturne shell. The fixed shell is deprecated. Earlier comparisons and measurements below describe the migration builds.

## Try it on Linux

Use the [native toolchain](../native.md) and an activated Kroma environment. From the repository root, run

```sh
python scripts/build-quilt
python scripts/build-gui
python run.py
```

Use the bundled Nocturne GUI. Close the player and run `python run.py --fixed-shell` for recovery. The switch lasts one launch. Both versions read and write the same sidebar and window session keys. A missing dock import produces a diagnostic and loads the fixed row.

Try Ctrl+B, Ctrl+I, dragging either divider, and pulling in from the far right edge. Shrink the window to 940 × 600 and enlarge it again. Open an editor, move to another tab and return. Ctrl+F and Alt+Left/Right still use the window search and history controls. The row starts locked. Separate windows require `--quilt-windows`.

For a disposable offscreen run, use `python scripts/smoke-quilt --shell`. It checks that the requested dock is visible in the compiled GUI. Without the flag the probe does not require the dock to be visible. Both also run the independent Quilt and theme probes. Add a PyInstaller directory as the last argument to check a portable build.

## Customize one layout (phase 06)

Choose **Customize Layout** in the title bar. Drag a panel tab into another strip to group them, or onto an edge to split them. Use the close button on Navigation or Details to hide it. Main always remains available, including as a tab. Choosing a page brings Main forward.

**Show Navigation** and **Show Details** open or raise the respective panel. **Reset Layout** stages the original expanded 240 px rail, Main and closed Details with a remembered width of 320 px. **Done** accepts the arrangement and locks it. **Cancel** restores the entry snapshot. Closing while editing also discards the draft. All these controls stay outside the dock.

In the original row the sidebars retain the phase 05 gestures. While editing and in a customized arrangement, Quilt sizes the splits proportionally and draws their dividers. Drag a divider even after Done. Ctrl+B hides or shows Navigation in this arrangement, and Ctrl+I toggles Details. Use Reset Layout followed by Done to return to the original gestures.

### Session and recovery

Nocturne stores one JSON string under the GUI-scoped session key `window.workspace`. Version 1 contains Quilt's public layout, the custom flag and remembered sidebar sizes and collapse state. A valid workspace takes precedence on the next Quilt launch. Quilt's autosave key is not used. [Named workspaces](#named-workspaces-phase-09) are stored separately, as preferences.

The four older sidebar keys hold the familiar row's sidebars. The fixed fallback starts from them. Since phase 09 the dock writes them only while Default is open and uncustomized, so another arrangement no longer changes what the fallback looks like.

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

## Browse panels (phase 08)

A browse panel shows one artist, album or playlist beside whatever Main is showing. Right-click an artist, album or playlist, or use the menu on its page, and choose **Open in new panel**. The panel opens to the right of Main. A second one opens below the first, and later ones join it as tabs. There can be eight. Close one with the button in its header, or with its tab's close button while customizing. Customize Layout moves them like any other panel.

The familiar row has none, and the fixed shell does not offer the menu entry. Opening one does not need Customize Layout, because it adds a panel without moving the others.

### What is separate and what is shared

Before the split, Main's pages read four view models that each hold one open record. Two pages of one kind would have shown the same record.

| | Each panel has its own | Shared by everything |
|---|---|---|
| Record and list | [LibraryArtist, LibraryAlbum, AlbumTracks, PlaylistTracks](../../GUI_API.md#declaring-your-own-pages) and TrackQuery | Database, services, the row cache and covers. A second list adds track ids, not rows |
| Navigation | Its own history of up to 20 steps | Main's router and history, which a panel never moves |
| Selection and scroll position | Yes, and each history step remembers both | Details describe the list that was used last, as in phase 07 |
| Columns | How they fit the panel's width | Which columns there are and their order. A change in one place shows in all |
| Editing | Nothing | The one artist, album and track editor, in Main |
| Queue, playback, pins, dialogs | Nothing | All of it |

Search, the library lists, imports, plugin source pages and Now Playing stay single and stay in Main. Each is either application state or the place you start from to open a panel.

### Editing

An edit command in a browse panel opens the editor in Main. There is never a second unsaved version of a record, so two panels cannot overwrite each other. A save reaches every panel through the event bus. The exceptions are dragging rows in an album or playlist and removing them, which are written at once and appear in every other list of it.

A record can also change while its editor is open, for example when a panel renames a playlist's track or a download finishes. The editor then takes the new values for the fields you have not touched, and keeps the ones you have.

Album repairs (split, unify, find tracks, reorder from source) are offered in Main only. They work on `albumVM`, which holds Main's album.

### Keyboard

The panel you pressed or opened last has the keyboard. Select all, Escape, arrows and Delete act on its list. Alt+Left and Alt+Right step its history. The arrows in the title bar always belong to Main. Playback keys work from every panel. When a panel closes or goes behind a tab, the keyboard returns to Main.

### Late results

A page is rebuilt for each step, so a list that is still loading for the previous page has nothing to arrive at. Plugin refreshes and identifications now carry the record they were started for. Before, starting one and opening another artist wrote the first artist's id onto the second.

### What a session keeps

`window.workspace` stays at version 1 and gains an optional `panels` list. Each entry has an ID (`browse-N`), a kind, an entity id, a scroll position and up to 500 selected track ids. The history of steps is not saved. On launch the dock first creates and registers these panels, then hands Quilt the layout that names them. [Workspace.js](../../../gui/nocturne/components/docking/Workspace.js) refuses a workspace whose panels and layout do not match, and the launch starts from the familiar row.

- A panel behind a tab is restored without building its page. The page is built when first seen.
- An entity that no longer exists is a message in the panel, with Back and Close. It does not take up the id of a newer record.
- A phase 07 build does not know the new IDs and starts from the familiar row.

### What browse panels cost

Median and range of five warm processes each, Kroma 4412276 against this phase, alternating revisions and shells. Software renderer, 1440 × 900, 1200 tracks, local Opus playing. [Raw data](browse.json), [script](../../../tests/nocturne_browse.py).

| No browse panel | Fixed before | Fixed after | Dock before | Dock after |
|---|---:|---:|---:|---:|
| Launch ms | 639 (610–642) | 643 (618–672) | 657 (636–699) | 684 (643–752) |
| Launch RSS MiB | 362.6 | 364.5 | 367.5 | 369.5 |
| Playing CPU % | 1.4 (1.2–1.8) | 1.4 (1.2–1.9) | 1.3 (1.1–1.4) | 1.7 (1.1–1.9) |
| Track change ms | 3.4 (3.3–3.5) | 3.8 (3.0–5.0) | 4.9 (4.5–6.0) | 5.2 (4.4–6.9) |
| Open an artist in Main, ms | 91 (69–92) | 90 (60–113) | 90 (60–91) | 93 (90–95) |
| Objects in the window | 14170 | 14530 | 14220 | 14590 |

| Dock after, two artist panels | Before opening | Visible | Behind Main | Closed |
|---|---:|---:|---:|---:|
| Playing CPU % | 1.6 (1.4–2.1) | 1.9 (1.7–2.9) | 1.5 (1.5–2.1) | 1.8 (1.3–2.7) |
| Frames in one second | 45 | 51 (50–54) | 46 | 46 |
| Track change ms | 6.4 (5.6–8.0) | 7.1 (6.3–7.5) | 7.2 (7.0–8.1) | 7.9 (6.5–8.8) |
| Objects in the window | 14620 | 16530 | 16530 | 14620 |
| Event handlers | 124 | 146 | 146 | 124 |
| RSS MiB | 453.5 | 479.1 | 484.0 | 473.4 |

- Without a browse panel the timings overlap. Memory is about 2 MiB higher and the window has about 360 more objects. The dock's median launch is 26 ms slower, inside the ranges, so five runs cannot settle it.
- A panel shows its rows 71 to 76 ms after the command, and 64 ms (51–82) once one has been open. An artist page in Main takes 93 ms the first time.
- Track changes get slower as the run goes on, with or without panels. One control run that never opened a panel went from 7.1 to between 7.5 and 8.6 ms. The panels add nothing that stands out from that.
- About 20 MiB stays in use after the first panels close. It does not keep growing. After 30 cycles to settle, 160 more cycles of opening and closing two panels left the live heap at 280.9 MiB, from 282.0. Objects and handlers were the same after every cycle.
- GPU rendering, long sessions and libraries far above 1200 tracks are unmeasured.

## Named workspaces (phase 09)

A workspace is a named way to arrange the window. The panel button in the title bar, beside Customize Layout, opens the menu. Three are built in.

| Workspace | Arrangement |
|---|---|
| Default | The familiar row from phase 05 |
| Listening | Artwork above Queue, and Lyrics beside them. Main is a tab behind Lyrics |
| Library Management | Navigation, Main, and Details with Queue as a second tab |

Arrange the window, then choose **Save as new workspace…** to keep it under a name of your own. **Update…** puts the current arrangement into the saved workspace that is open, after asking. **Manage workspaces…** lists them all, to open, duplicate, rename or delete. In that list, Up, Down and Return choose one, F2 renames and Delete deletes.

- Opening a workspace changes the arrangement only. Playback, the queue, the page in Main, unsaved lyrics and unsaved metadata stay as they are.
- What is on screen is a working copy. Moving panels never changes a saved workspace. The menu marks the open one as *changed*, and choosing it again puts it back. Which tab is in front does not count as a change.
- An arrangement that you leave without saving can be had back with **Back to unsaved layout**, also after a restart. There is room for one, the last.
- Default keeps the sidebar widths, collapse state and details you last had there. Reset Layout returns those to their first values and goes to Default.
- Built-in workspaces cannot be renamed, updated or deleted. Duplicate one to change it. A name can be used once, whatever its case, and includes the built-in names. Saving under a name that is taken is refused, never treated as a replacement.
- Switching is not offered while the layout is being edited. Choose Done or Cancel first.
- Deleting the open workspace leaves the window as it is, without a name.

Listening needs a window about 670 px high. A lower one grows, as it does for any added panel, and stays that size afterwards.

### Where it is kept

| | Key | File |
|---|---|---|
| Named workspaces | `workspaces` | settings.json, with the other preferences. Backups carry it |
| The arrangement on screen | `window.workspace` | session.json. Gains an optional `preset`, the workspace it came from |
| The one left unsaved | `window.workspace.unsaved` | session.json, in the same form |

`workspaces` is one JSON string, `{version, items}`. An item has an id (`own-N`), a name and what [Workspace.js](../../../gui/nocturne/components/docking/Workspace.js) calls its definition: Quilt's layout under `layout`, exactly as Quilt wrote it, the custom flag, and `panels` with the id, kind and entity of each browse panel. A saved familiar row also has its sidebar sizes, which its layout does not contain. Scroll positions, selections, history steps and drafts are left out. Built-in workspaces are code and are never written. [WorkspaceStore.qml](../../../gui/nocturne/components/docking/WorkspaceStore.qml) owns the list.

Deleting session.json returns the window to Default and keeps every named workspace.

### When one cannot be opened

[DockShell.qml](../../../gui/nocturne/components/docking/DockShell.qml) stages a workspace first. It drops what no longer exists, gives the browse panels free ids, checks the result with the same rules as a session, and makes the new browse panels. Only then does Quilt restore the layout, and the old browse panels go last. If any step fails, the window stays or goes back as it was, with a message.

| Found | What happens |
|---|---|
| A panel this version does not know | Left out, and its neighbours take the space. The saved workspace is not rewritten |
| A panel newer than the workspace | Closed |
| A deleted artist, album or playlist | Its panel says so, as in phase 08. The rest opens |
| Something that is not a layout, or has no Main | Refused. It stays in the list, to be renamed or deleted |
| An entry without a name or id | Not shown, and kept as it is |
| A list from a later version, or damaged | Not shown. The first change moves it to `workspaces.unread` instead of writing over it |

A browse panel that both arrangements have is the same panel before and after, with its scroll position, selection and history.

SQLite can give the id of a deleted playlist to a new one. A workspace saved with the old one then opens the new one. A panel that is open when its playlist is deleted does not have this problem.

A phase 08 build ignores the two new keys and the `preset` field, and opens the arrangement on screen as before.

### What workspaces cost

Median and range of five warm processes each, Kroma aacd757 against 0038d77 plus the final wording of one menu entry, alternating revisions and shells. Software renderer, 1440 × 900, 1200 tracks, local Opus playing. [Raw data](workspaces.json), [script](../../../tests/nocturne_workspaces.py).

| No workspace opened | Fixed before | Fixed after | Dock before | Dock after |
|---|---:|---:|---:|---:|
| Launch ms | 627 (626–645) | 624 (618–636) | 662 (651–671) | 663 (658–667) |
| Launch RSS MiB | 364.5 | 364.3 | 369.5 | 369.7 |
| Playing CPU % | 1.2 (1.1–1.3) | 1.1 (1.0–1.3) | 1.2 (1.1–1.4) | 1.3 (1.1–1.5) |
| Objects in the window | 14534 | 14551 | 14594 | 14612 |

| Switching to | The call, ms | Until the next frame, ms | Slowest frame of ten, ms |
|---|---:|---:|---:|
| Listening | 17.4 (17.3–18.1) | 23.4 (23.1–24.1) | 27.6 (27.3–30.1) |
| Library Management | 9.0 (8.7–9.3) | 20.9 (20.7–21.9) | 24.6 (22.5–26.7) |
| A saved one with two artist panels | 46.4 (45.0–47.6) | 78.9 (75.8–80.5) | 83.8 (81.1–92.3) |
| Default | 10.4 (10.2–10.5) | 32.7 (31.8–33.0) | 35.4 (33.2–36.2) |

- Without opening a workspace nothing stands out. The menu and its dialogs are built the first time they are used.
- The same track played on through all 40 switches of every run, with no track change, pause or seek. Over a run the playhead and the clock agreed to within 70 ms. This says nothing about audible gaps.
- No switch opened a window. The number of objects was the same after every round in every run.
- Visiting every panel raised memory from 396 to 436 MiB, and it stayed there. In one longer run, 240 switches took it from 434 to 443 MiB. About half of that was one step, and the last 120 switches added 1.3 MiB. The cause of that remainder was not looked for.
- GPU rendering, larger libraries and long sessions are unmeasured.

## Detached windows (phase 10)

After building the native modules and GUI, run `python run.py --quilt-windows`. Use a disposable library for testing.

1. Choose **Customize Layout**. Add Lyrics and Artwork from **Add Panel**.
2. Hover over the Lyrics tab strip and choose **Pop out into a new window**. Drag Artwork by its tab onto the new window. Drop near an edge for a split or over the tab strip for tabs. Choose **Done** in Main.
3. Move the window, close Main and launch again with both flags. Close the secondary window to return its panels to Main. To move only one back, enter Customize Layout and drag its tab back. Cancel restores the previous arrangement.

Only Lyrics and Artwork can leave Main. Queue, browsing panels, navigation and Details stay with Main's menus, editors and selection. Quilt supplies the tab menu, tooltips, theme, palette, font and native window frame. The lyrics timeline uses global pointer deltas and local tooltips. Artwork opens its playlist popup in its current window and requests Details in Main. Playback keys use the existing MainPanel handler. Navigation shortcuts stay in Main. Moving a panel preserves the live lyric editor. Save edits before quitting since drafts are never serialized.

The session and named arrangements use Quilt's version 1 window list. Moving or resizing a window schedules a session save. Closing Main cancels unfinished customization, flushes the settled session and disables writes before Quilt tears down secondary windows. Launch without `--quilt-windows` to recover detached panels as Main tabs. This can replace the working copy. Named layouts stay intact. Reset Layout and Done restore the familiar row. Use `--fixed-shell` for the deprecated shell.

Qt supplies logical screen coordinates. The window checks its bounds on show and when the screen or available desktop changes, reserving space for decorations. Missing positions fall back to the first available screen. Wayland controls placement. Frame margins are estimates, and reported available desktop dimensions can span multiple screens.

### Desktop checks still required

On Linux X11, Wayland and Windows, check dragging between windows, releasing outside, Escape cancellation, switching focus while typing, playlist and tooltip placement, native minimize, maximize and close, and quitting with secondary windows open. Restart after unplugging a display, unplug one while running and move between monitors with different scaling and negative origins. Check title bar reachability and that transport keys fire once. Keep detached windows opt-in until these pass. Windows uses native decorations.

## Ownership and constraints

- [main.qml](../../../gui/nocturne/main.qml) keeps the title bar and native grips, backdrop, full-height sidebar surfaces and dividers, transport, dialogs, toasts, shortcuts and session writes. One loader creates either [FixedShell.qml](../../../gui/nocturne/components/shell/FixedShell.qml) or [DockShell.qml](../../../gui/nocturne/components/docking/DockShell.qml). Each exposes three visual parents. There is one copy of each view. The content focus scope takes keyboard focus after the loader creates its own scope.
- [MainPanel.qml](../../../gui/nocturne/components/shell/MainPanel.qml) owns the router, NavigationHistory, page instances, column layouts, dirty-editor checks and transport key handlers. Signals request global dialogs, backup, details and errors. The window forwards navigation calls used by existing controls and automation. Nocturne and the host use API 18. Phase 08 added four types to it.
- [BrowsePanel.qml](../../../gui/nocturne/components/docking/BrowsePanel.qml) owns one browse panel, and DockShell.qml creates and destroys them. A page component takes its record as a property. Main passes the single view models, a panel passes its own objects.
- The tests wait with `wait()` from [nocturne_shell.py](../../../tests/nocturne_shell.py). `QTest.qWait` keeps Python's lock while it runs. A cover that is being read at that moment can then stop the process for good. `app.exec()` gives the lock up, so the application is not affected.
- The dock uses stable IDs nav, main and details. Outside editing, all three panels disallow moving and closing via chrome. Floating is always disabled. The window can still open or park details through the public API. Closed details stay instantiated. A closed panel may initially measure 0 × 0 in Quilt. It occupies zero row width in both layouts.
- In the default row both edges use the [phase 04 gestures](../docking.md). The left grip is visually above the row, where the stack clip cannot cut off half its hit area. A stationary click on its page side still clears selection. The right grip remains reachable when details are parked. The dock uses equal minimum and maximum side extents and owns all panel geometry. The main panel reserves 380 px. The right constraint uses the rail's requested extent to avoid a geometry feedback loop. During a rapid shrink, details yield space while the spring settles. Window minimums use the expanded side minima and external chrome so a wide saved preference cannot pin the window open.
- LiveResize follows both grips, their springs and the dock's public resizing state. The shell disables Quilt split grab width and layout interpolation. QuiltBridge.shell suppresses the extra divider paint under the window's continuous material. The separate smoke probe scopes its style to its own dock so a shared engine keeps the application's theme.

## Reproduce the checks

Use the offscreen test defaults. Run the same tests with and without the environment variable. The helper checks which shell actually loaded in the real-window fixtures. Isolated component tests still exercise their own harnesses.

```bash
KROMA_TEST_QUILT_SHELL=1 python -m pytest -q tests/test_{sidebar,sidebar_elastic,right_sidebar,live_resize,tab_navigation,grid_reflow,track_selection_qml,grid_selection_qml,title_bar,sidebar_header,sidebar_pins,scroll_tabs,library_collection_behavior,queue_dismiss}.py
python -m pytest -q tests/test_quilt_theme.py tests/test_quilt_docking.py tests/test_quilt_shell.py tests/test_quilt_music_panels.py tests/test_quilt_browse_panels.py tests/test_quilt_workspaces.py tests/test_library_types.py tests/test_late_results.py tests/test_gui_packages.py tests/test_smoke_mode.py
CAPTURE=panels.json KROMA_TEST_QUILT_SHELL=1 QT_QUICK_BACKEND=software python -m pytest -q tests/nocturne_panels.py
CAPTURE=browse.json KROMA_TEST_QUILT_SHELL=1 QT_QUICK_BACKEND=software python -m pytest -q tests/nocturne_browse.py
CAPTURE=workspaces.json KROMA_TEST_QUILT_SHELL=1 QT_QUICK_BACKEND=software python -m pytest -q tests/nocturne_workspaces.py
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
