"""Arranging panels: dragging, swapping, choosing a layout and taking it back.

What the outline shows during a drag is what letting go does, and every panel has a
page before, during and after. Driven with real input.
"""

from PySide6.QtCore import QPoint, Qt
import pytest

from app.gui.quilt import runtime_root
from test_panels import live  # noqa: F401
from test_quilt_music_panels import below
from test_quilt_navigation import Albums, wall  # noqa: F401
from test_quilt_shell import compiled  # noqa: F401
from test_tile_size import backend  # noqa: F401

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")

NO_ROOM = "There is no room for another panel. Close one or make the window wider."


# ------------------------------------------------------------------------ dragging


def test_swapping_two_panels_leaves_two_panels(live):
    live.lay("queue", "albums")
    places, ids = live.places(), live.ids
    live.drag("heading-albums", live.middle("queue"))
    assert live.tree == ["albums", "queue"] and live.ids == ids[::-1]
    assert live.places() == places
    live.sound()


def test_moving_beside_another_panel_adds_nothing(live):
    live.lay("queue", "albums")
    live.drag("heading-albums", live.side("queue", "left"))
    assert live.tree == ["albums", "queue"]
    live.sound()


def test_moving_in_a_row_keeps_every_size(live):
    live.open("three")
    widths = {page: live.rect(page)[2] for page in live.tree}
    live.drag("heading-details", live.side("songs", "left"))
    assert live.tree == ["details", "songs", "queue"]
    assert all(abs(live.rect(page)[2] - was) <= 2 for page, was in widths.items())


def test_the_space_a_panel_leaves_goes_to_its_neighbors(live):
    live.lay("songs", "queue", "lyrics")
    live.drag("heading-lyrics", live.side("songs", "bottom"))
    assert live.tree == [["songs", "lyrics"], "queue"]
    live.sound()


def test_three_equal_columns_from_two(live):
    live.lay("songs", "queue")
    live.drag("nav_Lyrics", live.edge("right"))
    assert live.tree == ["songs", "queue", "lyrics"]
    widths = [place[2] for place in live.places()]
    assert max(widths) - min(widths) <= 2
    live.sound()


@pytest.mark.parametrize("where", ["middle", "left", "right", "top", "bottom",
                                   "edge left", "edge right", "edge top", "edge bottom"])
@pytest.mark.parametrize("what", ["heading-songs", "nav_Lyrics"])
def test_a_drop_does_what_the_outline_said(live, what, where):
    live.lay("home", "queue", "songs")
    page = "songs" if what.startswith("heading") else "lyrics"
    to = live.middle("queue") if where == "middle" else live.edge(where[5:]) if where.startswith("edge") \
        else live.side("queue", where)
    before = live.tree
    live.drag(what, to, release=False)
    shown = live.outline
    if page == "songs" and where in ("right", "edge right"):
        assert shown is None, "it is there already"
        live.let_go(to)
        assert live.tree == before
        return
    rect, label = shown
    side = where.replace("edge ", "")
    assert label == (("Swap with Queue" if page == "songs" else "Show Lyrics here") if where == "middle"
                     else {"left": "Full height", "right": "Full height"}.get(side, "Full width")
                     if where.startswith("edge")
                     else {"left": "Left of", "right": "Right of", "top": "Above", "bottom": "Below"}[side] + " Queue")
    live.let_go(to)
    assert all(abs(a - b) <= 1 for a, b in zip(rect, live.rect(page))), (rect, live.rect(page))
    assert live.used == page and live.outline is None
    live.sound()


def test_a_page_on_screen_moves_with_its_panel(live):
    """Dragging it from the sidebar is the same as dragging its heading."""
    live.lay("songs", "queue", "lyrics")
    ids = live.ids
    live.drag("nav_Lyrics", live.middle("songs"))
    assert live.tree == ["lyrics", "queue", "songs"] and live.ids == ids[::-1]
    live.drag("nav_Lyrics", live.side("queue", "bottom"))
    assert live.tree == [["queue", "lyrics"], "songs"] and sorted(live.ids) == sorted(ids)
    live.sound()


def test_a_page_from_the_sidebar_replaces_only_the_one_it_is_dropped_on(live):
    live.lay("songs", "queue")
    ids, undos = live.ids, live.undos
    live.drag("nav_Lyrics", live.middle("songs"))
    assert live.tree == ["lyrics", "queue"] and live.ids == ids and live.undos == undos
    live.back()
    assert live.tree == ["songs", "queue"]


