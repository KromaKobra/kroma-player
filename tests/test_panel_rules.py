"""Where a page opens and what fills a panel, without a window."""
import pytest

from js_library import load


@pytest.fixture(scope="module")
def rules():
    return load("Panels", "Workspace")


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


def test_a_page_stays_in_the_window_it_was_asked_for_in(rules):
    """`order` is the main window's, and `here` the one it was asked for in. Every panel is in `shows`."""
    def opens(page, here=("panel-4", "panel-5"), origin="", there="", **more):
        now = state(THREE, recent=["panel-5", "panel-4", "panel-2", "panel-1", "panel-3"], **more)
        now.update(shows={**THREE, "panel-4": "artwork", "panel-5": "home"}, here=list(here))
        found = rules("Panels.target", now, page, origin, there)
        return found["panel"], found["why"]

    # Its own link, then where the page was put, then one of its kind.
    assert opens("album", origin="panel-5") == ("panel-5", "link")
    assert opens("album", origin="panel-4") == ("panel-5", "kind")
    assert opens("lyrics", origin="panel-5") == ("panel-4", "kind")
    assert opens("songs", homes={"songs": "panel-4"}) == ("panel-4", "home")
    # Nothing like it there, so the main window has it, by the same rules.
    assert opens("album", here=["panel-4"], origin="panel-4") == ("panel-1", "kind")
    assert opens("lyrics", here=["panel-5"], homes={"lyrics": "panel-3"}) == ("panel-3", "home")
    # One that is on screen is shown where it is.
    assert opens("artwork", here=["panel-5"], there="panel-4") == ("panel-4", "here")
    # The main window never opens anything in another.
    assert opens("lyrics", here=THREE, homes={"lyrics": "panel-4"}) == ("panel-2", "kind")
    assert opens("album", here=THREE) == ("panel-1", "kind")


def test_with_nothing_like_it_the_largest_panel_is_used(rules):
    shown = {"panel-1": "queue", "panel-2": "lyrics"}
    found = rules("Panels.target", state(shown, areas={"panel-1": 50, "panel-2": 90}), "albums", "", "")
    assert (found["panel"], found["why"]) == ("panel-2", "largest")


def test_of_two_equal_panels_the_first_is_used(rules):
    shown = {"panel-1": "queue", "panel-2": "lyrics"}
    assert rules("Panels.target", state(shown), "albums", "", "")["panel"] == "panel-1"


def test_putting_a_page_somewhere_makes_the_panel_forget_the_other_kind(rules):
    homes = {"songs": "panel-1", "details": "panel-2"}
    assert rules("Panels.put", homes, "queue", "panel-1") == {"details": "panel-2", "queue": "panel-1"}
    assert rules("Panels.put", homes, "lyrics", "panel-2") == {**homes, "lyrics": "panel-2"}
    assert rules("Panels.put", homes, "album", "panel-1") == homes
    assert homes == {"songs": "panel-1", "details": "panel-2"}


def test_a_closed_panel_is_forgotten(rules):
    homes = {"songs": "panel-1", "albums": "panel-1", "details": "panel-2"}
    assert rules("Panels.forget", homes, "panel-1") == {"details": "panel-2"}
    assert len(homes) == 3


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


def test_a_plugins_page_opens_with_the_pages_of_its_section():
    rules = load("Panels", "Workspace")
    rules("Workspace.setPlugins", [
        {"id": "a.b/dance", "title": "Dance", "icon": "disc", "section": "Now playing"},
        {"id": "a.b/notes", "title": "Notes", "icon": "disc", "section": "Tools"}], [])

    def opens(page, **more):
        return rules("Panels.target", state(THREE, **more), page, "", "")["panel"]

    assert opens("a.b/dance") == "panel-2" and opens("a.b/notes") == "panel-1"
    homes = rules("Panels.put", {}, "a.b/dance", "panel-3")
    assert homes == {"a.b/dance": "panel-3"} and opens("a.b/dance", homes=homes) == "panel-3"
    assert not rules("Panels.remembers", "album") and rules("Panels.remembers", "queue")


def test_a_hidden_page_fills_a_panel_only_when_there_is_no_other():
    rules = load("Panels", "Workspace")
    rules("Workspace.setPlugins", [], ["queue", "songs"])

    assert rules("Panels.filler", ["home"]) == "lyrics"
    assert rules("Panels.filler", ["lyrics", "artwork"]) == "albums"
    shown = []
    for _ in range(11):
        shown.append(rules("Panels.filler", shown))
    assert set(shown[-2:]) == {"queue", "songs"}


def test_swapping_keeps_sizes_and_stack_ids(rules):
    def leaf(stack, panel, size):
        return {"type": "tabs", "id": stack, "panels": [panel], "current": panel, "size": size}

    def tree(a, b, c):
        return {"type": "row", "id": "n1", "size": 1, "children": [
            leaf("n2", a, .3),
            {"type": "column", "id": "n3", "size": .7, "children": [leaf("n4", b, .4), leaf("n5", c, .6)]}]}

    before = tree("panel-1", "panel-2", "panel-3")
    assert rules("Panels.swap", before, "panel-1", "panel-3") == tree("panel-3", "panel-2", "panel-1")
    assert before == tree("panel-1", "panel-2", "panel-3")


def test_every_layout_uses_each_panel_once(rules):
    shapes = rules("Panels.shapes")
    assert [(one["id"], one["count"]) for one in shapes] == [
        ("one", 1), ("columns-2", 2), ("columns-3", 3), ("columns-4", 4), ("wide-stack", 3), ("grid", 4)]

    def walk(node):
        if "tabs" in node:
            assert node["tabs"] == [node["current"]]
            return node["tabs"]
        children = node.get("row") or node["column"]
        assert len(children) > 1 and sum(one["size"] for one in children) == pytest.approx(1)
        return [found for child in children for found in walk(child)]

    for at, shape in enumerate(shapes):
        ids = [f"panel-{number + 1}" for number in range(shape["count"])]
        made = rules.engine.evaluate(f"ids => Panels.shapes[{at}].tree(ids)").call(
            [rules.value(ids)]).toVariant()
        assert walk(made) == ids, shape["id"]
    # Panels that were side by side stay that way.
    assert [[leaf["tabs"][0] for leaf in row["row"]] for row in made["column"]] == [
        ["panel-1", "panel-2"], ["panel-3", "panel-4"]]


@pytest.mark.parametrize("width, sheet", [
    (220, (False, 220)), (659, (False, 659)), (660, (True, 360)), (879, (True, 360)), (880, (True, 460)), (1200, (True, 460))])
def test_the_editor_stands_beside_a_page_that_has_room(rules, width, sheet):
    found = rules("Panels.sheet", width)
    assert (found["beside"], found["width"]) == sheet
