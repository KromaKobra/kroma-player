"""One Back and one Forward, in the title bar, for the pages of every panel.

They take back the last page change wherever it was. What happens to the panels
themselves is for Undo layout change, which has a button of its own.
"""
import random

from PySide6.QtCore import QObject, QPoint, Qt
from PySide6.QtTest import QTest
import pytest

from app.gui.quilt import runtime_root
from test_panel_controls import rows
from test_panels import RAIL, live  # noqa: F401
from test_quilt_music_panels import settle, wait
from test_quilt_navigation import answer, guard
from test_quilt_shell import compiled  # noqa: F401
from test_tile_size import backend  # noqa: F401

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")


def test_back_takes_back_the_last_page_wherever_it_was(live):  # noqa: F811
    live.open("three")
    live.click("nav_Lyrics")
    live.click("nav_Albums")
    assert live.tree == ["albums", "queue", "lyrics"]
    live.back()
    assert live.tree == ["songs", "queue", "lyrics"]
    live.back()
    assert live.tree == ["songs", "queue", "details"]
    assert not live.can("Back")
    # And Forward does them again in the order they were done.
    live.forward()
    assert live.tree == ["songs", "queue", "lyrics"]
    live.forward()
    assert live.tree == ["albums", "queue", "lyrics"]
    assert not live.can("Forward")


def test_a_panel_has_no_arrows_of_its_own(live):  # noqa: F811
    live.open("three")
    live.click("nav_Lyrics")
    live.click("nav_Albums")
    live.back()
    names = [item.objectName() for item in live.window.findChildren(QObject)]
    assert not [name for name in names if name.startswith(("back-", "forward-"))]


def test_the_arrows_say_where_they_go(live):  # noqa: F811
    live.lay("songs", "queue")
    assert live.seen("navigationBackButton").property("tip") == "Back (Alt+Left)"
    live.click("nav_Albums")
    live.click("nav_Lyrics")
    assert live.seen("navigationBackButton").property("tip") == "Back to Queue (Alt+Left)"
    live.back()
    assert live.seen("navigationBackButton").property("tip") == "Back to Songs (Alt+Left)"
    assert live.seen("navigationForwardButton").property("tip") == "Forward to Lyrics (Alt+Right)"


@pytest.mark.parametrize("how", ["button", "keys", "mouse"])
def test_every_way_back_is_the_same_one(live, how):  # noqa: F811
    """Whichever panel is in use, and whichever is under the pointer."""
    def go(by):
        if how == "button":
            (live.back if by < 0 else live.forward)()
        elif how == "keys":
            live.key(Qt.Key_Left if by < 0 else Qt.Key_Right, Qt.AltModifier)
        else:
            QTest.mouseClick(live.window, Qt.BackButton if by < 0 else Qt.ForwardButton,
                             Qt.NoModifier, live.middle("queue"))
            settle()

    live.open("three")
    live.click("nav_Lyrics")
    live.click("nav_Albums")
    live.click("heading-queue")
    go(-1)
    assert live.tree == ["songs", "queue", "lyrics"] and live.used == "songs"
    live.click("heading-queue")
    go(-1)
    assert live.tree == ["songs", "queue", "details"] and live.used == "details"
    go(1)
    assert live.tree == ["songs", "queue", "lyrics"]


def test_the_panel_that_changed_is_pointed_out(live):  # noqa: F811
    live.lay("songs", "queue")
    live.click("nav_Lyrics")
    live.click("nav_Albums")
    wait(750)
    live.back()
    assert 0 < live.item("outline-songs").opacity() <= 1
    assert live.item("outline-lyrics").opacity() == 0
    # With one panel there is only one it can be.
    live.lay("songs")
    live.click("nav_Albums")
    wait(750)
    live.back()
    assert live.item("outline-songs").opacity() == 0


def test_going_somewhere_new_forgets_forward(live):  # noqa: F811
    """In every panel, as in any browser."""
    live.lay("songs", "queue")
    live.click("nav_Albums")
    live.back()
    assert live.can("Forward")
    live.click("nav_Lyrics")
    assert not live.can("Forward")
    live.back()
    assert live.tree == ["songs", "queue"] and not live.can("Back")


def test_arranging_is_not_a_step(live):  # noqa: F811
    live.lay("songs", "queue")
    live.click("nav_Albums")
    live.back()
    live.drag("heading-songs", live.middle("queue"))
    assert live.tree == ["queue", "songs"]
    places = live.places()
    assert not live.can("Back"), "swapping is for undo"
    live.forward()
    assert live.tree == ["queue", "albums"] and live.places() == places
    live.back()
    assert live.tree == ["queue", "songs"] and live.places() == places


def test_a_new_panel_is_not_a_step_either(live):  # noqa: F811
    live.lay("songs", "queue")
    live.click("nav_Albums")
    live.back()
    live.dock.add({"view": 0})
    settle()
    assert live.tree == ["songs", "queue", "lyrics"]
    assert not live.can("Back") and live.can("Forward")


