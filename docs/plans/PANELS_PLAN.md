# Panels that remember

> **Status: done, 2026-12-22.** *What changed while building* near the end lists where the result differs from this plan. Phases 3 to 6 have to be released together.

Read this if you are changing how Kroma's window is divided, or where a page opens.

**Prerequisites:** [Workspace guide](../quilt/shell/README.md), which describes the result.

**Goal:** Every panel is equal and always shows one page. There is no main panel, there are no tabs, and no panel is ever empty.

**Architecture:** Today a Quilt panel *is* a page, so moving Albums means moving the panel called `albums`. Here a panel becomes a lasting place with its own id, history and size, and it shows a page. Clicking changes which page a panel shows and never touches Quilt's layout. Dragging changes the layout and leaves the pages where they are. The rules live in two plain JavaScript files that can be tested without a window.

**Tech stack:** QML and JavaScript, Quilt's docking at the pinned release, pytest with `QJSEngine` and offscreen windows.

## Why

| Today | What goes wrong |
| --- | --- |
| One panel is always the main one. It cannot close, and moving it brings back the page before it | With Queue and Albums side by side, dragging Albums to the left of Queue gives three panels: Albums and Queue at 320 px, and a new Home at 560 px |
| Sidebar clicks go to the main panel, wherever that is | In a saved layout, Queue had 593 px and main had 335 px. Every album and song list opened in the narrow column |
| Pages can hide behind each other as tabs | A hidden page is one small icon. Dropping a panel on another hides it instead of swapping them |
| The heading menu has 15 or 16 commands | Most of them exist only because of tabs and the main panel |

The main panel was added to answer one question: where does a sidebar click go? The version before it had no answer and asked every time. The rule below replaces both.

## What it should do

### Where a page opens

**Clicking changes what a panel shows. Only dragging, a menu command, closing or choosing a layout changes the panels.** Ctrl+click and middle-click do the same as a plain click.

A page opens in the first of these that applies:

1. The panel already showing it. It is outlined, as now.
2. For a link inside a library panel to another library page, that same panel.
3. The panel it was last put in.
4. The panel of the same kind whose page changed most recently.
5. The largest panel.

There are two kinds. **Now playing** is Queue, Lyrics, Details and Artwork. **Library** is everything else, including records, editors, Import and Settings.

*Put in* means dragged there, chosen from the panel's heading, opened in a new panel, or part of a layout that was chosen. A plain click is not putting. Putting a page in a panel also makes that panel forget pages of the *other* kind, so putting Queue where Songs was does not leave Songs trying to come back there. Closing a panel forgets everything put in it.

### No empty panels

| Situation | What the panel shows |
| --- | --- |
| A layout needs more panels than are open | The next page from the list below |
| A menu adds a panel | The page that was chosen in the menu |
| The record it shows is deleted | The page before it that still exists, else that record's collection, else the next from the list |
| A saved layout names a page that is gone | The same |
| The last panel | It has no close button |

**The list:** Queue, Lyrics, Artwork, Details, Songs, Albums, Artists, Playlists, Home, Search, Statistics. Pages already on screen are skipped. If no library page is on screen, Songs comes first. There are 11 pages and at most 10 panels, so the list cannot run out.

A page with nothing in it, such as a queue with no songs, is still a page and keeps its own message.

### Arranging

| Action | Result |
| --- | --- |
| Drag a heading to the middle of another panel | The two swap places. Sizes stay with the places |
| Drag a heading to a side of another panel | It moves there, and the space it leaves goes to its neighbors |
| Drag a heading or sidebar page to the window's outer edge | A full-height or full-width panel. The others shrink in proportion |
| Drag a sidebar page to the middle of a panel | That panel shows it. If it is on screen elsewhere, the two panels swap |
| Drag a sidebar page to a side of a panel | A new panel with that page. If it is on screen, its panel moves there |
| Drop on the panel being dragged, outside the window, or press Escape | Nothing changes |
| Drop where a panel would be under its minimum | Nothing changes. The outline says *No room* |
| Choose a layout | One panel, two, three or four columns, one wide with two stacked, or two by two. Open panels keep their order. Extra ones close from the end |

Every panel has the same minimum, 220 by 220 px, so any page fits any panel and four columns fit a window 1,128 px wide with the sidebar open. Today's minimums are 240 to 320 px and depend on the page.

### Going back, and undo

> Changed since: Back and Forward are one pair in the title bar, for the whole window. See [ADR 0020](../architecture/decisions/0020-back-is-for-the-whole-window.md). The first two points are how it was built first.

- **Back belongs to each panel.** Its arrows sit in its heading once there is somewhere to go. Alt+Left and Alt+Right use the panel in use, and the mouse's Back and Forward buttons use the panel under the pointer.
- **The title bar loses its arrows and history button.** With equal panels they would have to pick one. The history list opens by right-clicking Back.
- **Undo puts panels back, not pages.** A panel that stayed keeps the page it is on now. One that comes back shows what it had, unless that page is on screen by then.

### Unsaved edits

| What happens to the editor's panel | Edits |
| --- | --- |
| A click would replace it, or it is closed | Kroma asks first, as now |
| Typing in the search box replaces it | No question. The edits stay, and Back returns to them |
| A layout, workspace or undo removes it | No question. The edits stay for the next time that editor opens |

Quitting with unsaved edits still asks.

### What is not changing

Quilt itself, the sidebar's width and collapse, saved workspaces, separate windows behind `--quilt-windows`, and up to eight extra artist, album or playlist pages.

## Global constraints

