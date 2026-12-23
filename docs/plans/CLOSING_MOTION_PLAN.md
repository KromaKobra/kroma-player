# A closing panel is covered by the ones beside it

> **Status: built (2026-12-22).** [What turned out differently](#what-turned-out-differently) is at the end.

Read this if you are changing how a panel closes, or who gets its space.

**Prerequisites:** [Workspace guide](../quilt/shell/README.md) · [0021](../architecture/decisions/0021-closing-a-panel-is-a-step-of-back.md) · [Pull a panel shut](PULL_TO_CLOSE_PLAN.md)

## Why

The × made a panel vanish and the others jump. Closing should look like what it is: the panels around it take its space.

## What it does

- **The panels on both sides close over it**, and each keeps half of its space. One at the end of a row or column has one neighbor, which gets all of it. No other panel changes size. Before, all of it went to the panel before it.
- The page that closes keeps its layout and is covered. It is not squeezed.
- It takes as long as the theme's layout motion, 190 ms. **Reduce motion** skips it.
- It is for the × and **Close panel**. Pulling a panel shut has its own motion, and gives the space to the panel across the line as before. Forward closes at once.
- Unsaved edits are asked about first.
- Back and undo give every panel the size it had. If the panels have changed since, the space comes back from both neighbors while they are still next to each other. Otherwise it comes from the first that is left.

## Approaches

| | For | Against |
| --- | --- | --- |
| **Close at once, and show the page in the gap (chosen)** | Back, undo and saving never see a panel that is half closed. Quilt's own layout motion moves the neighbors, which is public | Needs a stand-in for the panel |
| Shrink the panel, then close it | No stand-in | Everything that can happen in those 190 ms has to know. Uses `squeeze`, which is internal to Quilt |
| A new function in Quilt | Other apps get it | Quilt has no idea of a page that outlives its panel, and it would need a release |

## Build

**Files:** create `gui/components/docking/ClosingPanel.qml`. Change `gui/components/docking/DockShell.qml`, `gui/components/docking/PagePanel.qml`, `gui/main.qml`. Tests in `tests/test_closed_panels.py` and a new `tests/test_closing_motion.py`.

- `DockShell.without(tree, id)` is a layout without a panel, with its space shared. `trace()` uses it unless a side is given.
- A place in `trace()` has `beside`, a list of `{near, side}`, one for each neighbor, in place of one `near` and `side`. `putBack()` reads it.
- `DockShell.leaving` is the `ClosingPanel` on screen, or null. `hostOf()` draws the page there until it goes.
- `ClosingPanel` fills the space between the panels closing in, wherever they are at that moment, so there is never a gap or an overlap.

## What turned out differently

- **The album grid lost its place.** It only held its top row through the first step of a change in width. It now holds it until the panels stop.
- **An icon stayed behind where Qt draws without a graphics card**, over the panel that had closed over it. There the closing panel is drawn as one picture.
- **Quilt skips its motion when it is given a new layout**, because it works out the places before it turns the motion on. `cover()` turns it on first, with a change that changes nothing.
