# Panels and workspaces in Nocturne

Click to go somewhere. Drag to arrange.

The middle of the window is divided into panels. Every panel is equal and always shows one page. The title bar, sidebar and player stay where they are. Home opens on first launch, and after that your last layout comes back.

![Albums, Queue and Lyrics side by side](live/panels.png)

## Where a page opens

Clicking changes what a panel shows. It never adds, moves or closes one. Rest the pointer on a sidebar entry to see the panel it would open in.

A page opens in the first of these that applies:

1. The panel that already shows it. Its outline flashes.
2. For a link from one library page to another, the panel the link is in.
3. The panel you last put that page in.
4. The panel of the same kind whose page changed most recently.
5. The largest panel.

There are two kinds of page. Queue, Lyrics, Details and Artwork are about what is playing. Everything else is the library.

You *put* a page in a panel when you drag it there, open it in a new panel, or open a workspace that has it there. A click does not count. Putting a page somewhere also makes that panel forget pages of the other kind. Closing a panel forgets everything put in it.

So if you put Lyrics on the right, it opens on the right from then on, also after something else has been there.

## Change what a panel shows

Drag a sidebar entry or a pin to the middle of the panel. If the page is on screen already, the two panels change places.

![Dragging Artists onto Queue](live/pages.png)

## Going back

Back, in the title bar, takes back the last page change or closed panel, wherever it was. Press it again for the one before. Forward does them again. Rest the pointer on either to see what is next, or right-click it for the list. The panel that changes flashes.

Alt+Left, Alt+Right and the mouse's Back and Forward buttons do the same, wherever the pointer is.

A closed panel comes back where it was, with its size and its page. If the panels have changed since, it goes back to the ones that got its space, which give it up again. The others stay as they are. Forward closes it again. Panels that closed together come back together. Back passes over panels there is no room for, and a page that is on screen in another panel. Choosing a layout, opening a workspace and **Reset layout** make it forget the closed panels.

Moving, adding and resizing panels is for **Undo layout change**, below.

## Arrange panels

| To | Drag | Or |
| --- | --- | --- |
| Swap two panels | A heading to the middle of the other | Right-click the heading, **Move left**, **right**, **up** or **down** |
| Move a panel beside another | A heading to a side of the other | |
| Give it a whole side of the window | A heading to the icon on that side | |
| Add a panel | A sidebar entry to a side of a panel, or to an icon | Right-click a heading, **Open to the right** or **Open below**. Right-click a sidebar entry, **Open in new panel**. Or **Add panel** in the layout menu |
| Close a panel | The line beside it, past its smallest size until it snaps shut | The × in its heading, or right-click the heading, **Close panel** |
| Resize | The line between two panels | |

**Closing with the ×** or the menu shares the space: the panels on both sides close over it, and each keeps half. At the end of a row or column there is only one beside it, which gets all of it. No other panel changes size. **Reduce motion** skips the movement.

**Pulling a panel shut.** At its smallest size a panel resists. It snaps shut once the pointer is halfway across it, and letting go then closes it. Let go sooner and it stays, at its smallest size. Pull back before letting go to keep it. The panel across the line gets the space. If the line runs along several panels, they snap shut and close together. Hold Ctrl to close only the one beside the pointer. The line stops at the smallest size where panels are not equally deep, or where one has another panel behind it.

![Pulling Queue shut](live/pull.png)

While you drag a heading or an entry there is an icon on each side of the window, for a panel along all of it. The outline shows what letting go will do. Press Escape, or drop where nothing is marked, to change nothing.

![Dragging Lyrics onto Albums](live/swap.png)

The button at the top right opens the layout menu. **One panel**, **Two columns**, **Three columns**, **Four columns**, **One wide, two small** and **Two by two** divide the window at once. Open panels stay in order. The last ones close if there are too many, and new ones get the next page that is not on screen: Queue, Lyrics, Artwork, Details, Songs, Albums, Artists, Playlists, Home, Search, then Statistics.

![The layout menu](live/layouts.png)

**Undo layout change**, in that menu or with Ctrl+Z, steps back through the last 20 changes: moved, added, closed and resized panels, and the sidebar's width. In a text box, Ctrl+Z undoes typing instead. It brings panels back and leaves the pages of the others where you have got to. **Reset layout** returns to Home. Neither touches playback or unsaved edits.

Limits:

* A panel is at least 220 by 220 px, and there can be 10. Where there is no room, the outline says **No room** and those menu rows are grayed out.
* The last panel cannot be closed.
* A page is on screen once. Artists, albums and playlists are the exception: a second one opens a page of its own, up to eight.

### Unsaved edits