- **Never commit.** Stop at the end of each phase so Kroma can.
- Tests run offscreen. Ask before using `KROMA_TEST_ONSCREEN=1`.
- Never test against a real vault.
- Do not change Quilt. Change its layout only through Quilt's `mutate`, and build trees with `LayoutTree.js`, which `gui/components/docking/DockShell.qml` already imports.
- Words shown to people are *panel*, *page*, *layout* and *workspace*. Never *main*, *tab*, *group* or *stack*.
- The minimum is `220`, the limit is `10` panels, and the saved format is version `3`.
- Old saved layouts are converted. The originals stay under the same key with `.v2` added.

## Review focus

These are the cases most likely to hurt someone. Each has a test in the phase named.

1. **A record is deleted while a panel shows it.** The panel goes back to something real, never to a message or a blank. (Phase 3)
2. **Someone says *Keep editing* when asked about unsaved edits.** The page, its history and where pages were put are all unchanged. (Phase 3)
3. **A saved layout is damaged:** a page named twice, a panel without a page, or a page this version does not know. It opens with every panel filled, or is refused whole. (Phase 2)
4. **A layout wider than the window is opened,** such as four columns at 940 px. Every panel is still there and reachable. (Phase 4)
5. **The same sidebar page is clicked twice quickly.** One history entry, no flicker to another page. (Phase 3)

## Files

| File | Role | Phase |
| --- | --- | --- |
| `gui/components/docking/Panels.js` (new) | The rules: where a page opens, what fills a panel, swapping, layouts | 1 |
| `gui/components/docking/Layouts.js` (new) | Saved layouts: checking, converting, comparing, built-in workspaces | 2 |
| `gui/components/docking/Workspace.js` | Shrinks to facts about pages: names, titles, icons, records, editors | 3 |
| `gui/components/docking/PagePanel.qml` (new) | One panel: its heading, body and history | 3 |
| `gui/components/docking/BrowsePage.qml` | Replaces `BrowsePanel.qml`. An extra record page, now an `Item` instead of a panel | 3 |
| `gui/components/docking/DockShell.qml` | Holds the panels and what they show, places them, saves and undoes | 3, 4 |
| `gui/components/shell/LiveRoutes.qml` | Turns a click or link into a page in a panel | 3 |
| `gui/components/shell/PageCatalog.qml` | Draws each page in the panel showing it. Gains Artwork | 3 |
| `gui/components/docking/PanelChrome.qml` | The heading, the page picker and the arrange menu | 5 |
| `gui/components/shell/NavRail.qml`, `NavigationTools.qml`, `WorkspaceActions.qml` | Sidebar, title bar and layout menu | 5 |
| `StartView.qml` | Deleted. It existed for a main panel with nothing left to show | 3 |

## Phases

Do them in order, and finish each one's list before starting the next. Record failing tests before you begin, so old failures are not taken for new ones.

| Phase | What you will notice | Status |
| --- | --- | --- |
| 1. The rules | Nothing |Done |
| 2. Saved layouts | Nothing |Done |
| 3. Panels become places | No main panel and no tabs. Pages open where they belong |Done |
| 4. Arranging | Swap, move, add, layouts and undo |Done |
| 5. Headings, sidebar and title bar | Page picker, outlines on hover, short menus |Done |
| 6. Narrow pages | Every page works at 220 px |Done |
| 7. Documentation | Guides match the app |Done |

Every phase leaves the app starting and its tests passing. After phase 3 panels cannot be rearranged until phase 4, which is why 3 to 6 ship together. Phase 6 can be done at any point.

After each phase run these two together, since they share nothing:

```sh
python -m pytest -q -m "not gui"
python scripts/test-gui
```

---

## 1. The rules

**Files:** create `gui/components/docking/Panels.js`, `tests/js_library.py` and `tests/test_panel_rules.py`.

**Produces**, in `Panels.js`. A page is named by its key: `"queue"`, `"album"`, or `"browse-3"` for an extra record page. A panel is named `"panel-1"`, `"panel-2"` and so on.

```js
const minimum = 220
const limit = 10
const nowPlaying = ["queue", "lyrics", "details", "artwork"]
const fillers = ["queue", "lyrics", "artwork", "details", "songs", "albums",
                 "artists", "playlists", "home", "search", "statistics"]
const remembered = fillers.concat(["import", "settings", "backing", "history"])

function kind(page)                    // "now" or "library"
function filler(shown)                 // shown: page keys on screen. The next page for a new panel
function target(state, page, from, there)   // {panel, why}
function put(homes, page, panel)       // new homes. Pages not in `remembered` change nothing
function forget(homes, panel)          // new homes without that panel
function swap(root, a, b)              // Quilt's live tree with two panel ids exchanged. Stack ids and sizes stay
const shapes                           // [{id, name, count, tree(ids)}]
```

- `state` is `{shows: {panelId: page}, homes: {page: panelId}, recent: [panelId], areas: {panelId: px²}, order: [panelId]}`. `recent` has the latest change first. `order` is the order of the layout tree. Only panels in the main window are in it.
- `from` is the panel a link was in, or `""`. `there` is the panel already showing this exact page, or `""`.
- `why` is `"here"`, `"link"`, `"home"`, `"kind"` or `"largest"`.
- `shapes` ids are `one`, `columns-2`, `columns-3`, `columns-4`, `wide-stack` and `grid`. `tree(ids)` returns Quilt's saved form, `{row: [{tabs: [id], current: id, size}]}`. In `wide-stack` the wide panel has `.62`. `grid` is two rows of two, so panels that were side by side stay that way.

- [x] **Write the loader.** QML's `.pragma` and `.import` lines are not JavaScript, so a test has to supply the imports itself.

