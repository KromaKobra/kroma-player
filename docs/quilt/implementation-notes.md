# Live workspaces: routes, changes and what is left

The [original brief](implementation-handoff.md) defines the scope. The [workspace guide](shell/README.md) is for users, storage and rollback. Nothing here has been committed or released.

## Route inventory before migration

| Entry and identity | State owner | Open and leave | Regression coverage |
|---|---|---|---|
| Home 13, Listening history 15 | Home and history pages | Rail, Home links and Back | home, activity history |
| Now Playing 0, Queue 1 | player, queue list | Artwork, rail, Ctrl+1/2. Keep selection and player | quilt music |
| Search 2 and Source 14 | Search page, sourceVM | Rail, Ctrl+3, Ctrl+F, title text, recent filters, plugin result, Back | search, source |
| Playlists 3 and playlist ID | playlists page, playlistTracksVM | Ctrl+4, rail, pins, search, Back | tab navigation |
| Songs, Artists, Albums 4 + mode | libraryTracks, artistsVM, albumsVM | Ctrl+5, rail and profile Back | library, sidebar |
| Artist 9, Album 11 and entity ID | artistVM, albumVM, albumTracksVM | tiles, links, pins, history. Guard dirty entity changes | tab navigation |
| Independent artist, album, playlist by browse ID | per-panel models and selection | context menu, links. Release on close | quilt browse |
| Track 7, artist 10, album 12 editors | editVM, artistVM, albumVM | Edit links. Guard discard, replacement and quit | tab navigation, workspaces |
| Settings 5 | settings page | Ctrl+6, rail, plugin notices, backup | settings |
| Import 8 and Backing tracks 6 | import and backing services | rail, source pairing, player and selection commands. Done returns, jobs survive | import, backing |
| Details, Lyrics, Artwork | sidebarVM, lyricVM and pane draft, player | Ctrl+I, cover, workspace menu. Keep drafts | quilt windows, music |
| Track pin, transport and tapping keys | player and lyricTimingVM | commands only. Text gets first refusal | playback, lyrics |
| Title history, Alt+arrows, Ctrl+B | navigation history and sidebar | history visits and rail collapse | tab navigation, sidebar |

## What changed

The shipped window opens on live workspaces. The title bar, sidebar and player are outside Quilt. This section is from 2026-12-18. Every page was a panel of its own then, and two routers shared one set of pages, commands and unsaved-edit questions: `LiveRoutes` for panels, and `FixedRoutes`, the old one-page router, for recovery. The recovery shell has been removed since.

### Removed

* `MainPanel.qml`. Its pages are in `PageCatalog`, its commands in `RouteScope` and its router in `FixedRoutes`. The borrowed Queue and the hooks that raised Main on navigation are gone.
* The required `nav` and `main` panels and the rules that kept them open
* Customize Layout, Done, Cancel, lock mode, the layout toolbar and draft rollback
* `LivePreview.qml` and `preview-quilt --live`
* `canGoBack` passing and the *Open in main page* commands, now *Open full page*
* A `startImport` command that nothing called
* `PLAN.md`, the log of the earlier migration

### Kept on purpose

