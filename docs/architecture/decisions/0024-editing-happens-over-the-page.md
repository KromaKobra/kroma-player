# 0024. Editing happens over the page

**Status:** Accepted · **Date:** 2026-12
**Affects:** `gui/components/shell/Editing.qml`, `gui/components/editing/EditSheet.qml`, `gui/components/shell/LiveRoutes.qml`, `gui/components/docking/PagePanel.qml`, `gui/components/dialogs/UnsavedDialog.qml`, `gui/views/editing/`

---

## Context

The three editors were pages, so [the rules for pages](0019-panels-are-places.md) applied
to them. **Edit** on a track in Queue opened the editor in the library's panel, in place
of what was there, and the sidebar said Songs. The list it was chosen in was gone from
sight or had never been beside it, so fixing ten tracks meant going back and forth ten
times.

Editing is something you do to what is in front of you, and not a place to go.

---

## Decision

**The editor opens over the page it was asked for on, in the same panel. It is no page.
Beside the page where there is room, and over all of it where there is not.**

- `DockShell.shows` keeps the page. That the editor was open is a part of that page's
  entry in the panel's history, so Back closes it and Forward opens it.
- There is one editor for all windows, as there is one view model for each kind of record.
  Editing something from another panel moves it there.
- Beside a list, a plain click on another row or ‹ and › move it to that record. That is
  not a step of Back.
- Tracks, artists, albums and playlists share the frame: a title, ‹ › ×, and Revert and
  Save. `gui/views/editing/` has only the fields.
- The page and the editor each have a view model. See
  [viewmodels](../03-components/viewmodels.md#editors).
- One question asks about unsaved edits everywhere: Save, Discard or Keep editing.

---

## Consequences

**Edit never changes a panel nobody clicked in**, and the list stays in sight in any panel
of 660 px or more. The Songs panel of the Library Management workspace is about 700.

**A page can be covered and still be shown.** `PagePanel.covered` is true then. The page is
disabled and not hidden, because a hidden list lets go of its selection.

**A saved layout has no editors in it.** One from before that has them opens without them.

**Two records cannot be edited side by side.** They could not be before either, unless they
were of different kinds.

**An editor's page cannot be put anywhere**, or have a panel or window of its own. Its
panel can, and takes the editor along.

---

## Alternatives considered

**A dialog.** It is the same everywhere and takes little to build. It covers the list,
stops everything else until it is answered, and there are too many fields for it.

**A panel for editing**, as Details is one. It would be in the same place each time. It is
far from the row it is about, costs a panel while nothing is edited, and in a small window
there is no room for it.

**Editors as pages that open in the panel they are asked for in.** The smallest change. The
list would still be gone while its tracks are edited, and closing would still have to find
the way back.

---

## What would reverse it

People who regularly edit two things side by side, or who want the editor to stay in one
place while they go through several lists.

---

## See also

- [Workspace guide](../../quilt/shell/README.md#edit-where-you-are): what it does, for users
- [Edit where you are](../../plans/EDITING_PLAN.md): the rules in full
- [Edit a track's metadata](../04-workflows/edit-track-metadata.md): what a save does
