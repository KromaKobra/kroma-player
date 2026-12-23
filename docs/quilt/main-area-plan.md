# Implementing a permanent main area in Nocturne

> **Replaced** by [ADR 0019](../architecture/decisions/0019-panels-are-places.md). This was built, and there is no main area any more. The names of files and functions below are from then. The [workspace guide](shell/README.md) describes the app as it is.

This plan changed where ordinary navigation goes and what happens when the listener moves the contents of the main area. It kept the docking system there was.

**Click to navigate. Drag to arrange.** Moving Queue out of the main area should take one gesture. The listener should never have to create a replacement panel, pick a target for an ordinary click, or remember where they last clicked.

## The interaction to build first

| Action | Main area | Right panel |
| --- | --- | --- |
| Browse Albums, scroll down and select a record | Albums | — |
| Click Queue in the rail | Queue | — |
| Drag the Queue title to the right edge | Albums, same position and selection | Queue |
| Click a track in Queue and switch away from Kroma | Albums | Queue, focused |
| Return and click Artists | Artists | Queue, unchanged |
| Click Queue in the rail | Artists | Existing Queue revealed |
| Press Back in the main header | Albums | Queue, unchanged |
| Close the side panel | Albums fills the available space | — |

The same arrangement should result from dragging Queue directly from the rail while Albums is visible. In both cases, playback continues without interruption.

## Implementation order

Work from the repository root. QML paths below are relative to [gui/components](../../gui/components/). Complete each check before moving on. Keep intermediate behavior on a development branch until the full interaction works.

### 1. Capture the current behavior and write the acceptance tests

Start with [the native build guide](native.md). Run the focused tests listed at the end against the unchanged app. Record existing failures separately.

In `tests/test_quilt_navigation.py`, use the existing real-input fixtures to script the table above. Parameterize the last click over Albums and Queue. Assert panel IDs, active tabs, number of groups, selection, scroll position and absence of the placement prompt. Add the direct rail drag as a second path.

Identify tests for the old **Replace** question and empty canvas. Change their expectations alongside the relevant implementation steps. Keep keyboard choice, preview and Escape coverage for explicit placement commands.

**Check** — The new cases fail for the intended reasons. Existing local history, editing and drag tests still run.

### 2. Give the main area a stable identity

Start in `docking/DockShell.qml` and `docking/Workspace.js`. A **group** is one rectangle containing one or more tabs. Give one group a permanent browsing tab. Call its current occupant `mainViewId`. Its group is the main area. Other tabs in that group remain ordinary, closable tabs.

- Resolve the group from the occupant using the current layout tree. Keep the role in the shell. Quilt's `layout.main` is the entire window tree. Leave its meaning intact.
- When navigation swaps Albums for Artists, transfer the role to Artists at the same tab position. When another tab is selected, leave the role with the browsing tab. A new rail destination returns to that tab, preserving the other tabs.
- Reordering tabs or resizing the group preserves the role. Moving the browsing tab's **contents** leaves its role behind. Moving the **whole group** carries the role with it. Keep these as distinct operations.
- Keep `inUse` and `manager.activePanel` for focus. Never infer the main area from focus, current tab, size or recent activity during normal use.

**Check** — Split, resize, switch tabs and focus Queue repeatedly. The same browsing tab remains the destination. Replacing its content changes only its occupant.

### 3. Restore the role in every workspace

Update `Workspace.js`, `DockShell.snapshot()/apply()` and the save/load paths through `WorkspaceStore.qml`. Store the occupant reference in Kroma's workspace state, outside Quilt's tree. Carry it through `define`, `stage`, `seat`, `substitute` and any panel ID renaming. Cover session restore, named layouts, duplicates, unsaved layouts, reset and undo. Compare the role by position when comparing layout structure so browsing alone does not mark a layout as rearranged.

1. Set the built-in defaults explicitly. Use Home in Default, Songs in Library Management and Now Playing in Listening. Keep Lyrics visible initially in Listening and keep Now Playing as its browsing tab.
2. For older layouts, run the existing migrations first. Honor a valid saved reference. Otherwise prefer Home, then the first library or browsing view in layout order, then another eligible page. Exclude detached windows, utility-only panels and editors from automatic selection.
3. If no eligible page exists, restore Home in a new group if it fits, or as a tab alongside existing content. An empty layout becomes Home. Preserve saved views, split proportions where possible and unsaved edits. Repair stale references after missing records are pruned.
4. Validate one live browsing tab after the complete restore. Avoid saving intermediate empty states. Keep navigation history session-only.