* **The recovery shell.** `--fixed-shell` and a failed Quilt import still work and never touch the live layout. See the cost below.
* The v1 layout readers, the `.v1` and `.unread` copies, and the older sidebar keys the recovery shell reads
* Public window commands such as `openAlbum()` and `go()`, and GUI API 18, which [ADR 0017](../architecture/decisions/0017-kroma-ships-one-interface.md) has since retired
* `DockPreview.qml` and its tests. They cover Quilt's own lock mode and tab strip, which the shipped shell no longer shows.
* The `--quilt-windows` gate, [which has gone since](#every-panel-can-have-a-window-2026-12-22). Only Lyrics and Artwork could detach.
* Quilt's pin and patch. Nothing in Quilt had to change.

### What recovery costs

Keeping the recovery shell keeps the whole old router: `FixedRoutes.qml` and `FixedShell.qml`, about 200 lines, plus the branches that choose between the shells in `main.qml`, `RouteScope.qml` and `NavRail.qml`. The live shell never runs it. Changes to pages still have to work in both, and most of the older page tests run against the recovery shell.

**Proposal, for a separate decision:** retire it once the desktop checks below pass on Linux and Windows and one release has shipped without needing it. A failed Quilt import would then need a plain message in its place.

## Panels as places, 2026-12-22

[The plan](../plans/PANELS_PLAN.md) replaced the main area and the tabs. [ADR 0019](../architecture/decisions/0019-panels-are-places.md) has the reasons. Quilt did not change.

* **A page is not a panel.** `DockShell.shows` says which page each panel has. `show()` changes that and nothing else, and `PageCatalog` draws the page in the panel that has it. So browsing cannot move anything.
* **The rules have no window in them.** `Panels.js` and `Layouts.js` are plain functions that change nothing they are given, and are tested with a JavaScript engine alone.
* **The preview is the same sum.** `trial()` works out the new layout on a copy of Quilt's tree. The outline and the grayed menu rows read it, and `place()` puts up that same copy.
* **The guides are Quilt's, drawn again.** Quilt only shows its own during its own drag, which has no swapping and cannot start in the sidebar. `DropGuides.qml` draws them from the theme's `dropIndicator` part, with Quilt's icon places and motion, for `PlaceDrag`. The icons are the only way to a whole side. A strip along the window's edge did the same before, unmarked.
* **Never empty, also in between.** A new panel has its page before Quilt has the panel. If the page cannot be made, nothing changes. `tests/test_panels_random.py` does hundreds of things in a row and checks this after each.
* **Numbers are not used twice.** A panel or extra page gets a number nothing had before in that run, so history and undo cannot take one for another that is gone.
* **Back is about pages, and for the whole window.** Each panel keeps its own history, and every step in one has a number. `LiveRoutes.turn()` picks the panel with the highest, which is the last thing done for Back and the last thing taken back for Forward. A closed panel's steps keep their numbers for when it comes back.
* **Closing a panel is a step too.** `LiveRoutes.closed` and `reopened` hold those steps, numbered like the pages. `DockShell.trace()` writes down what it takes to open the panel again, and `returning()` works out where. When closing was the last change, that is undo. Panels that closed together are one step. `trace()` takes them out of a copy of the layout one after the other, and `returning()` puts them back in the opposite order, all of them or none. See [ADR 0021](../architecture/decisions/0021-closing-a-panel-is-a-step-of-back.md).
* **A closing panel is only a picture.** With the × the panel is gone from the layout at once, so Back, undo and saving never see it half closed. `ClosingPanel.qml` stands in for it and fills whatever its neighbors have not covered yet. `DockShell.hostOf()` draws the page there until it goes. The neighbors are moved by Quilt's own layout motion, which is off at any other time. Library grids hold their top row until they stop. See [the plan](../plans/CLOSING_MOTION_PLAN.md).
* **Who gets the space.** `DockShell.without()` shares it between both sides, by the sizes on screen, so that no other panel moves. Quilt alone would give all of it to the panel before. A pull still names one side.
* **The pull is Quilt's.** `style.pullToClose` turns it on, and Quilt reports it with `panelsPulledShut`, which names every panel along the line. `DockShell` turns Quilt's own closing down and does it itself, so that Back, undo and unsaved edits work as they do for the ×. Quilt puts the sizes from before the drag back first, and the drag still counts as resizing at that moment. That is why `remember()` has to be told.
* **Undo is about panels.** One that comes back finds the page it had, or an older one if that is on screen by now. One that stayed keeps its page.
* **An editor keeps its edits.** `LiveRoutes.guard()` asks where a closing panel would lose them, and `Editing.asks()` where a page or another record would. A workspace and typing a search leave them in the model.

### Every panel can have a window, 2026-12-22

[The plan](../plans/WINDOWS_PLAN.md) has the rules, and [ADR 0022](../architecture/decisions/0022-every-panel-can-have-a-window.md) the reasons.

* **One shell, a space for each window.** `DockShell` still has all the panels, pages and undo. What is true of one window only, its layout, its measurements and what fits, is in a `PanelSpace`. `spaceOf()` finds the one a panel is in. Panels are never made again when they change windows, so a page keeps its place, its model and its history.
* **All changes go through `arrange()`.** It takes the new layout of each window that gets one, and puts them up together. That is why a swap between two windows is one step to undo.
* **Quilt had to change.** A restore used to close every window and make them again, which loses their places on Wayland. It now keeps the ones that are in the layout, by their ids. Pins from before `v1.1.0-dev.3` do not do this.
* **Dialogs follow their page.** `anchors.centerIn: Overlay.overlay` uses the window the page is in. With `parent: Overlay.overlay` a dialog stays with the window it was made in. Dialogs that belong to no page are moved by `bring()` in `main.qml`.
* **Commands know their window.** `RouteScope.fromWindow()` sets it for as long as one runs. Clicks in a page do that through the page, and the player in a window through `PanelWindow.command()`.
* **The desktop has the drag.** Qt cannot follow a pointer into another window, so `PlaceDrag` gives the drag to the desktop. It does so when the pointer leaves, or as soon as there is another window at all, since that may be in front. `PanelDrop` covers all of each window and feeds the same `preview()` as before. `Drag.active = true` only returns when the drag is over, so `DockShell.land()` does the rest after that. By then the window it started in may close.
* **On Windows**, `NativeFrame` gives each window what `native_window.py` gives the main one.

### Editing over the page, 2026-12-23

[The plan](../plans/EDITING_PLAN.md) has the rules, and [ADR 0024](../architecture/decisions/0024-editing-happens-over-the-page.md) the reasons.

* **An editor is no page.** `DockShell.shows` keeps the page. `LiveRoutes.entry()` adds `editing: {kind, id}` to the history entry while the editor is over it, and `open()` shows and hides the editor on the way. `base` is the page's own key, so the same page with and without the editor is known to be the same.
* **One sheet, many panels.** `EditSheet` has its `parent` set to `PagePanel.side`, as pages have theirs set to `body`. So it goes to another panel or window with its fields, its scroll position and the keyboard.
* **Covered is not hidden.** A list that is hidden lets go of its selection, so a page under the editor is only disabled and faded out. Being disabled also keeps drags from being dropped on it.
* **The editor gets its width at once**, and only slides. The page is laid out once.
* **A click is a signal of the list.** `TrackTable` and `LibraryEntityView` send `picked` for a plain click that leaves one row, and `acted` when something else is done with a row. With unsaved edits, `Editing.follow()` waits for the double-click interval before it asks.
* **Neighbors are remembered.** `Editing.before` and `after` are read on arriving at a row, so a save that sorts the row away does not change where › goes.
* **Escape in a field** puts back the text it had when it got the keyboard, which after a save is the wrong text. `EditSheet.refocus()` gives it the keyboard again.

### Narrow pages

Every page works at 220 px. Margins shrink at 420 px of page width, where the panel's heading does. `ViewHeader` and `DetailHero` put their buttons under the words when there is no room beside them, and `EditRow` puts a label above its field. A new page reads its margin from its header's `sideMargin`. `tests/test_narrow_pages.py` opens every page at 220 and 320 px, and the editor at 700 and 900 too, and fails on anything cut off, off the page or drawn over something else.

### From the main area before it

Undo still leaves pages where they have got to, and library grids still keep the row that was at the top when their width changes. `mainViewId`, the start page, tabs in a panel, *Move to group*, *Grow*, *Shrink* and *Half size* are gone. The arrows in the title bar went too, for a pair in each panel, and came back as one pair for each window. See [ADR 0020](../architecture/decisions/0020-back-is-for-the-whole-window.md).

## Choices worth knowing

* An artist or album page and its editor have a model each, of the same class. The page shows what is stored while the editor has what was typed.
* Restoring a layout with a plugin's source page shows its text and waits. It does not send a search at launch.
* A record deleted since a layout was saved gives way to its collection.

## Measurements on 2026-12-18

Fedora 45, software renderer, offscreen, 1,200 songs. Medians of three runs each, one process at a time, alternating. `tests/nocturne_workspaces.py` takes them.

| | Prototype 2 | Live workspaces | Recovery shell |
|---|---|---|---|
| Launch | 652 ms | 674 ms | 633 ms |
| Memory at launch | 370 MiB | 370 MiB | 366 MiB |
| Objects | 14,614 | 15,094 | 14,628 |
| First frame of Listening | 25 ms | 79 ms | |
| First frame of Library Management | 20 ms | 92 ms | |
| First frame of Default | 32 ms | 85 ms | |

Switching workspaces is slower to its first frame. Most likely this is because it now changes the page as well as the panels, where before the page stayed. That has not been profiled. Playback kept its track through 8 switches in every run, and the playhead was never more than 40 ms off the clock.

## Checks on 2026-12-18

| Check | Result |
|---|---|
| scripts/build-gui (since removed), `scripts/smoke-quilt --shell` | Pass, no QML warnings |
| `tests/test_quilt_*.py` | 207 passed |
| The other tests | 2,901 passed, 2 failed, 7 skipped |
| `git diff --check` | Clean |

Both failures happen the same way on f10317d, each run by itself: `test_song_selection_and_context_actions_survive_a_layout_switch` and `test_the_menu_opens_under_the_button_and_hangs_left`. The skipped tests are for Windows.

When running tests in parallel, keep `test_lyrics_editor_qml.py` and the Quilt tests in separate checkouts. It writes a helper file into the GUI folder while they compile it.

## Not verified

Everything above ran offscreen on Linux. These need a person at a desktop:

* Detached windows on X11, Wayland and Windows: focus, native close, dragging across windows, mixed scaling and unplugging a display
* Screen readers, and reduced motion and high contrast by eye
* Real audio output and graphics-card frame pacing
* The CI jobs, which have not been dispatched

## Compiled shell captures

These use disposable library data under Qt offscreen rendering. They do not show native desktop behavior.

[Three panels](shell/live/panels.png) · [Changing a page](shell/live/pages.png) · [Swapping two](shell/live/swap.png) · [The layout menu](shell/live/layouts.png) · [Pulling one shut](shell/live/pull.png)

From the main area: [Moving Queue out](shell/live/move.png) · [Albums in the main area](shell/live/main-area.png) · [The browsing tab behind another](shell/live/covered.png)

From before that: [Choose a target](shell/live/choose.png) · [Artists beside Queue](shell/live/beside.png) · [Narrow stack](shell/live/narrow-stack.png) · [Empty canvas](shell/live/empty.png)