```python
"""tests/js_library.py: a GUI script and the ones it imports, in a bare engine."""
import re
from PySide6.QtQml import QJSEngine
from conftest import GUI

def load(*names):
    """Load scripts from gui/components/docking in order. Returns call("Panels.kind", ...)."""
    engine = QJSEngine()
    for name in names:
        source = (GUI / "components/docking" / f"{name}.js").read_text(encoding="utf-8")
        source = re.sub(r"^\.(pragma|import).*$", "", source, flags=re.M)
        public = re.findall(r"^(?:function|const)\s+(\w+)", source, flags=re.M)
        made = engine.evaluate(f"var {name} = (() => {{ {source}\nreturn {{ {', '.join(public)} }} }})()")
        assert not made.isError(), made.toString()

    def call(path, *args):
        fn = engine.evaluate(path)
        out = fn.call([engine.toScriptValue(arg) for arg in args]) if fn.isCallable() else fn
        assert not out.isError(), out.toString()
        return out.toVariant()
    call.engine = engine
    return call
```

Declare one name per `const` in `Panels.js` and `Layouts.js`, or the loader misses the second.

- [x] **Write the failing tests** in `tests/test_panel_rules.py`.

```python
def state(shows, homes=None, recent=None, areas=None):
    order = list(shows)
    return dict(shows=shows, homes=homes or {}, recent=recent or order,
                areas=areas or {one: 100 for one in order}, order=order)

THREE = {"panel-1": "songs", "panel-2": "queue", "panel-3": "details"}

@pytest.mark.parametrize("page, more, origin, there, expected", [
    ("queue",   {}, "", "panel-2", ("panel-2", "here")),
    ("lyrics",  {"homes": {"lyrics": "panel-3"}}, "", "", ("panel-3", "home")),
    ("artists", {}, "", "", ("panel-1", "kind")),
    ("lyrics",  {"recent": ["panel-2", "panel-3", "panel-1"]}, "", "", ("panel-2", "kind")),
    ("album",   {}, "panel-1", "", ("panel-1", "link")),
    ("album",   {}, "panel-2", "", ("panel-1", "kind")),        # a link in Queue leaves Queue alone
    ("lyrics",  {"homes": {"lyrics": "panel-9"}}, "", "", ("panel-2", "kind")),   # that panel has closed
])
def test_where_a_page_opens(rules, page, more, origin, there, expected):
    found = rules("Panels.target", state(THREE, **more), page, origin, there)
    assert (found["panel"], found["why"]) == expected

def test_with_nothing_like_it_the_largest_panel_is_used(rules):
    shown = {"panel-1": "queue", "panel-2": "lyrics"}
    found = rules("Panels.target", state(shown, areas={"panel-1": 50, "panel-2": 90}), "albums", "", "")
    assert (found["panel"], found["why"]) == ("panel-2", "largest")

def test_putting_a_page_somewhere_makes_the_panel_forget_the_other_kind(rules):
    homes = {"songs": "panel-1", "details": "panel-2"}
    assert rules("Panels.put", homes, "queue", "panel-1") == {"details": "panel-2", "queue": "panel-1"}
    assert rules("Panels.put", homes, "lyrics", "panel-2") == {**homes, "lyrics": "panel-2"}
    assert rules("Panels.put", homes, "album", "panel-1") == homes
    assert homes == {"songs": "panel-1", "details": "panel-2"}

@pytest.mark.parametrize("shown, page", [
    (["home"], "queue"), (["queue"], "songs"), (["home", "queue"], "lyrics"),
    (["browse-1"], "queue"), (["queue", "lyrics", "artwork", "details"], "songs"),
])
def test_what_fills_a_new_panel(rules, shown, page):
    assert rules("Panels.filler", shown) == page

def test_there_is_always_a_page_for_a_panel(rules):
    shown = []
    for _ in range(rules("Panels.limit")):
        shown.append(rules("Panels.filler", shown))
    assert len(set(shown)) == 10 and all(shown)
```

Also `test_swapping_keeps_sizes_and_stack_ids`, on a row whose second child is a column, and `test_every_layout_uses_each_panel_once`, checking for each shape that the ids in the tree equal the ids passed and that the sizes in each split add up to 1.

- [x] **Run them.** `python -m pytest -q tests/test_panel_rules.py` fails because `Panels.js` does not exist.
- [x] **Write `Panels.js`** and run them again until they pass.

---

## 2. Saved layouts

**Files:** create `gui/components/docking/Layouts.js`, `tests/test_layouts.py` and `tests/fixtures/panels-v2.json`. The app does not use the new file yet.

**Consumes:** `Panels.put`, `Panels.filler`, `Panels.remembered`, and the page facts in `Workspace.js`.

**The saved form.** Version 3 keeps `preset`, `routes`, `rail`, `collapsed` and Quilt's `layout`. What changes:

```js
{ version: 3,
  layout: {version: 1, main: /* leaves are panel ids, one each */, windows: [], closed: []},
  shows:  {"panel-1": "queue", "panel-2": "home"},     // every panel, in any window
  homes:  {"queue": "panel-1", "lyrics": "panel-2"},
  recent: ["panel-2", "panel-1"],
  copies: [{id: "browse-1", kind, entity, scroll, selected}] }   // was `panels`. `mainView` is gone
```

**Produces**, in `Layouts.js`:

```js
function valid(state)              // the whole v3 state, or false
function migrate(state, legacy)    // v1, v2 or v3 in, v3 out, or null. `legacy` as today
function stage(workspace, now)     // the session state that opens a workspace
function seat(state, live)         // reuses extra record pages that are already open
function define(state)             // what a named workspace keeps
function upgraded(item)            // a named workspace from v1 or v2 as v3, or null
function matches(state, workspace) // whether nothing was rearranged since
function unmoved(a, b)             // whether two states have the same panels and sizes
const builtIn                      // Default, Listening, Library Management
```

