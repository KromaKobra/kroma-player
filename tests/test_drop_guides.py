"""What is drawn over the panels while something is dragged.

The outline of where it will land, and an icon on each side of the window for a panel
along all of it. That a drop does what they say is in test_arranging.py. The window is
opened with less motion, as in the other tests, and `moving` is for the ones about it.
"""

from PySide6.QtCore import QObject, QPoint, Qt, QUrl
from PySide6.QtQml import QQmlComponent
from PySide6.QtTest import QTest
import pytest

from app.gui.quilt import runtime_root
from nocturne_shell import wait
from test_panels import live  # noqa: F401
from test_quilt_shell import compiled  # noqa: F401
from test_tile_size import backend  # noqa: F401

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")

SIDES = ["left", "right", "top", "bottom"]


def icons(live):
    """The icons there are, by side, and whether each is lit."""
    found = {side: live.item("fullEdge-" + side) for side in SIDES}
    return {side: icon.property("lit") for side, icon in found.items() if icon.isVisible()}


@pytest.fixture
def moving(live):
    """The app's own motion, which is on for most people."""
    probe = QQmlComponent(live.engine)
    probe.setData(b"import QtQuick\nimport App\nQtObject { property QtObject prefs: Appearance }", QUrl())
    held = probe.create()
    prefs = held.property("prefs")
    prefs.setProperty("reducedMotion", False)
    yield live
    prefs.setProperty("reducedMotion", True)


def track(marker):
    """Every place a marker is drawn at from now on, as its left edge."""
    seen = []
    marker.xChanged.connect(lambda: seen.append(marker.x()))
    return seen


def until(done):
    for _ in range(300):
        if done():
            return
        wait(10)
    raise AssertionError("it never came to rest")


@pytest.mark.parametrize("what", ["heading-songs", "nav_Lyrics"])
def test_each_side_of_the_window_has_an_icon_during_a_drag(live, what):
    live.lay("songs", "queue")
    assert icons(live) == {}
    live.drag(what, live.middle("queue"), release=False)
    assert icons(live) == dict.fromkeys(SIDES, False)
    width, height = live.dock.width(), live.dock.height()
    centers = {side: live.at(live.item("fullEdge-" + side)) - live.dock.mapToScene(QPoint(0, 0)).toPoint()
               for side in SIDES}
    assert all(abs(centers[side].y() - height / 2) <= 1 for side in ("left", "right"))
    assert all(abs(centers[side].x() - width / 2) <= 1 for side in ("top", "bottom"))
    assert centers["left"].x() == centers["top"].y() < 40
    assert abs(width - centers["right"].x() - centers["left"].x()) <= 1
    assert abs(height - centers["bottom"].y() - centers["top"].y()) <= 1
    live.let_go(live.middle("queue"))
    assert icons(live) == {}


@pytest.mark.parametrize("side", SIDES)
def test_the_icon_under_the_pointer_lights_up(live, side):
    live.lay("home", "queue", "songs")
    live.drag("nav_Lyrics", live.edge(side), release=False)
    assert icons(live) == {one: one == side for one in SIDES}
    assert live.outline[1] == ("Full height" if side in ("left", "right") else "Full width")


def test_only_the_icon_is_for_the_whole_side(live):
    """The rest of the window's edge belongs to the panel that is there."""
    live.lay("songs", "queue")
    at = live.dock.mapToScene(QPoint(4, round(live.dock.height() * .3))).toPoint()
    live.drag("nav_Lyrics", at, release=False)
    assert live.outline[1] == "Left of Songs"
    assert icons(live) == dict.fromkeys(SIDES, False)


def test_a_panel_with_nowhere_to_go_has_no_icons(live):
    live.lay("songs")
    live.drag("heading-songs", live.middle("songs"), release=False)
    assert icons(live) == {} and live.outline is None
    live.let_go(live.middle("songs"))
    live.drag("nav_Songs", live.middle("songs"), release=False)
    assert icons(live) == {}, "the same panel, by its page"
    live.let_go(live.middle("songs"))
    live.drag("nav_Queue", live.middle("songs"), release=False)
    assert icons(live) == dict.fromkeys(SIDES, False)


def test_escape_takes_the_guides_away(live):
    live.lay("songs", "queue")
    live.drag("nav_Lyrics", live.edge("left"), release=False)
    assert live.outline and icons(live)
    live.key(Qt.Key_Escape)
    assert live.outline is None and icons(live) == {}


def test_the_outline_glides_from_one_place_to_the_next(moving):
    live = moving
    live.lay("songs", "queue")
    marker = live.item("dropPreview")
    first, second = live.rect("songs")[0], live.rect("queue")[0]
    live.drag("nav_Lyrics", live.middle("queue"), release=False)
    until(lambda: marker.opacity() == 1 and live.outline[0] == live.rect("queue"))
    places = track(marker)
    QTest.mouseMove(live.window, live.middle("songs"))
    until(lambda: live.outline[0] == live.rect("songs"))
    assert len([x for x in places if first + 1 < x < second - 1]) > 1, places


def test_the_outline_comes_and_goes_in_place(moving):
    live = moving
    live.lay("songs", "queue")
    marker = live.item("dropPreview")
    faded = []
    marker.opacityChanged.connect(
        lambda: faded.append((marker.opacity(), marker.x(), marker.property("label"))))
    spot = live.rect("queue")[0], "Swap with Queue"
    # Picked up over its own panel, where there is nothing to show yet.
    live.drag("heading-songs", live.middle("songs"), release=False)
    assert not marker.isVisible()
    for _ in range(2):
        QTest.mouseMove(live.window, live.middle("queue"))
        until(lambda: marker.opacity() == 1)
        QTest.mouseMove(live.window, live.middle("songs"))
        until(lambda: not marker.isVisible())
    assert len([one for one in faded if 0 < one[0] < 1]) > 3
    assert {one[1:] for one in faded} == {spot}


def test_with_less_motion_the_guides_are_there_at_once(live):
    live.lay("songs", "queue")
    marker = live.item("dropPreview")
    live.drag("nav_Lyrics", live.middle("songs"), release=False)
    places = track(marker)
    QTest.mouseMove(live.window, live.middle("queue"))
    assert places == [live.rect("queue")[0]]
    QTest.keyClick(live.window, Qt.Key_Escape)
    assert not marker.isVisible() and icons(live) == {}


def test_the_guides_have_rounded_corners(live):
    live.lay("songs", "queue")
    live.drag("nav_Lyrics", live.middle("queue"), release=False)
    faces = [live.item(name).findChild(QObject, "face") for name in ("dropPreview", "openPreview")]
    faces += [live.item("fullEdge-" + side) for side in SIDES]
    # What flashes when a page is on screen already comes right after its hint.
    faces += [live.item("outline-queue")]
    assert all(face.property("radius") > 4 for face in faces)