@pytest.mark.parametrize("where", ["its own", "outside", "Escape", "no room"])
def test_nothing_happens_without_a_target(live, where):
    live.lay("songs", "queue", "lyrics", "details")
    before, undos = (live.state(), live.places()), live.undos
    # The window is 1,200 px beside the sidebar, so half a column is under the minimum.
    to = {"its own": live.middle("queue"), "outside": QPoint(30, 700),
          "Escape": live.middle("songs"), "no room": live.edge("top")}[where]
    if where == "no room":
        # Room for two on top of each other and not for three, with the whole sidebar in sight.
        live.window.resize(1440, 700)
        live.lay("songs", "queue")
        live.drag("nav_Lyrics", live.side("queue", "bottom"))
        assert live.tree == ["songs", ["queue", "lyrics"]]
        to = live.side("lyrics", "bottom")
        before, undos = (live.state(), live.places()), live.undos
        live.drag("nav_Details", to, release=False)
        assert live.outline[1] == "No room"
    else:
        live.drag("heading-queue", to, release=False)
        assert (live.outline is None) == (where != "Escape")
    if where == "Escape":
        live.key(Qt.Key_Escape)
        assert live.outline is None
    live.let_go(to)
    assert (live.state(), live.places()) == before and live.undos == undos
    live.sound()


def test_a_page_goes_back_to_where_it_was_put(live):
    """Even when that is not a panel its kind of page would go to by itself."""
    live.lay("songs", "queue", "details")
    chosen = live.ids[0]
    live.drag("nav_Lyrics", live.middle("songs"))
    live.click("nav_Artists")
    assert live.tree == ["artists", "queue", "details"]
    live.click("nav_Lyrics")
    assert live.tree == ["lyrics", "queue", "details"] and live.dock.panelOf("lyrics") == chosen


def test_moving_a_panel_leaves_its_page_alone(live, wall):  # noqa: F811
    live.lay("albums", "queue")
    albums = Albums(live)
    top, chosen = albums.browse()
    live.drag("heading-albums", live.middle("queue"))
    assert (albums.first, albums.selected) == (top, chosen) and live.focused() == "albums"
    assert live.dock.shape("columns-3")
    settle_twice(live)
    assert albums.selected == chosen


def settle_twice(live):
    live.key(Qt.Key_Shift)
    live.key(Qt.Key_Shift)


def test_a_drag_with_unsaved_edits_asks_nothing_until_they_would_go(live):
    from test_quilt_navigation import answer, guard
    live.lay("songs", "queue")
    live.link("songs", "editTrack", 1)
    live.vm("editVM").title = "Half typed"
    live.drag("heading-songs", live.middle("queue"))
    assert live.tree == ["queue", "songs"] and live.editor == ("songs", "track", 1) and not guard(live)
    live.drag("nav_Lyrics", live.middle("songs"))
    answer(live, False)
    assert live.tree == ["queue", "songs"] and live.editor and live.vm("editVM").title == "Half typed"
    live.drag("nav_Lyrics", live.middle("songs"))
    answer(live, True)
    assert live.tree == ["queue", "lyrics"] and not live.editor


# ------------------------------------------------------------------ choosing a layout


@pytest.mark.parametrize("shape, start, pages", [
    ("columns-4", ["home"], ["home", "queue", "lyrics", "artwork"]),
    ("columns-3", ["queue", "songs"], ["queue", "songs", "lyrics"]),
    ("columns-2", ["queue"], ["queue", "songs"]),
    ("one", ["songs", "queue", "details"], "songs"),
    ("wide-stack", ["songs", "queue", "details"], ["songs", ["queue", "details"]]),
    ("grid", ["songs", "queue"], [["songs", "queue"], ["lyrics", "artwork"]]),
])
def test_a_layout_is_never_missing_a_page(live, shape, start, pages):
    live.lay(*start)
    undos, ids = live.undos, live.ids
    assert live.dock.fits(shape) and live.dock.shape(shape)
    settle_twice(live)
    assert live.tree == pages and live.undos == undos + 1
    assert live.ids[:len(ids)] == ids[:len(live.ids)], "open panels are kept, in order"
    live.sound()
    live.dock.undo()
    settle_twice(live)
    assert live.tree == (start if len(start) > 1 else start[0]) and live.ids == ids
    live.sound()


def test_a_layout_without_room_is_not_there_to_choose(live):
    live.window.resize(1000, 700)
    live.lay("songs")
    before = live.state()
    assert not live.dock.fits("columns-4") and not live.dock.shape("columns-4")
    assert live.dock.fits("columns-3")
    assert live.state() == before


def test_a_layout_that_is_too_wide_still_opens(live):
    live.lay("songs", "queue", "lyrics", "details")
    name = live.dock.saveWorkspace("Four")
    assert live.dock.shape("one")
    settle_twice(live)
    live.window.setMinimumWidth(940)
    live.window.resize(940, 700)
    settle_twice(live)
    assert live.dock.openWorkspace(name)
    settle_twice(live)
    live.window.setMinimumWidth(940)
    live.window.resize(940, 700)
    settle_twice(live)
    assert live.tree == ["songs", "queue", "lyrics", "details"]
    places = live.places()
    assert max(w for _, _, w, _ in places) - min(w for _, _, w, _ in places) <= 2
    assert places[0][0] >= 0 and places[-1][0] + places[-1][2] <= live.dock.width() + 1
    # It can still be made smaller, and a page still swapped.
    live.drag("heading-details", live.middle("songs"))
    assert live.tree == ["details", "queue", "lyrics", "songs"]
    assert live.dock.shape("columns-2")
    settle_twice(live)
    live.sound()