**Check** — Add fixtures to `tests/test_quilt_workspaces.py` for all presets, a legacy empty layout, a utilities-only layout, a renamed browse panel and a missing reference. Save, reopen and restart twice. The chosen area stays put.

### 4. Route ordinary navigation before changing the gestures

In `shell/LiveRoutes.qml`, distinguish a plain `rail` call from a link with an origin and from an explicit placement request. Keep `NavRail.qml` responsible for input and presentation. Use the existing `action`, `place`, `raise` and edit guards.

| Input | Resolution order |
| --- | --- |
| Plain rail click, Enter or pinned record | Reveal an exact open destination, including a hidden tab. Otherwise replace the browsing tab and bring it forward. |
| Link inside a view | Keep existing origin-based navigation and local history. Respect singleton and editor constraints. |
| Ctrl+F or typed search | Reveal Search if open. Otherwise use the browsing tab. Keep the existing safe fallback for unsaved edits. |
| Explicit tab, split, drop or move | Use the requested target and existing placement validation. |

Match the actual destination. An album detail page and the Albums collection can light the same rail entry without being the same page. Revealing an existing view must preserve its scroll, selection and history. A repeated click must not create another history entry. Keep the placement chooser available only for explicit commands that still need a target.

**Check** — With Queue focused, click Songs, Artists and Albums in sequence. Group and tab counts stay constant. No chooser appears. With Queue hidden behind Lyrics, clicking Queue reveals it in place. Canceling an editor guard leaves the original view intact.

### 5. Prepare the previous page before moving anything

In `LiveRoutes.qml` and `shell/NavigationHistory.qml`, add a helper that plans what will remain in the browsing tab. Use existing route descriptors and `keep`, `describe`, `follow` and `drop` where appropriate. Preserve independent record state in `docking/BrowsePanel.qml`.

1. Capture the current route, scroll, selection, cursor and tab position. Work on a copy of the history.
2. Remove the extracted entry from that copy. Walk backward to the nearest restorable page. Skip deleted records and singletons already in use elsewhere. Keep older valid history and prevent Forward from reopening the extracted page.
3. Fall back to Home. If Home is moving or already occupied, try Songs, Albums, Artists and Playlists in that order. If all are occupied, use a lightweight local start page with library links. Treat it as an empty browsing tab with a restorable descriptor.
4. Give the moved view its current content and a fresh local history rooted there. Keep live editor state intact. Avoid loading pages, moving focus or modifying the real history during preview.

**Check** — With Home → Albums → Queue, the proposed replacement is Albums and its Back destination is Home. Test Queue as the first page, moving Home itself, a deleted record and an occupied fallback. Canceling leaves the original history identical.

### 6. Implement one reversible move through the docking code

Extend `DockShell.trial()`, `landing` and `place()`. Start with a programmatic **Move to right** test. This is the key dependency for the gestures.

1. For a move out of the browsing tab, trial the layout **with the replacement still occupying the source**. This allows splitting the only panel against its own edge. Reject dropping back onto itself with no change. Preserve ordinary tab reordering.
2. Check minimum sizes, available panel instances and edit guards before changing anything. A direction that cannot fit should be disabled. Show why and offer an explicit tab action. Preserve the existing Ctrl+click fallback.
3. Capture the pre-move layout and the affected session histories. Keep the live Queue instance. Insert the replacement at the source position, transfer the main role, then move Queue to the validated target. Apply the same rule for moving into another group or a supported window.
4. Commit focus, save and record one undo entry only after both sides succeed. On failure restore the snapshot and histories, release temporary views and restore focus. Do not rewind playback or discard newer edits.
5. Immediate Undo should restore Queue alone with Albums behind it in history. After further navigation, respect Kroma's existing layout-only undo behavior and keep newer content safe.

**Check** — Extract the only view, extract from a multi-tab group and move an ordinary side panel. Only the first two need a replacement. Verify one Undo, a failed move, canceled confirmation and a narrow window.