Move the version 1 and 2 readers here from `Workspace.js` as they are. `valid` requires that `shows` names exactly the panels in the layout, that no page appears twice, that each leaf has one panel, that there are 1 to 10 panels in the main window, and that windows hold only Lyrics or Artwork.

**Converting version 2.** Number the groups in tree order, the main window first.

| Version 2 | Version 3 |
| --- | --- |
| The page in front of a group | The page its panel shows |
| Every page in the group that is in `Panels.remembered`, hidden or not | Put in that panel, both kinds |
| A hidden record or editor | Dropped |
| `start` in front | The next page in the group, else `Panels.filler` |
| `mainView` | Its panel is first in `recent`, so library pages keep opening where they did |

**Repairing.** `migrate` also fixes a v3 state that `valid` would refuse only because of `shows`: a page named twice keeps its first panel, and any panel left without a known page gets `Panels.filler`. A damaged tree is refused whole.

**What counts as rearranging.** `matches` compares the tree, sizes, windows, sidebar and `homes`, with panels numbered by position. It ignores `shows` and `recent`. So browsing does not mark a workspace as changed, and putting a page somewhere does.

**Built in:** Default is Home. Listening is Artwork (`.6`) above Queue (`.4`), taking `.4` of the width, beside Lyrics, with the sidebar collapsed. Library Management is Songs (`.68`) beside Details (`.32`), with Queue also put in the second panel. Every page shown is put in its panel.

- [x] **Write the fixture**, holding two real layouts as `narrow` and `three`:

```json
{"narrow": {"version": 2, "preset": "library", "mainView": "home", "routes": {}, "rail": 200, "collapsed": false,
  "layout": {"version": 1, "windows": [], "closed": [], "main": {"row": [
    {"tabs": ["queue"], "current": "queue", "size": 0.6393},
    {"tabs": ["home", "lyrics"], "current": "home", "size": 0.3607}]}}},
 "three": {"version": 2, "preset": "listening", "mainView": "songs", "routes": {}, "rail": 200, "collapsed": true,
  "layout": {"version": 1, "windows": [], "closed": [], "main": {"row": [
    {"tabs": ["songs"], "current": "songs", "size": 0.4728},
    {"tabs": ["queue"], "current": "queue", "size": 0.3028},
    {"tabs": ["details", "lyrics"], "current": "details", "size": 0.2244}]}}}}
```

`closed` is empty here for brevity. The loader in the test fills it with every other page, because the version 2 reader requires that.

- [x] **Write the failing tests** in `tests/test_layouts.py`.

```python
def test_tabs_become_what_a_panel_remembers(layouts, old):
    new = layouts("Layouts.migrate", old("three"), "")
    assert new["shows"] == {"panel-1": "songs", "panel-2": "queue", "panel-3": "details"}
    assert new["homes"] == {"songs": "panel-1", "queue": "panel-2", "details": "panel-3", "lyrics": "panel-3"}
    assert new["recent"][0] == "panel-1"
    assert [leaf["size"] for leaf in new["layout"]["main"]["row"]] == [0.4728, 0.3028, 0.2244]
    assert "mainView" not in new and layouts("Layouts.valid", new)

def test_the_old_main_panel_is_only_a_starting_point(layouts, old):
    new = layouts("Layouts.migrate", old("narrow"), "")
    assert new["shows"] == {"panel-1": "queue", "panel-2": "home"}
    assert new["recent"] == ["panel-2", "panel-1"]

@pytest.mark.parametrize("shows, repaired", [
    ({"panel-1": "queue", "panel-2": "queue"}, {"panel-1": "queue", "panel-2": "songs"}),
    ({"panel-1": "queue"}, {"panel-1": "queue", "panel-2": "songs"}),
    ({"panel-1": "home", "panel-2": "podcasts"}, {"panel-1": "home", "panel-2": "queue"}),
])
def test_a_panel_without_a_page_gets_one(layouts, two, shows, repaired):
    assert layouts("Layouts.migrate", {**two, "shows": shows}, "")["shows"] == repaired

def test_browsing_is_not_rearranging_but_putting_is(layouts, two):
    saved = {**layouts("Layouts.define", two), "id": "own-1", "name": "Mine"}
    browsed = {**two, "shows": {**two["shows"], "panel-2": "albums"}}
    assert layouts("Layouts.matches", browsed, saved)
    assert not layouts("Layouts.matches", {**two, "homes": {**two["homes"], "lyrics": "panel-2"}}, saved)
```

Also `test_v1_still_opens` over `tests/fixtures/quilt-v1.json`, `test_the_start_page_is_replaced`, `test_a_hidden_record_is_dropped`, `test_a_damaged_tree_is_refused` (a split with one child, sizes that do not add up, two panels in one leaf, 11 panels) and `test_the_built_in_ones_are_valid`.

- [x] **Run them** with `python -m pytest -q tests/test_layouts.py`, watch them fail, write `Layouts.js`, and run them until they pass.

---

## 3. Panels become places

The largest phase. It cannot be split, because Quilt's panel ids change meaning all at once.

**Files:** create `gui/components/docking/PagePanel.qml` and `tests/test_panels.py`. Rename `BrowsePanel.qml` to `BrowsePage.qml`. Modify `DockShell.qml`, `PanelChrome.qml`, `WorkspaceStore.qml`, `LiveRoutes.qml`, `RouteScope.qml`, `PageCatalog.qml`, `NavRail.qml`, `WorkspaceActions.qml`, `gui/App/BrowsePanels.qml`, `gui/views/library/LibraryView.qml` and `gui/main.qml`. Delete `StartView.qml`.

**Produces**