Kroma asks before a click replaces an editor with unsaved edits, or its panel is closed. Typing in the search box, or changing the layout, does not ask. The edits stay in the editor for when you go back to it. Quitting asks.

## Keyboard

| Keys | Opens or does |
| --- | --- |
| Ctrl+1 to Ctrl+6 | Lyrics, Queue, Search, Playlists, the library page used last, Settings |
| Ctrl+I | Details |
| Ctrl+B | Collapses the sidebar |
| Ctrl+F | The search box. Typing shows Search in the panel it belongs in |
| Alt+Left, Alt+Right | Back and Forward |
| Ctrl+Z | Undoes the last change to the panels |
| Enter or Space on a heading | Its menu |
| Shift+F10 or Menu on a heading or sidebar entry | Its menu |

A short bar beside a title marks the panel in use, which is the one the keyboard is in.

## Named workspaces

Default, Listening and Library Management are built in. A workspace remembers the panels, what each shows, where pages were put, and the sidebar. Browsing in one does not count as changing it. Moving or resizing panels, or putting a page somewhere, does, and the menu then says **changed**.

**Save as new workspace** keeps the current arrangement under a name, and **Update** replaces one of yours. **Back to unsaved layout** returns to the last changed layout you left. Saved layouts hold which records were open. They leave out unsaved edits, playback and track selection. A plugin's source page comes back with its text and does not search again until you ask.

## Separate windows and recovery

Start with `python run.py --quilt-windows` to try Lyrics and Artwork in windows of their own, from the button in their heading. Closing such a window brings the panel back. Starting without the flag does too. Other pages stay in the main window until this has been checked on real desktops.

Run `python run.py --reset-layout` to start on Home with the default sidebar width. Your previous layout stays saved until you change the arrangement.

## Storage and going back

Close Kroma before editing its files, and back up `session.json` and `settings.json` together. In Nocturne's section, `window.workspace` and `window.workspace.unsaved` are strings in `session.json`, and `workspaces` in `settings.json` has the named ones. All three hold JSON.

