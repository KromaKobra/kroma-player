# 0019. Panels are places, and none is the main one

**Status:** Accepted · **Date:** 2026-12
**Affects:** `gui/components/docking/`, `gui/components/shell/LiveRoutes.qml`, `gui/components/shell/PageCatalog.qml`, the saved layout format

---

## Context

Nocturne's window can be divided, and one question decides how that feels: when
someone clicks Albums in the sidebar, where does it open?

There have been two answers. The first asked every time, by letting the listener
pick a panel to replace. The second gave the window a permanent browsing tab, the
main area, and sent every click there.

Both came from the same model: a Quilt panel *was* a page. The Albums page was the
panel called `albums`, so showing another page in a place meant taking one panel out
and putting another in. That made three things hard.

- **There had to be a main panel.** Something had to receive clicks, and it could
  not close. Many music layouts have no such panel. Four equal columns do not.
- **There had to be tabs.** Two pages could only share a place by stacking, which
  hid one of them behind an icon.
- **Moving a page changed the layout.** With Queue and Albums side by side, dragging
  Albums to the other side of Queue gave three panels, because the main area had to
  be left with something in it.

---

## Decision

**A panel is a lasting place that shows one page. All panels are equal, there are no
tabs, and no panel is ever empty.**

- A panel has an id, a size and a history of its own. `DockShell` keeps which page
  each one shows. Going somewhere changes that and never touches Quilt's tree.
  Arranging changes the tree and leaves the pages in their panels.
- **Where a page opens is a rule, not a role.** The panel that has it, the panel a
  library link is in, the panel it was last put in, the latest panel of its kind,
  the largest. `target()` in `Panels.js` is the whole of it.
- **Only deliberate acts are remembered.** Dragging a page somewhere says where it
  belongs. A click does not, so browsing cannot rearrange anything.
- **A panel is never made without a page.** Menus that add one ask which page first.
  Anything else takes the next from a fixed list, which has more pages than there
  can be panels.
- Saved layouts are version 3. Older ones are converted, and the originals are kept.

---

## Consequences

**Any layout works the same.** One panel, four columns or two by two follow the same
five steps. Resting on a sidebar entry shows the answer before the click.

**What tabs were good for is still there.** Put Lyrics on the right and it opens on
the right, without a hidden page to find again.

**Every page has to fit every panel.** The minimum is one number, 220 px, and no
longer depends on the page. `tests/test_narrow_pages.py` opens every page at that
width, and a new page has to pass it.

**Two pages cannot share a place at once.** Someone who kept Queue and Lyrics as tabs
now has one of them there and clicks for the other. It opens in the same panel.

**The heading menu got short.** Most of its 16 commands existed for tabs and the main
panel. Grow, shrink and half size went too, since the line between panels does that.

**An older Kroma cannot read a version 3 layout.** It starts on Home. The
[workspace guide](../../quilt/shell/README.md#storage-and-going-back) says how to go
back.

---

## Alternatives considered

**Keep the main area and let the listener choose which panel it is.** It keeps a role
that has to be explained, and four equal columns still have a special one.

**Open in the panel used last.** Nothing to learn, until a click in the queue sends
the next album into the narrow column it is in. It is what the first version was
built to avoid.

**Keep tabs as an option.** Every rule above would need a second half for pages that
are open and out of sight. That was where most of the confusion was.

**Allow empty panels, with a hint in them.** An empty panel is a question the window
asks and the listener has to answer. A page they can change is easier.

---

## What would reverse it

People regularly needing two pages in one place at the same moment, and not being
served by a click between them. Tabs could then come back inside a panel, as a list
of pages it holds, without a page becoming a panel again.

---

## See also

- [Panels that remember](../../plans/PANELS_PLAN.md): the plan, with every rule
- [0020](0020-back-is-for-the-whole-window.md): why Back is not a panel's own
- [Workspace guide](../../quilt/shell/README.md): what it looks like in use
- [The main area plan](../../quilt/main-area-plan.md): the design this replaces
- [interface](../03-components/interface.md)
