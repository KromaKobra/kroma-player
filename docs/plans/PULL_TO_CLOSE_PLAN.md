# Pull a panel shut

> **Status: built (2026-12-22), except Task 7.** Quilt `v1.1.0-dev.3` has to be published first. The gesture is in both working trees, tested against a local Quilt build. [What turned out differently](#what-turned-out-differently) is at the end.

Read this if you are changing how a panel is closed, what the line between two panels does, or what Back takes back.

**Prerequisites:** [Workspace guide](../quilt/shell/README.md) · [0019](../architecture/decisions/0019-panels-are-places.md) · [0020](../architecture/decisions/0020-back-is-for-the-whole-window.md)

## Why

Panels should be shaped by hand, directly, and not through menus and options. Closing one by pulling its edge shut is easy to do and easy to guess, and the sidebar works that way already. The × and **Close panel** stay. Back is where people look when they want something returned, so Back is what brings a closed panel back.

## Goals

- Pull the line between two panels past a panel's minimum. It resists, snaps shut, and closes when let go.
- It feels like the sidebar, and takes a longer pull.
- Back reopens a closed panel, and Forward closes it again.
- The title bar loses its undo button.

**Not goals:** opening a panel by pulling, collapsing one to a strip, changing the sidebar, or making Back cover resizing, moving and adding.

**It has failed if** a panel ever closes during an ordinary resize, one pull closes a panel that did not visibly snap shut, unsaved edits are lost, or Back stops being a dependable way to the previous page.

## The gesture

| The pointer is | The panel | Letting go |
| --- | --- | --- |
| Before the minimum, 220 px | Resizes, as now | Keeps that size |
| Up to 110 px past it, which is halfway across the panel | Gives way less and less, about 35 px in all. A tint grows along the line | Springs back to 220 px |
| Halfway across it or farther | Snaps shut. Its neighbour fills the space | Closes |
| Pulled back while shut, by 64 px or to 20 px before halfway | Springs open again | Not closed |

- **It takes a longer pull than the sidebar, which shuts after 60 px.** Shutting the sidebar only collapses it, and closing a panel is more of a commitment. Someone who makes a panel small in one quick move goes well past its minimum. The panel keeps giving way all the way there, so it never seems stuck before it shuts.
- The start of the pull, the tint and the spring are the sidebar's, and so are the rules for going back and forth without letting go. **Reduce motion** skips the spring.
- It works for widths and heights, and in both directions. The line closes the panel it is pushed into.
- The space goes to the neighbour across the line, so nothing moves on release.
- While it is squeezed, a page keeps the layout it has at 220 px and is covered from the side. No page has to work below its minimum.
- Nothing is saved until release. A drag that is interrupted closes nothing.

**Whatever snaps shut closes.** A line that runs along several panels pulls them all shut together. This was decided on 2026-12-22, after trying it. The first version closed at most one.

| Case | What happens |
| --- | --- |
| Two or more panels along the line | They resist, snap shut and close together |
| Ctrl held | Only the panel beside the pointer closes. Where the line cannot be divided, it stops |
| Back, Forward and undo | All of them return or close in one step |
| One has unsaved edits | They spring back, and there is one question. Discarding closes them all, and keeping closes none |
| One cannot close, or has another panel behind it | The line stops at the minimum |
| They are not equally deep | The line stops at the minimum of the one that gets there first |
| A group with several tabs (Quilt only) | The whole group closes |

**Unsaved edits.** The panel goes back to the size it had before the drag, and the usual question appears. Discarding closes it.

**Undo.** The whole drag is one change. Undoing it gives the panel the size it had before the drag.

## Back and Forward

Closing a panel becomes a step, in order with the page changes. This covers the pull, the × and **Close panel**.

- **Back** reopens the panel where it was, at its old size, with its page and its history. The panel flashes, as others do.
- **Forward** closes it again, and asks first if there are unsaved edits.
- Closing is something new, so it leaves nothing to go forward to.
- The tooltip says *Back: reopen Queue* or *Forward: close Queue*. The right-click list has *Reopen Queue* and *Close Queue*. Two that closed together are *Queue and Lyrics*, and more are *3 panels*.
- If its page is open somewhere else by then, the panel shows the page it had before that one. Undo has the same rule today.

**When the panels have changed since it closed**, those changes stay. The panel returns beside the neighbour that got its space, on the same side, as near its old size as fits. If that neighbour has gone, it goes where a new panel would: the right edge, or else the bottom. One that was in a window of its own returns to the main window.

**Back passes over a closed panel** when it is open again already, or when there is no room for it. It never gets stuck on one.

The last 20 are kept, for as long as Kroma is open. Choosing a layout, opening a workspace and **Reset layout** clear them, because the old place no longer means anything. Panels closed by those are for undo, not Back.

## Undo layout change

The title bar button goes. The command stays in the layout menu, which shows its new shortcut, **Ctrl+Z**. In a text box, Ctrl+Z still undoes typing. When closing a panel was the last change to the panels, Back and undo do the same thing and use the same entry.

## Approaches

| | For | Against |
| --- | --- | --- |
| **In Quilt (chosen)** | The drag, line snapping and layout are there already. Other Quilt apps can use it | Two repositories, and a Quilt release before Kroma can ship it |
| In Kroma, replacing Quilt's resize step | One repository | Copies Quilt's code and depends on parts it does not document |
| The sidebar's handle over each line | Reuses the handle | Cannot move lines that continue each other together, or snap them |

## What each side does

**Quilt** gets the gesture and knows nothing about pages, edits or Back.

- `DockStyle.pullToClose` turns it on. It is off by default, so other apps see no change. Panels with `closable: false` never close this way.
- `DockArea.panelsPulledShut(event)` is sent on release, with the panels' ids and the side their space goes to. Quilt then closes them, unless the app sets `event.accepted` to false, as with a window's `closing`.
- `closePanel`, `closePanels` and `removePanel` take an optional side, for who gets the space. Without one they work as they do now.
- The window's minimum size and saved layouts never see a squeezed size.

**Kroma** turns it on, answers the signal through `closePlaces()` in `gui/components/docking/DockShell.qml`, and does everything about edits, undo and Back. The steps of Back stay in `gui/components/shell/LiveRoutes.qml`.

## Order of work

1. **Back, Forward, the button and Ctrl+Z**, in Kroma. This needs nothing from Quilt.
2. **The gesture**, in Quilt, with its tests and reference pages.
3. **Kroma's side of the gesture**, tested against a local Quilt build.
4. **You publish** `v1.1.0-dev.3`. Then `scripts/fetch-quilt --update v1.1.0-dev.3` pins it. Until then step 3 must not be pushed, because checks and other machines install the pinned Quilt.

You make every commit, in both repositories.

## How it is checked

- **Quilt:** the thresholds as plain functions, then mouse drags for widths, heights, both directions, going back and forth, lines with several panels, Ctrl, panels that cannot close, interruption, and the option being off.
- **Kroma:** size and place after Back and undo, one undo entry for a drag, unsaved edits, Back after later changes, no room, a page open elsewhere, Ctrl+Z in a text box, and the random test with pulls added.
- All of it runs offscreen. How the pull feels needs your hand on it.

## Documents to change

- A new decision record, 0021, for closing being a step of Back. It replaces that part of 0020.
- The workspace guide and implementation notes here, and the docking guide and reference in Quilt.

---

# Build steps

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans to do this task by task. Steps use checkbox (`- [ ]`) syntax for tracking. **Never commit, in either repository.** Where a plan would normally commit, run the task's tests and leave the changes in the working tree.

**Goal:** Pulling the line between two panels past a panel's minimum closes it, and Back brings it back.

**Architecture:** `LiveRoutes` numbers every step. A closed panel becomes one more kind of step, kept beside the panels' own histories, and `DockShell` knows how to put the panel back. Quilt learns the pull as a small state machine in `LayoutTree.js`, which changes only the geometry it draws and never the layout tree.

**Tech stack:** QML and JavaScript, Qt 6.12.1, Quilt's `qmltestrunner` suite, pytest with offscreen windows.

## Global constraints

- Minimum 220 px. Shut at 60 px past it. Open again after 64 px back, or within 40 px of the minimum. At most 24 px of give, as `24 * (1 - exp(-0.65 * d / 24))`. Changed since: see [What turned out differently](#what-turned-out-differently).
- One pull closes at most one panel. Changed in Task 8.
- `pullToClose` is false by default. With it off, no existing Quilt test changes.
- At most 20 closed panels are kept, and none after a restart.
- Tests run offscreen. Suites run side by side: `.venv/bin/python scripts/test-gui FILES`.

## Review focus

1. The window is made narrower after a panel closes: Back passes over the panel and still takes back pages.
2. A panel is closed, brought back with Ctrl+Z and closed again: Back reopens it once, not twice.
3. A record is deleted while its panel is closed: the panel comes back with another page.
4. A line that snaps near a minimum still lets the pull start.
5. A line is grabbed again while the panel springs back.

## Task 1: Back reopens a closed panel (Kroma)

**Files:** `gui/components/docking/DockShell.qml`, `gui/components/shell/LiveRoutes.qml`, `gui/components/shell/HistoryMenu.qml`, `gui/components/shell/NavigationTools.qml`, `gui/main.qml`. Tests in `tests/test_closed_panels.py` and `tests/test_back_and_forward.py`.

**Produces**

- `DockShell`: `closePlace(id, how)`, where `how.to` names the side that gets the space and `how.forward` says Back had reopened it. `dismiss(id, byKey)` calls it. `returning(was)` gives the layout with a closed panel back in it, or null when there is no room. `reopen(was)` does it and returns whether it did. `branch()` drops what closed panels had to go forward to.
- `LiveRoutes`: `closed` and `reopened`, lists of `{ when, panel, label, does, ... }` with `does` being "Reopen" or "Close". `shut(was, forward)` records a closing. `forgetClosed()` clears both lists.
- `words(step)`: " to Queue", ": reopen Queue", ": close Queue" or "".

**A closing remembers** the panel, its title, the session state before it, the panels that got its space (`near`), the side of them it was on (`side`), and its size along that side (`extent`).

- [x] Write the failing tests, and change `test_a_closed_panel_is_passed_over_until_it_is_back` to what is now true:
  - `test_back_reopens_a_closed_panel` for ×, the heading menu, a row, a column and a panel beside a column: `live.places()`, `live.tree` and `live.ids` equal those before, and `live.undos` too.
  - `test_forward_closes_it_again`, and Back once more.
  - `test_closing_is_in_order_with_the_pages`: Albums, close Lyrics, Artists. Back gives Albums, then Lyrics' panel, then Songs.
  - `test_closing_leaves_nothing_to_go_forward_to`.
  - `test_the_arrows_and_the_list_say_what_happens_to_a_panel`: the tips are `Back: reopen Queue (Alt+Left)` and `Forward: close Queue (Alt+Right)`. The rows are `Reopen Queue` and `Close Queue`.
  - `test_later_changes_stay_when_a_panel_comes_back`: close Queue, move a divider, add Lyrics. After Back the others keep their order, and Queue is on its old side of its neighbour, within 2 px of its old size.
  - `test_a_panel_whose_neighbour_has_gone_comes_back_at_the_edge`.
  - `test_forward_asks_about_unsaved_edits`.
  - `test_a_page_that_is_open_elsewhere_by_then`: the panel shows the page before it.
  - `test_choosing_a_layout_forgets_closed_panels`, also for a workspace and for reset.
  - Review focus 1, 2 and 3: `test_no_room_is_passed_over`, `test_closing_twice_is_reopened_once`, `test_a_record_deleted_while_its_panel_was_closed`.
- [x] Run them and see them fail because Back does nothing.
- [x] Implement. When the closing is the latest undo entry, `reopen` is `undo()`. Otherwise the panel goes beside the node that holds exactly `near`, or the first panel of `near` still open, or where `spare()` says. Every size stays at or above the minimum.
- [x] Run the panel suites: `.venv/bin/python scripts/test-gui tests/test_back_and_forward.py tests/test_arranging.py tests/test_panels.py tests/test_panels_random.py tests/test_panel_controls.py tests/test_quilt_navigation.py tests/test_quilt_workspaces.py tests/test_quilt_windows.py tests/test_quilt_shell.py tests/test_layouts.py`.

## Task 2: The undo button goes (Kroma)

**Files:** `gui/main.qml`, `gui/components/shell/WorkspaceActions.qml`. Tests in `tests/test_back_and_forward.py`.

- [x] Replace the two tests that use the button:
  - `test_undo_is_in_the_layout_menu_and_on_ctrl_z`: no `undoLayoutButton` exists. Ctrl+Z takes back a divider and leaves the pages. The menu row shows `Ctrl+Z`.
  - `test_ctrl_z_in_a_text_box_undoes_typing`: with the search box focused, the panels stay.
- [x] See them fail, then remove the button, give its width to the search area, and add the shortcut and its label.
- [x] Run the suites of Task 1 again, with `tests/test_sidebar_header.py`.

## Task 3: The pull, as plain functions (Quilt)

**Files:** `Quilt/LayoutTree.js`. Tests in its `tst_layout_tree.qml`.

**Produces**

- `startPull` returns the state of a pull that has not begun.
- `followPull(state, past, minimum)` changes it for a pointer `past` px beyond the minimum, and sets `state.shut`, `state.size` and `state.progress` (0 to 1).
- `pullable(states, canClose)` returns `{ a, b }`: for each end of a handle, the stack a pull would close, or null.
- `restoreResize(state)` puts back the weights from before a drag.
- `removePanel(root, panelId, side)`: the neighbour on `side` gets the space.
- `computeLayout` takes `opts.squeeze`, `{ id, into, size }`: one child is drawn at `size` and its neighbour gets the difference.

- [x] Write the failing tests: 0 and 24 px as limits, shut at 60 and not at 59, open at 40 but not at 41 after a pull of 60, open 64 px back from a pull of 160, shut again after 40 px more, `progress`, stacks with two tabs or `closable: false`, a split as a neighbour, `removePanel` with each side, and a squeezed layout whose tree is unchanged.
- [x] See them fail, implement, see them pass with `./run-tests.sh`.

## Task 4: The pull, with a pointer (Quilt)

**Files:** create `Quilt/SplitPull.qml`. Change `Quilt/DockArea.qml`, `Quilt/DockManager.qml`, `Quilt/DockStack.qml`, `Quilt/DockStyle.qml`, `Quilt/SplitHandles.qml`, `Quilt/CMakeLists.txt` and Quilt's docking guide and reference. Tests in its `tst_dock_area.qml`.

**Produces**

- `DockStyle.pullToClose: bool`, false by default.
- `DockArea.panelPulledShut(var event)`, on the main area, with `panelId`, `side` and `accepted`.
- `DockArea.settling: bool`, true while a panel springs back after release.
- `closePanel(id, side)` and `removePanel(id, side)`, on the area and the manager.

`SplitPull` holds the state, the spring and the tint. `DockArea` asks it what to squeeze. `DockStack` keeps the content at its minimum and holds it to the edge that does not move.

- [x] Write the failing tests: widths and heights in both directions, release at 50 px and at 70 px past, there and back without letting go, a line with two panels, Ctrl on the same line, `closable: false`, the option off, `accepted = false` leaving the sizes from before the drag, content width while squeezed, the space going across the line, `saveLayout` and `minimumWidth` during a pull, an interrupted drag, and review focus 4 and 5.
- [x] See them fail, implement, and run the whole suite with `./run-tests.sh`.
- [x] Look at it: screenshots of a pull at 0, 30, 59 and 61 px.

## Task 5: Kroma uses it

**Files:** `gui/components/docking/DockShell.qml`, `gui/main.qml`. Tests in a new `tests/test_pull_to_close.py`, and `tests/test_panels_random.py`.

- [x] Install the local Quilt: `.venv/bin/python scripts/build-quilt --source ../quilt`.
- [x] Write the failing tests:
  - `test_pulling_a_panel_shut_closes_it`, for each side of a row and a column: one panel fewer, the neighbour as large as both, and one more entry to undo.
  - `test_undo_gives_back_the_size_before_the_drag`, and the same with Back.
  - `test_letting_go_early_keeps_the_panel` at 220 px.
  - `test_unsaved_edits_are_asked_about`: the panel is back at its size. Keeping leaves it, and discarding closes it.
  - `test_a_line_on_two_panels_closes_neither`.
  - `test_the_last_panel_has_no_line_to_pull`.
  - `test_nothing_is_saved_during_a_pull`.
- [x] See them fail, then set `style.pullToClose`, answer the signal with `closePlaces()`, and add `settling` to `LiveResize`.
- [x] Add pulls to the random test, and run every GUI test: `.venv/bin/python scripts/test-gui`. Then `.venv/bin/python -m pytest -q -m "not gui" -n 6 --dist loadfile`.

## Task 6: Documents

- [x] Write decision 0021, mark 0020 as replaced in part, and add both to the index.
- [x] Update the workspace guide and implementation notes. Set this plan's status, and add what turned out differently.
- [x] `python3 scripts/check-docs` reports nothing new.

## Task 8: Several panels along the line

This replaces what Tasks 1 to 5 say about one panel, and comes before Task 7, since the signal has to have its final name when the release is published.

**Produces**

- Quilt: `panelsPulledShut(var event)` with `panelIds`, `side` and `accepted`, in place of `panelPulledShut`. `closePanels(ids, side)` on the area and the manager. `pullable(states, canClose, alone)` gives every group along the line. `opts.squeeze` of `computeLayout` is a list.
- Kroma: `DockShell.closePlaces(ids, how)` and `canClose(ids)` in place of `closePlace(id, how)`. A step in `LiveRoutes.closed` has `panels`, and `places` with where each was. `guard(pages, proceed)` takes several pages.

- [x] Quilt: failing tests, code, docs, and the whole suite.
- [x] Kroma: failing tests in `tests/test_pull_to_close.py`, code, and every test.
- [x] Compare the layouts after pull, Back and Forward for random layouts and lines.

## Task 7: The pin, once the release is published

- [ ] `scripts/fetch-quilt --update v1.1.0-dev.3`, `scripts/fetch-quilt`, `scripts/smoke-quilt`, and the tests of Task 5 on the published build.

## What turned out differently

- **The size of a pulled panel** cannot be read from what is on screen, because it is squeezed to nothing when it closes. `DockShell` works it out from the layout tree.
- **Closing at the end of a pull happens while the drag still counts as resizing.** Undo ignores everything during a resize, so the pull has to say that it is done. Without that, a page opened just before the pull was missing after Back.
- **A panel with no size left still drew its icons over its neighbour** where Qt draws without a graphics card. Quilt no longer draws a panel that is shut.
- **An interrupted pull puts the old size back**, and not the minimum.
- **`DockArea.settling` is new.** Kroma's artwork waits for the last size of a panel, and needs to know that it is still springing back.
- **60 px was too easy to do by accident.** A panel now shuts halfway across its smallest size, `max(60, minimum / 2)`: 110 px in Kroma. It opens again 20 px before that. The give grows with the distance, `0.4 * distance` at most. The sidebar keeps its own numbers, in `ElasticResizeHandle.qml`.
- **One pull can close several panels.** See [the gesture](#the-gesture) and Task 8.
- **The new tests for Back** are in `tests/test_closed_panels.py`, so that they run beside the others.
