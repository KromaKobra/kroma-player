"""Selecting tracks by dragging over them, with a real pointer on the real table.

What decides between selecting and anything else is the direction the hand goes in
first, so every drag here is a press and small steps, as a hand makes them.
"""
from __future__ import annotations

import time

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QPointF, Qt
from PySide6.QtGui import QInputDevice, QMouseEvent, QWheelEvent
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest

from test_album_search_rows import backend  # noqa: F401 (fixture)
from test_play_from_lists import lists  # noqa: F401 (fixture)
from test_player_bar import _run, bar  # noqa: F401 (fixture)
from test_queue_panel import queue  # noqa: F401 (fixture)
from test_quilt_shell import compiled  # noqa: F401 (fixture)
from test_tab_navigation import app  # noqa: F401 (fixture)
from test_track_selection_qml import table  # noqa: F401 (fixture)

ROW, GAP = 58, 40
X = 400                 # on the title, away from the number and the buttons


class Hand:
    """The mouse, over one table. Points are in the list's own view of itself."""

    def __init__(self, root):
        self.root = root
        self.window = root.window()
        self.list = root.findChild(QQuickItem, "trackList")
        self.at = QPointF()

    def _point(self, point):
        return self.list.mapToScene(point).toPoint()

    def middle(self, row):
        """The middle of a row, wherever it is drawn."""
        y = _run(self.list, f"itemAtIndex({row}).mapToItem(contentItem.parent, 0, {ROW / 2}).y")
        return QPointF(X, y)

    def press(self, at, modifiers=Qt.NoModifier):
        self.at, self.modifiers = QPointF(at), modifiers
        QTest.mousePress(self.window, Qt.LeftButton, modifiers, self._point(self.at))

    def move(self, to, steps=8):
        start, to = QPointF(self.at), QPointF(to)
        for step in range(1, steps + 1):
            self.at = start + (to - start) * step / steps
            # QTest's own has no modifiers, and a real one has those that are held.
            at = QPointF(self._point(self.at))
            QCoreApplication.sendEvent(self.window, QMouseEvent(
                QEvent.MouseMove, at, self.window.mapToGlobal(at), Qt.NoButton, Qt.LeftButton,
                self.modifiers))
            QCoreApplication.processEvents()

    def release(self):
        QTest.mouseRelease(self.window, Qt.LeftButton, self.modifiers, self._point(self.at))
        for _ in range(5):
            QCoreApplication.processEvents()

    def drag(self, start, end, modifiers=Qt.NoModifier):
        self.press(start, modifiers)
        self.move(end)
        self.release()

    def click(self, row, modifiers=Qt.NoModifier):
        QTest.mouseClick(self.window, Qt.LeftButton, modifiers, self._point(self.middle(row)))
        for _ in range(5):
            QCoreApplication.processEvents()

    def escape(self):
        QTest.keyClick(self.window, Qt.Key_Escape)

    def scroll(self, y):
        _run(self.list, f"contentY = originY + {y}")
        QTest.qWait(30)


@pytest.fixture
def swept(table):  # noqa: F811
    root, view, model, row, backdrop, select, settle = table
    root.window().requestActivate()
    root.window().resize(900, 420)
    settle()
    return Hand(root), model


# ------------------------------------------------------------- what is selected


@pytest.mark.parametrize("path, selected", [
    ([1, 4], [1, 2, 3, 4]),
    ([4, 1], [1, 2, 3, 4]),
    ([1, 4, 2], [1, 2]),
    ([3, 5, 1], [1, 2, 3]),
])
def test_dragging_selects_what_it_crosses(swept, path, selected):
    hand, model = swept
    hand.press(hand.middle(path[0]))
    for row in path[1:]:
        hand.move(hand.middle(row))
    hand.release()
    assert model.selectedRows() == selected


def test_the_old_selection_goes(swept, table):  # noqa: F811
    hand, model = swept
    table[5](5, 6)
    hand.drag(hand.middle(1), hand.middle(3))
    assert model.selectedRows() == [1, 2, 3]


def test_ctrl_adds_to_the_selection(swept, table):  # noqa: F811
    hand, model = swept
    table[5](5, 8)
    hand.press(hand.middle(1), Qt.ControlModifier)
    hand.move(hand.middle(4))
    # Drawn as one with the row it reaches, before anything is written.
    assert model.selectedRows() == [5, 8]
    backdrop = table[4]
    assert backdrop(4).property("bottomLeftRadius") == 0
    assert backdrop(5).property("topLeftRadius") == 0
    assert backdrop(5).property("bottomLeftRadius") > 0
    hand.release()
    assert model.selectedRows() == [1, 2, 3, 4, 5, 8]