Version 3, since panels became places, has `layout` (Quilt's tree, one panel to a leaf), `shows` (the page of each panel), `homes` (the panel each page was put in), `recent`, `copies` (extra records) and `routes` (which record a page has). [Layouts.js](../../../gui/components/docking/Layouts.js) describes and checks it.

Layouts from older versions are converted when they are read. A group of tabs becomes one panel with the page that was in front, and the others open there from then on. A panel that only had the start page gets a page from the list above. The original stays under the same key with `.v1` or `.v2` added.

A layout with a page missing, named twice or unknown opens with every panel filled. One that cannot be read at all is not opened: the window starts on Home, and the old text moves to a key ending in `.unread` once you change the arrangement. One unreadable workspace in a good list stays listed and can be deleted.

An older Kroma cannot read version 3 and starts on Home. To give it its layouts back, close Kroma and restore both backed-up files, or copy these by hand:

| File | Copy | Over |
|---|---|---|
| session.json | `window.workspace.v2` | `window.workspace` |
| session.json | `window.workspace.unsaved.v2` | `window.workspace.unsaved` |
| settings.json | `workspaces.v2` | `workspaces` |

Where there is no `.v2` key, delete the original key instead. Then delete the `.v2` keys, so a later upgrade converts the layouts you have by then. Workspaces saved in the newer version are lost this way. For a build from before version 2, do the same with `.v1`.

## Development and verification

Follow the [native build guide](../native.md). QML edits show on the next launch. There is nothing to rebuild.

```sh
python -m pytest -q tests/test_panel_rules.py tests/test_layouts.py     # the rules, without a window
python -m pytest -q tests/test_panels.py tests/test_arranging.py        # with real mouse and keyboard input
python -m pytest -q tests/test_back_and_forward.py                      # going back, and undo
python -m pytest -q tests/test_closed_panels.py                         # closed panels and Back
python -m pytest -q tests/test_closing_motion.py                        # what closing looks like
python -m pytest -q tests/test_pull_to_close.py                         # pulling a panel shut
python -m pytest -q tests/test_narrow_pages.py                          # every page at 220 and 320 px
python scripts/smoke-quilt --shell
```

[ADR 0019](../../architecture/decisions/0019-panels-are-places.md) has the reasons for this design, and [ADR 0020](../../architecture/decisions/0020-back-is-for-the-whole-window.md) those for Back, with [ADR 0021](../../architecture/decisions/0021-closing-a-panel-is-a-step-of-back.md) for closed panels. The [implementation notes](../implementation-notes.md) list every route, what was removed and what was kept.

| File | Owns |
|---|---|
| `docking/Panels.js` | The rules: where a page opens, what fills a panel, swapping, the layouts to choose from |
| `docking/Layouts.js` | Saved layouts: checking, converting, comparing, and the built-in workspaces |
| `docking/Workspace.js` | Facts about pages: names, titles, icons, records and editors |
| `docking/DockShell.qml` | The panels, what each shows, arranging, undo and the session |
| `docking/PagePanel.qml` | One panel: its heading, body and where it has been |
| `docking/PanelChrome.qml`, `docking/PagesMenu.qml` | The heading and its menu, and the list of pages for a new panel |
| `docking/DropGuides.qml` | The outline and the icons during a drag |
| `docking/ClosingPanel.qml` | A panel that has closed, while the ones beside it close over it |
| `docking/BrowsePage.qml` | An extra artist, album or playlist with a model of its own |
| `docking/WorkspaceStore.qml` | The named workspaces preference |
| `shell/LiveRoutes.qml` | Turning a click, a link or Back into a page in a panel, and which panel Back is for |
| `shell/NavigationTools.qml`, `shell/HistoryMenu.qml` | The arrows and the search box in the title bar, and the list behind an arrow |
| `shell/RouteScope.qml` | Commands, transport keys, loading a record into its model |
| `shell/PageCatalog.qml` | The pages themselves, one of each, drawn in the panel that shows them |
| `shell/PlaceDrag.qml` | Dragging a heading, sidebar entry or pin |

Paths are under `gui/components`. Quilt owns the tree, panel geometry and windows.

Offscreen tests cannot certify a compositor. On X11, Wayland and Windows, check cross-window drags, monitor removal, mixed scaling, native close, keyboard traversal, menus, dialogs, screen readers, reduced motion and high contrast.

## Historical pre-redesign Linux results on 2026-12-18

Kroma f3501e0 plus the phase 04 and 05 changes, Quilt b03f6a6 plus the phase 04 patch (since merged into Quilt as [72662a0](https://github.com/KromaKobra/quilt/commit/72662a0)). Fedora 45, x86-64, Python 3.15.3, Qt and PySide6 6.12.1, Fusion, software renderer, scale 1. The [comparison table](measurements.md) includes ranges and links to both sets of raw measurements.

I alternated shells in pairs of cold and warm processes. The table uses five pairs per shell after the loader focus and width fixes. Early development runs are excluded. Some runs overlapped other tests or packaging. The left-margin click fix landed during measurement. The capture drags the right divider and never clicks that margin. A stopped capture batch resumed with the matching warm cache. Filesystem cache and machine load were uncontrolled.

### Appearance

All 60 frames matched the phase 01 visible dimensions and accent values. The locked window had the same title, player and sidebar boundaries at all three sizes. The closed details host started at zero height as well as zero width. The following differences remained in a pixel comparison with the [reference frames](../baseline/README.md).

- Dark Songs at 1280 × 780 differed only in the 42-pixel-wide thumbnail column. Image readiness varied on both shells.
- Artwork Albums at 1440 × 900 and light Albums at 940 × 600 showed small differences in the playing progress indicator and the rasterization of individual characters in album and artist labels. The largest changed area by pixel count inside the dock was 397 pixels on the artwork page and 682 on the light page. Inspection showed the same text and card placement. Quilt rounds split positions during resize. The precise cause of the variable glyph pixels is unverified.
- Outside those regions, the sidebar gradients, seams, title bar and controls matched. The software backend cannot verify full blur or masked covers.

### Performance and playback

The original phase 01 launch medians were 761 ms cold and 619 ms warm. The current fixed row took 756 and 620 ms. Quilt took 805 and 657 ms, about 50 and 37 ms more than the fixed row. Launch RSS rose by 4.6–4.9 MiB. The new path loads the native dock and theme, Qt Quick Shapes and QML Core. The default path skips these dock imports. The measurements include initial layout and first paint, so they cannot assign the cost to individual modules.

During dragging, Quilt's median p95 interval was 23.0 ms cold and 23.1 ms warm. The fixed row measured 22.3 and 22.6 ms, with overlapping ranges. Phase 01 measured 21.6 ms for both. Both current layouts had one column change during each drag, none afterward, no additional grid delegates or cover calls during drag and at most two gaps over 25 ms. No repeated idle frame source appeared. There was one details view with the same 127 descendants after ten close/reopen cycles. Longer-term retention remains unmeasured.

Playback advanced 1.98–2.02 seconds in each two-second sample across both layouts. The same track kept playing through navigation, scrolling and resize. This checks transport continuity with a local silent Opus file. It cannot detect audible glitches or prove network playback. The added launch and memory cost is a reason to keep the candidate opt-in while evaluating the real desktop renderer.
