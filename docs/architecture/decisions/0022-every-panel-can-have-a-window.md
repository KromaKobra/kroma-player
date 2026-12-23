# 0022. Every panel can have a window, with a Back of its own

**Status:** Accepted · **Date:** 2026-12
**Affects:** `gui/components/docking/DockShell.qml`, `gui/components/docking/PanelSpace.qml`, `gui/components/docking/PanelWindow.qml`, `gui/components/shell/LiveRoutes.qml`, `gui/components/shell/PlaceDrag.qml`, `app/gui/native_window.py`

---

## Context

Lyrics and Artwork could have a window of their own, behind a flag. The window had the
desktop's title bar, closing it put the panel back, and nothing else could leave. Its
dialogs, messages and Back were still the main window's.

[0020](0020-back-is-for-the-whole-window.md) made one Back for everything, and said what
would reverse that: people browsing in two places in turns. Two windows are that.

---

## Decision

**Any panel can leave, into a window that works as the main one does. What happens in a
window stays in it, unless someone moves a panel.**

- A window can hold several panels. It has no sidebar and no search box. The player is a
  setting.
- Closing a window closes its panels, as one step of the main window's Back. Returning
  them has a button.
- Back and Forward are for the window they are in. A panel takes its history along.
- A page opens in the window it was asked for in, if that has a panel of its kind, and
  in the main one if not.
- Undo is for all windows, since moving a panel changes two of them.
- The main window always has a panel, and closing it closes Kroma.

---

## Consequences

**× means one thing.** It closes, on a panel and on a window.

**An arrow never changes another screen.** Back in a window that has just got a panel
goes through that panel's pages, and not to where the panel was before.

**Undo can change a window that is behind another.** A move between windows could not be
taken back otherwise.

**The desktop has a say.** On Wayland it decides where a window opens. Neither Wayland
nor X11 tells Escape from letting go outside of all windows, so both open one.

---

## Alternatives considered

**Panels return when their window is closed.** What there was before. It rearranges the
main window for someone who only wanted something gone.

**One Back for all windows.** The last thing done may be on another screen.

**A second Kroma window, sidebar and all.** Two of everything that there should be one
of: the queue, the editors and what is selected.

**Only pages about what is playing.** It would have been less work, and there is no
reason a listener could guess for why Songs has to stay.

---

## What would reverse it

People losing panels by closing windows, or pressing Back in the main window for
something they did in another one.

---

## See also

- [Workspace guide](../../quilt/shell/README.md#panels-in-windows-of-their-own)
- [Every panel can have a window of its own](../../plans/WINDOWS_PLAN.md): the rules in full