def test_shift_click_carries_on_from_where_the_drag_began(swept):
    hand, model = swept
    hand.drag(hand.middle(2), hand.middle(4))
    hand.click(6, Qt.ShiftModifier)
    assert model.selectedRows() == [2, 3, 4, 5, 6]


def test_a_swept_range_is_drawn_like_a_selection(swept, table):  # noqa: F811
    hand, model = swept
    row, backdrop = table[3], table[4]
    hand.press(hand.middle(1))
    hand.move(hand.middle(4))
    drawn = {i: (row(i).property("selected"), backdrop(i).property("topLeftRadius") > 0,
                 backdrop(i).property("bottomLeftRadius") > 0) for i in range(6)}
    assert drawn == {0: (False, True, True), 1: (True, True, False), 2: (True, False, False),
                     3: (True, False, False), 4: (True, False, True), 5: (False, True, True)}
    hand.release()
    assert {i: row(i).property("selected") for i in range(6)} == {i: 1 <= i <= 4 for i in range(6)}


def test_from_below_the_last_row(swept, table):  # noqa: F811
    hand, model = swept
    model.set_ids(list(model._ids)[:4], uids=[1, 2, 3, 4])
    table[6]()
    hand.drag(QPointF(X, 4 * ROW + 60), hand.middle(2))
    assert model.selectedRows() == [2, 3]


def test_past_the_last_row_is_the_last_row(swept, table):  # noqa: F811
    hand, model = swept
    model.set_ids(list(model._ids)[:4], uids=[1, 2, 3, 4])
    table[6]()
    hand.drag(hand.middle(1), QPointF(X, 4 * ROW + 80))
    assert model.selectedRows() == [1, 2, 3]


def test_sideways_does_not_select(swept):
    hand, model = swept
    hand.press(hand.middle(2))
    hand.move(hand.middle(2) + QPointF(60, 10))
    hand.move(hand.middle(5))
    hand.release()
    assert model.selectedRows() == []


# --------------------------------------------------------------- what it costs


def test_the_model_is_told_once(swept, table):  # noqa: F811
    hand, model = swept
    model.set_ids([model._ids[0]] * 5000, uids=list(range(1, 5001)))
    table[6]()
    writes = []
    model.selectionChanged.connect(lambda: writes.append(len(model.selectedUids())))
    model.uid_reads = model.selected_rows_reads = 0
    hand.press(hand.middle(1))
    hand.move(hand.middle(4))
    hand.scroll(4000 * ROW)
    hand.move(hand.at + QPointF(0, 3))
    # Asked once, whether the track the drag began on is selected. That one is carried.
    assert (writes, model.uid_reads, model.selected_rows_reads) == ([], 1, 0)
    hand.release()
    assert len(writes) == 1 and writes[0] > 3990


def test_details_follow_on_release(swept, table, monkeypatch):  # noqa: F811
    hand, model = swept
    model.set_ids(list(range(1, 9)), uids=list(range(1, 9)))
    _run(table[0], "active = true")
    table[6]()
    sidebar, told = _run(table[0], "sidebarVM"), []
    monkeypatch.setattr(sidebar, "_on_inputs_changed", lambda: told.append(sidebar._selected_ids))
    hand.press(hand.middle(1))
    hand.move(hand.middle(3))
    assert told == []
    hand.release()
    assert told == [[2, 3, 4]]


# ------------------------------------------------------------------- scrolling


def test_it_scrolls_near_the_edges(swept):
    hand, model = swept
    height = hand.list.height()
    hand.scroll(20 * ROW)
    hand.press(QPointF(X, height / 2))
    hand.move(QPointF(X, height / 2 + 30))
    still = hand.list.property("contentY")
    QTest.qWait(120)
    assert hand.list.property("contentY") == still, "not in the middle"

    hand.move(QPointF(X, height - 6))
    QTest.qWait(250)
    lower = hand.list.property("contentY")
    assert lower > still + 20
    last = max(model_rows(hand))
    hand.move(QPointF(X, height + 40))
    QTest.qWait(250)
    assert hand.list.property("contentY") > lower + 60, "faster, from outside"
    assert max(model_rows(hand)) > last, "the rows that came by are selected"

    hand.move(QPointF(X, 4))
    turned = hand.list.property("contentY")
    QTest.qWait(250)
    assert hand.list.property("contentY") < turned - 20
    hand.release()
    settled = hand.list.property("contentY")
    QTest.qWait(80)
    assert hand.list.property("contentY") == settled


def model_rows(hand):
    """The rows swept so far, which the model has not been told of."""
    sweep = hand.root.property("sweep").toVariant()
    return range(min(sweep["from"], sweep["to"]), max(sweep["from"], sweep["to"]) + 1)


