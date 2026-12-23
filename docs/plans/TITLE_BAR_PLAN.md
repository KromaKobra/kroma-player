# A slimmer title bar

> **Status: built (2026-12-23).** [What turned out differently](#what-turned-out-differently) is at the end.

Read this if you are changing the title bar, its search box, or the window buttons.

**Prerequisites:** [Workspace guide](../quilt/shell/README.md) · [Moving to Quilt](../quilt/theme-migration.md)

## Why

The title bar is too tall, its window buttons are tiny, and the search box is a wide dark slab. It should be slim, and search should be sleek and comfortable to use.

## What it does

**Height.** 48 px, down from 64. The pages get the other 16. Separate windows have the same bar, so they change too.

**Window buttons.** Bare icons, with nothing behind them at rest.

- The icons are 15 px, up from 10. The pointer brings up a soft 32 px circle, and it is red for close.
- Each button is as tall as the bar, and close reaches the corner of the window. A maximized window can be closed by throwing the pointer into the corner.
- Tab, Space and Enter work on them as they do now, and so do their tooltips and screen reader names.

**Search box.** A 34 px pill beside Back and Forward.

- It is 168 px wide and says "Search". With the keyboard in it, it opens to the right, to 420 px or what fits, and says "Search your library…". Nothing else moves, and 60 px is always left to drag the window by.
- It stays open while there is text in it. Clicking away from an empty one closes it.
- Ctrl+F and Tab open it like a click does. Escape, Enter and the clear button do what they do now.
- Opening takes 340 ms, the theme's slow motion, and closing 240 ms. **Reduce motion** skips both.

**Glass.** The pill blends into the bar, and its rim is what shows.

- The fill is almost clear, and there is no shadow. The pointer brightens it a little.
- The rim is 1 px and faint, with one bright spot along the top and a dimmer one opposite. They slide along as the box opens.
- With the keyboard in it, the rim takes the accent colour, with a soft glow around it. The thick outline goes.

| White over the bar, at rest | Dark | Light |
| --- | --- | --- |
| Fill, top to bottom | 5% to 2% | 30% to 10% |
| Rim | 8.5% white | 17% dark blue |
| Bright spot, and the one opposite | 46%, 20% | 95%, 75% |

These come from a web mockup. They may need a small change over real covers.

**Not goals:** changing what search does, the sidebar, the workspace button or Back and Forward, blurring what is behind the pill, or a release of Quilt.

**It has failed if** the window is harder to drag, a button is harder to hit, you cannot tell that the search box has the keyboard, or the search box is hard to find.

## Approaches

| | For | Against |
| --- | --- | --- |
| **Kroma draws its own window buttons, and the pill is a Nocturne style (chosen)** | No Quilt release. Quilt can already leave its buttons out, and a style can draw its own rim | Kroma has to look after three buttons |
| Make both adjustable in Quilt | Other apps get it | Needs a Quilt release and a new pin before Kroma can change |
| Change Quilt's buttons from outside | The least code | Their size and icons are fixed, so it would depend on Quilt's insides |

## Build

- `gui/Nocturne/Nocturne.qml`: `titleBarHeight` is 48. The sidebar, the pages and separate windows follow it.
- A new `WindowButtons.qml` beside `gui/components/shell/PlayerMenuBar.qml`, which turns Quilt's buttons off and shows these. Both kinds of window use that bar.
- A new style for the pill in `gui/Nocturne/look/`, with its rim in a painter, registered in `gui/Nocturne/NocturneLook.qml`.
- A new `SearchPill.qml` there too, for the box and how it opens, used by `gui/components/shell/NavigationTools.qml`. The field in it stays Quilt's text field, so typing, undo and clearing do not change.
- `gui/main.qml`: the room kept for the window buttons.
- Tests in `tests/test_title_bar.py`: the new height, opening and closing, staying open with text, room to drag at the smallest window, and the corner closing the window. They run offscreen. Dragging and maximizing on a real desktop is only checked if you say so, because it opens windows.
- `gui/README.md`: what the title bar does now.

## What turned out differently

- **The window buttons are called `windowControls`.** Quilt's own are hidden but still there, under the name `windowButtons`.
- **What goes beside them is `tools`.** Quilt's `trailing` holds both, so that the buttons come last and reach the corner.
- **The lights on the rim showed on both edges where Qt draws without a graphics card.** It forgets a gradient's transform when the gradient changes, so the gradient never does.