def test_a_closed_panel_is_passed_over_until_it_is_back(live):  # noqa: F811
    live.open("three")
    live.click("nav_Albums")
    live.click("nav_Lyrics")
    live.click("close-lyrics")
    live.back()
    assert live.tree == ["songs", "queue"] and not live.can("Back")
    live.dock.undo()
    settle()
    assert live.tree == ["songs", "queue", "lyrics"]
    live.back()
    assert live.tree == ["songs", "queue", "details"]


def test_a_page_that_is_on_screen_elsewhere_is_passed_over(live):  # noqa: F811
    """Or it would be taken from the panel it is in."""
    live.lay("songs", "queue")
    live.click("nav_Albums")
    live.dock.add({"view": 4, "libraryMode": 0})
    settle()
    assert live.tree == ["albums", "queue", "songs"]
    assert not live.can("Back"), "the arrow is not lit for a page it would not go to"
    live.click("close-songs")
    live.back()
    assert live.tree == ["songs", "queue"]


def test_back_asks_only_about_the_edits_it_would_leave(live):  # noqa: F811
    live.open("three")
    live.link("songs", "editTrack", 1)
    live.vm("editVM").title = "Half typed"
    live.click("nav_Lyrics")
    live.back()
    assert not guard(live) and live.tree == ["trackEditor", "queue", "details"]
    live.back()
    answer(live, False)
    assert live.tree == ["trackEditor", "queue", "details"]
    assert live.vm("editVM").title == "Half typed"
    live.back()
    answer(live, True)
    assert live.tree == ["songs", "queue", "details"]


def test_a_page_that_is_done_is_left_like_going_back(live):  # noqa: F811
    """Also when something else has changed since. Forward leads to both."""
    live.open("three")
    live.link("songs", "editTrack", 1)
    live.click("nav_Lyrics")
    live.item("trackEditView").done.emit()
    settle()
    assert live.tree == ["songs", "queue", "lyrics"]
    live.back()
    assert live.tree == ["songs", "queue", "details"]
    live.forward()
    assert live.tree == ["songs", "queue", "lyrics"]


@pytest.mark.parametrize("seed", range(3))
def test_forward_retraces_every_step_back(live, seed):  # noqa: F811
    pick = random.Random(seed)
    live.lay("songs", "queue", "home")
    for _ in range(12):
        live.click("nav_" + pick.choice(RAIL))
    seen = [live.state("shows")]
    while live.can("Back"):
        live.back()
        seen.append(live.state("shows"))
        assert seen[-1] != seen[-2], "a press that does nothing"
    assert live.tree == ["songs", "queue", "home"]
    for before in reversed(seen[:-1]):
        live.forward()
        assert live.state("shows") == before
    assert not live.can("Forward")


# --------------------------------------------------------------------- the list


def test_the_list_behind_an_arrow_goes_several_steps(live):  # noqa: F811
    live.lay("songs", "queue")
    for page in ("Albums", "Lyrics", "Artists"):
        live.click("nav_" + page)
    live.click("navigationBackButton", Qt.NoModifier, Qt.RightButton)
    assert rows(live) == ["Albums", "Queue", "Songs"]
    live.click(live.row("Queue"))
    wait(200)
    assert live.tree == ["albums", "queue"] and live.focused() == "queue"
    live.click("navigationForwardButton", Qt.NoModifier, Qt.RightButton)
    assert rows(live) == ["Lyrics", "Artists"]
    live.click(live.row("Artists"))
    wait(200)
    assert live.tree == ["artists", "lyrics"]


# --------------------------------------------------------- undo, which is separate


def test_undo_has_a_button_once_there_is_something_to_undo(live):  # noqa: F811
    live.lay("songs", "queue")
    live.dock.setProperty("undoStack", [])
    settle()
    assert not live.there("undoLayoutButton")
    search = live.item("globalSearchField").width()
    live.click("nav_Albums")
    assert not live.there("undoLayoutButton"), "going somewhere is for Back"
    live.click("close-queue")
    assert live.tree == "albums"
    assert live.item("globalSearchField").width() == search, "nothing moves to make room for it"
    live.click("undoLayoutButton")
    assert live.tree == ["albums", "queue"]
    assert not live.there("undoLayoutButton")


def test_undo_takes_back_a_divider_and_leaves_the_pages(live):  # noqa: F811
    live.lay("songs", "queue")
    before = live.places()
    left = live.panel("songs")
    start = live.at(left, 1) + QPoint(3, 0)
    QTest.mousePress(live.window, Qt.LeftButton, Qt.NoModifier, start)
    for step in range(1, 9):
        QTest.mouseMove(live.window, start - QPoint(step * 10, 0))
        wait(20)
    live.let_go(start - QPoint(80, 0))
    assert live.places() != before
    live.click("nav_Albums")
    live.back()
    assert live.places() != before, "Back is for pages"
    live.forward()
    live.click("undoLayoutButton")
    assert live.places() == before and live.tree == ["albums", "queue"]
