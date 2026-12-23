"""Closing a panel is a step: Back opens it again, and Forward closes it again.

In order with the pages, which are in test_back_and_forward.py. Everything else that is
done to the panels is for Undo layout change. Driven with real input.
"""
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
import pytest

from app.gui.quilt import runtime_root
from test_panel_controls import rows
from test_panels import live, remove_album  # noqa: F401
from test_quilt_music_panels import settle, wait
from test_quilt_navigation import answer, guard
from test_quilt_shell import compiled  # noqa: F401
from test_tile_size import backend  # noqa: F401

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")


def shape(live, name):
    """One of the layouts, which starts with Songs and then has Queue, Lyrics and Artwork."""
    live.lay("songs")
    assert live.dock.shape(name)
    settle()


def pull_line(live, page, by):
    """Moves the line on the right of a panel."""
    x, y, width, height = live.rect(page)
    start = live.dock.mapToScene(live.dock.boundingRect().topLeft()).toPoint() + QPoint(x + width, y + height // 2)
    QTest.mousePress(live.window, Qt.LeftButton, Qt.NoModifier, start)
    for step in range(1, 9):
        QTest.mouseMove(live.window, start + QPoint(by * step // 8, 0))
        wait(10)
    live.let_go(start + QPoint(by, 0))


# ---------------------------------------------------------------------- there and back


@pytest.mark.parametrize("name, page", [
    ("columns-3", "songs"), ("columns-3", "queue"), ("columns-3", "lyrics"),
    ("wide-stack", "songs"), ("wide-stack", "queue"), ("grid", "queue"), ("grid", "artwork")])
def test_back_reopens_a_closed_panel(live, name, page):  # noqa: F811
    """The same panel in the same place, with the size it had, and the others too."""
    shape(live, name)
    before, tree, ids, undos = live.places(), live.tree, live.ids, live.undos
    live.click("close-" + page)
    assert live.places() != before
    live.back()
    assert live.places() == before and live.tree == tree and live.ids == ids
    assert live.used == page
    assert live.undos == undos, "it is the same as undoing it"
    live.sound()


@pytest.mark.parametrize("page, takers", [
    ("songs", {"queue": 1}), ("queue", {"songs": .5, "lyrics": .5}),
    ("lyrics", {"queue": .5, "artwork": .5}), ("artwork", {"lyrics": 1})])
def test_the_panels_beside_it_share_its_space(live, page, takers):  # noqa: F811
    """Half each, or all of it for the only one. The others stay as they are."""
    live.lay("songs", "queue", "lyrics", "artwork")
    pull_line(live, "songs", 40)
    before = {one: live.rect(one)[2] for one in ("songs", "queue", "lyrics", "artwork")}
    live.click("close-" + page)
    after = {one: live.rect(one)[2] for one in before if one != page}
    assert after == {one: pytest.approx(before[one] + takers.get(one, 0) * before[page], abs=1) for one in after}
    live.sound()


def test_panels_above_and_below_share_it_too(live):  # noqa: F811
    live.lay("songs")
    live.drag("nav_Queue", live.side("songs", "bottom"))
    live.drag("nav_Lyrics", live.side("queue", "bottom"))
    assert live.tree == ["songs", "queue", "lyrics"]
    before = {one: live.rect(one)[3] for one in live.tree}
    live.click("close-queue")
    for one in ("songs", "lyrics"):
        assert live.rect(one)[3] == pytest.approx(before[one] + before["queue"] / 2, abs=1)
    live.sound()


def test_a_panel_at_its_smallest_gets_its_share(live):  # noqa: F811
    """It is wider than its part of the layout says, and none of the others may give for that."""
    live.lay("songs", "queue", "lyrics", "artwork")
    for page in ("songs", "queue", "lyrics"):
        pull_line(live, page, -80)
    live.window.resize(1160, 900)
    settle()
    before = {one: live.rect(one)[2] for one in ("songs", "queue", "lyrics", "artwork")}
    assert before["songs"] == 220 and before["artwork"] > 220
    live.click("close-queue")
    half = before["queue"] / 2
    assert [live.rect(one)[2] for one in ("songs", "lyrics", "artwork")] == [
        pytest.approx(size, abs=1) for size in (before["songs"] + half, before["lyrics"] + half, before["artwork"])]


def test_the_menu_closes_a_panel_the_same_way(live):  # noqa: F811
    live.lay("songs", "queue")
    assert live.choose("queue", "Close panel")
    assert live.tree == "songs"
    live.back()
    assert live.tree == ["songs", "queue"]


def test_the_panel_that_comes_back_is_pointed_out(live):  # noqa: F811
    live.lay("songs", "queue")
    live.click("close-queue")
    wait(750)
    live.back()
    assert 0 < live.item("outline-queue").opacity() <= 1


def test_forward_closes_it_again(live):  # noqa: F811
    live.lay("songs", "queue", "lyrics")
    before = live.places()
    live.click("close-queue")
    after = live.places()
    live.back()
    live.forward()
    assert live.tree == ["songs", "lyrics"] and live.places() == after
    assert not live.can("Forward")
    live.back()
    assert live.tree == ["songs", "queue", "lyrics"] and live.places() == before
    live.sound()


def test_closing_is_in_order_with_the_pages(live):  # noqa: F811
    live.lay("songs", "queue", "lyrics")
    live.click("nav_Albums")
    live.click("close-lyrics")
    live.click("nav_Artists")
    seen = [live.tree]
    while live.can("Back"):
        live.back()
        seen.append(live.tree)
    assert seen == [["artists", "queue"], ["albums", "queue"], ["albums", "queue", "lyrics"],
                    ["songs", "queue", "lyrics"]]
    for tree in seen[-2::-1]:
        live.forward()
        assert live.tree == tree
    assert not live.can("Forward")


def test_a_panel_comes_back_with_where_it_has_been(live):  # noqa: F811
    live.lay("songs", "queue")
    live.click("nav_Lyrics")
    trail = live.history("lyrics")
    live.click("close-lyrics")
    live.back()
    assert live.history("lyrics") == trail
    live.back()
    assert live.tree == ["songs", "queue"]
    live.forward()
    live.forward()
    assert live.tree == "songs"


def test_closing_leaves_nothing_to_go_forward_to(live):  # noqa: F811
    """In any panel, and not in the one that closes either."""
    live.lay("songs", "queue")
    live.click("nav_Albums")
    live.click("nav_Lyrics")
    live.back()
    live.back()
    assert live.can("Forward") and live.tree == ["songs", "queue"]
    live.click("close-queue")
    assert not live.can("Forward")
    live.back()
    assert live.tree == ["songs", "queue"]
    live.forward()
    assert live.tree == "songs" and not live.can("Forward")


def test_going_somewhere_forgets_the_panel_forward_would_close(live):  # noqa: F811
    live.lay("songs", "queue")
    live.click("close-queue")
    live.back()
    live.click("nav_Albums")
    assert not live.can("Forward")
    live.back()
    assert live.tree == ["songs", "queue"] and not live.can("Back")


# ----------------------------------------------------------------------- what it says


def test_the_arrows_and_the_list_say_what_happens_to_a_panel(live):  # noqa: F811
    live.lay("songs", "queue")
    live.click("nav_Albums")
    live.click("close-queue")
    assert live.seen("navigationBackButton").property("tip") == "Back: reopen Queue (Alt+Left)"
    live.click("navigationBackButton", Qt.NoModifier, Qt.RightButton)
    assert rows(live) == ["Reopen Queue", "Songs"]
    live.click(live.row("Songs"))
    wait(200)
    assert live.tree == ["songs", "queue"]
    live.forward()
    assert live.seen("navigationForwardButton").property("tip") == "Forward: close Queue (Alt+Right)"
    live.click("navigationForwardButton", Qt.NoModifier, Qt.RightButton)
    assert rows(live) == ["Close Queue"]
    live.click(live.row("Close Queue"))
    wait(200)
    assert live.tree == "albums"


# --------------------------------------------------- when something has changed since


def test_later_changes_stay_when_a_panel_comes_back(live):  # noqa: F811
    """It takes its space back from both of the ones that got it."""
    live.lay("songs", "queue", "lyrics")
    size = live.rect("queue")[2]
    live.click("close-queue")
    pull_line(live, "songs", -60)
    settle()
    songs, lyrics = live.rect("songs"), live.rect("lyrics")
    undos = live.undos
    live.back()
    assert live.tree == ["songs", "queue", "lyrics"]
    assert live.rect("queue")[2] == pytest.approx(size, abs=2)
    assert live.rect("songs")[2] == pytest.approx(songs[2] - size / 2, abs=2)
    assert live.rect("lyrics")[2] == pytest.approx(lyrics[2] - size / 2, abs=2)
    assert live.undos == undos + 1
    live.sound()
    live.dock.undo()
    settle()
    assert live.tree == ["songs", "lyrics"] and live.rect("songs") == songs


def test_one_that_has_too_little_left_gives_less(live):  # noqa: F811
    """The other makes up for it, and a panel further away is left alone."""
    live.lay("songs", "queue", "lyrics", "details")
    size = live.rect("queue")[2]
    live.click("close-queue")
    pull_line(live, "songs", -200)
    songs, lyrics, details = (live.rect(one) for one in ("songs", "lyrics", "details"))
    given = songs[2] - 220
    assert given < size / 2
    live.back()
    assert live.tree == ["songs", "queue", "lyrics", "details"] and live.rect("details") == details
    assert live.rect("songs")[2] == pytest.approx(220, abs=1)
    assert live.rect("queue")[2] == pytest.approx(size, abs=2)
    assert live.rect("lyrics")[2] == pytest.approx(lyrics[2] - (size - given), abs=2)
    live.sound()


def test_it_goes_beside_the_first_when_they_have_been_parted(live):  # noqa: F811
    live.lay("songs", "queue", "lyrics")
    live.click("close-queue")
    live.drag("nav_Artwork", live.side("lyrics", "left"))
    assert live.tree == ["songs", "artwork", "lyrics"]
    artwork, lyrics = live.rect("artwork"), live.rect("lyrics")
    live.back()
    assert live.tree == ["songs", "queue", "artwork", "lyrics"]
    assert live.rect("artwork") == artwork and live.rect("lyrics") == lyrics
    live.sound()


def test_a_panel_beside_a_column_comes_back_beside_it(live):  # noqa: F811
    shape(live, "wide-stack")
    width = live.rect("songs")[2]
    live.click("close-songs")
    assert live.tree == ["queue", "lyrics"]
    live.drag("heading-queue", live.middle("lyrics"))
    live.back()
    assert live.tree == ["songs", ["lyrics", "queue"]]
    assert live.rect("songs")[2] == pytest.approx(width, abs=3)
    live.sound()


def test_a_panel_whose_neighbors_have_gone_comes_back_at_the_edge(live):  # noqa: F811
    live.lay("songs", "queue", "lyrics", "details")
    live.click("close-queue")
    # The two that got its space go, without that being a step.
    for page in ("songs", "lyrics"):
        live.dock.removePlace(live.dock.panelOf(page), "")
    settle()
    assert live.tree == "details"
    live.back()
    assert live.tree == ["details", "queue"]
    live.sound()


def test_a_page_that_is_open_elsewhere_by_then(live):  # noqa: F811
    """The panel has the page before it, as it does after an undo."""
    live.lay("songs", "queue")
    live.click("nav_Lyrics")
    live.click("close-lyrics")
    live.dock.add({"view": 0})
    settle()
    assert live.tree == ["songs", "lyrics"]
    live.back()
    assert live.tree == ["songs", "queue", "lyrics"]
    live.sound()


def test_a_record_deleted_while_its_panel_was_closed(live, backend):  # noqa: F811
    live.lay("queue", "albums")
    live.link("albums", "openAlbum", 7)
    assert live.tree == ["queue", "album"]
    live.click("close-album")
    remove_album(backend.get_service("album_service"), 7)
    settle()
    live.back()
    assert live.tree == ["queue", "albums"]
    live.sound()


def test_its_pages_open_in_it_again(live):  # noqa: F811
    """Where a page belongs comes back with the panel, unless it belongs elsewhere by now."""
    live.lay("songs", "queue", "home")
    live.dock.place({"route": {"view": 18}}, {"kind": "middle", "panel": live.dock.panelOf("home")})
    settle()
    place = live.dock.panelOf("details")
    live.click("close-details")
    live.dock.add({"view": 0})
    live.click("close-lyrics")
    live.back()
    live.back()
    assert live.dock.panelOf("details") == place
    assert live.state("homes")["homes"]["details"] == place


# ------------------------------------------------------------------------ passed over


def test_no_room_is_passed_over(live):  # noqa: F811
    """And the pages behind it can still be gone back to."""
    live.lay("songs", "queue", "lyrics", "details")
    live.click("nav_Albums")
    live.click("close-lyrics")
    live.window.resize(980, 640)
    settle()
    assert live.dock.width() < 4 * 220
    assert live.seen("navigationBackButton").property("tip") == "Back to Songs (Alt+Left)"
    live.back()
    assert live.tree == ["songs", "queue", "details"] and not live.can("Back")
    live.window.resize(1440, 900)
    settle()
    live.back()
    assert live.tree == ["songs", "queue", "lyrics", "details"]


def test_closing_twice_is_reopened_once(live):  # noqa: F811
    live.lay("songs", "queue", "lyrics")
    live.click("close-queue")
    live.dock.undo()
    settle()
    assert not live.can("Back"), "it is open again"
    live.click("close-queue")
    live.back()
    assert live.tree == ["songs", "queue", "lyrics"] and not live.can("Back")


def test_undo_that_takes_a_panel_away_is_not_a_step(live):  # noqa: F811
    live.lay("songs", "queue")
    live.dock.add({"view": 0})
    settle()
    live.click("close-lyrics")
    live.dock.undo()
    live.dock.undo()
    settle()
    assert live.tree == ["songs", "queue"] and not live.can("Back")


@pytest.mark.parametrize("how", ["a layout", "a workspace", "reset"])
def test_choosing_a_layout_forgets_closed_panels(live, how):  # noqa: F811
    live.lay("songs", "queue", "lyrics")
    live.click("close-queue")
    assert live.can("Back")
    if how == "a layout":
        live.dock.shape("columns-3")
    elif how == "a workspace":
        live.dock.openWorkspace("listening")
    else:
        live.dock.reset()
    settle()
    assert not live.can("Back")


# --------------------------------------------------------------------- unsaved edits


def test_forward_asks_about_unsaved_edits(live):  # noqa: F811
    live.lay("queue", "songs")
    live.link("songs", "editTrack", 1)
    live.click("close-songs")
    live.back()
    assert live.tree == ["queue", "songs"] and live.editor == ("songs", "track", 1)
    live.vm("editVM").title = "Half typed"
    live.forward()
    answer(live, False)
    assert live.tree == ["queue", "songs"] and live.editor and live.vm("editVM").title == "Half typed"
    live.forward()
    answer(live, True)
    assert live.tree == "queue" and not live.can("Forward")
    live.back()
    assert not guard(live) and live.tree == ["queue", "songs"] and live.editor == ("songs", "track", 1)