```qml
// PagePanel.qml: Q.DockPanel. Made and destroyed by DockShell, one per place.
required property var shell
readonly property string page           // shell.shows[panelId]
readonly property NavigationHistory history
readonly property Item body
minimumWidth: 220; minimumHeight: 220; tabbable: false

// DockShell.qml
property var shows: ({}); property var homes: ({}); property var recent: []   // reassigned, never edited in place
readonly property var order            // panel ids of the main window, in tree order
property string inUse                  // now a panel id
function panelOf(page)                 // the panel id showing it, or ""
function hostOf(page)                  // the Item to draw it in: that panel's body, or a hidden item
function target(page, from, there)     // Panels.target with what is on screen
function show(id, page)                // changes one panel's page. Never changes the layout
function put(id, page)                 // Panels.put
function dismiss(id, byKey)            // refuses the last panel in the main window
function reveal(id, byKey)             // focus it. As today

// LiveRoutes.qml
function navigate(route, how)          // how: {locate, then}. Picks the panel by the rule
function putIn(id, route)              // the same, into a panel someone chose
function step(by, id)                  // Back or Forward in a panel, `inUse` by default
function visit(index, id)
function fallback(id)                  // the route for a panel whose page is gone. Never null
```

**How it fits together**

1. `show()` reassigns `shows` and moves that panel to the front of `recent`. Pages follow by binding: `RouteScope.host(key)` returns `workspace.hostOf(key)`, and `shows(key)` is whether that item is visible. I checked in the running app that a page moved to a hidden item and then into another panel keeps its scroll position and selection.
2. `LibraryView.qml` draws Artists and Albums through `workspace.panel(...)`. Use `workspace.hostOf(...)`.
3. Artwork becomes a page in `PageCatalog.qml`, with the same lazy loading it has now, and `Workspace.viewOf("artwork")` returns its route.
4. Pages say where a link came from by page key, through `content.from("queue", …)`. Keep that, and turn the key into a panel with `panelOf()`.
5. Keep `destinationIn`, `claim` and `detach` in `LiveRoutes.qml`. They decide whether a record uses the shared page or an extra one, and that still holds. `detach` ends in `dock.show(id, copy)` instead of `dock.swap()`.
6. `step`, `leave` and `fallback` skip pages that are on screen elsewhere or deleted. `fallback` tries the panel's history, then the record's collection, then `Panels.filler`.
7. When the record a panel shows stops existing, call `show` with `fallback(id)`. This replaces the *no longer in your library* message in `BrowsePage.qml`.
8. Sessions use `Layouts.js`. Keep the version 2 text under `window.workspace.v2`, `window.workspace.unsaved.v2` and `workspaces.v2`, the way `.v1` works in `readSession()` and `WorkspaceStore.load()`. The named list's own version becomes 3.
9. A panel in its own window is never a target unless it already shows the page. The last panel in the main window cannot be moved to one. Starting without `--quilt-windows` docks such panels at the right edge.
10. Three things need a stopgap until later phases. In `NavRail.qml`, every kind of click calls `navigate`, and an entry is lit when its page is on screen. The title bar's arrows act on the panel in use. *Add panel*, *Undo layout change*, *Open in new panel* and dragging are hidden or off.

**Remove:** `mainViewId`, `mainStackId`, `browsing`, `group`, `swap`, `reorder`, `leaves`, `extract`, `placeByMain`, `toward`, `spotsFor`, `request`, `pending` and everything that asks which panel, `markerLeft`, `settleMain`, `retreat`, `bring`, `resume`, `giveWay`, `railAction`'s `move`, and from `Workspace.js` `anchor`, `substitute`, `carryOn`, `browsing`, `aside` and the version readers that moved. Keep `editing`, which `RouteScope.qml` uses.

- [x] **Change the shared test helpers first.** In `tests/test_quilt_music_panels.py`, `Shell.panel(page)` finds the panel through `dock.panelOf(page)`, and `Shell.lay()` builds version 3. In `tests/test_quilt_navigation.py`, `Live.tree` maps panel ids to pages, so `live.tree == ["albums", "queue"]` still reads the same. Object names stay keyed by page: `heading-queue`, `close-queue`.
- [x] **Write the failing tests** in `tests/test_panels.py`. `live.open(name)` applies a layout from the phase 2 fixture. `live.ids` is the panel ids in tree order, and `live.place(id)` is a panel's rectangle. `live.link(page, command, id)` follows a link by evaluating `from(page, () => command(id))` on the content area.

```python
RAIL = ["Home", "Statistics", "Queue", "Search", "Lyrics", "Details", "Songs", "Albums",
        "Artists", "Playlists", "Import", "Settings"]

@pytest.mark.parametrize("name", ["narrow", "three"])
def test_a_click_never_changes_the_panels(live, name):
    live.open(name)
    before = live.ids, [live.place(one) for one in live.ids]
    for page in RAIL:
        for how in (Qt.NoModifier, Qt.ControlModifier):
            live.click("nav_" + page, how)
            assert (live.ids, [live.place(one) for one in live.ids]) == before
            assert len(set(live.tree)) == len(live.tree)

def test_pages_that_share_a_panel_take_turns(live):
    live.open("three")
    live.click("nav_Lyrics");  assert live.tree == ["songs", "queue", "lyrics"]
    live.click("nav_Details"); assert live.tree == ["songs", "queue", "details"]

def test_a_link_opens_in_its_own_library_panel_but_never_over_the_queue(live):
    live.open("three")
    live.link("songs", "openAlbum", 1); assert live.tree == ["album", "queue", "details"]
    live.link("queue", "editTrack", 1);  assert live.tree == ["trackEditor", "queue", "details"]

def test_every_panel_can_close_but_the_last(live):
    live.open("three")
    live.click("close-songs"); live.click("close-queue")
    assert live.tree == ["details"] and not live.there("close-details")

def test_back_belongs_to_the_panel(live):
    live.open("three")
    live.click("nav_Lyrics"); live.click("nav_Albums")
    live.click("back-lyrics"); assert live.tree == ["albums", "queue", "details"]
    live.click("back-albums"); assert live.tree == ["songs", "queue", "details"]
```

