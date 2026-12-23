"""Dragging a panel or a page out of its window, into another one or onto the desktop.

As the pointer leaves the window, Kroma gives the drag to the desktop. There is none in
these tests, so they send the events it would. `scripts/check-window-drag` does it with a
real pointer.
"""
import pytest
import shiboken6
from PySide6.QtCore import QCoreApplication, QMimeData, QPoint, QPointF, Qt
from PySide6.QtGui import QDragEnterEvent, QDragLeaveEvent, QDragMoveEvent, QDropEvent
from PySide6.QtTest import QTest

from app.gui.quilt import runtime_root
from nocturne_shell import wait
from test_panels import js
from test_quilt_music_panels import below, settle
from test_quilt_shell import WORKSPACE, compiled  # noqa: F401
from test_quilt_windows import live, together  # noqa: F401
from test_tile_size import backend  # noqa: F401

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")

KIND = "application/x-kroma-panel"


class Desktop:
    """What the desktop does with a drag it has been given."""

    def __init__(self, live, kind=KIND, action=Qt.MoveAction):  # noqa: F811
        self.live, self.under, self.dropped, self.action = live, None, False, action
        self.data = QMimeData()
        self.data.setData(kind, b"")

    def _send(self, make, win, at):
        event = make(at, self.action, self.data, Qt.LeftButton, Qt.NoModifier)
        event.setDropAction(Qt.IgnoreAction)
        event.ignore()
        QCoreApplication.sendEvent(win, event)
        wait(10)
        return event.isAccepted()

    def over(self, win, at):
        """The pointer is over a window now, or over none."""
        if self.under and self.under is not win:
            QCoreApplication.sendEvent(self.under, QDragLeaveEvent())
        if win:
            if self.under is not win:
                self._send(QDragEnterEvent, win, at)
            self._send(QDragMoveEvent, win, at)
        self.under = win
        wait(10)

    def drop(self, win, at):
        self.over(win, at)
        self.dropped = self._send(lambda at, *rest: QDropEvent(QPointF(at), *rest), win, at)
        self.release()

    def release(self):
        QTest.mouseRelease(self.source, Qt.LeftButton, Qt.NoModifier, self.start)

    def carry(self, win, name, *steps):
        """Picks something up, takes it out of its window, and goes on from there."""
        item = self.live.find(win, name)
        grip = item if item.metaObject().indexOfSignal("handedOver()") >= 0 else next(
            i for i in below(item) if i.metaObject().indexOfSignal("handedOver()") >= 0)
        self.source, self.start = win, self.live.at(item, .3)
        given = []

        def go():
            given.append(True)
            for step in steps:
                step()

        grip.handedOver.connect(go)
        QTest.mousePress(win, Qt.LeftButton, Qt.NoModifier, self.start)
        QTest.mouseMove(win, self.start + QPoint(30, 4))
        assert self.live.dock.property("carried") and not given
        QTest.mouseMove(win, QPoint(win.width() + 40, 200))
        settle()
        grip.handedOver.disconnect(go) if shiboken6.isValid(grip) else None
        assert given == [True]
        assert not self.live.dock.property("carried")
        QTest.mouseRelease(win, Qt.LeftButton, Qt.NoModifier, self.start) if shiboken6.isValid(win) else None
        settle()


def guides(live, win):  # noqa: F811
    """What is drawn over the panels of a window: the icons, and what letting go would do."""
    seen = {i.objectName(): i for i in below(win.contentItem()) if i.isVisible() and i.opacity() > 0}
    outline = seen.get("dropPreview")
    return any(name.startswith("fullEdge") for name in seen), outline and outline.property("label")


def test_a_heading_dragged_to_another_window(live):  # noqa: F811
    live.lay("songs", "queue", "home", "albums")
    win = live.detach("queue")
    win.resize(900, 700)
    wait(20)
    panel = live.panel("home")
    undos = live.undos
    desktop = Desktop(live)
    # Beside a panel there.
    desktop.carry(live.window, "heading-home", lambda: desktop.drop(win, live.at(live.panel("queue"), .9, .5)))
    assert desktop.dropped and live.inside(win) == ["queue", "home"] and live.tree == ["songs", "albums"]
    assert live.panel("home") == panel and panel.window() == win and win.isActive()
    assert live.undos == undos + 1
    live.dock.undo()
    settle()
    assert live.inside(win) == ["queue"] and live.tree == ["songs", "home", "albums"]
    # Along a whole side of it.
    desktop.carry(live.window, "heading-home", lambda: desktop.over(win, live.at(live.panel("queue"))),
                  lambda: desktop.drop(win, live.at(live.find(win, "fullEdge-top"))))
    assert live.inside(win) == ["home", "queue"]
    home, queue = live.panel("home"), live.panel("queue")
    assert home.width() == queue.width() and live.at(home).y() < live.at(queue).y()
    live.dock.undo()
    settle()
    # And in place of one, which takes its place.
    undos = live.undos
    desktop.carry(live.window, "heading-home", lambda: desktop.drop(win, live.at(live.panel("queue"))))
    assert live.inside(win) == ["home"] and live.tree == ["songs", "queue", "albums"]
    assert live.undos == undos + 1
    live.everywhere()