# ---------------------------------------------------------------------- a new panel


def test_adding_without_room_says_so(live):
    live.window.resize(1128, 618)
    live.lay("songs", "queue", "lyrics", "details")
    assert live.window.width() == 1128 and live.dock.roomToAdd()
    live.window.openAlbum(1)
    settle_twice(live)
    live.dock.add({"view": 11, "entityId": 2})
    settle_twice(live)
    assert len(live.ids) == 5 and live.places()[-1][2] == pytest.approx(live.dock.width(), abs=2)
    assert not live.dock.roomToAdd()
    before = live.state(), live.places()
    live.dock.add({"view": 11, "entityId": 3})
    settle_twice(live)
    assert (live.state(), live.places()) == before
    assert any(i.property("message") == NO_ROOM and i.isVisible() for i in below(live.window.contentItem()))
    live.sound()


def test_ten_panels_are_the_most(live):
    """However wide the window is."""
    live.window.resize(3200, 900)
    live.lay("songs", "queue", "lyrics", "details", "artwork", "albums", "artists", "playlists", "home")
    assert live.dock.roomToAdd()
    live.drag("nav_Search", live.side("home", "right"))
    assert len(live.ids) == 10 and not live.dock.roomToAdd()
    live.drag("nav_Import", live.side("songs", "left"), release=False)
    assert live.outline[1] == "No room"
    live.let_go(live.side("songs", "left"))
    assert len(live.ids) == 10 and not live.dock.panelOf("import")
    # Fewer is always possible.
    live.drag("nav_Import", live.middle("songs"))
    assert live.tree[0] == "import" and live.dock.shape("columns-4")
    settle_twice(live)
    live.sound()


def test_adding_a_page_that_is_on_screen_shows_it(live):
    live.lay("songs", "queue")
    live.dock.add({"view": 1})
    settle_twice(live)
    assert live.tree == ["songs", "queue"] and live.used == "queue"


def test_the_panel_beside_this_one(live):
    live.lay("songs", "queue", "lyrics", "details")
    assert live.dock.shape("grid")
    settle_twice(live)
    assert live.tree == [["songs", "queue"], ["lyrics", "details"]]
    a, b, c, d = live.ids
    near = {side: [live.dock.neighbor(one, side) for one in live.ids] for side in ("left", "right", "top", "bottom")}
    assert near == {"left": ["", a, "", c], "right": [b, "", d, ""], "top": ["", "", a, b], "bottom": [c, d, "", ""]}
    assert live.dock.swap(a, d)
    settle_twice(live)
    assert live.ids == [d, b, c, a] and live.used == "songs"


# ----------------------------------------------------------------------------- undo


def test_undo_moves_panels_and_not_pages(live):
    live.lay("songs", "queue")
    places = {one: live.place(one) for one in live.ids}
    live.drag("heading-songs", live.middle("queue"))
    live.click("nav_Artists")
    assert live.tree == ["queue", "artists"]
    live.dock.undo()
    settle_twice(live)
    assert live.tree == ["artists", "queue"]
    assert {one: live.place(one) for one in live.ids} == places


@pytest.mark.parametrize("taken", [False, True], ids=["free", "on screen by then"])
def test_undo_brings_back_a_closed_panel(live, taken):
    live.lay("songs", "queue")
    live.click("nav_Lyrics")
    live.click("nav_Details")
    trail, closed = live.history("details"), live.ids[1]
    assert len(trail[0]) == 3
    live.click("close-details")
    assert live.tree == "songs"
    if taken:
        live.click("nav_Details")
        assert live.tree == "details"
    live.dock.undo()
    settle_twice(live)
    assert live.ids[1] == closed
    assert live.tree == (["details", "lyrics"] if taken else ["songs", "details"])
    page = live.tree[1]
    assert live.history(page) == (trail[0], trail[1] - taken)
    live.sound()


def test_undo_takes_back_a_new_panel(live):
    live.lay("songs", "queue")
    ids = live.ids
    live.drag("nav_Lyrics", live.edge("right"))
    assert len(live.ids) == 3
    live.dock.undo()
    settle_twice(live)
    assert live.ids == ids and live.tree == ["songs", "queue"]
    live.sound()


def test_a_divider_that_is_moved_is_one_step(live):
    live.lay("songs", "queue")
    undos, before = live.undos, live.places()
    x = live.rect("songs")[2]
    start = live.dock.mapToScene(live.dock.boundingRect().topLeft()).toPoint() + QPoint(x, 300)
    from PySide6.QtTest import QTest
    QTest.mousePress(live.window, Qt.LeftButton, Qt.NoModifier, start)
    for step in range(1, 6):
        QTest.mouseMove(live.window, start + QPoint(20 * step, 0))
    live.let_go(start + QPoint(100, 0))
    assert live.rect("songs")[2] == pytest.approx(x + 100, abs=6) and live.undos == undos + 1
    live.dock.undo()
    settle_twice(live)
    assert live.places() == before