And one test for each of these:

| Test | Checks |
| --- | --- |
| `test_a_deleted_record_gives_way` | For the shared page and an extra one: Songs, then album 1, delete it, and the panel shows Songs. With no history it shows Albums. `browseMissing` never appears |
| `test_keeping_edits_changes_nothing` | A dirty track editor, click Songs, *Keep editing*: `shows`, `homes`, `recent` and the history are equal to before |
| `test_typing_a_search_keeps_staged_edits` | One panel with a dirty track editor. Type `a`: Search is shown and nothing was asked. Back: the editor has the same text and is still dirty |
| `test_clicking_twice_is_one_step` | Two quick clicks on Albums leave one new history entry |
| `test_a_page_keeps_its_place_when_it_is_away` | Scroll and select in Albums, click Artists, then Albums: same scroll and selection |
| `test_old_layouts_open_and_the_originals_are_kept` | Start with each fixture layout as the session. `shows` is as in phase 2, and `window.workspace.v2` holds the original text |
| `test_a_restart_brings_everything_back` | `shows`, `homes`, `recent` and sizes survive a restart |
| `test_a_panel_in_its_own_window_is_left_alone` | With `quiltWindows`, Lyrics detached: clicking Lyrics raises it, and Queue opens in the main window |

- [x] **Run** `python scripts/test-gui tests/test_panels.py` and see them fail. Implement until they pass.
- [x] **Go through the old tests**, file by file. Rewrite each one that checks something still true. Delete the ones about the main panel, tabs or the *which panel* question. Tests that need dragging, adding or undo are marked `skip("phase 4")`, and phase 4 has to remove every one. The files are `test_quilt_navigation.py` (76 tests), `test_quilt_workspaces.py` (29), `test_quilt_music_panels.py` (23), `test_quilt_browse_panels.py` (23), `test_quilt_windows.py` (9), `test_quilt_shell.py` (9), `test_stats_qml.py` (17) and `test_tab_navigation.py`.

**Done when**
- [x] Both commands above pass, and `grep -rnE "mainView|mainStack|browsingTab" gui` finds only the version 2 reader in `Layouts.js`.
- [x] Every skipped test names phase 4.

---

## 4. Arranging

**Files:** modify `DockShell.qml`, `LiveRoutes.qml`, `gui/components/shell/PlaceDrag.qml` and `gui/App/BrowsePanels.qml`. Extend `tests/test_panels.py`.

**Produces**, in `DockShell.qml`:

```qml
// what: {panel: id} to move one, or {route} for a page from the sidebar.
// spot: {kind: "middle" | "side" | "edge", panel, side}. `panel` is absent for "edge".
function trial(what, spot)      // {tree, rect, fits, label}, or null when it changes nothing
function place(what, spot)      // does it. False when it does not fit or nothing changes
function swap(a, b)
function neighbor(id, side)     // the panel on that side, or ""
function add(route)             // at the right edge, else the bottom. The new id, or "" without room
function roomToAdd()            // whether add would work
function shape(id)              // one of Panels.shapes
function fits(shapeId)
function undo()
```

**How it fits together**

1. **What you see is what you get.** `trial()` works on a copy of `root` that keeps Quilt's stack ids. `place()` commits that same copy with `mutate(() => found.tree, false)`. I checked in the running app that exchanging panels this way keeps the scroll position, selection and keyboard focus.
2. `middle` calls `Panels.swap`, or `putIn` for a page that is not on screen. `side` uses `LayoutTree.applyDrop` with half the space.
3. `edge` gives the new panel `1 / (n + 1)`, where `n` is how many children the root has in that direction, or 1. Shrink the others in proportion. Quilt's own rule takes the space from the largest child, so two equal columns would become 17, 50 and 33.
4. Zones: the outer 12 px of the window is an edge when there are two or more panels. The outer quarter of a panel is a side. The rest is the middle. A side without room never falls back to the middle, because that would replace a page by surprise.
5. Labels: *Swap with Queue*, *Show Lyrics here*, *Left of Queue*, *Right of Queue*, *Above Queue*, *Below Queue*, *Full height*, *Full width*, *No room*.
6. A new panel is registered with Quilt before the tree that names it is committed, and removed again if that fails.
7. `shape()` keeps panels in tree order, closes extras from the end, fills new ones with `Panels.filler`, and puts each *new* page in its panel. Panels that stay remember what they did.
8. **Undo.** Each entry is the whole state before the change, plus the history of any panel it closed. Up to 20 entries, as now. `Layouts.unmoved` decides whether there is one, so browsing and `putIn` never add any. On undo a panel that is still open keeps its page. One that comes back shows its saved page, else the latest page in its history that is not on screen, else `Panels.filler`. `homes` goes back whole.
9. *Open in new panel* in the artist, album and playlist menus calls `add`. Without room it says *There is no room for another panel. Close one or make the window wider.*

- [x] **Write the failing tests**, using real mouse input through `Live.drag()`. `live.columns(*pages)` shows those pages in equal columns. `live.middle(page)`, `live.side(page, side)` and `live.edge(side)` are points to drop on.