def test_the_last_panel_of_a_window_dragged_home(live):  # noqa: F811
    live.lay("songs", "queue")
    win = live.detach("queue")
    desktop = Desktop(live)
    desktop.carry(win, "heading-queue", lambda: desktop.drop(live.window, live.at(live.panel("songs"), .9, .5)))
    assert not live.apart and not shiboken6.isValid(win) and live.tree == ["songs", "queue"]
    assert live.window.isActive()


def test_a_window_in_front_of_the_first_one(live):  # noqa: F811
    """There the pointer has not left the first one, and only the desktop knows."""
    live.lay("songs", "queue", "home")
    given, grip = [], live.find(live.window, "heading-home")
    grip.handedOver.connect(lambda: given.append(True))

    def pick_up():
        given.clear()
        start = live.at(grip, .3)
        QTest.mousePress(live.window, Qt.LeftButton, Qt.NoModifier, start)
        for by in range(20, 60, 10):
            QTest.mouseMove(live.window, start + QPoint(by, 4))
            wait(60)
        QTest.keyClick(live.window, Qt.Key_Escape)
        QTest.mouseRelease(live.window, Qt.LeftButton, Qt.NoModifier, start)
        settle()
        return bool(given)

    # With no other there is nothing it could be over.
    assert not pick_up()
    live.detach("queue")
    assert pick_up()
    assert live.tree == ["songs", "home"]


def test_a_sidebar_entry_dragged_to_another_window(live):  # noqa: F811
    live.lay("songs", "queue")
    win = live.detach("queue")
    win.resize(900, 700)
    wait(20)
    desktop = Desktop(live)
    desktop.carry(live.window, "nav_Lyrics", lambda: desktop.drop(win, live.at(live.panel("queue"), .5, .9)))
    assert live.inside(win) == ["queue", "lyrics"] and live.tree == "songs"
    desktop.carry(live.window, "nav_Albums", lambda: desktop.drop(win, live.at(live.panel("queue"))))
    assert live.inside(win) == ["albums", "lyrics"] and live.tree == "songs"
    live.everywhere()


def test_letting_go_outside_opens_a_window(live):  # noqa: F811
    live.lay("songs", "queue")
    desktop = Desktop(live)
    desktop.carry(live.window, "heading-queue", lambda: desktop.over(None, None), desktop.release)
    win, = live.apart
    assert live.inside(win) == ["queue"] and live.tree == "songs"
    desktop.carry(live.window, "nav_Lyrics", desktop.release)
    assert [live.inside(one) for one in live.apart] == [["queue"], ["lyrics"]] and live.tree == "songs"
    # One that is alone in its window has what it asks for.
    before = live.dock.snapshot().toVariant()["layout"]
    desktop.carry(win, "heading-queue", desktop.release)
    assert live.dock.snapshot().toVariant()["layout"] == before and len(live.apart) == 2
    live.everywhere()


def test_escape_outside_changes_nothing(live):  # noqa: F811
    """The desktop takes the key, and the button is still down."""
    live.lay("songs", "queue")
    win = live.detach("queue")
    before = live.dock.snapshot().toVariant()["layout"], live.undos
    desktop = Desktop(live)
    desktop.carry(live.window, "heading-songs", lambda: desktop.over(win, live.at(live.panel("queue"), .9, .5)),
                  lambda: desktop.over(None, None))
    assert (live.dock.snapshot().toVariant()["layout"], live.undos) == before
    assert guides(live, win) == (False, None) == guides(live, live.window)


def test_escape_over_another_window_changes_nothing(live):  # noqa: F811
    """X11 and Wayland then say that no button is down. They take it out of the window first."""
    live.lay("songs", "queue", "home")
    win = live.detach("queue")
    before = live.dock.snapshot().toVariant()["layout"], live.undos
    desktop = Desktop(live)

    def escape():
        desktop.release()
        QCoreApplication.sendEvent(win, QDragLeaveEvent())

    beside = live.at(live.panel("queue"), .9, .5)
    desktop.carry(live.window, "heading-home", lambda: desktop.over(win, beside), escape)
    assert (live.dock.snapshot().toVariant()["layout"], live.undos) == before
    # Taken on from there and let go of outside is something else.
    desktop.under = None
    desktop.carry(live.window, "heading-home", lambda: desktop.over(win, beside), lambda: desktop.over(None, None),
                  lambda: wait(100), desktop.release)
    assert [live.inside(one) for one in live.apart] == [["queue"], ["home"]]


