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
| Track pin, transport and retime keys | player and lyricVM | commands only. Text gets first refusal | playback, lyrics |
| Title history, Alt+arrows, Ctrl+B | navigation history and sidebar | history visits and rail collapse | tab navigation, sidebar |

## What changed

The shipped window opens on live workspaces. The title bar, sidebar and player are outside Quilt. Every page is a panel of its own. Two routers share one set of pages, commands and unsaved-edit questions: `LiveRoutes` routes navigation and history through the main browsing tab, and `FixedRoutes` is the old one-page router for recovery.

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
* The `--quilt-windows` gate. Only Lyrics and Artwork can detach.
* Quilt's pin and patch. Nothing in Quilt had to change.

### What recovery costs

Keeping the recovery shell keeps the whole old router: `FixedRoutes.qml` and `FixedShell.qml`, about 200 lines, plus the branches that choose between the shells in `main.qml`, `RouteScope.qml` and `NavRail.qml`. The live shell never runs it. Changes to pages still have to work in both, and most of the older page tests run against the recovery shell.

**Proposal, for a separate decision:** retire it once the desktop checks below pass on Linux and Windows and one release has shipped without needing it. A failed Quilt import would then need a plain message in its place.

## The main area, 2026-12-19

The [main area plan](main-area-plan.md) replaced the empty canvas and the question which view to replace. Quilt and its patch did not change.

* **One role, held by the shell.** `mainViewId` in `DockShell` names the view in the browsing tab. It goes to whatever navigation puts there. Focus, size and the tab in front have no say. The main group is looked up from it, so moving a divider or another tab cannot lose it.
* **One way to move.** A drag, a menu command and Ctrl+click all end in `place()`. For a view in the browsing tab that is `extract()`, which puts the page before it in first and then moves the view. If either half fails, the layout, the histories and the keyboard go back to what they were.
* **The preview is the same sum.** `trial()` works out the layout with the returning page in it. The outlines, the greyed menu rows and the drop all read it.
* **`retreat()` only looks.** It picks the page that comes back on a copy of the history, so a drag that is given up has loaded nothing and moved nothing.
* **Undo after browsing.** Each undo step keeps how far the browsing tab had got. Undone at once, a moved view gets its place and its history back. After going elsewhere, only the arrangement goes back.
* **Library pages keep their row.** A grid that gets another number of columns, or is shown again, starts at the item that was at its top before.
* **Rearranged or not.** What the browsing tab shows is left out when a layout is compared with its saved workspace. Which records the other panels show still counts.

Checked offscreen on Linux. The eight Quilt and tab files pass with nothing skipped, except for `test_switching_over_and_over_leaves_nothing_behind`, which is off by one object in some runs, as it is without this change. The count does not grow over 160 switches. In the rest of the suite, the two failures listed under the checks of 2026-12-18 remain. Playing music while moving views and switching applications on a real desktop, and trying it on someone new to it, have not been done.

Open questions for a person to settle: the order of the fallback pages, Now Playing as the main area of Listening, middle-click for a new tab, and whether the title bar still needs arrows of its own.

## Choices worth knowing

* An artist or album page and its editor share one model. Opening a different record while the editor has unsaved edits asks first. A page that has to give up the model moves to a browse panel of its own.
* Undo puts the arrangement back and leaves the other open views where they have got to, so it cannot discard a newer edit.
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

[Moving Queue out](shell/live/move.png) · [Albums in the main area](shell/live/main-area.png) · [The browsing tab behind another](shell/live/covered.png)

From before the main area: [Choose a target](shell/live/choose.png) · [Artists beside Queue](shell/live/beside.png) · [Narrow stack](shell/live/narrow-stack.png) · [Empty canvas](shell/live/empty.png)