```python
def test_swapping_two_panels_leaves_two_panels(live):
    live.columns("queue", "albums")
    places = [live.place(one) for one in live.ids]
    live.drag("heading-albums", live.middle("queue"))
    assert live.tree == ["albums", "queue"]
    assert [live.place(one) for one in live.ids] == places

def test_moving_beside_another_panel_adds_nothing(live):
    live.columns("queue", "albums")
    live.drag("heading-albums", live.side("queue", "left"))
    assert live.tree == ["albums", "queue"]

@pytest.mark.parametrize("shape, start, pages", [
    ("columns-4", ["home"], ["home", "queue", "lyrics", "artwork"]),
    ("columns-2", ["queue"], ["queue", "songs"]),
    ("one", ["songs", "queue", "details"], ["songs"]),
    ("grid", ["songs", "queue"], [["songs", "queue"], ["lyrics", "artwork"]]),
])
def test_a_layout_is_never_missing_a_page(live, shape, start, pages):
    live.columns(*start)
    assert live.dock.shape(shape)
    assert live.tree == pages

def test_three_equal_columns_from_two(live):
    live.columns("songs", "queue")
    live.drag("nav_Lyrics", live.edge("right"))
    assert live.tree == ["songs", "queue", "lyrics"]
    widths = [live.place(one)[2] for one in live.ids]
    assert max(widths) - min(widths) <= 2

@pytest.mark.parametrize("seed", range(4))
def test_no_panel_is_ever_empty(live, seed):
    """300 random clicks, drags, menus, layouts, closes, undos and deletions."""
    # After each: 1 to 10 panels, `shows` names exactly those in the layout, no page twice,
    # every page's item is visible in its panel, and the panels cover the canvas.
```

And one test for each of these:

| Test | Checks |
| --- | --- |
| `test_a_drop_does_what_the_outline_said` | For all four sides, four edges and the middle: the outline's rectangle equals the panel's within 1 px |
| `test_nothing_happens_without_a_target` | Own panel, outside the window, Escape, and a side without room. State equal to before, and the label *No room* for the last |
| `test_a_page_goes_back_to_where_it_was_put` | Drag Lyrics from the sidebar to the middle of Details, click Details, click Lyrics: same panel each time |
| `test_undo_moves_panels_and_not_pages` | Swap, browse to Artists, undo: places are back and Artists is still shown |
| `test_undo_brings_back_a_closed_panel` | With its page and its history. If that page is open by then, with the one before it |
| `test_a_layout_that_is_too_wide_still_opens` | Four columns saved, then opened in a window 940 px wide: four visible panels of equal width, all inside the canvas |
| `test_adding_without_room_says_so` | In a 1,128 by 600 px window with four columns, the first new panel goes along the bottom. The second is refused with the message above, and nothing changes |

The random test should take well under a minute per seed. `scripts/test-gui` runs files side by side, so if `test_panels.py` gets slow, move it to a file of its own.

- [x] **Implement**, then remove every `skip("phase 4")`.

**Done when**
- [x] Both commands pass with nothing skipped for this plan.
- [x] The two cases in *Why* give two panels.

---

## 5. Headings, sidebar and title bar

**Files:** modify `PanelChrome.qml`, `NavRail.qml`, `NavigationTools.qml`, `WorkspaceActions.qml`, `gui/main.qml` and `gui/Nocturne/Icons.js`. Tests in `tests/test_panels.py`, `tests/test_title_bar.py` and `tests/test_sidebar.py`.

**The heading**

```text
Albums ▾                              ‹  ›  ×
```

> Changed since: the title no longer opens a list of pages, and `putIn` is gone with it. Drag a page onto the panel instead. Enter on a heading opens its menu.

- **Click the title, or press Enter on it,** to choose what the panel shows. Two sections, *Now playing* and *Library*, list the sidebar's pages with a check on the current one. Choosing one calls `putIn`. A page on screen elsewhere swaps the two panels, and its row says *Swap*.
- **Right-click, the Menu key or Shift+F10** opens the arrange menu: *Move left*, *Move right*, *Move up*, *Move down*, *Open to the right*, *Open below*, *Close panel*. The moves call `swap` with `neighbor()` and appear only where there is one. The two *Open* rows are submenus listing the pages not on screen, so a new panel always has one. In a separate window the menu has only *Return to the main window*.
- The arrows show when the panel has somewhere to go in either direction, and the other is dimmed. Right-clicking Back lists the panel's history.
- *Open in new window* stays for Lyrics and Artwork behind `--quilt-windows`, and is hidden for the last panel in the main window.

**The sidebar**

- Three sections: *Library* (Home, Search, Songs, Albums, Artists, Playlists, Statistics), *Now playing* (Queue, Lyrics, Details, Artwork) and *Tools* (Import), with Settings at the bottom. Artwork is new here.
- Every page on screen is highlighted the same way. The separate dot goes. A record highlights its collection.
- Resting on a page for 150 ms, or reaching it with Tab, outlines the panel it would open in, labeled *Lyrics opens here* or *Lyrics is here*. Not with a single panel.
- The menu on a page or pin has *Open in new panel*, dimmed without room or when the page is on screen. *Open beside* and *Open in new tab* go.
- With several panels, scrolling over the sidebar no longer changes pages. With one it works as now.

**The title bar**

- Remove the Back, Forward and history buttons and move the search box into their place.
- The workspace menu starts with the six layouts, each with a small icon (`layout-one` to `layout-grid` in `Icons.js`), dimmed with *No room* when `fits()` says so. Then the workspaces and their commands as now. *Add panel* lists every sidebar page not on screen.

- [x] **Write the failing tests:**