### 7. Connect drag, menus and keyboard to the same operation

Update `docking/PanelChrome.qml`, `shell/NavRail.qml` and the existing carry, preview and release paths in `DockShell.qml`.

- Dragging the main title to an edge previews the new split and labels the source with the returning page, for example **Albums**. Use the same calculated geometry on release. Escape or pointer cancellation changes nothing.
- Offer **Move to right**, **Move to left**, **Move above** and **Move below** in the heading menu. Keep existing advanced placement and reorder options. Show window commands only for views that support them.
- Keep rail drag to edge for split and center for tab. Middle-click opens a tab in the main group. Reveal an existing singleton instead of duplicating it. Keep Ctrl+click for opening beside the main area, with a tab fallback if space is tight.
- Keep right-click and Shift+F10 placement commands. Ensure every drag operation has a keyboard-accessible alternative. Distinguish **Open in new tab** on a destination from **Move to group** on an existing view.

**Check** — Compare the two Queue drags and the menu command from the same starting state. All three produce the same panel order, role and visible content. Verify collapsed rail, keyboard operation and Escape.

### 8. Make the main area recognizable on a continuous surface

Use `PanelChrome.qml` and the existing Nocturne controls. Keep the same material, background, elevation, divider treatment, header height and spacing across **all** groups. No special main-area tint, card, gutter or permanent focus border.

```text
‹  ›  Albums                   ⋯ │ Queue                     ⋯  ×
                                 │
      Album grid                 │ Up next
```

- Reserve a consistent position for Back and Forward in the main header. Keep them visible when disabled. Give the browsing tab a persistent home-shaped marker in the tab strip when another tab covers it, with tooltip and accessible name **Main browsing tab**. Selecting it returns to the current browsing page.
- Omit Close on the permanent browsing tab. Guard the menu, shortcuts, middle-click close and programmatic dismiss paths too. Other tabs and panels retain Close. Preserve ways to finish or cancel an editor and return to browsing.
- Keep compact local history controls where applicable. Bind header arrows to their own histories. Keep existing title-bar history and keyboard shortcuts scoped to the view in use. Label the title-bar arrows with their target view in tooltips and accessible names.
- Keep the existing short focus bar and keyboard focus rings. They move with focus. The main controls stay put. Keep row selection independent. In the rail, distinguish the current browsing destination from other visible destinations with a secondary presence mark.

**Check** — Focus Queue, then Albums, then Queue again. Only focus cues move. Verify both themes, narrow widths, tab overflow, reduced motion and keyboard navigation. Check that mouse and keyboard users can both locate the main tab when it is covered.

### 9. Verify the full lifecycle and update the user guide

Run the focused suite from the project environment with the native Quilt runtime available.

```sh
python -m pytest -q tests/test_quilt_navigation.py tests/test_quilt_workspaces.py \
  tests/test_quilt_docking.py tests/test_quilt_browse_panels.py \
  tests/test_quilt_music_panels.py tests/test_quilt_windows.py \
  tests/test_quilt_shell.py tests/test_tab_navigation.py
```

Check for skipped GUI tests. Repeat the opening scenario manually with music playing. Switch applications after selecting a Queue track, return, navigate, undo, save a named layout and restart. Verify that Ctrl+A acts locally, rail navigation remains predictable, no extra tabs accumulate and playback is unaffected by layout changes.

Before release, try two tasks with someone unfamiliar with the design. Ask them to keep Queue visible while browsing Albums. Later, after using Queue and switching applications, ask where Artists will appear before they click. Observe whether the drag or menu is discoverable and whether the destination is predictable without explaining focus.

Update [the workspace guide](shell/README.md), the Quilt overview and obsolete test descriptions when the implementation lands. Replace instructions about the empty canvas and the ordinary Replace question. Include both ways to keep Queue visible and how to undo the move.

## Design decisions to review

The permanent browsing tab keeps extra tabs safe even when they share its group. The fallback order, Listening preset assignment and middle-click behavior are proposed defaults. The existing title-bar arrows remain local to the last-used view for compatibility. If testing shows people confuse those arrows with the main header's arrows, evaluate removing the duplicate title-bar controls while retaining keyboard history.
