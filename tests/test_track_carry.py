"""Picking tracks up by dragging them sideways, and letting go of them again.

What a drag is, is decided by the way the hand goes first. See test_track_sweep for the
other way, and for the hand itself.
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import QCoreApplication, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QInputDevice, QWheelEvent
from PySide6.QtQml import QQmlComponent, qmlContext, qmlEngine
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest

from app.gui.nocturne import gui_root
from nocturne_shell import wait
from test_album_search_rows import backend  # noqa: F401 (fixture)
from test_grid_selection_qml import grid  # noqa: F401 (fixture)
from test_panels import live as panels  # noqa: F401 (fixture)
from test_play_from_lists import lists  # noqa: F401 (fixture)
from test_player_bar import _run, bar  # noqa: F401 (fixture)
from test_queue_panel import queue  # noqa: F401 (fixture)
from test_quilt_music_panels import below
from test_quilt_navigation import js
from test_quilt_shell import compiled  # noqa: F401 (fixture)
from test_tab_navigation import app  # noqa: F401 (fixture)
from test_track_selection_qml import table  # noqa: F401 (fixture)
from test_track_sweep import ROW, X, Hand, swept  # noqa: F401 (fixture)

SIDEWAYS = [QPointF(-60, 0), QPointF(60, 0)]
UPRIGHT = [QPointF(0, -70), QPointF(0, 70)]
KEY = "application/x-kroma-tracks"


class Carried:
    """What is being carried, and how it is drawn in one window."""

    def __init__(self, window, engine):
        self.window, self.engine = window, engine
        self.drag = engine.singletonInstance("App", "TrackDrag")

    @property
    def what(self):
        return js(self.drag.property("carried"))

    @property
    def uids(self):
        return self.what and [int(uid) for uid in self.what["uids"]]

    @property
    def stack(self):
        found, = self.window.findChildren(QQuickItem, "carriedTracks")
        return found

    @property
    def pile(self):
        return self.stack.findChild(QQuickItem, "carriedPile")

    def cover(self, n):
        return next(i for i in below(self.pile) if i.objectName() == f"carriedCover{n}")

    @property
    def covers(self):
        return sum(i.isVisible() for i in below(self.pile) if "carriedCover" in i.objectName())

    @property
    def number(self):
        badge = self.stack.findChild(QQuickItem, "carriedNumber")
        return badge.property("count") if badge.isVisible() else None


class Held:
    """A table on its own, a hand, and the covers in the same window."""

    def __init__(self, table):  # noqa: F811
        self.root, self.list, self.model, self.row, _, self.select, self.settle = table
        self.root.window().requestActivate()
        self.root.window().resize(900, 420)
        self.settle()
        self.hand = Hand(self.root)
        self.window = self.root.window()
        self.engine = qmlEngine(self.root)
        self.add("import App\nimport 'components/tracks'\nCarriedTracks { }")
        self.carried = Carried(self.window, self.engine)

    def add(self, source):
        component = QQmlComponent(self.engine)
        component.setData(("import QtQuick\n" + source).encode(),
                          QUrl.fromLocalFile(str(gui_root() / "Harness.qml")))
        made = component.create(qmlContext(self.window) or self.engine.rootContext())
        assert made is not None, component.errorString()
        made.setParent(self.window)
        made.setParentItem(self.window.contentItem())
        self.settle()
        return made

    def pull(self, row, by, modifiers=Qt.NoModifier):
        """Press on a row and drag. The button stays down."""
        self.hand.press(self.hand.middle(row), modifiers)
        self.hand.move(self.hand.at + by)

    def dim(self, row):
        """How faint a row is drawn."""
        drawn = self.row(row)
        card = drawn.findChild(QQuickItem, "entrySelectionBackground").parentItem()
        return round(card.opacity(), 2)

    @property
    def mode(self):
        gestures, = [i for i in self.root.childItems() if i.property("startEdge") is not None]
        return gestures.property("mode")


@pytest.fixture
def held(table):  # noqa: F811
    made = Held(table)
    yield made
    assert made.carried.what is None, "a drag was left behind"


# ------------------------------------------------------------- what is picked up


@pytest.mark.parametrize("by", SIDEWAYS)
def test_sideways_picks_up_one_track(held, by):
    held.select(5)
    held.pull(2, by)
    assert held.carried.uids == [1002]
    assert held.carried.what["trackIds"] == [held.model.trackIdAt(2)]
    assert held.model.selectedRows() == [5]
    held.hand.release()
    assert held.model.selectedRows() == [5]


@pytest.mark.parametrize("by", SIDEWAYS + UPRIGHT)
def test_a_selected_track_brings_the_others(held, by):
    held.select(4, 1, 3)
    held.pull(3, by)
    # In the order of the list, whatever they were picked in and wherever the hand is.
    assert held.carried.uids == [1001, 1003, 1004]
    held.hand.release()
    assert held.model.selectedRows() == [1, 3, 4]


def test_a_selected_track_alone_is_picked_up_too(held):
    held.select(3)
    held.pull(3, QPointF(0, 70))
    assert held.carried.uids == [1003]
    held.hand.release()


def test_a_click_just_before_does_not_undo_the_selection(held):
    """The first click on a track that is selected takes a moment to deselect it."""
    held.hand.click(3)
    held.hand.click(3)
    held.pull(3, QPointF(60, 0))
    QTest.qWait(400)
    assert held.model.selectedRows() == [3]
    held.hand.release()


def test_ctrl_up_and_down_selects_from_a_selected_track_too(held):
    held.select(2)
    held.pull(2, QPointF(0, 3 * ROW), Qt.ControlModifier)
    assert held.carried.what is None
    held.hand.release()
    assert held.model.selectedRows() == [2, 3, 4, 5]


def test_a_drag_stays_what_it_started_as(held):
    held.pull(1, QPointF(60, 0))
    held.hand.move(held.hand.at + QPointF(0, 3 * ROW))
    assert held.carried.uids == [1001]
    held.hand.release()
    assert held.model.selectedRows() == []

    held.pull(1, QPointF(0, ROW))
    held.hand.move(held.hand.at + QPointF(300, ROW))
    assert held.carried.what is None
    held.hand.release()
    assert held.model.selectedRows() == [1, 2, 3]


def test_what_is_not_in_the_library_stays(held):
    track = held.model.trackIdAt(0)
    held.model.set_ids([track, 0, track, 0, track], uids=[1000, 1001, 1002, 1003, 1004])
    held.settle()
    held.pull(1, QPointF(60, 0))
    assert held.carried.what is None and held.mode == "none"
    held.hand.release()
    assert held.model.selectedRows() == []

    held.select(0, 1, 2)
    held.pull(1, QPointF(60, 0))
    assert held.carried.uids == [1000, 1002]
    held.hand.release()


def test_up_and_down_selects_from_a_track_that_cannot_be_picked_up(held):
    held.model.set_ids([0] * 5, uids=[1000, 1001, 1002, 1003, 1004])
    held.settle()
    held.select(1)
    held.pull(1, QPointF(0, 2 * ROW))
    held.hand.release()
    assert held.model.selectedRows() == [1, 2, 3]


def test_the_space_below_the_last_row_picks_nothing_up(held):
    held.model.set_ids(list(held.model._ids)[:3], uids=[1000, 1001, 1002])
    held.settle()
    held.select(2)
    for by in SIDEWAYS + UPRIGHT[1:]:
        held.hand.press(QPointF(X, 300))
        held.hand.move(held.hand.at + by)
        assert held.carried.what is None
        held.hand.release()


@pytest.mark.parametrize("kind", ["songs", "album", "artist", "playlist", "queue", "search"])
def test_every_page_says_where_its_tracks_are_from(lists, kind):  # noqa: F811
    lists.queue.appendEntries([{"id": id} for id in lists.ids[:4]])
    songs = lists.open(kind)
    hand, carried = Hand(lists.table), Carried(lists.window, qmlEngine(lists.table))
    hand.press(hand.middle(1))
    hand.move(hand.at + QPointF(60, 0))
    assert carried.what["trackIds"] == [songs[1]]
    entry, = carried.what["entries"]
    assert entry == js(_run(lists.table, f"entriesFor([{songs[1]}])"))[0]
    assert entry["id"] == songs[1] and entry["sourceType"]
    hand.release()
    assert carried.what is None


# ------------------------------------------------------------------ how it looks


@pytest.mark.parametrize("rows, covers, number", [
    ([2], 1, None), ([2, 3], 2, 2), (range(40), 3, 40)])
def test_the_stack_shows_how_many(held, rows, covers, number):
    held.select(*rows)
    held.pull(2, QPointF(60, 0))
    assert held.carried.covers == covers and held.carried.number == number
    held.hand.release()


def test_the_covers_are_those_of_the_nearest_tracks(held):
    """The one in the hand first. The others are likely to be on screen, too."""
    held.select(0, 4, 5, 80)
    held.pull(4, QPointF(60, 0))
    title = held.row(4).property("title")
    assert [cover["title"] for cover in held.carried.what["covers"]] == [title] * 3
    held.hand.release()
    held.select(4, 80, 90)
    held.pull(4, QPointF(60, 0))
    assert [cover["title"] for cover in held.carried.what["covers"]] == [title, "", ""]
    held.hand.release()


def test_it_follows_the_pointer(held):
    held.pull(2, QPointF(60, 0))
    for by in (QPointF(0, 0), QPointF(35, 90), QPointF(-200, -120)):
        held.hand.move(held.hand.at + by)
        at = held.carried.stack.mapToScene(QPointF(14, 14))
        assert (at - QPointF(held.hand._point(held.hand.at))).manhattanLength() < 2
    assert held.carried.stack.width() == held.carried.stack.height() == ROW
    assert held.carried.cover(0).rotation() == 6
    held.hand.release()


def test_what_was_picked_up_is_dimmed(held):
    held.select(1, 3)
    held.pull(3, QPointF(60, 0))
    QTest.qWait(350)
    assert [held.dim(row) for row in range(5)] == [1, .45, 1, .45, 1]
    # It is the track that is dim, wherever its row goes.
    held.model.insert(0, 2000)
    QTest.qWait(350)
    assert [held.dim(row) for row in range(5)] == [1, 1, .45, 1, .45]
    held.hand.release()
    QTest.qWait(350)
    assert {held.dim(row) for row in range(5)} == {1}


def test_nothing_under_it_lights_up(held):
    """A row that did would seem to be where the tracks go."""
    row = held.row(4)
    card = row.findChild(QQuickItem, "entrySelectionBackground")
    QTest.mouseMove(held.window, held.hand._point(held.hand.middle(4)))
    QTest.qWait(250)
    lit = card.property("color")
    QTest.mouseMove(held.window, held.hand._point(held.hand.middle(2)))
    QTest.qWait(250)
    plain = card.property("color")
    assert lit != plain
    held.pull(2, QPointF(60, 0))
    held.hand.move(held.hand.middle(4))
    QTest.qWait(250)
    assert card.property("color") == plain
    held.hand.release()
    QTest.mouseMove(held.window, held.hand._point(held.hand.at + QPointF(5, 0)))
    QTest.qWait(250)
    assert card.property("color") == lit


def test_it_is_drawn_over_everything(lists):  # noqa: F811
    lists.open("songs")
    hand, carried = Hand(lists.table), Carried(lists.window, qmlEngine(lists.table))
    bars = [lists.window.property("menuBar"), lists.window.property("footer"),
            *(i for i in below(lists.window.contentItem()) if i.objectName() == "navRail")]
    assert len(bars) == 3 and all(bars)
    before = lists.window.grabWindow()
    hand.press(hand.middle(1))
    hand.move(hand.at + QPointF(60, 0))
    for part in bars:
        middle = part.mapToScene(QPointF(part.width() * .5, part.height() * .5))
        hand.move(hand.list.mapFromScene(middle), 20)
        wait(60)
        shot = lists.window.grabWindow()
        centre = carried.cover(0).mapToScene(QPointF(29, 29)).toPoint()
        spots = [(centre.x() + dx, centre.y() + dy) for dx in (-15, 0, 15) for dy in (-15, 0, 15)]
        spots = [(x, y) for x, y in spots if 0 <= y < shot.height()]
        changed = [before.pixelColor(*at) != shot.pixelColor(*at) for at in spots]
        assert sum(changed) >= len(changed) - 1, part
    hand.release()


# ------------------------------------------------------------------ letting go


def test_it_goes_back_to_where_it_was_picked_up(held):
    held.pull(2, QPointF(200, 0))
    start = QPointF(held.hand._point(held.hand.middle(2)))
    held.hand.release()
    assert held.carried.what is None and held.carried.stack.isVisible()
    QTest.qWait(500)
    assert not held.carried.stack.isVisible()
    assert (held.carried.stack.mapToScene(QPointF(14, 14)) - start).manhattanLength() < 2


def test_without_motion_it_is_gone_at_once(held):
    theme = held.engine.singletonInstance("App", "Appearance")
    theme.setProperty("reducedMotion", True)
    try:
        held.pull(2, QPointF(200, 0))
        assert held.carried.stack.isVisible()
        held.hand.release()
        QTest.qWait(30)
        assert not held.carried.stack.isVisible()
    finally:
        theme.setProperty("reducedMotion", False)


def place(held):
    """Somewhere that takes tracks: the right half of the window."""
    return held.add(f"""
        DropArea {{
            objectName: "place"; x: 600; width: 300; height: 420; keys: ["{KEY}"]
            property int dropped: 0
            onDropped: drop => {{ dropped++; drop.accept() }}
        }}""")


def test_letting_go_drops_it_where_it_is(held):
    area = place(held)
    held.pull(2, QPointF(100, 0))
    QTest.qWait(300)
    assert not area.property("containsDrag") and round(held.carried.pile.opacity(), 2) == .6
    held.hand.move(QPointF(700, held.hand.at.y()))
    QTest.qWait(300)
    assert area.property("containsDrag") and held.carried.pile.opacity() == 1
    held.hand.release()
    assert area.property("dropped") == 1 and held.carried.what is None
    QTest.qWait(400)
    assert not held.carried.stack.isVisible() and not area.property("containsDrag")


def another_button(held):
    QTest.mousePress(held.window, Qt.RightButton, Qt.NoModifier, held.hand._point(held.hand.at))
    QTest.mouseRelease(held.window, Qt.RightButton, Qt.NoModifier, held.hand._point(held.hand.at))


@pytest.mark.parametrize("stop", [
    lambda held: held.hand.escape(),
    another_button,
    lambda held: held.root.setVisible(False),
], ids=["escape", "another button", "hidden"])
def test_a_drag_that_is_stopped_drops_nothing(held, stop):
    area = place(held)
    held.select(2, 4)
    held.pull(2, QPointF(300, 0))
    assert area.property("containsDrag")
    stop(held)
    assert held.carried.what is None and not area.property("containsDrag")
    # The button is still down, and picks nothing up until it is pressed again.
    held.hand.move(held.hand.at - QPointF(200, 60))
    held.hand.move(held.hand.at + QPointF(200, 60))
    assert held.carried.what is None
    held.hand.release()
    assert area.property("dropped") == 0
    assert held.model.selectedRows() == [2, 4]
    held.root.setVisible(True)
    held.settle()
    held.pull(1, QPointF(60, 0))
    assert held.carried.uids == [1001]
    held.hand.release()


def test_escape_and_letting_go_change_nothing(lists):  # noqa: F811
    lists.queue.appendEntries([{"id": id} for id in lists.ids[:4]])
    songs, entries = lists.open("playlist"), lists.entries()
    hand, carried = Hand(lists.table), Carried(lists.window, qmlEngine(lists.table))
    lists.select(1, 2)
    selected = js(_run(lists.table, "selectedTrackIds()"))
    for escape in (True, False):
        hand.press(hand.middle(2))
        # Above the list, where nothing takes them. The playlist itself would move them.
        hand.move(QPointF(hand.at.x() + 200, hand.at.y()))
        hand.move(QPointF(hand.at.x(), -80))
        assert carried.what["trackIds"] == songs[1:3]
        if escape:
            hand.escape()
        hand.release()
        assert carried.what is None
        assert lists.shows() == songs and lists.entries() == entries
        assert js(_run(lists.table, "selectedTrackIds()")) == selected


# -------------------------------------------------------- the list during a drag


def test_the_page_goes_away_during_a_drag(panels):  # noqa: F811
    panels.lay("songs", "queue")
    carried = Carried(panels.window, panels.engine)

    def pick_up():
        rows, = [i for i in below(panels.window.contentItem()) if i.objectName() == "trackList"
                 and i.isVisible() and i.parentItem().property("mode") == "queue"]
        hand = Hand(rows.parentItem())
        hand.press(QPointF(150, 1.5 * ROW + 40))
        hand.move(hand.at - QPointF(60, 0))
        assert len(carried.uids) == 1
        return hand

    hand = pick_up()
    # Another page in its panel, as a key does it, and then the panel itself.
    panels.link("queue", "goLibrary", 1)
    if carried.what:
        panels.show("lyrics")
    hand.release()
    assert carried.what is None
    panels.lay("songs", "queue")
    hand = pick_up()
    panels.close("queue")
    wait(400)
    assert carried.what is None
    hand.release()
    panels.lay("songs", "queue")
    pick_up().release()
    assert carried.what is None


def test_a_carried_track_is_deleted(held):
    held.select(1, 2)
    held.pull(2, QPointF(100, 0))
    held.model.remove(2)
    held.settle()
    held.hand.move(held.hand.at + QPointF(30, 30))
    # Whoever takes them leaves out what is no longer in the library.
    assert held.carried.uids == [1001, 1002]
    held.hand.release()


def test_the_queue_moves_on_during_a_drag(queue):  # noqa: F811
    queue.play(3, added=2)
    hand, carried = Hand(queue.table), Carried(queue.table.window(), qmlEngine(queue.table))
    uid = queue.vm.uidAt(2)
    hand.press(hand.middle(2))
    hand.move(hand.at + QPointF(60, 0))
    queue.player.next()
    queue.settle()
    assert carried.uids == [uid] and queue.vm.uidAt(1) == uid
    hand.release()
    assert carried.what is None


def test_the_number_picks_nothing_up(queue):  # noqa: F811
    """It moves the row and pulls it out of the list, and that is all it does."""
    queue.play(3, added=2)
    hand, carried = Hand(queue.table), Carried(queue.table.window(), qmlEngine(queue.table))
    grip = QPointF(_run(queue.table, "sideMargin") + 10, hand.middle(4).y())
    for by in (QPointF(60, 0), QPointF(0, ROW)):
        hand.press(grip)
        hand.move(grip + by)
        assert _run(queue.table, "_dragRows.length") == 1
        assert carried.what is None
        hand.move(grip)
        hand.release()
        QTest.qWait(400)


# ----------------------------------------------------------------------- tiles


@pytest.fixture
def tiles(grid):  # noqa: F811
    root, view, model, cell, _, select, settle = grid
    made = Held((root, root.findChild(QQuickItem, "trackList"), model, None, None, select, settle))
    root.window().resize(900, 600)
    settle()

    # No way back from here to `made`. The engine is in it, and has to go when the test is
    # over, on this thread, not whenever the next thread to collect garbage finds it.
    rows = made.list

    def middle(index):
        tile = cell(index)
        return rows.mapFromItem(tile, QPointF(tile.width() / 2, tile.height() / 3))
    made.hand.middle = middle
    made.cell, made.view = cell, view
    yield made
    assert made.carried.what is None


def test_no_tile_under_it_lights_up(tiles):
    held, tile = tiles, tiles.cell(1)
    face = tile.findChild(QQuickItem, "entrySelectionBackground")
    plain = face.property("color")
    held.pull(0, QPointF(60, 0))
    held.hand.move(held.hand.middle(1))
    QTest.qWait(100)
    assert face.property("color") == plain
    held.hand.release()
    QTest.mouseMove(held.window, held.hand._point(held.hand.at + QPointF(5, 0)))
    QTest.qWait(100)
    assert face.property("color") != plain


@pytest.mark.parametrize("by", SIDEWAYS + UPRIGHT)
def test_a_tile_is_picked_up_in_every_direction(tiles, by):
    top = tiles.view.property("contentY")
    tiles.pull(1, by)
    assert tiles.carried.uids == [1001] and tiles.model.selectedRows() == []
    QTest.qWait(350)
    assert round(tiles.cell(1).opacity(), 2) == .45 and tiles.cell(2).opacity() == 1
    assert tiles.view.property("contentY") == top
    tiles.hand.release()
    tiles.select(0, 1, 5)
    tiles.pull(1, by)
    assert tiles.carried.uids == [1000, 1001, 1005]
    tiles.hand.release()


def test_a_tile_is_clicked_as_before(tiles):
    played = []
    tiles.root.rowActivated.connect(lambda row, track: played.append(row))
    tiles.hand.click(1)
    assert tiles.model.selectedRows() == [1]
    tiles.hand.click(2, Qt.ControlModifier)
    assert tiles.model.selectedRows() == [1, 2]
    QTest.mouseDClick(tiles.window, Qt.LeftButton, Qt.NoModifier,
                      tiles.hand._point(tiles.hand.middle(0)))
    assert played == [0]


def test_beside_the_tiles_nothing_is_picked_up(tiles):
    tiles.model.set_ids(list(tiles.model._ids)[:1], uids=[1000])
    tiles.settle()
    tiles.hand.press(tiles.hand.middle(0) + QPointF(400, 0))
    tiles.hand.move(tiles.hand.at + QPointF(60, 60))
    assert tiles.carried.what is None
    tiles.hand.release()


def test_the_wheel_and_a_finger_scroll_the_tiles(tiles):
    at = QPointF(450, 300)
    QCoreApplication.sendEvent(tiles.window, QWheelEvent(
        at, tiles.window.mapToGlobal(at), QPoint(), QPoint(0, -240), Qt.NoButton, Qt.NoModifier,
        Qt.NoScrollPhase, False))
    QTest.qWait(500)
    by_wheel = tiles.view.property("contentY")
    assert by_wheel > 50
    device = QTest.createTouchDevice(QInputDevice.DeviceType.TouchScreen)
    QTest.touchEvent(tiles.window, device).press(0, QPoint(450, 500))
    for y in range(490, 200, -10):
        QTest.touchEvent(tiles.window, device).move(0, QPoint(450, y))
        QTest.qWait(8)
    assert tiles.carried.what is None
    QTest.touchEvent(tiles.window, device).release(0, QPoint(450, 210))
    assert tiles.view.property("contentY") > by_wheel + 100


def test_a_tile_right_after_the_wheel(tiles):
    """The view is still moving. The tile that was pressed is the one picked up."""
    _run(tiles.view, "flick(0, -6000)")
    for _ in range(100):
        if tiles.view.property("contentY") > 50:
            break
        QTest.qWait(5)
    assert tiles.view.property("moving") and tiles.view.property("contentY") > 50
    at = QPointF(450, 300)
    tiles.hand.press(at)
    assert not tiles.view.property("moving"), "a press stops it"
    inside = tiles.view.mapFromItem(tiles.list, at)
    row = int(_run(tiles.view, f"indexAt({inside.x()} + contentX, {inside.y()} + contentY)"))
    tiles.hand.move(at + QPointF(60, 0))
    assert row > 0 and tiles.carried.uids == [1000 + row]
    tiles.hand.release()
