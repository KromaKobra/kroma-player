"""Pulling the line between two panels past a panel's minimum closes the panel.

Quilt does the pull and has the tests for how it feels. Here it is what Kroma makes of it:
one step for Back, one change for undo, and a question when there are unsaved edits.
Driven with real input.
"""
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QMouseEvent
from PySide6.QtQml import QQmlExpression
from PySide6.QtTest import QTest
import pytest

from app.gui.quilt import runtime_root
from test_closed_panels import pull_line, rows, shape
from test_panels import live  # noqa: F401
from test_quilt_music_panels import settle, wait
from test_quilt_navigation import answer, guard
from test_quilt_shell import WORKSPACE, compiled  # noqa: F401
from test_tile_size import backend  # noqa: F401

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")

LEAST = 220
SHUT = 130     # past halfway across a panel at its minimum, where it shuts


def pull(live, page, side, past, release=True, keys=Qt.NoModifier):
    """Pushes the line on one side of a panel into it, to `past` px beyond its minimum."""
    x, y, width, height = live.rect(page)
    across = side in ("left", "right")
    at = {"left": (x, y + height // 2), "right": (x + width, y + height // 2),
          "top": (x + width // 2, y), "bottom": (x + width // 2, y + height)}[side]
    start = live.dock.mapToScene(live.dock.boundingRect().topLeft()).toPoint() + QPoint(*at)
    far = (width if across else height) - LEAST + past
    far *= 1 if side in ("left", "top") else -1
    end = start + (QPoint(far, 0) if across else QPoint(0, far))
    QTest.mousePress(live.window, Qt.LeftButton, keys, start)
    for step in range(1, 9):
        at = QPointF(start + (end - start) * step / 8)
        # QTest has no way to move with a key held.
        QCoreApplication.sendEvent(live.window, QMouseEvent(
            QEvent.MouseMove, at, QPointF(live.window.position()) + at, Qt.NoButton, Qt.LeftButton, keys))
        wait(8)
    if release:
        let_go(live, end)
    return end


def let_go(live, at):
    live.let_go(at)
    wait(400)
    assert not live.dock.property("resizing") and not live.dock.property("settling")


def ask(live, text):
    """What an expression comes to inside the window."""
    read = QQmlExpression(live.engine.contextForObject(live.content), live.content, text)
    value = read.evaluate()[0]
    assert not read.hasError(), read.error().toString()
    return value


@pytest.mark.parametrize("layout, page, side, into", [
    ("columns-3", "songs", "right", "queue"), ("columns-3", "queue", "left", "songs"),
    ("columns-3", "queue", "right", "lyrics"), ("wide-stack", "queue", "bottom", "lyrics"),
    ("wide-stack", "lyrics", "top", "queue"), ("wide-stack", "songs", "right", "queue")])
def test_pulling_a_panel_shut_closes_it(live, layout, page, side, into):  # noqa: F811
    shape(live, layout)
    before, tree, ids, undos = live.places(), live.tree, live.ids, live.undos
    old, new = live.rect(page), live.rect(into)
    end = pull(live, page, side, SHUT, release=False)
    wait(400)
    held = live.rect(into)
    assert live.ids == ids, "nothing closes before the line is let go"
    let_go(live, end)
    along = 2 if side in ("left", "right") else 3
    assert not live.panel(page) and live.rect(into) == held, "nothing moves as it closes"
    assert held[along] == pytest.approx(old[along] + new[along], abs=2)
    assert live.undos == undos + 1
    live.sound()
    live.back()
    assert live.places() == before and live.tree == tree and live.ids == ids and live.undos == undos
    live.forward()
    assert not live.panel(page) and live.rect(into) == held
    live.dock.undo()
    settle()
    assert live.places() == before and live.ids == ids
    live.sound()


@pytest.mark.parametrize("past", [50, 105])
def test_letting_go_early_keeps_the_panel(live, past):  # noqa: F811
    """Making a panel small in one quick move goes well past its minimum."""
    live.lay("songs", "queue")
    undos = live.undos
    pull(live, "songs", "right", past)
    assert live.tree == ["songs", "queue"] and live.rect("songs")[2] == LEAST
    assert live.undos == undos + 1 and not live.can("Back"), "it is a resize"


def test_a_page_keeps_its_layout_while_it_is_squeezed(live):  # noqa: F811
    live.lay("songs", "queue")
    end = pull(live, "songs", "right", 50, release=False)
    panel = live.panel("songs")
    assert panel.width() == LEAST and panel.parentItem().width() < LEAST
    let_go(live, end)


def test_it_comes_back_at_its_size_after_something_else_has_moved(live):  # noqa: F811
    shape(live, "columns-3")
    width = live.rect("songs")[2]
    pull(live, "songs", "right", SHUT)
    pull_line(live, "queue", 60)
    moved = live.rect("lyrics")
    live.back()
    assert live.tree == ["songs", "queue", "lyrics"] and live.rect("lyrics") == moved
    assert live.rect("songs")[2] == pytest.approx(width, abs=2)


def test_it_comes_back_at_the_page_it_had_just_got_to(live):  # noqa: F811
    live.lay("queue", "songs")
    live.link("songs", "openAlbum", 1)
    pull(live, "album", "left", SHUT)
    assert live.tree == "queue"
    live.back()
    assert live.tree == ["queue", "album"]


def test_unsaved_edits_are_asked_about(live):  # noqa: F811
    live.lay("queue", "songs")
    live.link("songs", "editTrack", 1)
    live.vm("editVM").title = "Half typed"
    before, undos = live.places(), live.undos
    pull(live, "trackEditor", "left", SHUT)
    assert live.places() == before and guard(live), "it is back at its size, and asks"
    answer(live, False)
    assert live.tree == ["queue", "trackEditor"] and live.vm("editVM").title == "Half typed"
    assert live.places() == before and live.undos == undos and not live.can("Forward")
    pull(live, "trackEditor", "left", SHUT)
    answer(live, True)
    assert live.tree == "queue" and live.undos == undos + 1
    live.back()
    assert live.tree == ["queue", "trackEditor"] and live.places() == before


# -------------------------------------------------------- several along the same line


@pytest.mark.parametrize("layout, page, side, gone", [
    ("wide-stack", "queue", "left", ["queue", "lyrics"]), ("grid", "songs", "right", ["songs", "lyrics"]),
    ("grid", "queue", "left", ["queue", "artwork"]), ("grid", "songs", "bottom", ["songs", "queue"]),
    ("grid", "lyrics", "top", ["lyrics", "artwork"])])
def test_panels_along_the_line_close_together(live, layout, page, side, gone):  # noqa: F811
    """In one step for Back and for undo, and it says which."""
    shape(live, layout)
    before, tree, ids, undos = live.places(), live.tree, live.ids, live.undos
    stay = [one for one in ("songs", "queue", "lyrics", "artwork") if live.panel(one) and one not in gone]
    end = pull(live, page, side, SHUT, release=False)
    wait(400)
    assert live.ids == ids
    held = [live.rect(one) for one in stay]
    let_go(live, end)
    assert not any(live.panel(one) for one in gone) and [live.rect(one) for one in stay] == held
    assert live.undos == undos + 1
    live.sound()
    names = " and ".join(one.capitalize() for one in gone)
    assert live.seen("navigationBackButton").property("tip") == f"Back: reopen {names} (Alt+Left)"
    live.back()
    assert live.places() == before and live.tree == tree and live.ids == ids and live.undos == undos
    assert not live.can("Back")
    assert live.seen("navigationForwardButton").property("tip") == f"Forward: close {names} (Alt+Right)"
    live.forward()
    assert not any(live.panel(one) for one in gone) and [live.rect(one) for one in stay] == held
    assert not live.can("Forward") and live.undos == undos + 1
    live.dock.undo()
    settle()
    assert live.places() == before and live.ids == ids
    live.sound()


def test_the_list_has_one_row_for_them(live):  # noqa: F811
    shape(live, "wide-stack")
    live.click("nav_Albums")
    pull(live, "queue", "left", SHUT)
    live.click("navigationBackButton", Qt.NoModifier, Qt.RightButton)
    assert rows(live) == ["Reopen Queue and Lyrics", "Songs"]
    live.click(live.row("Songs"))
    wait(200)
    assert live.tree == ["songs", ["queue", "lyrics"]]


def test_ctrl_closes_only_the_one_beside_it(live):  # noqa: F811
    shape(live, "grid")
    before = live.places()
    pull(live, "queue", "left", SHUT, keys=Qt.ControlModifier)
    assert not live.panel("queue") and all(map(live.panel, ("songs", "lyrics", "artwork")))
    assert live.seen("navigationBackButton").property("tip") == "Back: reopen Queue (Alt+Left)"
    live.back()
    assert live.places() == before
    live.sound()


def test_they_come_back_together_after_something_else_has_moved(live):  # noqa: F811
    shape(live, "grid")
    queue, artwork = live.rect("queue"), live.rect("artwork")
    pull(live, "queue", "left", SHUT)
    assert live.tree == ["songs", "lyrics"]
    live.drag("nav_Albums", live.edge("left"))
    assert live.tree == ["albums", ["songs", "lyrics"]]
    albums, undos = live.rect("albums"), live.undos
    live.back()
    assert live.undos == undos + 1, "both in one change"
    assert live.tree == ["albums", [["songs", "queue"], ["lyrics", "artwork"]]] and live.rect("albums") == albums
    for page, old, beside in (("queue", queue, "songs"), ("artwork", artwork, "lyrics")):
        assert live.rect(page)[3] == pytest.approx(old[3], abs=2)
        assert live.rect(beside)[2] == LEAST, "as wide as there is room for by now"
    live.sound()
    live.forward()
    assert live.tree == ["albums", ["songs", "lyrics"]]


def test_unsaved_edits_in_one_keep_them_all(live):  # noqa: F811
    shape(live, "wide-stack")
    live.drag("heading-songs", live.middle("lyrics"))
    live.link("songs", "editTrack", 1)
    live.vm("editVM").title = "Half typed"
    before, tree, undos = live.places(), live.tree, live.undos
    assert tree == ["lyrics", ["queue", "trackEditor"]]
    pull(live, "queue", "left", SHUT)
    assert live.places() == before and guard(live), "they are back at their sizes, and it asks"
    answer(live, False)
    assert live.tree == tree and live.places() == before and live.undos == undos
    assert live.vm("editVM").title == "Half typed"
    pull(live, "queue", "left", SHUT)
    answer(live, True)
    assert not guard(live) and live.tree == "lyrics" and live.undos == undos + 1
    live.back()
    assert live.tree == tree and live.places() == before


def test_two_editors_are_one_question(live):  # noqa: F811
    """Or the first would have lost its edits by the time the second was kept."""
    shape(live, "wide-stack")
    live.drag("heading-songs", live.middle("queue"))
    live.drag("nav_Albums", live.middle("lyrics"))
    live.link("albums", "editAlbum", 1)
    live.link("songs", "editTrack", 1)
    assert live.tree == ["queue", ["trackEditor", "albumEditor"]]
    track, album = live.vm("editVM"), live.vm("albumVM")
    track.title = "Half typed"
    album.name = "Also half"
    assert track.isDirty and album.isDirty
    pull(live, "trackEditor", "left", SHUT)
    answer(live, False)
    assert live.tree == ["queue", ["trackEditor", "albumEditor"]]
    assert track.title == "Half typed" and album.name == "Also half"
    pull(live, "trackEditor", "left", SHUT)
    answer(live, True)
    assert not guard(live) and live.tree == "queue"
    assert not track.isDirty and not album.isDirty


def test_back_waits_until_there_is_room_for_them_all(live):  # noqa: F811
    """One of the two would fit, but that is not what was closed."""
    shape(live, "wide-stack")
    pull(live, "queue", "left", SHUT)
    live.drag("nav_Albums", live.side("songs", "bottom"))
    live.drag("nav_Artists", live.side("albums", "bottom"))
    assert live.tree == ["songs", "albums", "artists"]
    assert LEAST * 3 < live.dock.height() < LEAST * 4
    assert not live.can("Back")
    live.dock.undo()
    settle()
    assert live.tree == ["songs", "albums"]
    live.back()
    assert live.tree == [["songs", ["queue", "lyrics"]], "albums"]
    live.sound()


def test_forward_never_closes_the_last_ones(live):  # noqa: F811
    """Undo can go back to before the panel that would be left was there."""
    live.lay("queue", "lyrics")
    live.drag("heading-lyrics", live.side("queue", "bottom"))
    live.drag("nav_Songs", live.edge("left"))
    assert live.tree == ["songs", ["queue", "lyrics"]]
    pull(live, "queue", "left", SHUT)
    assert live.tree == "songs"
    live.back()
    assert live.can("Forward")
    live.dock.undo()
    settle()
    assert live.tree == ["queue", "lyrics"]
    assert not live.can("Forward")


def test_the_last_panel_stays(live):  # noqa: F811
    live.lay("songs", "queue")
    pull(live, "songs", "right", SHUT)
    assert live.tree == "queue"
    whole = live.places()
    y = live.window.height() // 2
    left = live.dock.mapToScene(live.dock.boundingRect().topLeft()).toPoint().x()
    QTest.mousePress(live.window, Qt.LeftButton, Qt.NoModifier, QPoint(left + 20, y))
    QTest.mouseMove(live.window, QPoint(left + 700, y))
    live.let_go(QPoint(left + 700, y))
    assert live.tree == "queue" and live.places() == whole


def test_nothing_is_saved_during_a_pull(live):  # noqa: F811
    live.lay("songs", "queue")
    live.saved()
    writes = []
    live.settings.valueChanged.connect(lambda key: writes.append(key) if key == WORKSPACE else None)
    end = pull(live, "songs", "right", SHUT, release=False)
    wait(400)
    assert not writes
    let_go(live, end)
    assert len(writes) == 1
    assert len(live.saved()["shows"]) == 1


def test_the_panels_beside_it_are_told_while_it_springs_back(live):  # noqa: F811
    """So that artwork waits for its last size, as it does for the sidebar."""
    def moving():
        return ask(live, "LiveResize.active")
    ask(live, "Appearance.reducedMotion = false")
    live.lay("songs", "queue")
    end = pull(live, "songs", "right", 100, release=False)
    assert moving()
    QTest.mouseRelease(live.window, Qt.LeftButton, Qt.NoModifier, end)
    assert live.dock.property("settling") and moving()
    wait(500)
    assert not moving()
