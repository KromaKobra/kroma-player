# 0021. Closing a panel is a step of Back

**Status:** Accepted · **Date:** 2026-12
**Affects:** `gui/components/shell/LiveRoutes.qml`, `gui/components/shell/HistoryMenu.qml`, `gui/components/shell/WorkspaceActions.qml`, `gui/components/docking/DockShell.qml`, `gui/main.qml`

---

## Context

[0020](0020-back-is-for-the-whole-window.md) kept Back to pages, and gave what happens
to the panels a button of its own.

Then a panel could be closed by pulling its edge past its minimum. That is quick, and
as easy to do by mistake as on purpose. Whoever does it by mistake looks for the panel
where they look for everything else that has gone: under Back. The undo button was a
second arrow with almost the same meaning, in a title bar that had little room.

---

## Decision

**Closing a panel is a step of Back, in order with the page changes. Everything else
done to the panels still belongs to undo, which has a menu row and Ctrl+Z but no
button.**

- It does not matter how the panel was closed: by its edge, the × or **Close panel**.
- Back opens it again where it was, with its size, its page and where it had been.
  Forward closes it again, and asks first about unsaved edits.
- Panels that one pull closed together are one step. They all come back, or none does
  if there is no room for all of them.
- What changed in between stays. The panel goes back between the ones that got its space,
  or beside the one that is left. If they have gone too, it goes where a new panel would.
- Back passes over a panel it cannot open, because it is open already or there is no
  room.
- Choosing a layout, opening a workspace and **Reset layout** forget the closed
  panels, since the places they had mean nothing in the new one.

What 0020 says about one pair of arrows, about the order of the steps, and about each
panel keeping its own history still holds.

---

## Consequences

**Closing by hand is safe to try**, so the gesture needs no question and no message.

**A closing can be taken back in two ways.** When it was the last thing done to the
panels, Back and undo do the same and use up the same entry.

**There is a second list after all.** A closed panel has no history of its own to put
the step in, so `LiveRoutes` keeps the last 20. They take their numbers from the same
count as the pages, so the highest is still the latest.

---

## Alternatives considered

**All of undo in Back.** The reason against it in 0020 stands: someone who nudges a
divider and presses Back expects a page. A panel that has gone is different. It took a
page with it.

**A message with an Undo button after closing.** One more thing to read and dismiss,
for something Back already means.

**Keeping the button as well.** It would take room from the search box for what a menu
row and a shortcut do.

---

## What would reverse it

People pressing Back for a page and being surprised by a panel.

---

## See also

- [Workspace guide](../../quilt/shell/README.md#going-back)
- [Pull a panel shut](../../plans/PULL_TO_CLOSE_PLAN.md): the gesture