def test_coming_back_into_the_first_window(live):  # noqa: F811
    live.lay("songs", "queue", "home")
    desktop = Desktop(live)
    desktop.carry(live.window, "heading-songs", lambda: desktop.over(None, None),
                  lambda: desktop.drop(live.window, live.at(live.panel("home"), .9, .5)))
    assert live.tree == ["queue", "home", "songs"] and not live.apart


@pytest.mark.parametrize("place", ["title", "sidebar", "divider"])
def test_a_place_that_takes_nothing(live, place):  # noqa: F811
    """It is still Kroma, so this is no letting go on the desktop."""
    live.lay("songs", "queue")
    win = live.detach("queue")
    before = live.dock.snapshot().toVariant()["layout"]
    where = {"title": (win, QPoint(200, 20)), "sidebar": (live.window, QPoint(40, 500)),
             "divider": (live.window, QPoint(600, live.window.height() - 10))}[place]
    desktop = Desktop(live)
    desktop.carry(live.window, "heading-songs", lambda: desktop.drop(*where))
    assert live.dock.snapshot().toVariant()["layout"] == before and live.apart == [win]


def test_the_guides_show_only_in_the_window_under_the_pointer(live):  # noqa: F811
    live.lay("songs", "queue", "home")
    win = live.detach("queue")
    win.resize(900, 700)
    wait(20)
    desktop, seen = Desktop(live), []

    def look():
        wait(200)
        seen.append((guides(live, live.window), guides(live, win)))

    desktop.carry(live.window, "heading-home", look,
                  lambda: desktop.over(win, live.at(live.panel("queue"), .9, .5)), look,
                  lambda: desktop.over(live.window, live.at(live.panel("songs"))), look,
                  lambda: desktop.over(None, None), look)
    none = False, None
    assert seen == [(none, none), (none, (True, "Right of Queue")), ((True, "Swap with Songs"), none), (none, none)]


def test_no_room_in_the_other_window(live):  # noqa: F811
    live.lay("songs", "queue", "home")
    win = live.detach("queue")
    win.resize(320, 480)
    wait(20)
    seen, desktop = [], Desktop(live)

    def look():
        wait(200)
        seen.append(guides(live, win)[1])

    desktop.carry(live.window, "heading-home", lambda: desktop.over(win, live.at(live.panel("queue"), .9, .5)), look,
                  lambda: desktop.drop(win, live.at(live.panel("queue"), .9, .5)))
    assert seen == ["No room"] and live.inside(win) == ["queue"] and live.tree == ["songs", "home"] and live.apart == [win]


@pytest.mark.parametrize("kind", ["text/plain", KIND])
def test_a_drag_from_another_program_is_ignored(live, kind):  # noqa: F811
    """Another Kroma's panel too."""
    live.lay("songs", "queue")
    win = live.detach("queue")
    before = live.dock.snapshot().toVariant()["layout"]
    desktop = Desktop(live, kind)
    for where in (win, live.window):
        at = QPoint(200, 300)
        assert not desktop._send(QDragEnterEvent, where, at)
        desktop._send(QDragMoveEvent, where, at)
        assert guides(live, where) == (False, None)
        assert not desktop._send(lambda at, *rest: QDropEvent(QPointF(at), *rest), where, at)
    settle()
    assert live.dock.snapshot().toVariant()["layout"] == before


@pytest.mark.parametrize("name, what", [("heading-queue", "queue"), ("nav_Lyrics", None)])
def test_a_drag_shows_what_it_is(live, name, what):  # noqa: F811
    """A small picture under the pointer, for the desktop to draw."""
    live.lay("songs", "queue")
    item = live.find(live.window, name)
    grip = item if what else next(i for i in below(item) if i.metaObject().indexOfSignal("handedOver()") >= 0)
    of, start = live.panel(what) if what else item, live.at(item, .3)
    QTest.mousePress(live.window, Qt.LeftButton, Qt.NoModifier, start)
    QTest.mouseMove(live.window, start + QPoint(30, 4))
    for _ in range(100):
        if grip.property("picture").isValid():
            break
        wait(20)
    assert grip.property("picture").isValid()
    drag, = (i for i in below(grip) if i.metaObject().indexOfProperty("picture") >= 0 and i is not grip)
    assert drag.width() <= 240 and drag.height() <= 180
    assert abs(drag.width() / drag.height() - of.width() / of.height()) < .1
    QTest.keyClick(live.window, Qt.Key_Escape)
    QTest.mouseRelease(live.window, Qt.LeftButton, Qt.NoModifier, start)
    settle()
    assert not grip.property("picture").isValid() and live.tree == ["songs", "queue"]