| Test | Checks |
| --- | --- |
| `test_the_title_chooses_the_page` | Queue, Songs. Choose Lyrics in Queue's heading: `["lyrics", "songs"]`. Choose Songs there: `["songs", "lyrics"]` |
| `test_the_arrange_menu_only_offers_what_works` | Three columns, the middle panel: Move left and Move right, no up or down. One panel: no moves and no Close |
| `test_a_new_panel_from_the_menu_has_the_chosen_page` | *Open below*, Artwork: a new panel below, showing Artwork |
| `test_everything_can_be_done_from_the_keyboard` | Choose a page, move, open beside and close without the mouse. Focus ends in the panel that changed |
| `test_resting_on_a_page_shows_where_it_opens` | For every page, the outlined panel is the one it opens in when clicked |
| `test_the_sidebar_marks_every_page_on_screen` | Three panels, three highlighted entries, the same style |
| `test_mouse_back_uses_the_panel_under_the_pointer` | With another panel in use |
| `test_the_words_main_and_tab_are_gone` | No visible text, tooltip or accessible name in the shell contains the word *main*, *tab*, *group* or *stack*, apart from *Return to the main window* |

- [x] **Implement**, then update `test_title_bar.py` and `test_sidebar.py` for the controls that moved.

---

## 6. Narrow pages

**Files:** the pages below, and create `tests/test_narrow_pages.py`.

I drew every page but Statistics and a plugin's source page in a 232 px column. Songs, Albums, Artists, Queue, Lyrics, Details and Search already work. Home does too, though a shelf's title is cut to an ellipsis beside its buttons. These do not:

| Page | Problem | Fix |
| --- | --- | --- |
| Playlists | The options button is cut off | *New playlist* shows only its icon below 280 px |
| Listening history | The toolbar runs past both edges | Buttons wrap to a second line |
| Artist and Album | Play and Shuffle are cut off beside the picture | Below 360 px, picture on top and buttons underneath |
| Import | *Import files* and the empty message run past the left edge | Wrap both |
| Backing tracks | Text and buttons overlap | Stack them, and wrap the text |
| Edit track, artist and album | Labels take half the width, and chips and buttons are cut off | Below 420 px, labels go above their fields |
| Settings | The last color swatches are cut off | Swatches wrap |
| Artwork | Two buttons touch both edges | Icons only below 260 px |
| Every list of tracks | Long titles run off the edge at 220 px | Below 300 px, the numbers beside artwork and the room for the menu button go, and the title takes what is left |
| Search | *Filter* is cut off, and top matches are too narrow to read | Buttons wrap, and one column of matches |
| Lyrics editor | The first button is cut off, and the words have no room | Below 260 px only the rows show, on two lines each |
| Home and Statistics | A shelf loses its title, and *Play something unplayed* leaves its card | The title goes above its buttons, and the button says less |

The last four were found by the test and its pictures.

- [x] **Write the failing test.** `test_every_control_can_be_reached(page, width)` runs over every page at 220 and 320 px. Each visible button and text field must lie inside its panel, unless it is inside something that scrolls sideways. Give the records in it two long artist names, so chips are tested.
- [x] **Run it.** The pages in the table fail. Add Statistics and Source to the table if they do too.
- [x] **Fix one page at a time**, following how `HomeView.qml` and `StatisticsView.qml` change with width. Wide layouts must not move: compare `tests/nocturne_capture.py` frames from before and after.

---

## 7. Documentation

- [x] Rewrite [the workspace guide](../quilt/shell/README.md) around *Where a page opens* and *Arranging* above. Include how to go back to an older Kroma using the `.v2` keys. An older version starts on Home when it finds version 3.
- [x] Add `docs/architecture/decisions/0019-panels-are-places.md`: why there is no main panel, why a page is not a panel, and what would reverse it. Add it to the list in that folder's `README.md`.
- [x] Mark `docs/quilt/main-area-plan.md` and `docs/quilt/live-workspaces.md` as replaced, with a link to the new record.
- [x] Update `gui/README.md`, `docs/quilt/README.md`, `docs/quilt/05-layouts-and-windows.md` and `docs/quilt/implementation-notes.md` where they mention the main area or tabs.
- [x] Remove the `main-tab` icon and any function nothing calls.
- [x] Run `python scripts/check-docs`. It reported 121 problems before this work, and must not report more.

**Done when** someone who has not read this can make four columns, keep Lyrics on the right, and say where Artists will open before clicking it.

## Choices I made that you may want to change

1. **Ctrl+click and middle-click no longer add a panel.** You said clicks never should, so I took that to include them. Adding is a drag or a menu command.
2. **The title bar's Back, Forward and history buttons go away.** Each panel has its own.
3. **Grow, Shrink and Half size leave the menu.** Sizes change by dragging a divider or choosing a layout.
4. **The order of the list that fills new panels.** Queue, Lyrics and Artwork come first because most layouts already have a library page.

## What changed while building

| Phase | Plan | Built |
| --- | --- | --- |
| 2 | A version 2 layout is converted or refused | One with more than ten groups keeps the first ten |
| 3 | Old tests are skipped until phase 4 | They were rewritten once, after phase 5, since they use menus and drags from both |
| 4 | Moving beside another panel takes half its space | In the same row or column it only changes the order, and every size stays |
| 4 | At most ten panels | Panels in windows of their own count too, so closing one cannot bring back an eleventh |
| 4 | | A page in a window of its own does not swap into the main one. Dropping it on a side or edge brings it back |
| 5 | Two sections in the page menus | Three, the same as in the sidebar |
| 5 | *One wide with two stacked* | *One wide, two small* |
| 6 | The pages in the table | Also lists of tracks, Search, the lyrics editor, Home and Statistics |
| 6 | Banners change at a fixed width | They change when their buttons do not fit. *Export* leaves first and is still in the menu |
| 6 | | Margins change at 420 px on every page, where the panel's heading does. Home and Statistics changed at 480 |
