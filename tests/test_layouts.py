"""Saved layouts: checking them, bringing older ones along, and comparing two."""
import copy
import json
from pathlib import Path

import pytest

from js_library import load

FIXTURES = Path(__file__).parent / "fixtures"
V1 = json.loads((FIXTURES / "quilt-v1.json").read_text(encoding="utf-8"))
V2 = json.loads((FIXTURES / "panels-v2.json").read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def layouts():
    return load("Panels", "Workspace", "Layouts")


def leaf(*tabs, size=None):
    made = {"tabs": list(tabs), "current": tabs[0]}
    return made if size is None else {**made, "size": size}


def within(node):
    """Every id in a saved tree, in order."""
    if not node:
        return []
    return node["tabs"] if "tabs" in node else [
        found for child in node.get("row") or node["column"] for found in within(child)]


@pytest.fixture
def old(layouts):
    """old(name): a version 2 session, with the pages it does not show closed."""
    def make(name, **changes):
        state = {**copy.deepcopy(V2[name]), **copy.deepcopy(changes)}
        layout = state["layout"]
        shown = within(layout["main"]) + [one for win in layout["windows"] for one in within(win["layout"])]
        layout["closed"] = [one for one in layouts("Workspace.routes") if one not in shown]
        return state
    return make


def tree(*columns, **changes):
    """A version 2 layout to put in one."""
    return {"version": 1, "windows": [], "closed": [], "main": {"row": list(columns)}, **changes}


@pytest.fixture
def two():
    return {"version": 3, "preset": "default", "routes": {}, "rail": 240, "collapsed": False, "copies": [],
            "layout": {"version": 1, "windows": [], "closed": [],
                       "main": {"row": [leaf("panel-1", size=.6), leaf("panel-2", size=.4)]}},
            "shows": {"panel-1": "queue", "panel-2": "home"},
            "homes": {"queue": "panel-1", "home": "panel-2"}, "recent": ["panel-2", "panel-1"]}


# ------------------------------------------------------------------ older layouts

def test_tabs_become_what_a_panel_remembers(layouts, old):
    new = layouts("Layouts.migrate", old("three"), "")
    assert new["shows"] == {"panel-1": "songs", "panel-2": "queue", "panel-3": "details"}
    assert new["homes"] == {"songs": "panel-1", "queue": "panel-2", "details": "panel-3", "lyrics": "panel-3"}
    assert new["recent"][0] == "panel-1"
    assert [one["size"] for one in new["layout"]["main"]["row"]] == [0.4728, 0.3028, 0.2244]
    assert "mainView" not in new and layouts("Layouts.valid", new)


def test_the_old_main_panel_is_only_a_starting_point(layouts, old):
    new = layouts("Layouts.migrate", old("narrow"), "")
    assert new["shows"] == {"panel-1": "queue", "panel-2": "home"}
    assert new["recent"] == ["panel-2", "panel-1"]


def test_the_page_in_front_is_the_one_shown(layouts, old):
    behind = leaf("songs", "albums", size=.5)
    behind["current"] = "albums"
    new = layouts("Layouts.migrate", old("narrow", layout=tree(behind, leaf("home", size=.5))), "")
    assert new["shows"] == {"panel-1": "albums", "panel-2": "home"}
    assert new["homes"] == {"songs": "panel-1", "albums": "panel-1", "home": "panel-2"}


def test_the_start_page_is_replaced(layouts, old):
    new = layouts("Layouts.migrate", old("narrow", mainView="start", layout=tree(
        leaf("start", "queue", size=.5), leaf("home", size=.5))), "")
    assert new["shows"] == {"panel-1": "queue", "panel-2": "home"}
    new = layouts("Layouts.migrate", old("narrow", mainView="start", layout=tree(
        leaf("start", size=.5), leaf("queue", size=.5))), "")
    assert new["shows"] == {"panel-1": "songs", "panel-2": "queue"}


def test_a_hidden_record_is_dropped(layouts, old):
    def record(number):
        return {"id": f"browse-{number}", "kind": "album", "entity": number, "scroll": 9, "selected": [1]}

    new = layouts("Layouts.migrate", old(
        "narrow", panels=[record(1), record(2)], routes={"artist": {"view": 9, "entityId": 4}},
        layout=tree(leaf("browse-1", "browse-2", size=.5), leaf("home", "artist", size=.5))), "")
    assert new["shows"] == {"panel-1": "browse-1", "panel-2": "home"}
    assert new["copies"] == [record(1)] and "panels" not in new
    assert new["homes"] == {"home": "panel-2"} and new["routes"] == {}


def test_a_shown_record_is_kept(layouts, old):
    new = layouts("Layouts.migrate", old("narrow", mainView="artist", routes={"artist": {"view": 9, "entityId": 4}},
                                         layout=tree(leaf("artist", size=.5), leaf("home", size=.5))), "")
    assert new["shows"]["panel-1"] == "artist" and new["routes"] == {"artist": {"view": 9, "entityId": 4}}


def test_a_window_of_its_own_keeps_its_panel(layouts, old):
    window = {"x": 20, "y": 10, "width": 460, "height": 400, "layout": leaf("artwork", "lyrics")}
    new = layouts("Layouts.migrate", old("narrow", mainView="home", layout=tree(
        leaf("home", size=.5), leaf("queue", size=.5), windows=[window])), "")
    assert new["shows"] == {"panel-1": "home", "panel-2": "queue", "panel-3": "artwork"}
    assert within(new["layout"]["windows"][0]["layout"]) == ["panel-3"]
    assert new["homes"]["lyrics"] == "panel-3" and new["recent"] == ["panel-1", "panel-2", "panel-3"]


@pytest.mark.parametrize("at, shows", [
    (0, ["songs"]), (1, ["songs", "details"]), (2, ["songs", "lyrics"])])
def test_v1_still_opens(layouts, at, shows):
    """The main panel of then was wherever its own navigation had got to."""
    new = layouts("Layouts.migrate", V1[at], "songs")
    assert layouts("Layouts.valid", new)
    assert list(new["shows"].values()) == shows
    assert new["rail"] == 275 and new["collapsed"] is (at == 2)
    assert V1[at]["version"] == 1


def test_a_layout_from_a_later_version_is_not_guessed_at(layouts, two):
    assert layouts("Layouts.migrate", {**two, "version": 4}, "") is None
    assert layouts("Layouts.migrate", None, "") is None


# ---------------------------------------------------------------- damaged layouts

@pytest.mark.parametrize("shows, repaired", [
    ({"panel-1": "queue", "panel-2": "queue"}, {"panel-1": "queue", "panel-2": "songs"}),
    ({"panel-1": "queue"}, {"panel-1": "queue", "panel-2": "songs"}),
    ({"panel-1": "home", "panel-2": "podcasts"}, {"panel-1": "home", "panel-2": "queue"}),
    ({"panel-1": "browse-3", "panel-2": "home"}, {"panel-1": "queue", "panel-2": "home"}),
    ({"panel-1": "home", "panel-2": "start"}, {"panel-1": "home", "panel-2": "queue"}),
    ({"panel-1": "home", "panel-2": "queue", "panel-7": "songs"}, {"panel-1": "home", "panel-2": "queue"}),
    ("nonsense", {"panel-1": "queue", "panel-2": "songs"}),
])
def test_a_panel_without_a_page_gets_one(layouts, two, shows, repaired):
    broken = {**two, "shows": shows}
    assert not layouts("Layouts.valid", broken)
    new = layouts("Layouts.migrate", broken, "")
    assert new["shows"] == repaired and layouts("Layouts.valid", new)



@pytest.mark.parametrize("shows, routes, repaired, kept", [
    ({"panel-1": "trackEditor", "panel-2": "home"}, {"trackEditor": {"view": 7, "entityId": 2}},
     {"panel-1": "songs", "panel-2": "home"}, {}),
    ({"panel-1": "artistEditor", "panel-2": "home"}, {"artistEditor": {"view": 10, "entityId": 5}},
     {"panel-1": "artist", "panel-2": "home"}, {"artist": {"view": 9, "entityId": 5}}),
    ({"panel-1": "home", "panel-2": "albumEditor"}, {"albumEditor": {"view": 12, "entityId": 4}},
     {"panel-1": "home", "panel-2": "album"}, {"album": {"view": 11, "entityId": 4}}),
    # Nobody knows any more whose editor it was.
    ({"panel-1": "artistEditor", "panel-2": "home"}, {}, {"panel-1": "artists", "panel-2": "home"}, {}),
    # The page it belonged to is on another panel already, whichever of the two is first.
    ({"panel-1": "trackEditor", "panel-2": "songs"}, {}, {"panel-1": "queue", "panel-2": "songs"}, {}),
    ({"panel-1": "artist", "panel-2": "artistEditor"},
     {"artist": {"view": 9, "entityId": 7}, "artistEditor": {"view": 10, "entityId": 5}},
     {"panel-1": "artist", "panel-2": "queue"}, {"artist": {"view": 9, "entityId": 7}}),
])
def test_a_saved_editor_opens_as_the_page_it_belonged_to(layouts, two, shows, routes, repaired, kept):
    saved = {**two, "shows": shows, "homes": {}, "routes": routes}
    assert not layouts("Layouts.valid", saved)
    new = layouts("Layouts.migrate", saved, "")
    assert layouts("Layouts.valid", new) and (new["shows"], new["routes"]) == (repaired, kept)
    # The same in a workspace someone named, whatever version wrote it.
    opened = layouts("Layouts.stage", {**saved, "id": "own-1", "name": "Mine"}, {})
    assert (opened["shows"], opened["routes"]) == (repaired, kept)


def test_an_extra_page_of_the_same_record_is_the_page_it_belonged_to(layouts, two):
    copies = [{"id": "browse-3", "kind": "artist", "entity": 5, "scroll": 0, "selected": []}]
    new = layouts("Layouts.migrate", {**two, "copies": copies, "shows": {"panel-1": "browse-3", "panel-2": "artistEditor"},
                                      "routes": {"artistEditor": {"view": 10, "entityId": 5}}}, "")
    assert new["shows"] == {"panel-1": "browse-3", "panel-2": "queue"}


def test_what_is_only_a_hint_never_costs_the_layout(layouts, two):
    new = layouts("Layouts.migrate", {**two, "recent": ["panel-9", "panel-1", 4], "homes": {
        "queue": "panel-9", "podcasts": "panel-1", "lyrics": "panel-2"}}, "")
    assert new["recent"] == ["panel-1", "panel-2"] and new["homes"] == {"lyrics": "panel-2"}
    for key in ("recent", "homes", "copies", "routes"):
        assert layouts("Layouts.migrate", {**two, key: "nonsense"}, "")["shows"] == two["shows"]


@pytest.mark.parametrize("main", [
    None, "nonsense", {"row": []}, {"row": [leaf("panel-1", size=1)]},
    {"row": [leaf("panel-1", size=.6), leaf("panel-2", size=.6)]},
    {"row": [leaf("panel-1", size=.6), leaf("panel-2")]},
    {"row": [leaf("panel-1", size=.6), leaf("panel-1", size=.4)]},
    {"row": [leaf("panel-1", "panel-3", size=.6), leaf("panel-2", size=.4)]},
    {"row": [leaf("queue", size=.6), leaf("panel-2", size=.4)]},
    {"row": [leaf(f"panel-{number}", size=1 / 11) for number in range(1, 12)]},
])
def test_a_damaged_tree_is_refused(layouts, two, main):
    broken = {**two, "layout": {**two["layout"], "main": main}}
    assert not layouts("Layouts.valid", broken)
    assert layouts("Layouts.migrate", broken, "") is None


def test_ten_panels_is_all_there_can_be_in_every_window(layouts, old, two):
    """Or closing a window would bring back an eleventh."""
    pages = ["home", "songs", "albums", "artists", "playlists", "queue", "details", "search", "settings", "import"]
    window = {"x": 0, "y": 0, "width": 400, "height": 400, "layout": leaf("lyrics")}
    ten = [leaf(page, size=.1) for page in pages]
    new = layouts("Layouts.migrate", old("narrow", layout=tree(*ten, windows=[window])), "")
    assert [new["shows"][f"panel-{number}"] for number in range(1, 11)] == pages[:9] + ["lyrics"]
    assert len(new["shows"]) == 10
    assert sum(one["size"] for one in new["layout"]["main"]["row"]) == pytest.approx(1)
    assert len(layouts("Layouts.migrate", old("narrow", layout=tree(*ten)), "")["shows"]) == 10


@pytest.mark.parametrize("gone, shows, homes", [
    ({"browse-1": "albums"}, {"panel-1": "albums", "panel-2": "home"}, {"home": "panel-2"}),
    ({"browse-1": "home"}, {"panel-1": "queue", "panel-2": "home"}, {"home": "panel-2"}),
    ({}, {"panel-1": "browse-1", "panel-2": "home"}, {"home": "panel-2"}),
])
def test_a_page_whose_record_is_gone_is_replaced(layouts, two, gone, shows, homes):
    copy_ = {"id": "browse-1", "kind": "album", "entity": 7, "scroll": 0, "selected": []}
    state = {**two, "shows": {"panel-1": "browse-1", "panel-2": "home"}, "copies": [copy_], "homes": homes}
    new = layouts("Layouts.refill", state, gone)
    assert new["shows"] == shows and new["homes"] == homes and layouts("Layouts.valid", new)


@pytest.mark.parametrize("change", [
    {"rail": 20}, {"rail": None}, {"collapsed": "no"},
    {"copies": [{"id": "browse-1", "kind": "album", "entity": 4, "scroll": 0, "selected": []}]},
    {"homes": {"queue": "panel-4"}}, {"recent": ["panel-1"]},
])
def test_only_a_whole_state_is_valid(layouts, two, change):
    assert layouts("Layouts.valid", two)
    assert not layouts("Layouts.valid", {**two, **change})


def apart(two, *pages, **changes):
    """`two` with a window for each of these pages."""
    ids = [f"panel-{number + 3}" for number in range(len(pages))]
    windows = [{"id": f"window-{number + 1}", "x": 0, "y": 0, "width": 400, "height": 400, "layout": leaf(one), **changes}
               for number, one in enumerate(ids)]
    return {**two, "layout": {**two["layout"], "windows": windows}, "recent": ["panel-1", "panel-2", *ids],
            "shows": {**two["shows"], **dict(zip(ids, pages))}}


def test_any_page_can_have_a_window(layouts, two):
    for page in ("lyrics", "songs", "settings", "history"):
        state = apart(two, page)
        assert layouts("Layouts.valid", state) and layouts("Layouts.migrate", state, "")["shows"]["panel-3"] == page
    assert not layouts("Layouts.valid", apart(two, "nonsense"))
    assert layouts("Layouts.migrate", apart(two, "nonsense"), "")["shows"]["panel-3"] != "nonsense"
    pages = ["albums", "artists", "playlists", "search", "settings", "import", "statistics", "lyrics", "history"]
    assert layouts("Layouts.valid", apart(two, *pages[:8]))
    assert not layouts("Layouts.valid", apart(two, *pages)), "eleven"


@pytest.mark.parametrize("change", [{"id": "main"}, {"id": 1}, {"id": "window-0"}, {"maximized": "yes"}, {"width": 0}, {"layout": None}])
def test_a_damaged_window_is_refused(layouts, two, change):
    assert layouts("Layouts.valid", apart(two, "songs", maximized=True))
    assert not layouts("Layouts.valid", apart(two, "songs", **change))


def test_two_windows_have_two_names(layouts, two):
    assert not layouts("Layouts.valid", apart(two, "songs", "albums", id="window-1"))
    nameless = apart(two, "songs", "albums")
    for one in nameless["layout"]["windows"]:
        del one["id"]
    assert layouts("Layouts.valid", nameless), "older versions gave them none"


def test_where_a_window_is_changes_nothing(layouts, two):
    here = apart(two, "songs", "albums")
    there = apart(two, "songs", "albums", x=90, y=-20, width=700, height=300, maximized=True)
    saved = {**layouts("Layouts.define", here), "id": "own-1", "name": "Mine"}
    assert all("id" not in one for one in saved["layout"]["windows"])
    assert layouts("Layouts.unmoved", here, there) and layouts("Layouts.matches", there, saved)
    assert not layouts("Layouts.unmoved", here, two) and not layouts("Layouts.matches", two, saved)


def test_windows_that_are_open_are_used_again(layouts, two):
    live = {"shows": two["shows"], "copies": [], "last": 8, "windows": ["window-7"]}
    state = layouts("Layouts.migrate", apart(two, "songs", "home"), "")
    ids = [one.get("id") for one in layouts("Layouts.seat", state, live)["layout"]["windows"]]
    assert ids == ["window-7", None]


# --------------------------------------------------------------------- workspaces

def test_browsing_is_not_rearranging_but_putting_is(layouts, two):
    saved = {**layouts("Layouts.define", two), "id": "own-1", "name": "Mine"}
    browsed = {**two, "shows": {**two["shows"], "panel-2": "albums"}, "recent": ["panel-1", "panel-2"]}
    assert layouts("Layouts.matches", browsed, saved)
    assert not layouts("Layouts.matches", {**two, "homes": {**two["homes"], "lyrics": "panel-2"}}, saved)


def test_other_names_for_the_same_panels_are_not_a_change(layouts, two):
    saved = {**layouts("Layouts.define", two), "id": "own-1", "name": "Mine"}
    names = {"panel-1": "panel-8", "panel-2": "panel-4"}
    other = json.loads(json.dumps(two).replace("panel-1", "panel-8").replace("panel-2", "panel-4"))
    assert list(other["shows"]) == list(names.values())
    assert layouts("Layouts.matches", other, saved)
    assert layouts("Layouts.define", other) == layouts("Layouts.define", two)
    swapped = copy.deepcopy(two)
    swapped["layout"]["main"]["row"] = [leaf("panel-2", size=.6), leaf("panel-1", size=.4)]
    assert not layouts("Layouts.matches", swapped, saved)


def test_resizing_is_rearranging(layouts, two):
    saved = {**layouts("Layouts.define", two), "id": "own-1", "name": "Mine"}
    for size, same in ((.602, True), (.7, False)):
        moved = copy.deepcopy(two)
        moved["layout"]["main"]["row"] = [leaf("panel-1", size=size), leaf("panel-2", size=1 - size)]
        assert layouts("Layouts.matches", moved, saved) is same
    assert not layouts("Layouts.matches", {**two, "rail": 300}, saved)
    assert not layouts("Layouts.matches", {**two, "collapsed": True}, saved)


def test_undo_only_cares_about_panels_and_sizes(layouts, two):
    browsed = {**two, "shows": {"panel-1": "songs", "panel-2": "home"}, "homes": {}, "recent": ["panel-1", "panel-2"]}
    assert layouts("Layouts.unmoved", two, browsed)
    swapped = copy.deepcopy(two)
    swapped["layout"]["main"]["row"] = [leaf("panel-2", size=.6), leaf("panel-1", size=.4)]
    assert not layouts("Layouts.unmoved", two, swapped)


def test_the_built_in_ones_are_valid(layouts):
    found = {one["name"]: one for one in layouts("Layouts.builtIn")}
    assert list(found) == ["Default", "Listening", "Library Management"]
    for one in found.values():
        state = layouts("Layouts.stage", one, {"rail": 300, "collapsed": True})
        assert layouts("Layouts.valid", state)
        assert state["rail"] == 300 and state["collapsed"] is one["collapsed"]
        assert {page: panel for panel, page in state["shows"].items()}.items() <= state["homes"].items()
        assert layouts("Layouts.matches", state, one)
    assert list(found["Default"]["shows"].values()) == ["home"]
    assert sorted(found["Listening"]["shows"].values()) == ["artwork", "lyrics", "queue"]
    assert found["Library Management"]["shows"] == {"panel-1": "songs", "panel-2": "details"}
    assert found["Library Management"]["homes"]["queue"] == "panel-2"


def test_a_workspace_opens_without_places_in_its_lists(layouts, two):
    here = {"id": "browse-4", "kind": "album", "entity": 7, "scroll": 90, "selected": [3]}
    now = {**two, "shows": {"panel-1": "queue", "panel-2": "browse-4"}, "copies": [here]}
    kept = layouts("Layouts.define", now)
    assert kept["copies"] == [{"id": "browse-1", "kind": "album", "entity": 7}]
    assert kept["shows"]["panel-2"] == "browse-1" and "preset" not in kept
    state = layouts("Layouts.stage", {**kept, "id": "own-1", "name": "Mine"}, {})
    assert layouts("Layouts.valid", state) and state["preset"] == "own-1"
    assert state["copies"] == [{"id": "browse-1", "kind": "album", "entity": 7, "scroll": 0, "selected": []}]


def test_opening_uses_what_is_on_screen_again(layouts, two):
    """A panel with the same page goes on as it is, and a new one gets a name nothing has had."""
    def album(number, entity):
        return {"id": f"browse-{number}", "kind": "album", "entity": entity, "scroll": 0, "selected": []}

    state = {**two, "shows": {"panel-1": "browse-1", "panel-2": "home"}, "copies": [album(1, 7)], "homes": {"home": "panel-2"}}
    live = {"shows": {"panel-1": "home", "panel-2": "songs", "panel-5": "browse-3"},
            "copies": [album(1, 2), album(3, 7)], "last": 6}
    new = layouts("Layouts.seat", state, live)
    assert new["shows"] == {"panel-5": "browse-3", "panel-1": "home"} and new["copies"] == [album(3, 7)]
    assert within(new["layout"]["main"]) == ["panel-5", "panel-1"]
    assert new["homes"] == {"home": "panel-1"} and new["recent"] == ["panel-1", "panel-5"]
    other = layouts("Layouts.seat", {**two, "shows": {"panel-1": "queue", "panel-2": "lyrics"}}, live)
    assert list(other["shows"]) == ["panel-7", "panel-8"]
    assert layouts("Layouts.valid", new) and layouts("Layouts.valid", other)
    # The same goes for an extra page, which history and undo know by its record.
    third = layouts("Layouts.seat", {**state, "copies": [album(1, 9)]}, live)
    assert third["shows"] == {"panel-8": "browse-7", "panel-1": "home"}


@pytest.mark.parametrize("name", ["narrow", "three"])
def test_older_workspaces_are_brought_along(layouts, old, name):
    state = old(name)
    item = {"id": "own-2", "name": "Mine", "version": 2, "layout": state["layout"], "mainView": state["mainView"],
            "routes": {}, "rail": 200, "collapsed": False}
    new = layouts("Layouts.upgraded", item)
    assert new["version"] == 3 and (new["id"], new["name"]) == ("own-2", "Mine")
    assert layouts("Layouts.matches", {**layouts("Layouts.migrate", state, ""), "collapsed": False}, new)
    # One from before that says nothing of the sidebar still does not.
    first = {"id": "own-3", "name": "Older", "custom": True, "layout": {"version": 1, "main": {"tabs": ["main"], "current": "main"},
                                                                    "closed": ["nav", "details"], "windows": []}}
    new = layouts("Layouts.upgraded", first)
    assert new["shows"] == {"panel-1": "home"} and "rail" not in new
    assert layouts("Layouts.upgraded", {"id": "own-4", "name": "Broken", "version": 2, "layout": {}}) is None


# ----------------------------------------------------------------- opening and undoing

def test_the_highest_number_in_use(layouts, two):
    extra = {"id": "browse-9", "kind": "album", "entity": 1, "scroll": 0, "selected": []}
    assert layouts("Layouts.highest", two) == 2
    assert layouts("Layouts.highest", {**two, "copies": [extra]}) == 9


def album(number, entity):
    return {"id": f"browse-{number}", "kind": "album", "entity": entity, "scroll": 0, "selected": []}


def after_closing(two, **now):
    """`two`, whose first panel was closed, and what is there instead."""
    layout = {**two["layout"], "main": leaf("panel-2")}
    return {**two, "layout": layout, "shows": {"panel-2": "songs"}, "homes": {}, "recent": ["panel-2"], **now}


def test_undo_keeps_what_is_on_screen_and_brings_back_the_rest(layouts, two):
    back = layouts("Layouts.restored", two, after_closing(two))
    assert back["lost"] == [] and layouts("Layouts.valid", back["state"])
    assert back["state"]["shows"] == {"panel-1": "queue", "panel-2": "songs"}
    assert back["state"]["homes"] == two["homes"] and back["state"]["layout"] == two["layout"]
    assert back["state"]["recent"] == ["panel-2", "panel-1"]


def test_undo_never_shows_a_page_twice(layouts, two):
    back = layouts("Layouts.restored", two, after_closing(two, shows={"panel-2": "queue"}))
    assert back["lost"] == ["panel-1"] and layouts("Layouts.valid", back["state"])
    assert back["state"]["shows"]["panel-2"] == "queue"


@pytest.mark.parametrize("shown, routes, copies", [
    ("album", {"album": {"view": 11, "entityId": 7}}, []),      # the same record, on the other kind of page
    ("browse-8", {}, [album(8, 7)]),
])
def test_undo_knows_a_record_by_what_it_is(layouts, two, shown, routes, copies):
    before = {**two, "shows": {"panel-1": "browse-3", "panel-2": "home"}, "copies": [album(3, 7)], "homes": {}}
    now = after_closing(two, shows={"panel-2": shown}, routes=routes, copies=copies)
    back = layouts("Layouts.restored", before, now)
    assert back["lost"] == ["panel-1"] and layouts("Layouts.valid", back["state"])
    # Another record is no reason to lose it.
    routes = {"album": {"view": 11, "entityId": 2}} if routes else {}
    now = after_closing(two, shows={"panel-2": shown}, routes=routes, copies=[album(8, 2)] if copies else [])
    back = layouts("Layouts.restored", before, now)
    assert back["lost"] == [] and back["state"]["shows"] == {"panel-1": "browse-3", "panel-2": shown}
    assert layouts("Layouts.valid", back["state"]) and back["state"]["routes"] == routes


def test_undo_gives_a_returning_page_its_own_record(layouts, two):
    """The panel that goes away had the same page at another one."""
    before = {**two, "shows": {"panel-1": "album", "panel-2": "home"}, "homes": {},
              "routes": {"album": {"view": 11, "entityId": 1}}}
    now = {**two, "layout": {**two["layout"], "main": {"row": [leaf("panel-2", size=.5), leaf("panel-3", size=.5)]}},
           "shows": {"panel-2": "home", "panel-3": "album"}, "homes": {}, "recent": ["panel-3", "panel-2"],
           "routes": {"album": {"view": 11, "entityId": 2}}}
    back = layouts("Layouts.restored", before, now)
    assert back["lost"] == [] and back["state"]["routes"] == {"album": {"view": 11, "entityId": 1}}


# -------------------------------------------------------------- the pages of plugins

def plugged_in(name, section):
    return {"id": f"test.{name}/page", "title": name.title(), "icon": "disc", "section": section, "url": f"file:///{name}.qml"}


DANCE, NOTES = plugged_in("dance", "Now playing"), plugged_in("notes", "Tools")


@pytest.fixture
def plugged():
    """The scripts by themselves, because they keep what plugins add."""
    call = load("Panels", "Workspace", "Layouts")
    call("Workspace.setPlugins", [DANCE, NOTES], [])
    return call


@pytest.fixture
def dancing(two):
    return {**two, "shows": {"panel-1": DANCE["id"], "panel-2": "home"},
            "homes": {DANCE["id"]: "panel-1", "home": "panel-2"}}


def test_a_saved_layout_keeps_a_plugins_page(plugged, dancing):
    assert plugged("Layouts.valid", dancing)
    new = plugged("Layouts.migrate", dancing, "")
    assert new["shows"] == dancing["shows"] and new["homes"] == dancing["homes"]

    kept = {**plugged("Layouts.define", new), "id": "own-1", "name": "Mine"}
    assert kept["shows"]["panel-1"] == DANCE["id"]
    assert plugged("Layouts.matches", new, kept)
    elsewhere = {**new, "homes": {**new["homes"], DANCE["id"]: "panel-2"}}
    assert not plugged("Layouts.matches", elsewhere, kept)


def test_without_its_plugin_the_panel_has_another_page(plugged, dancing):
    plugged("Workspace.setPlugins", [NOTES], [])

    assert not plugged("Layouts.valid", dancing)
    new = plugged("Layouts.migrate", dancing, "")
    assert plugged("Layouts.valid", new) and new["shows"] == {"panel-1": "queue", "panel-2": "home"}
    assert new["homes"][DANCE["id"]] == "panel-1", "it goes back there when it returns"


def test_a_page_keeps_its_number(plugged):
    """History has numbers, for as long as Kroma runs."""
    numbers = {page: plugged("Workspace.viewOf", page)["view"] for page in ("home", "statistics", DANCE["id"], NOTES["id"])}
    assert len(set(numbers.values())) == 4
    for there in ([], [NOTES], [plugged_in("third", "Library"), NOTES, DANCE]):
        plugged("Workspace.setPlugins", there, [])
        assert {page: plugged("Workspace.viewOf", page)["view"] for page in numbers} == numbers
        assert [plugged("Workspace.exists", page["id"]) for page in (DANCE, NOTES)] == [DANCE in there, NOTES in there]
    assert plugged("Workspace.exists", "home") and not plugged("Workspace.exists", "start")
    assert not plugged("Workspace.exists", "test.none/page")


def test_a_page_has_the_title_and_icon_it_has_now(plugged):
    assert (plugged("Workspace.titleOf", DANCE["id"]), plugged("Workspace.iconOf", DANCE["id"])) == ("Dance", "disc")
    plugged("Workspace.setPlugins", [{**DANCE, "title": "Disco", "icon": "info"}], [])
    assert (plugged("Workspace.titleOf", DANCE["id"]), plugged("Workspace.iconOf", DANCE["id"])) == ("Disco", "info")


def test_what_there_is_to_choose_from(plugged):
    def listed():
        return {section["name"]: section["pages"] for section in plugged("Workspace.listed")}

    before = listed()
    assert before["Now playing"] == ["queue", "lyrics", "details", "artwork", DANCE["id"]]
    assert before["Tools"] == ["import", NOTES["id"], "settings"]

    plugged("Workspace.setPlugins", [DANCE], ["import", "queue"])
    assert listed() == {**before, "Now playing": ["lyrics", "details", "artwork", DANCE["id"]], "Tools": ["settings"]}
    assert plugged("Workspace.exists", "import"), "it still opens"

    plugged("Workspace.setPlugins", [], [])
    assert [list(section["pages"]) for section in plugged("Workspace.sections")] == list(listed().values())