def test_starting_at_an_edge_and_leaving_it_does_not_scroll(swept):
    """The topmost row on screen is where many a selection starts."""
    hand, _ = swept
    hand.scroll(20 * ROW)
    y = hand.list.property("contentY")
    hand.press(QPointF(X, 20))
    hand.move(QPointF(X, 45))
    QTest.qWait(120)
    assert hand.list.property("contentY") == y
    hand.move(QPointF(X, 150))
    hand.move(QPointF(X, 20))
    QTest.qWait(120)
    assert hand.list.property("contentY") < y, "but coming back to it does"
    hand.release()


def test_wheel_scrolls_during_a_sweep_and_the_range_follows(swept):
    hand, model = swept
    hand.press(hand.middle(1))
    hand.move(hand.middle(3))
    hand.scroll(4 * ROW)
    hand.release()
    assert model.selectedRows() == [1, 2, 3, 4, 5, 6, 7]


# ------------------------------------------------------------- changing its mind


def test_escape_brings_the_selection_back(swept, table):  # noqa: F811
    hand, model = swept
    table[5](5)
    hand.press(hand.middle(1))
    hand.move(hand.middle(3))
    assert table[3](2).property("selected") is True
    hand.escape()
    table[6]()
    assert table[3](2).property("selected") is False
    assert table[3](5).property("selected") is True
    hand.move(hand.middle(4))
    assert table[3](3).property("selected") is False, "the button is still down, but it is over"
    hand.release()
    assert model.selectedRows() == [5]
    hand.drag(hand.middle(0), hand.middle(1))
    assert model.selectedRows() == [0, 1], "and the next one works"


# -------------------------------------------------------------- what has to stay


def test_clicks_are_as_before(swept, table):  # noqa: F811
    hand, model = swept
    played = []
    table[0].rowActivated.connect(lambda row, track: played.append(row))
    hand.click(2)
    assert model.selectedRows() == [2]
    hand.click(4, Qt.ControlModifier)
    assert model.selectedRows() == [2, 4]
    hand.click(6, Qt.ShiftModifier)
    assert model.selectedRows() == [4, 5, 6]
    hand.click(1)
    assert model.selectedRows() == [1]
    QTest.qWait(450)
    hand.click(1)
    QTest.qWait(450)
    assert model.selectedRows() == [], "a second click deselects"
    assert not played
    QTest.mouseDClick(hand.window, Qt.LeftButton, Qt.NoModifier, hand._point(hand.middle(3)))
    assert played == [3]


def test_a_shaky_click_is_a_click(swept):
    hand, model = swept
    hand.press(hand.middle(2))
    hand.move(hand.middle(2) + QPointF(4, 5), steps=3)
    hand.release()
    assert model.selectedRows() == [2]


def _wheel(hand, notches):
    """Turn the wheel, and return while the list is still coasting."""
    at = hand.list.mapToScene(QPointF(X, 100))
    for _ in range(notches):
        event = QWheelEvent(at, hand.window.mapToGlobal(at), QPoint(0, 0), QPoint(0, -120),
                            Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False)
        event.setTimestamp(int(time.monotonic() * 1000))
        QCoreApplication.sendEvent(hand.window, event)
        QTest.qWait(15)


def test_a_click_or_a_drag_right_after_the_wheel(swept):
    """The list is still coasting. The row that was pressed is the one that counts."""
    hand, model = swept
    _wheel(hand, 4)
    assert hand.list.property("moving")
    row = _run(hand.list, f"indexAt({X}, contentY + 150)")
    hand.press(QPointF(X, 150))
    still = hand.list.property("contentY")
    QTest.qWait(60)
    assert hand.list.property("contentY") == still, "a press stops it"
    hand.release()
    assert model.selectedRows() == [row]

    _wheel(hand, 4)
    assert hand.list.property("moving")
    row = _run(hand.list, f"indexAt({X}, contentY + 100)")
    hand.press(QPointF(X, 100))
    hand.move(QPointF(X, 100 + 2 * ROW))
    hand.release()
    assert model.selectedRows() == [row, row + 1, row + 2]


def test_a_finger_scrolls_and_selects_nothing(swept):
    hand, model = swept
    device = QTest.createTouchDevice(QInputDevice.DeviceType.TouchScreen)
    y = hand.list.property("contentY")
    QTest.touchEvent(hand.window, device).press(0, QPoint(X, 300))
    for at in range(290, 100, -10):
        QTest.touchEvent(hand.window, device).move(0, QPoint(X, at))
        QTest.qWait(8)
    assert hand.list.property("contentY") > y + 100
    QTest.touchEvent(hand.window, device).release(0, QPoint(X, 110))
    QTest.qWait(30)
    assert model.selectedRows() == []


# -------------------------------------------------------------------- the queue


