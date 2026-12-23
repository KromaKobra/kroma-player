# 0020. Back is for the whole window, and undo is separate

**Status:** Superseded in part by [0021](0021-closing-a-panel-is-a-step-of-back.md) and [0022](0022-every-panel-can-have-a-window.md) · **Date:** 2026-12
**Affects:** `gui/components/shell/LiveRoutes.qml`, `gui/components/shell/NavigationHistory.qml`, `gui/components/shell/NavigationTools.qml`, `gui/components/docking/DockShell.qml`

> **Superseded in part (2026-12).** Closing a panel is a step of Back now, and undo has
> no button. One pair of arrows for the whole window still holds, but with several
> windows each has its own.

---

## Context

[0019](0019-panels-are-places.md) made every panel equal. Arrows in the title bar
would have had to belong to one of them, so each panel got its own.

That was one pair of arrows for each panel with somewhere to go. They were clutter,
and hard to use: a click in the sidebar opens a page wherever the rules say, and
taking it back meant finding that panel first. The title bar also lacked something
nearly every app has there.

---

## Decision

**One Back and one Forward, in the title bar, take back the last page change in
whichever panel it was. What happens to the panels themselves is undone by a button
of its own.**

- Every way back is the same one: the arrows, Alt+Left and Alt+Right, and the mouse's
  Back and Forward buttons.
- Going somewhere new leaves nothing to go forward to, in any panel.
- The tooltip names the page an arrow goes to, and the panel that changes flashes.
- **Undo layout change** has a button beside the layout menu for as long as there is
  something to undo.
- Each panel still keeps where it has been. A step in that history has a number, and
  the highest one is the latest in the window. There is no second list to keep in
  step with the first.

---

## Consequences

**Nobody has to know which panel changed** to take a click back.

**One panel cannot be taken back past another.** After an album, then an artist, then
Lyrics somewhere else, Lyrics goes first. Dragging a page onto the one panel is the
way around it.

**A closed panel keeps its place.** It is passed over while it is closed, and its
steps count again when undo brings it back.

---

## Alternatives considered

**One timeline for pages and panels.** Back would also reverse a resize. But someone
who opens an album, nudges a divider and presses Back expects the page before the
album. They would see the divider move and stay on the album.

**Arrows for the panel in use.** The title bar would look right, and the arrows would
mean something else after every click. That is what 0019 set out to avoid.

**Both, with one in each panel and one for the window.** Two answers to the same
question, and the clutter stays.

---

## What would reverse it

People regularly browsing in two panels in turns, and wanting to go back in one while
the other stays.

---

## See also

- [Workspace guide](../../quilt/shell/README.md#going-back)
- [ADR 0021](0021-closing-a-panel-is-a-step-of-back.md) and
  [ADR 0022](0022-every-panel-can-have-a-window.md): what replaced parts of this
- [interface](../03-components/interface.md)
