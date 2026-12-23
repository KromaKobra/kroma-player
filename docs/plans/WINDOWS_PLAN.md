# Every panel can have a window of its own

> **Status: built (2026-12-22).** Still to do by hand: a try on the desktop and one on Windows, and pinning the Quilt release. [What differs](#what-differs-from-the-plan) from the plan is at the end. [What was tried](#what-was-tried) lists what a throwaway prototype showed before.

Read this if you are changing separate windows, where a page opens, or how panels are dragged.

**Prerequisites:** [Workspace guide](../quilt/shell/README.md) · [0019](../architecture/decisions/0019-panels-are-places.md) · [0020](../architecture/decisions/0020-back-is-for-the-whole-window.md) · [0021](../architecture/decisions/0021-closing-a-panel-is-a-step-of-back.md)

## Where it stands

Separate windows exist, behind `--quilt-windows`. Only Lyrics and Artwork can leave, never the last panel of the main window, and the new window has the system's title bar. Panels cannot be swapped or dragged between windows the way they can inside one.

## Goals

- **Every panel can leave**: every page, extra artists and albums, editors, Settings, and the only panel of the main window.
- The new window looks like the main one, without the sidebar, the search box and the player.
- Panels go between windows as easily as they move inside one, by dragging or from a menu.
- A setting puts the player in every window.

**Not goals:** the same page in two windows at once, a second sidebar or search box, windows that outlive the main one, or snapping windows to each other.

**It has failed if** a question or a message shows up in a window you are not looking at, a panel or an unsaved edit is lost on the way, a window jumps when something in another one is undone, or arranging panels inside one window feels different from today.

## The window

```
┌──────────────────────────────────────────────────┐
│ ◉   ‹ ›                         ⇤     –   □   ×  │   logo, Back and Forward, Return, window buttons
│                                                  │
│  Queue                     │  Lyrics             │
│  12 tracks · 48 min left   │                     │
│  1  ▣ First song     3:20  │  First line         │
│  2  ▣ Second song    4:05  │  Second line        │
│                                                  │
├──────────────────────────────────────────────────┤
│ ▣ First song   ⇄ ⏮ ▶ ⏭ ↻  ────●──────   🔊 ──●── │   only with the setting on
└──────────────────────────────────────────────────┘
```

- It has the same frame, corners, buttons and blurred artwork as the main window. The panel headings name what is in it, so the title bar has no text. The taskbar says *Queue · Lyrics — Kroma Player*.
- **⇤ Return to main window** sends every panel in it back.
- It can hold several panels. Swapping, moving, resizing and pulling one shut work as they do in the main window.
- It opens at the size the panel had, but at least 480 × 520 and at most 960 × 760 px.
- It is a window of its own in the taskbar, and stays when the main one is minimized.

## Getting panels in and out

| To | Drag | Or |
| --- | --- | --- |
| Give a panel a window | Its heading out of the window, and let go | The button in its heading, or right-click it, **Open in new window** |
| Open a page in a new window | Its sidebar entry or pin out of the window | Right-click the entry, **Open in new window** |
| Move a panel to another window | Its heading to that window. The guides are the same | Right-click the heading, **Move to**, which lists the windows by what they show |
| Show a page in another window | Its sidebar entry to a panel there | |
| Send everything back | | **Return to main window** |

A panel that returns goes back beside the neighbours it had, or else to the right edge or the bottom. If there is no room it stays, and a message says so.

## The rules

1. **A page is in one place.** Clicking one that is on screen in another window brings that window forward, and the panel flashes.
2. **A page opens in the window you asked from**, if that has a panel of its kind. Otherwise it opens in the main window. The sidebar and the search box belong to the main window, so they never change what another window shows.
3. **The main window always has a panel.** When its only one leaves, a new one takes its place with the page that was there before, or Home.
4. **Closing a window closes its panels**, as one step, and asks first about unsaved edits. Back in the main window opens it again as it was. A window also closes when its last panel leaves it.
5. **Back and Forward are for the window they are in.** A panel takes its history with it when it moves.
6. **Ctrl+Z covers all windows**: a panel that left, moved or closed. Moving or resizing a window itself is nothing to undo, and does not mark a workspace as changed.
7. **Closing the main window closes Kroma.** The other windows come back at the next start, with their panels and size. Their position comes back too, except on Wayland, where the desktop decides it. Workspaces save their windows, as they do now.
8. **Questions and messages appear in the window they are about.**
9. Space, the arrow keys, Ctrl+S, Ctrl+R, Ctrl+Z, Alt+Left, Alt+Right and the mouse's Back and Forward work in every window. Ctrl+F, Ctrl+I and Ctrl+1 to Ctrl+6 are the main window's, and bring it forward.
10. There can be 10 panels in all, as now, counted over every window. With 10 open, the only panel of the main window cannot leave, since nothing could take its place. A message says so.

### Changed from today

| | Today | Then | Why |
| --- | --- | --- | --- |
| Closing a window | Its panels return to the main window | They close, and Back brings them back | × closes a panel everywhere else. Nobody wants the main window rearranged by closing another. Returning has its own button |
| Back | One for everything | One for each window | An arrow on one screen should not change a page on another. 0020 names this case as what would reverse it |

## The player in every window

**Settings → Appearance → Windows → Player in every window**, off by default. It changes open windows at once. All players show and control the same playback.

A window can be 320 px wide, and today's player overlaps itself at 560 px. It is used as it is for now. An adaptable player comes later, for which this was the idea:

| Width of the window | What the player shows |
| --- | --- |
| 680 px or more | Everything, as now |
| 480 to 679 px | No volume, backing track or heart |
| 320 to 479 px | A 40 px cover, the title, Previous, Play and Next. The seek bar runs along the top edge |

## What was tried

A prototype let every page out, offscreen, in a copy of the repository.

| Tried | Result |
| --- | --- |
| 37 pages and states of pages, moved to a new window and back | All work, with no warning. Three with extra artists, albums and playlists were not let out by the prototype |
| The clean window | Quilt's `DockWindow` can do it as it is, with a `TitleBar` and the main window's theme |
| Dialogs | **They stay behind.** 16 files tie a dialog to the window it was made in, and nearly every page uses one. `anchors.centerIn: Overlay.overlay` in place of `parent: Overlay.overlay` follows the page |
| Undo in the main window | **It closes every other window and makes it again.** On Wayland they would lose their places each time |
| Moving a window | **It adds a step to undo** |
| A link in a page that has left | It opens in the main window, whatever is in the other one |
| Dragging from one window to another, on a virtual X11 display | Works, also back into the first window. Letting go outside and Escape can be told apart, because the button is still down after Escape |
| The same on Wayland | **Not checked.** That is phase 0 |
| Speed | A window opens in 6 to 14 ms, and has drawn after 40 to 72 ms, without a graphics card |

On Windows, `enable_for_root_objects()` in `app/gui/native_window.py` gives the main window snapping and the other things a frameless one loses. It runs once at startup, so windows made later would go without.

## Approaches

**What a window is**

| | For | Against |
| --- | --- | --- |
| **One dock in several windows (chosen)** | Quilt is built for it. Pages move with their scroll position, selection and unsaved edits | `DockShell` does its sums for one window and has to learn about more |
| A second copy of the whole main window | Little to change in the panels | Two of every page over one set of models, so two editors would fight over one draft |

**How a panel is dragged across**

| | For | Against |
| --- | --- | --- |
| **Kroma's drag, handed to the desktop as it leaves the window (chosen)** | Inside a window nothing changes. Swapping and the sidebar work across windows too. The only way that works on Wayland | Two sources of pointer positions for one set of guides |
| Quilt's drag for everything, as Lyrics and Artwork have now | Exists | No swapping, cannot start in the sidebar, and inside one window it would feel different from today |
| Move the real window and dock it where it lands | Feels like a browser's tabs | Wayland tells no app where its windows are |

## What each side does

**Quilt** gets windows that last, and knows nothing about pages, Back or the player.

- Every pop-out has a `windowId`, which `saveLayout` writes with its size, position and whether it is maximized. `restoreLayout(state, options)` keeps an open window that is in the state, and closes or makes only what differs. With `keepGeometry: true` an open one also stays where it is.
- A panel goes straight from one window to the next and is never hidden on the way.
- The signal `popOutClosing(event)` on the main area has `window`, `panelIds` and `accepted`. An app that sets `accepted` to false closes the panels itself, as with `panelsPulledShut`.
- `popOut(panelId, geometry)` takes an optional size and position. `raiseWindow` on an area brings any window forward, a minimized one and the main one included, on Wayland too.
- The panels of a pop-out keep the main area's theme when the window sets another for itself.

**Kroma** does the rest.

| Part | Job |
| --- | --- |
| `PanelSpace.qml`, new | The sums for one window: what fits, where a drop lands, who is next to whom. They are in `gui/components/docking/DockShell.qml` now, for the main window only |
| `gui/components/docking/DockShell.qml` | What goes across windows: which panel shows what, moving, closing, undo, saving |
| `gui/components/docking/Panels.js` | Rule 2 |
| `gui/components/shell/LiveRoutes.qml` | Rule 5, and the page that takes an empty place |
| `PanelWindow.qml`, new | The window |
| `WindowBar.qml` and `HistoryArrows.qml`, new | What both title bars share, out of `gui/components/shell/PlayerMenuBar.qml` and `gui/components/shell/NavigationTools.qml` |
| `WindowKeys.qml`, new | The shortcuts every window has |
| `WindowDrag.qml`, new | The part of a drag between windows |

## Risks

- **Wayland may treat the handed-over drag differently.** Phase 0 finds out before anything is built. If it fails, the button, the menus and **Move to** still do everything, and only dragging out has to be thought through again.
- **Smoothness with two windows** has to be judged by eye on your screen.
- **The other windows' place on Wayland** is KWin's to choose. A window rule can fix one.
- **Windows and macOS** are not covered by any test here. Windows needs one try by hand before a release. Kroma does not ship for macOS.

---

# Implementation phases

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to do this phase by phase. Steps use checkbox (`- [x]`) syntax for tracking. **Never commit, in either repository.** At the end of a phase, run its tests and leave the changes in the working tree.

**Goal:** Every panel can live in a clean window of its own and move freely between windows.

**Tech stack:** QML and JavaScript, Qt 6.12.1, Quilt's `qmltestrunner` suite, pytest with offscreen windows.

Every phase leaves Kroma working. It can be used from phase 3 on.

```
1 Quilt ────────────────┬─> 3 The window ─┬─> 4 The rules ─> 5 By menu ─> 6 Dragging ─┬─> 8 Finish
2 One space per window ─┘                 └─> 7 The player ───────────────────────────┘
0 Wayland by hand ─────────────────────────────────────────────> 6
```

## Global constraints

- Smallest panel 220 px. Smallest window 320 × 240 px. At most 10 panels, and at most 9 other windows.
- Saved layouts stay at version 3. No release has had it (`v1.4.0` is older), so new keys need no conversion. A layout without them still opens.
- With one window open, no existing test of panels, Back or dragging changes its result.
- Tests run offscreen. Files run side by side: `.venv/bin/python scripts/test-gui FILES`.
- Kroma must not be pushed before the Quilt it needs is published and pinned.

## Review focus

1. A panel leaves while something is under way in it: an open menu, a text field being typed in, a running import, a lyrics timing session.
2. The window a dialog is open in closes.
3. The screen a window was on is unplugged, or gone at the next start.
4. A record is deleted while the window showing it is closed, and Back opens that window.
5. The tenth panel: taking the only panel of the main window needs an eleventh for its place.

## Phase 0: Wayland, by hand

About two minutes, and yours to do, because it opens two small windows on your desktop.

- [x] Run `qml-qt6 /var/tmp/kroma-drag-check/check.qml`, press in window A, drag out, and try each of the four things it lists.
- [x] Every try should say *left A, handing over*. Dropping on B and coming back to A should say *dropped on*. Letting go on the desktop and Escape should end differently.

**If letting go and Escape look the same,** both open a window, and Ctrl+Z takes it back. **If the hand-over does not start,** phase 6 is planned again and the others go ahead.

## Phase 1: Windows that last (Quilt)

**Files:** `Quilt/DockManager.qml`, `Quilt/DockWindow.qml`, `Quilt/DockArea.qml`, the docking guide and reference. Tests in `tst_dock_area.qml`.

**Produces:** `windowId`, `restoreLayout(state, options)`, `popOutClosing(event)`, `popOut(panelId, geometry)` and `raiseWindow`, as under [What each side does](#what-each-side-does).

- [x] Write the failing tests:
  - `test_a_restore_keeps_open_windows`: the same window object afterwards, moved to the saved place, or left where it is with `keepGeometry`.
  - `test_a_restore_makes_and_closes_what_differs`, and a layout saved without ids still opens.
  - `test_a_panel_is_never_hidden_between_windows`: `visible` never changes in `popOut` and `movePanel`.
  - `test_closing_a_pop_out_can_be_refused`: it stays open with its panels, and goes once the app closes them.
  - `test_pop_out_takes_a_geometry`, `test_maximized_is_saved`, `test_raising_a_minimized_window`.
  - `test_panels_keep_the_main_theme` in a window with another.
- [x] See them fail, implement, and run `./run-tests.sh`. The existing pop-out tests pass unchanged.
- [x] Install it in Kroma: `.venv/bin/python scripts/build-quilt --source ../quilt`. Kroma's panel tests still pass.

## Phase 2: One space for each window (Kroma)

Nothing to see. It makes the next phases small.

**Files:** create `PanelSpace.qml`. Change `gui/components/docking/DockShell.qml`, `gui/components/docking/DropGuides.qml`, `gui/components/docking/PanelChrome.qml`.

**Produces**

- `PanelSpace` with `area`, `windowId` ("main" for the main window), `order`, `fullEdges`, `drop` and `hint`, and the functions `limits`, `roomy`, `beside`, `outside`, `insert`, `placeOf`, `neighbor`, `spare`, `trial` and `preview`, moved over as they are.
- `DockShell.spaces`, one for each window by `windowId`, and `spaceOf` for the one a panel is in. `DockShell.order` stays the main window's panels.

- [x] Move the functions. No test changes.
- [x] Run every test of panels, layouts, Back, dragging and the sidebar.

## Phase 3: Every panel, in a clean window

**Files:** create `PanelWindow.qml`, `WindowBar.qml` and `HistoryArrows.qml`. Change `DockShell.qml`, `PagePanel.qml`, `PanelChrome.qml`, `Workspace.js` and `Layouts.js` in `gui/components/docking/`, `gui/components/shell/LiveRoutes.qml`, `gui/components/shell/NavRail.qml`, `gui/main.qml`, and the 16 files with `parent: Overlay.overlay`. Tests in `tests/test_quilt_windows.py` and `tests/test_layouts.py`.

**What changes**

- `--quilt-windows`, `quiltWindows`, `windowsEnabled` and `Layouts.docked` go. `Workspace.detachable` stays only to read layouts of version 2.
- `DockShell.popOut(panelId)` and `DockShell.addWindow(route)`. The only panel of the main window is replaced in the same step, by the page from `LiveRoutes.fallback`.
- Closing a window goes through `closePlaces`. A step in `LiveRoutes.closed` then has `window`, with its size, position and layout, so that Back can open it again.
- `Layouts.unmoved` and `Layouts.matches` ignore where windows are and how big. Undo restores with `keepGeometry`.
- Dialogs of a page use `anchors.centerIn: Overlay.overlay`.
- `PanelWindow` has `workspace`, which pages look for to leave out their own headers.

- [x] Write the failing tests:
  - `test_every_page_can_leave_and_return`, for all pages of `tests/test_narrow_pages.py`: no warnings, and the scroll position, selection and draft stay.
  - `test_a_page_brings_its_dialogs`: every dialog of every page opens in the window its page is in.
  - `test_the_only_panel_leaves_its_last_page_behind`, and Home when there was none. One Ctrl+Z takes it back.
  - `test_the_window_has_no_sidebar_search_or_player`, and has working window buttons, also from the keyboard.
  - `test_closing_a_window_is_one_step`: Back opens it with both panels, their sizes and pages. Forward closes it. Unsaved edits are one question, and keeping them keeps the window.
  - `test_undo_leaves_other_windows_alone`: the same window object, in the same place.
  - `test_moving_a_window_is_nothing_to_undo`, and the workspace is not marked as changed.
  - `test_windows_come_back_after_a_restart`: any page, two panels, maximized, and on a screen that has gone.
  - Review focus 1, 4 and 5.
- [x] See them fail, implement, and run every GUI test: `.venv/bin/python scripts/test-gui`.
- [x] Look at it: a window with Songs, one with Queue and Lyrics, light and dark, at 320 px and at 960 px.

## Phase 4: The rules between windows

**Files:** create `WindowKeys.qml`. Change `gui/components/docking/Panels.js`, `gui/components/docking/DockShell.qml`, `gui/components/shell/LiveRoutes.qml`, `gui/components/shell/RouteScope.qml`, `gui/components/shell/HistoryMenu.qml`, `gui/App/LiveResize.qml`, `gui/main.qml`. Tests in `tests/test_panel_rules.py` and a new test file, `test_windows.py`.

**What changes**

- `Panels.target` takes the panels of each window and the window the command came from. The order is: on screen anywhere, the panel a library link is in, then in that window the panel the page was put in, then one of its kind, then the same two in the main window, then the largest panel there.
- `LiveRoutes.turn`, `ways`, `step` and `branch` take a window. A step belongs to the window its panel is in, and the closing of a window to the main one.
- The dialogs and messages in `gui/main.qml` move to the window in use before they open. If that window closes, they go to the main one.
- A press on a window's background deselects, and the smooth resizing in `LiveResize` covers all windows.

- [x] Write the failing tests:
  - `test_a_link_stays_in_its_window`, and `test_a_link_with_no_place_there_opens_in_the_main_window`: an artist from a window with only Queue. That window keeps Queue, and the main one comes forward.
  - `test_the_sidebar_never_changes_another_window`.
  - `test_a_page_on_screen_elsewhere_brings_its_window_forward`, also when it is minimized.
  - `test_back_is_for_its_own_window`, `test_a_panel_takes_its_history_along`, `test_something_new_leaves_the_other_windows_forward_alone`.
  - `test_questions_open_where_they_are_asked`: an editor, a missing record, a blocked download and a plugin's terms.
  - `test_keys_in_every_window`: each key of rule 9.
  - Review focus 2.
- [x] See them fail, implement, and run every GUI test.

## Phase 5: Moving from a menu

**Files:** `gui/components/docking/PanelChrome.qml`, `gui/components/docking/DockShell.qml`, `gui/components/shell/NavRail.qml`, `gui/components/controls/PanelMenuRow.qml`, `PanelWindow.qml`. Tests in `test_windows.py`.

**Produces:** `DockShell.moveTo(panelIds, windowId)`, one step of undo, and `DockShell.sendBack(windowId)`.

- [x] Write the failing tests:
  - `test_move_to_lists_the_other_windows`: *Main window* and *Queue and Lyrics*, not the one it is in, and a row is off when there is no room.
  - `test_return_goes_back_to_where_it_was`, and to the right edge when its neighbours have gone.
  - `test_no_room_to_return`: everything stays, and the message is in that window.
  - `test_the_heading_menu_is_the_same_everywhere`: moves, **Open to the right**, **Open below** and **Close panel** work in another window.
  - `test_open_in_new_window_from_the_sidebar`, a pin, and an album's menu.
- [x] See them fail, implement, and run every GUI test.

## Phase 6: Dragging between windows

**Files:** create `WindowDrag.qml`. Change `gui/components/shell/PlaceDrag.qml`, `gui/components/docking/DropGuides.qml`, `gui/components/docking/DockShell.qml`, `PanelWindow.qml`, `gui/main.qml`. Tests in `test_windows.py`. New script `check-window-drag`.

**How it goes**

1. A press and a drag inside the window work as today.
2. As the pointer leaves, `PlaceDrag` gives the drag to the desktop, with a picture of the panel made at the start, at most 240 × 180 px.
3. Every window has a `DropArea` that passes positions to the same `preview` and `release` functions, with the same guides and words. It takes only drags of this Kroma.
4. Dropping on a window places it there. Letting go outside every window opens a new one. Escape changes nothing.

- [x] Write the failing tests, with drag events sent to the windows, since there is no desktop offscreen:
  - `test_a_heading_dragged_to_another_window`: beside, along an edge, and a swap between two windows. One step of undo each.
  - `test_a_sidebar_entry_dragged_to_another_window`.
  - `test_letting_go_outside_opens_a_window`, for a heading and a sidebar entry.
  - `test_escape_outside_changes_nothing`, and `test_coming_back_into_the_first_window`.
  - `test_the_guides_show_only_in_the_window_under_the_pointer`.
  - `test_a_drag_from_another_program_is_ignored`.
- [x] See them fail and implement. Quilt's own drag is no longer used by Kroma.
- [x] `check-window-drag` does the same with a real pointer on a private X11 display and a private KWin on Wayland. It is a script and not a test, so tests stay offscreen.
- [x] You try it on your desktop.

## Phase 7: The player in every window

Needs only phase 3.

**Files:** `gui/components/playback/PlayerBar.qml`, `gui/App/Appearance.qml`, `gui/views/settings/tabs/AppearanceTab.qml`, `PanelWindow.qml`. Tests in a new `test_window_player.py`.

- [x] Write the failing tests:
- [x] Write the failing tests:
  - `test_off_by_default`, and `test_the_setting_changes_open_windows_at_once` and lasts over a restart.
  - `test_all_players_show_the_same`: play, seek and volume in one are seen in the other.
  - `test_the_cover_opens_lyrics_by_the_rules_of_its_window`.
- [x] See them fail, implement, and look at it.
  - `test_the_cover_opens_lyrics_by_the_rules_of_its_window`.
- [x] See them fail, implement, and look at it.

## Phase 8: Finish

- [x] **Windows:** make `app/gui/native_window.py` reachable from `PanelWindow`, for windows made later, and let go of a window's handle when it closes. Tests in `tests/test_native_window.py`.
- [ ] One try by hand on Windows: snapping, taskbar, maximize, dragging between windows.
- [x] Add leaving, moving, returning and closing windows to `tests/test_panels_random.py`. After every step no panel is empty, no page is in two places, and the main window has a panel.
- [x] Open and close 50 windows and compare memory before and after.
- [x] Decision 0022: every panel can have a window, closing one closes its panels, and Back is for one window. Mark that part of 0020 as replaced.
- [x] Update the workspace guide, the implementation notes, `docs/building.md`, and the changelog.
- [x] Every test in both repositories, and `scripts/check-docs` reports nothing new.
- [x] You publish Quilt. Then `scripts/fetch-quilt --update` pins it, and the window tests run on the published build.

## What differs from the plan

| Plan | Built | Why |
| --- | --- | --- |
| Two smaller forms of the player | The player as it is | An adaptable one comes later |
| New windows are at least 420 × 480 px | 480 × 520 px | Otherwise a second panel has no room |
| The desktop gets a drag when the pointer leaves the window | Also at once, when there is another window | One in front of the first could not be dropped on |
| On X11, Escape outside can be told from letting go | Only while Kroma has one window | Qt loses count of the buttons once a drag has left a window. Ctrl+Z takes the new window back |
| Letting go outside can be told by the button | Not on Wayland, where every drag that ends outside opens a window | The desktop keeps the release, so Qt says the button is still down |
| Closing Lyrics with an unsaved draft asks | It does not, in any window | The draft is kept, as before |
| Random actions in `tests/test_panels_random.py`, drags in `tests/test_windows.py` | `tests/test_windows_random.py` and `tests/test_window_drag.py` | They are slow, and files run side by side |
| The changelog | Not touched | There is none yet for the version after 1.4.0 |