@pytest.fixture
def lined_up(queue):  # noqa: F811
    """One song playing, two up next, and an album after them: headings above 1 and 3."""
    queue.play(3, added=2)
    return queue, Hand(queue.table)


def test_sweeping_past_a_heading(lined_up):
    queue, hand = lined_up  # noqa: F811
    for row in range(8):
        middle = hand.middle(row)
        assert _run(queue.table, f"rowAt({middle.y()})") == row
        assert _run(queue.table, f"rowAt({middle.y() - ROW / 2 + 1})") == row
        assert _run(queue.table, f"rowAt({middle.y() + ROW / 2 - 1})") == row
    for row in (1, 3):
        assert _run(queue.table, f"rowAt({hand.middle(row).y() - ROW / 2 - GAP / 2})") == -1
    assert _run(queue.table, "rowAt(-5)") == -1

    hand.drag(hand.middle(0), hand.middle(4))
    assert queue.vm.selectedRows() == [0, 1, 2, 3, 4]
    # From a track that is selected they would be picked up.
    queue.vm.clearSelection()
    heading = hand.middle(3) - QPointF(0, ROW / 2 + GAP / 2)
    hand.drag(hand.middle(1), heading)
    assert queue.vm.selectedRows() == [1, 2], "on a heading, from above"
    hand.drag(hand.middle(5), heading)
    assert queue.vm.selectedRows() == [3, 4, 5], "and from below"


def test_a_heading_and_the_end_of_the_queue_start_nothing(lined_up):
    queue, hand = lined_up  # noqa: F811
    hand.drag(hand.middle(3) - QPointF(0, ROW / 2 + GAP / 2), hand.middle(5))
    assert queue.vm.selectedRows() == []
    queue.scroll(9999)
    ending, = queue.endings()
    end = ending.mapToItem(hand.list, QPointF(X, ending.height() / 2))
    hand.drag(end, end - QPointF(0, 3 * ROW))
    assert queue.vm.selectedRows() == []


def test_the_queue_moves_on_during_a_sweep(lined_up):
    """The tracks that were swept are selected, not whatever has taken their rows."""
    queue, hand = lined_up  # noqa: F811
    uids = [queue.vm.uidAt(row) for row in range(8)]
    hand.press(hand.middle(2))
    hand.move(hand.middle(5))
    queue.player.next()
    queue.settle()
    assert queue.vm.selectedUids() == uids[2:6]
    hand.move(hand.at + QPointF(0, 2 * ROW))
    hand.release()
    assert queue.vm.selectedUids() == uids[2:6]
    assert queue.vm.uidAt(0) != uids[0]


def test_the_number_keeps_its_drag(lined_up):
    queue, hand = lined_up  # noqa: F811
    uids = [queue.vm.uidAt(row) for row in range(24)]
    number = _run(queue.table, "sideMargin") + 10
    grip = QPointF(number, hand.middle(4).y())
    hand.drag(grip, grip + QPointF(0, 2 * ROW))
    queue.settle()
    QTest.qWait(400)
    assert [queue.vm.uidAt(row) for row in range(3, 8)] == [uids[i] for i in (3, 5, 6, 4, 7)]
    assert queue.vm.selectedRows() == []
    count = queue.vm.rowCount()
    grip = QPointF(number, hand.middle(4).y())
    hand.drag(grip, grip + QPointF(160, 0))
    queue.settle()
    assert queue.vm.rowCount() == count - 1 and uids[5] not in queue.vm.selectedUids()
    assert queue.vm.uidAt(4) == uids[6]
    assert queue.vm.selectedRows() == []


def test_the_background_still_deselects(swept, table):  # noqa: F811
    hand, model = swept
    model.set_ids(list(model._ids)[:3], uids=[1, 2, 3])
    table[6]()
    hand.drag(hand.middle(0), hand.middle(2))
    assert model.selectedRows() == [0, 1, 2]
    QTest.mouseClick(hand.window, Qt.LeftButton, Qt.NoModifier, hand._point(QPointF(X, 330)))
    assert model.selectedRows() == []


@pytest.mark.parametrize("kind", ["songs", "album", "artist", "playlist", "search"])
def test_on_every_page(lists, kind):  # noqa: F811
    """Under whatever the page has above its rows, and on whatever else it lets drag."""
    lists.open(kind)
    if kind == "search":
        # The best matches are above the songs, and scroll with them.
        lists.registry.get_service("search_view_model").query = "daft"
        QTest.qWait(300)
        assert _run(lists.list, "headerItem.height") > ROW
    hand = Hand(lists.table)
    model = lists.table.property("listVM")
    hand.drag(hand.middle(1), hand.middle(3))
    assert model.selectedRows() == [1, 2, 3]
