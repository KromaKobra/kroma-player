"""What the queue page says about the queue: its headings, its end, and Clear.

The real window over a throwaway vault. Which song is in which part is
``test_queue_rules.py``'s business. Here it is that each heading lies between the
right two rows, and is never drawn anywhere else on the way there. A heading is
not a row, so nothing but these tests keeps the two together.
"""
from __future__ import annotations

import random

import pytest
from PySide6.QtCore import QObject, QPointF, Qt
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest

from app.gui.quilt import runtime_root
from app.models.track import Album, Artist, Track
from nocturne_shell import active, wait
from test_album_search_rows import backend  # noqa: F401 (fixture)
from test_player_bar import _below, _click, _run, _shown
from test_quilt_music_panels import Shell
from test_quilt_shell import compiled  # noqa: F401 (fixture)
from test_tab_navigation import _call, app  # noqa: F401 (fixture)

# A row, and the gap above one that has a heading.
ROW, GAP = 58, 40
QUEUE, SEARCH = 1, 2
UP_NEXT, REST, SIMILAR = HEADINGS = "upNextDivider", "restDivider", "similarDivider"


class Queue:
    """The queue page, and an album of 24 songs to fill it with."""

    def __init__(self, window, registry):
        self.window, self.registry = window, registry
        self.player = registry.get_service("player_view_model")
        self.vm = registry.get_service("queue_view_model")
        self.mgr = registry.get_service("queue_manager")

        session = registry.get_service("db_session")
        artist, album = Artist(name="Daft Punk"), Album(name="Discovery")
        session.add_all([artist, album])
        tracks = [Track(title=f"Song {i}", duration_seconds=200, artists=[artist], albums=[album])
                  for i in range(1, 25)]
        session.add_all(tracks)
        session.commit()
        self.album, self.songs = album.id, [t.id for t in tracks]
        self.session, self.artist = session, artist

        self.table, = [i for i in window.findChildren(QQuickItem)
                       if i.property("mode") == "queue" and i.property("reorderable") is True]
        self.list = self.table.findChild(QQuickItem, "trackList")

    def play(self, start=0, shuffle=False, added=0):
        self.player.playCollection(
            [{"id": i, "sourceType": "album", "sourceId": self.album} for i in self.songs],
            start, shuffle)
        self.add(added)
        self.settle()

    def add(self, count):
        if count:
            self.vm.appendEntries([{"id": 1 + i % 3} for i in range(count)])

    def autoplay(self, others=40):
        """Turn Autoplay on, in a library with *others* to find by the same artist."""
        others = [Track(title=f"Other {i}", duration_seconds=200, artists=[self.artist])
                  for i in range(others)]
        self.session.add_all(others)
        self.session.commit()
        self.player.autoplay = True
        return {t.id for t in others}

    def scroll(self, y):
        """To *y* below the first row, as far as there is anything there."""
        _run(self.list, f"contentY = originY + Math.min({y}, Math.max(0, contentHeight - height))")
        wait(30)

    def rows(self):
        """Where each row that has an object is drawn, down from the top of the list."""
        found = _run(self.list, """(function () {
            var tops = {}
            for (var i = 0; i < count; i++) {
                var row = itemAtIndex(i)
                if (row) tops[i] = row.mapToItem(contentItem.parent, 0, 0).y
            }
            return tops
        })()""")
        return {int(row): top for row, top in found.toVariant().items()}

    def heading(self, name):
        found, = self.window.findChildren(QQuickItem, name)
        return found

    def endings(self):
        """The line below the last row, while there is one."""
        return [i for i in self.window.findChildren(QQuickItem, "queueEnd") if i.isVisible()]

    def headings(self):
        """The middle of each heading that is showing, measured like the rows."""
        return {name: item.mapToItem(self.list, QPointF(0, item.height() / 2)).y()
                for name in HEADINGS if (item := self.heading(name)).isVisible()}

    def settle(self):
        """Wait until nothing on the page is on its way anywhere, or being looked for."""
        wait(40)
        while self.registry.get_service("autoplay").busy:
            wait(5)
        last, still = None, 0
        for _ in range(100):
            fading = [*map(self.heading, HEADINGS), *self.endings()]
            now = (self.rows(), self.headings(), [item.opacity() for item in fading])
            still = still + 1 if now == last else 0
            if still == 3:
                return
            last = now
            wait(12)
        raise AssertionError("the queue never came to rest")

    def says(self):
        """Each heading showing on the page, by the row it belongs above."""
        return {self.heading(name).property("row"): self.heading(name).property("text")
                for name in self.headings()}

    def check(self):
        """Each heading is in a gap between the last row of one part and the next.

        And no other two rows have one.
        """
        rows, shown = self.rows(), self.headings()
        up_next, rest, similar = self.mgr.part_sizes()
        expected = {SIMILAR: 1 + up_next + rest} if similar else {}
        if not self.mgr.hand_built:
            expected |= ({UP_NEXT: 1} if up_next else {}) | ({REST: 1 + up_next} if rest else {})
        view = range(-ROW, int(self.list.height()) + ROW)
        for name in HEADINGS:
            row = expected.get(name)
            if row is None:
                assert name not in shown, f"{name} over nothing"
            elif row in rows and (name in shown or int(rows[row]) in view):
                assert name in shown, f"{name} is missing"
                assert shown[name] == pytest.approx(rows[row] - GAP / 2, abs=0.5)
                assert self.heading(name).opacity() == 1
            elif name in shown:
                assert int(shown[name]) not in view, f"{name} is somewhere on screen"
        for row in rows:
            if row + 1 in rows:
                gap = GAP if row + 1 in expected.values() else 0
                assert rows[row + 1] - rows[row] == pytest.approx(ROW + gap, abs=0.5), row

    def frames(self, action):
        """Do *action* and return what every frame drew, headings and rows."""
        seen = []

        def drawn():
            seen.append((self.headings(), self.rows()))
        self.window.beforeSynchronizing.connect(drawn, Qt.DirectConnection)
        try:
            action()
            self.settle()
        finally:
            self.window.beforeSynchronizing.disconnect(drawn)
        return seen

    # ---- dragging, the way the grip does it

    def grab(self, row):
        # Where the row really is, or the list scrolls as it does at an edge.
        self.held = self.list.mapToGlobal(QPointF(0, self.rows()[row] + ROW / 2)).y()
        _run(self.table, f"_beginDrag({row}, {self.held}, 100, 'reorder')")

    def pull(self, rows):
        _run(self.table, f"_dragPointerY = {self.held + rows * ROW}")
        self.settle()

    def drop(self, commit=True):
        _run(self.table, f"_endDrag({'true' if commit else 'false'})")
        wait(300)
        self.settle()


@pytest.fixture
def queue(app):  # noqa: F811
    window, _, registry, warnings = app
    assert active(window)
    window.resize(1200, 900)
    made = Queue(window, registry)
    yield made
    assert not [w.toString() for w in warnings]


# ------------------------------------------------------------- the headings


@pytest.mark.parametrize("start, added, says", [
    (3, 0, {1: "Next from Discovery"}),
    (3, 2, {1: "Up next", 3: "Next from Discovery"}),
    (23, 2, {1: "Up next"}),
    (23, 0, {}),
])
def test_a_part_has_a_heading_if_it_has_songs(queue, start, added, says):
    queue.play(start, added=added)

    assert queue.says() == says
    queue.check()


def test_a_hand_built_queue_has_no_headings(queue):
    queue.vm.clearAll()
    queue.vm.appendEntries([{"id": i} for i in queue.songs[:5]])
    queue.settle()

    assert queue.says() == {}
    assert _shown(queue.window, "queueEnding").property("text") == "Ends here"


def test_an_empty_queue_says_only_that_it_is_empty(queue):
    queue.play(added=2)
    queue.player.stop_player()
    queue.vm.clearAll()
    queue.settle()

    assert queue.says() == {}
    assert not queue.endings()


def test_history_has_no_headings_and_the_queue_gets_them_back(queue):
    queue.play(added=6)
    for _ in range(4):
        queue.player.next()
    page = queue.table.parentItem()
    toggle = next(i for i in _below(page) if i.property("model") is not None
                  and i.property("currentIndex") is not None and i.inherits("QQuickItem")
                  and _run(i, "Array.isArray(model) && model[1] === 'History'"))

    def choose(half):
        # A real click: setting the value skips what the control does after one.
        at = toggle.mapToScene(QPointF(toggle.width() * (.25 + .5 * half), toggle.height() / 2))
        QTest.mouseClick(queue.window, Qt.LeftButton, Qt.NoModifier, at.toPoint())

    choose(1)
    wait(300)
    assert page.property("showingHistory") is True
    assert queue.headings() == {}
    assert not queue.endings()

    choose(0)
    queue.settle()
    assert page.property("showingHistory") is False
    assert queue.says() == {1: "Up next", 3: "Next from Discovery"}
    queue.check()


def test_the_headings_are_there_when_the_page_is_opened_later(queue, qt_app):
    _call(queue.window, qt_app, "go", SEARCH)
    queue.vm.clearAll()
    queue.play(added=2)
    queue.player.next()
    queue.add(3)
    _call(queue.window, qt_app, "go", QUEUE)
    queue.settle()

    assert queue.says() == {1: "Up next", 5: "Next from Discovery"}
    queue.check()


def test_the_heading_follows_the_name_of_the_album(queue):
    queue.play()
    heading = queue.heading(REST)
    label = next(i for i in _below(heading) if i.property("text"))
    session = queue.registry.get_service("db_session")
    album = session.get(Album, queue.album)

    album.name = "<b>Discovery</b>"
    session.commit()
    bus = queue.registry.get_service("event_bus")
    bus.emit("album.updated", album)
    assert heading.property("text") == "Next from <b>Discovery</b>"
    assert label.property("contentWidth") > 0
    assert _run(label, "textFormat === Text.PlainText"), "a name is not markup"

    session.delete(album)
    session.commit()
    bus.emit("album.deleted", queue.album)
    assert heading.property("text") == "Next"


# --------------------------------------------------- staying where they belong


@pytest.mark.parametrize("y", [0, 30, 70, 400, 9999])
def test_the_headings_scroll_with_their_rows(queue, y):
    queue.play(added=4)
    queue.scroll(y)
    queue.check()
    queue.scroll(0)
    queue.settle()

    assert set(queue.headings()) == {UP_NEXT, REST}
    queue.check()


def test_songs_added_above_the_view_do_not_shift_the_heading(queue):
    queue.play(added=16)
    queue.scroll(800)
    for _ in range(3):
        before = queue.headings()[REST]
        drawn = queue.frames(lambda: queue.vm.insertNextEntries([{"id": 1}, {"id": 2}]))
        queue.check()
        assert queue.headings()[REST] == pytest.approx(before, abs=0.5)
        assert drawn and all(REST in shown for shown, _ in drawn)
        assert max(abs(shown[REST] - before) for shown, _ in drawn) < 1, "it flickered"


@pytest.mark.parametrize("added, y, passed, move", [
    (8, 1100, 0, None), (10, 857, 1, None),
    (8, 590, 0, None),  # right above the edge, where the gaps still have rows showing
    (20, 9999, 0, (2, 31)),
])
def test_songs_put_down_above_the_view_leave_no_blank_rows(queue, added, y, passed, move):
    """A ListView moves the rows above the new ones twice, if it has any ready."""
    queue.play(added=added)
    queue.scroll(y)
    for _ in range(passed):
        queue.player.next()
        queue.settle()
    if move:
        queue.vm.moveRows([move[0]], move[1])
    else:
        queue.add(2)
    queue.settle()
    for _ in range(5):
        queue.check()
        assert queue.list.property("cacheBuffer") > 0, "the spare rows are back"
        _run(queue.list, "contentY = Math.max(originY, contentY - 250)")
        wait(30)
    queue.scroll(0)
    assert queue.rows()[0] == pytest.approx(0, abs=0.5)


def test_the_headings_follow_when_the_list_moves_its_first_row(queue):
    """It does not always say so, which is why a heading asks its row where it is."""
    queue.play(added=12)
    queue.scroll(70)
    queue.player.play_queue_rows([24])
    queue.settle()

    queue.check()


def test_up_next_stays_still_while_songs_pass_beneath_it(queue):
    queue.play(added=4)
    drawn = queue.frames(queue.player.next)

    assert {round(shown[UP_NEXT]) for shown, _ in drawn} == {ROW + GAP / 2}
    assert len({round(rows[1]) for _, rows in drawn}) > 2, "nothing moved, so nothing was tested"
    assert round(drawn[-1][0][REST]) == 4 * ROW + GAP * 3 / 2


def test_the_album_heading_moves_up_when_up_next_runs_out(queue):
    queue.play(added=1)
    drawn = queue.frames(queue.player.next)
    path = [shown[REST] for shown, _ in drawn if shown]

    assert queue.says() == {1: "Next from Discovery"}
    assert path == sorted(path, reverse=True), "it went the wrong way first"
    assert path[0] <= 2 * ROW + GAP * 3 / 2 + 1
    assert path[-1] == pytest.approx(ROW + GAP / 2, abs=0.5)
    queue.check()


@pytest.mark.parametrize("y", [0, 100])
def test_a_heading_and_the_row_under_it_move_as_one(queue, y):
    queue.play()
    queue.scroll(y)
    was = queue.rows()[1]
    drawn = queue.frames(lambda: queue.vm.insertNextEntries([{"id": 1}]))

    path = [(shown[REST], rows[2]) for shown, rows in drawn]
    assert len({row for _, row in path}) > 4
    assert max(abs(row - GAP / 2 - heading) for heading, row in path) < 1
    assert {round(shown[UP_NEXT]) for shown, _ in drawn} == {ROW + GAP / 2 - y}
    assert queue.rows()[1] == pytest.approx(was, abs=0.5), "the new song is in view"


def test_only_the_row_that_leaves_up_next_moves(queue):
    """It is on screen, and the others are not going its way."""
    queue.play(added=4)
    queue.scroll(100)
    drawn = queue.frames(queue.player.next)

    first = {round(rows[0]) for _, rows in drawn if -ROW < rows[0]}
    assert len(first) > 3 and min(first) == -ROW + GAP - 24, "it closed the gap above it"
    for row in range(1, 8):
        assert len({round(rows[row]) for _, rows in drawn[2:]}) == 1
    queue.check()


@pytest.mark.parametrize("y", [100, 700, 9999])
def test_a_heading_that_comes_or_goes_out_of_sight_moves_nothing(queue, y):
    """The rows below it are drawn lower or higher, so the list has to scroll as much."""
    queue.play(added=1)
    queue.scroll(y)

    def seen():
        """Where every song on screen is, whatever its row number."""
        return {queue.vm.uidAt(row): top for row, top in queue.rows().items()
                if -ROW < top < queue.list.height()}

    def moved(action):
        before, tops = seen(), []
        drawn = queue.frames(action)
        assert drawn
        after = seen()
        for uid in before.keys() & after.keys():
            tops.append(abs(after[uid] - before[uid]))
        assert len(tops) > 5
        # In between as well: the lowest rows on screen are in every frame.
        depth = [max(top for top in rows.values() if top < queue.list.height()) for _, rows in drawn]
        return max(*tops, max(depth) - min(depth))

    assert moved(queue.player.next) < 1
    assert queue.mgr.part_sizes()[0] == 0
    queue.check()
    if y > 100:
        assert moved(lambda: queue.add(1)) < 1
        assert queue.mgr.part_sizes()[0] == 1
        queue.check()
        assert moved(queue.vm.clearUpNext) < 1
        queue.check()


# Three of forty that were tried, each for a fault it found: a heading that jumped as
# the list scrolled itself, blank rows, and a heading that went missing.
@pytest.mark.parametrize("seed, autoplay", [
    (10, False), (13, False), (31, False), (1, True), (2, True), (3, True)])
def test_the_headings_survive_anything_the_queue_does(queue, seed, autoplay):
    rng = random.Random(seed)
    if autoplay:
        queue.autoplay(200)
    queue.play(20 if autoplay else rng.randrange(6), added=rng.randrange(1, 14))
    done = set()
    for _ in range(16):
        if queue.vm.rowCount() < 3:
            queue.play(added=3)
        if rng.random() < 0.6:
            queue.scroll(rng.choice([0, 30, 70, 9999, rng.randrange(900)]))
        before, count = queue.headings(), queue.vm.rowCount()
        what, act = rng.choice([
            ("next", queue.player.next), ("previous", queue.player.previous),
            ("add", lambda: queue.add(2)),
            ("play next", lambda: queue.vm.insertNextEntries([{"id": 1}])),
            ("remove", lambda: queue.vm.removeAtRows([rng.randrange(1, count)])),
            ("jump", lambda: queue.player.play_queue_rows([rng.randrange(1, count)])),
            ("move", lambda: queue.vm.moveRows([rng.randrange(1, count)], rng.randrange(1, count))),
            ("clear", queue.vm.clearUpNext), ("shuffle", queue.player.toggleShuffle),
            ("shuffle", queue.player.toggleShuffle),
            ("play", lambda: queue.play(rng.randrange(20), added=rng.randrange(6))),
            *[("ending", lambda: queue.play(rng.randrange(21, 24), added=rng.randrange(2))),
              ("ending", lambda: queue.play(23)),
              ("repeat", queue.player.cycleRepeatMode)] * autoplay,
        ])
        done.add(what)
        drawn = queue.frames(act)
        queue.check()
        for name, end in queue.headings().items():
            if name not in before:
                continue
            # It may glide from one place to the other, or ride on its row when
            # the list moves that. Anywhere else on screen, it has come loose.
            low, high = sorted((before[name], end))
            row = queue.heading(name).property("row")
            strayed = [(shown[name], rows.get(row)) for shown, rows in drawn
                       if name in shown and 0 <= shown[name] <= queue.list.height()
                       and not low - 1 <= shown[name] <= high + 1
                       and abs(shown[name] + GAP / 2 - rows.get(row, -ROW)) > 1]
            assert not strayed, f"{what}: {name} went from {before[name]} to {end} by way of {strayed}"
    assert len(done) > 4


# ------------------------------------------------------- while a song is dragged


@pytest.mark.parametrize("grabbed, steps, up_next", [
    # 0 | 1 2 3 | 4 5 6 …
    ([2], [0, 1, 2, 3, 1, 0], [3, 3, 2, 2, 3, 3]),       # an added song, down and back
    ([3], [0, 1, 2], [3, 2, 2]),                          # the last one: a step is enough
    ([5], [0, -1, -2, -3, -4, -1], [3, 3, 4, 4, 4, 3]),  # an album song, up and back
    ([4], [0, -1, -2], [3, 4, 4]),
    ([2, 3], [0, 1, 2, -1], [3, 1, 1, 3]),               # two at once
    ([3, 4], [0, 1, -1], [3, 2, 4]),                      # one from either side of the line
])
def test_a_drag_shows_which_part_the_song_would_land_in(queue, grabbed, steps, up_next):
    queue.play(added=3)
    _select(queue, grabbed if len(grabbed) > 1 else [])
    queue.grab(grabbed[0])
    seen = []
    for step in steps:
        queue.pull(step)
        seen.append(queue.heading(REST).property("row") - 1)
        assert queue.headings()[UP_NEXT] == pytest.approx(ROW + GAP / 2, abs=0.5)
        assert queue.headings()[REST] == pytest.approx((1 + seen[-1]) * ROW + GAP * 3 / 2, abs=0.5)
        # Nothing is drawn over a heading but the rows in the hand.
        for row, top in queue.rows().items():
            assert row in grabbed or not any(top < y + 7 and y - 7 < top + ROW
                                             for y in queue.headings().values())
    assert seen == up_next

    where = queue.headings()
    drawn = queue.frames(queue.drop)
    assert drawn
    assert queue.mgr.part_sizes()[0] == up_next[-1]
    assert queue.headings() == pytest.approx(where, abs=0.5)
    for shown, _ in drawn:
        assert shown == pytest.approx(where, abs=1), "the heading moved after the song was let go"
    queue.check()


def test_a_drag_that_is_given_up_puts_the_heading_back(queue):
    queue.play(added=3)
    queue.grab(2)
    queue.pull(3)
    assert queue.heading(REST).property("row") == 3
    queue.drop(commit=False)

    assert queue.heading(REST).property("row") == 4
    queue.check()


def test_dragging_the_only_added_song_away_takes_up_next_with_it(queue):
    queue.play(added=1)
    queue.grab(1)
    queue.pull(2)
    assert queue.says() == {1: "Next from Discovery"}
    queue.drop()
    assert queue.says() == {1: "Next from Discovery"}
    queue.check()

    queue.grab(3)
    queue.pull(-2)
    assert queue.says() == {1: "Next from Discovery"}, "there is no part up there to land in"
    queue.drop()
    queue.check()


def test_a_drag_with_the_mouse_while_scrolled_down(queue):
    queue.play(added=6)
    queue.scroll(200)
    rows = queue.rows()
    page = queue.list.mapToScene(QPointF(0, 0))
    x = page.x() + queue.table.property("sideMargin") + 13

    def at(row, rows_down=0.0):
        return QPointF(x, page.y() + rows[row] + ROW / 2 + rows_down * ROW).toPoint()
    QTest.mouseMove(queue.window, at(5))
    wait(50)
    QTest.mousePress(queue.window, Qt.LeftButton, Qt.NoModifier, at(5))
    for part in (0.2, 0.6, 1, 2, 3, 4):
        QTest.mouseMove(queue.window, at(5, part))
        wait(20)
    queue.settle()
    assert queue.table.property("_dragMode") == "reorder"
    assert queue.heading(REST).property("row") == 6
    assert queue.headings()[REST] == pytest.approx(rows[6] + GAP / 2, abs=0.5)
    QTest.mouseRelease(queue.window, Qt.LeftButton, Qt.NoModifier, at(5, 4))
    wait(300)
    queue.settle()

    assert queue.mgr.part_sizes()[0] == 5
    queue.check()


def test_the_rows_are_clicked_where_they_are_drawn(queue):
    """And a gap belongs to no row. A click there lets go of the selection."""
    queue.play(added=2)
    x = queue.list.mapToScene(QPointF(300, 0)).x()

    def click(y):
        at = QPointF(x, queue.list.mapToScene(QPointF(0, y)).y()).toPoint()
        QTest.mouseClick(queue.window, Qt.LeftButton, Qt.NoModifier, at)
        wait(400)
        return queue.vm.selectedRows()
    rows = queue.rows()
    for edge in (3, ROW - 3):
        for row in range(6):
            assert click(rows[row] + edge) == [row]
    assert click(queue.headings()[REST]) == []


def _select(queue, rows):
    _run(queue.table, "clearSelection()")
    for row in rows:
        _run(queue.table, f"handleClick(listVM.uidAt({row}), true, false)")


def _blocks(queue):
    """The selected rows as they are drawn: joined to the next, or round where they end."""
    blocks, open_ = [], False
    for top, row in sorted((top, row) for row, top in queue.rows().items()):
        item = _run(queue.list, f"itemAtIndex({row})")
        face, = item.findChildren(QQuickItem, "entrySelectionBackground")
        if not item.property("selected"):
            open_ = False
            continue
        assert (face.property("topLeftRadius") == 0) == open_, "half of a joint"
        if open_:
            assert top == pytest.approx(last + ROW, abs=0.5), "joined over a gap"
            blocks[-1].append(row)
        else:
            blocks.append([row])
        open_, last = face.property("bottomLeftRadius") == 0, top
    return blocks


def test_a_selection_stops_at_a_gap_and_starts_again_after_it(queue):
    queue.play(added=3)
    _select(queue, range(6))
    assert _blocks(queue) == [[0], [1, 2, 3], [4, 5]]

    # The gap moves with the parts, and the selection with the gap.
    queue.add(1)
    queue.settle()
    _select(queue, range(6))
    assert _blocks(queue) == [[0], [1, 2, 3, 4], [5]]
    queue.player.next()
    queue.settle()
    assert _blocks(queue) == [[0], [1, 2, 3], [4]]
    queue.vm.clearUpNext()
    queue.settle()
    assert _blocks(queue) == [[0], [1]]


def test_a_selection_dragged_over_the_line_joins_up(queue):
    """And is split again where it was, if the drag is given up."""
    queue.play(added=3)
    _select(queue, [3, 4])
    assert _blocks(queue) == [[3], [4]]
    for grabbed in (3, 4):
        queue.grab(grabbed)
        held = queue.rows()[grabbed]
        queue.pull(0.2)
        apart = queue.rows()[4] - queue.rows()[3]
        assert apart == pytest.approx(ROW + GAP, abs=0.5), "it closed before it was moved"
        queue.pull(1)
        assert _blocks(queue) == [[3, 4]]
        assert queue.rows()[grabbed] == pytest.approx(held + ROW, abs=1), "it left the hand"
        queue.drop(commit=False)
        assert _blocks(queue) == [[3], [4]]
        queue.check()

    queue.grab(4)
    queue.pull(1)
    queue.drop()
    assert _blocks(queue) == [[4, 5]]
    queue.check()

    # Two that were together stay so, wherever the line goes meanwhile.
    queue.vm.clearUpNext()
    queue.play(added=3)
    _select(queue, [1, 2])
    queue.grab(1)
    queue.pull(4)
    assert _blocks(queue) == [[1, 2]]
    queue.drop()


@pytest.mark.parametrize("held", [[1], [2], [4, 5], [3, 4]])
def test_a_song_lands_at_the_place_nearest_to_the_hand(queue, held):
    """However the gaps lie once it is there."""
    queue.window.resize(1200, 1100)  # out of reach of the edges, where the list scrolls
    for pull in (-2.4, -1.6, -1.2, -0.7, 0.7, 1.2, 1.6, 2.4):
        queue.play(added=1 if held == [1] else 3)
        _select(queue, held if len(held) > 1 else [])
        grabbed, uid = held[-1], queue.vm.uidAt(held[-1])
        queue.grab(grabbed)
        queue.pull(pull)
        at = queue.rows()[grabbed]
        queue.drop()
        landed = queue.rows()[next(r for r in range(9) if queue.vm.uidAt(r) == uid)]
        assert abs(landed - at) <= (ROW + GAP) / 2 + 1, pull
        queue.check()
        queue.vm.clearUpNext()


# ------------------------------------------------------- rows drawn lower down
#
# The list believes every row is higher up than the gaps have it drawn.


def _painted(queue, row):
    """Whether *row* can be seen, and not only asked where it is."""
    picture, page = queue.window.grabWindow(), queue.list.mapToScene(QPointF(0, 0))
    left = int(page.x() + queue.table.property("sideMargin"))
    top = int(page.y() + max(0, queue.rows()[row]))
    bottom = int(page.y() + queue.rows()[row] + ROW)
    return len({picture.pixel(x, y) for x in range(left, left + 200, 2)
                for y in range(top, bottom, 2)}) > 20


def test_a_row_is_seen_until_all_of_it_has_scrolled_away(queue):
    queue.play(added=2)
    for y in range(3 * ROW, 9 * ROW, 47):
        queue.scroll(y)
        partly = [row for row, top in queue.rows().items() if -ROW + 24 < top < 0]
        assert all(_painted(queue, row) for row in partly), (y, partly)
        assert min(queue.rows().values()) <= 0


def test_scrolling_does_not_set_rows_in_motion(queue):
    """An object that was one row and is now another has not moved between them."""
    queue.play(added=6)
    # Two in one go, too: an object can be put away before it was ever drawn.
    for ys in ([9999], [0], [700, 0], [9999], [0, 9999], [0], [350], [9999], [0]):
        drawn = queue.frames(lambda: [_run(
            queue.list, f"contentY = originY + Math.min({y}, contentHeight - height)") for y in ys])
        for _, rows in drawn:
            steps = {(row, round(rows[row + 1] - rows[row])) for row in rows if row + 1 in rows}
            assert {step for row, step in steps if row not in (0, 6)} <= {ROW}
            assert {step for row, step in steps if row in (0, 6)} <= {ROW + GAP}


def test_a_removed_row_leaves_from_where_it_was(queue):
    queue.play(added=2)
    tops = []
    gone = _run(queue.list, "itemAtIndex(2)")
    was = queue.rows()[2]

    def drawn():
        tops.append(gone.mapToItem(queue.list, QPointF(0, 0)).y())
    queue.window.beforeSynchronizing.connect(drawn, Qt.DirectConnection)
    queue.vm.removeAtRows([2])
    wait(120)
    queue.window.beforeSynchronizing.disconnect(drawn)
    queue.settle()

    assert len(tops) > 3
    assert max(tops) - min(tops) < 0.5 and tops[0] == pytest.approx(was, abs=0.5)
    queue.check()


@pytest.mark.parametrize("added", [0, 3])
def test_the_list_scrolls_to_the_end_of_its_last_line(queue, added):
    queue.play(added=added)
    queue.scroll(9999)
    ending, = queue.endings()
    bottom = ending.mapToItem(queue.list, QPointF(0, ending.height())).y()

    assert bottom == pytest.approx(queue.list.height(), abs=1)
    assert queue.rows()[queue.vm.rowCount() - 1] + ROW <= bottom - 40
    _run(queue.list, "flick(0, -3000)")
    wait(200)
    ending, = queue.endings()
    assert ending.mapToItem(queue.list, QPointF(0, ending.height())).y() == pytest.approx(bottom, abs=1)


# ------------------------------------------------------------ the end, and Clear


def test_the_last_line_says_what_happens_at_the_end(queue):
    queue.play(22, added=1)
    ending = _shown(queue.window, "queueEnding")
    assert ending.property("text") == "Ends here"
    queue.player.cycleRepeatMode()
    assert ending.property("text") == "Then starts again"
    queue.player.toggleShuffle()
    queue.settle()
    ending = _shown(queue.window, "queueEnding")
    assert ending.property("text") == "Then reshuffles and starts again"
    queue.player.toggleShuffle()
    queue.player.cycleRepeatMode()
    queue.settle()
    ending = _shown(queue.window, "queueEnding")
    assert ending.property("text") == "Then starts again", "Next still goes round"

    faded = []

    def drawn():
        faded.append(min(i.opacity() for i in queue.endings()))
    queue.window.beforeSynchronizing.connect(drawn, Qt.DirectConnection)
    queue.player.next()
    wait(100)
    queue.window.beforeSynchronizing.disconnect(drawn)
    assert min(faded) < 0.5, "it is in the way of the rows until they have moved up"
    queue.settle()
    ending = _shown(queue.window, "queueEnding")

    last = queue.rows()[queue.vm.rowCount() - 1]
    top = ending.mapToItem(queue.list, QPointF(0, 0)).y()
    assert top > last + ROW
    assert queue.endings()[0].opacity() == 1


# ----------------------------------------------------------------- autoplay


@pytest.mark.parametrize("start, added, says", [
    (22, 0, {1: "Next from Discovery", 2: "Similar to Discovery"}),
    (22, 1, {1: "Up next", 2: "Next from Discovery", 3: "Similar to Discovery"}),
    (23, 2, {1: "Up next", 3: "Similar to Discovery"}),
    (23, 0, {1: "Similar to Discovery"}),
    (3, 0, {1: "Next from Discovery"}),
])
def test_similar_songs_have_a_heading_of_their_own(queue, start, added, says):
    queue.autoplay()
    queue.play(start, added=added)
    assert queue.says() == says
    queue.check()


def test_songs_similar_to_a_queue_built_by_hand_are_just_similar(queue):
    queue.autoplay()
    queue.vm.clearAll()
    queue.vm.appendEntries([{"id": i} for i in queue.songs[:2]])
    queue.settle()
    assert queue.says() == {2: "Similar songs"}
    queue.check()


def test_the_heading_stays_where_it_is_when_the_similar_songs_begin(queue):
    queue.autoplay()
    queue.play(23)
    where = queue.headings()[SIMILAR]
    drawn = queue.frames(queue.player.next)
    assert queue.mgr.plays_similar
    assert {round(shown.get(SIMILAR, -1)) for shown, _ in drawn} == {round(where)}
    queue.check()


def test_a_similar_song_dragged_up_joins_the_album(queue):
    queue.autoplay()
    queue.play(21)
    queue.player.next()
    queue.settle()
    assert queue.says() == {1: "Next from Discovery", 2: "Similar to Discovery"}
    queue.grab(3)
    queue.pull(-2)
    assert queue.says() == {1: "Next from Discovery", 3: "Similar to Discovery"}
    queue.drop()
    assert queue.mgr.part_sizes()[:2] == (0, 2)
    queue.check()
    queue.player.cycleRepeatMode()
    queue.settle()
    assert queue.says() == {1: "Next from Discovery"} and queue.vm.rowCount() == 3


def test_autoplay_is_turned_on_where_the_queue_ends(queue):
    others = queue.autoplay()
    queue.player.autoplay = False
    queue.play(22)
    switch, ending = (_shown(queue.window, name) for name in ("queueAutoplay", "queueEnding"))
    assert not switch.property("checked") and ending.property("text") == "Ends here"
    _click(queue.window, switch)
    queue.settle()

    assert queue.player.autoplay
    assert set(queue.vm.trackIds()[2:]) <= others and queue.vm.rowCount() == 22
    assert queue.says() == {1: "Next from Discovery", 2: "Similar to Discovery"}
    queue.check()
    queue.scroll(9999)
    switch, ending = (_shown(queue.window, name) for name in ("queueAutoplay", "queueEnding"))
    assert switch.property("checked") and ending.property("text") == "Then more similar songs"

    _click(queue.window, switch)
    queue.settle()
    assert not queue.player.autoplay and queue.vm.trackIds() == queue.songs[22:]
    assert _shown(queue.window, "queueEnding").property("text") == "Ends here"
    queue.check()


def test_the_last_line_says_what_autoplay_will_do(queue):
    """Whether or not it has found anything yet, and also when it cannot."""
    def says():
        return _shown(queue.window, "queueEnding").property("text")

    queue.player.autoplay = True
    queue.play(18)
    assert says() == "Then similar songs"
    queue.player.next(), queue.player.next(), queue.player.next()
    queue.settle()
    assert says() == "No more similar songs", "or it would seem to be broken"
    assert _shown(queue.window, "queueAutoplay").property("checked")


def test_there_is_no_switch_that_does_nothing(queue):
    """Repeat wins, so while it is on there is nothing for Autoplay to do."""
    queue.play(20)
    assert _shown(queue.window, "queueAutoplay")
    queue.player.cycleRepeatMode()
    queue.settle()
    assert not [i for i in queue.window.findChildren(QQuickItem, "queueAutoplay") if i.isVisible()]
    ending = _shown(queue.window, "queueEnding")
    middle = ending.mapToItem(queue.list, QPointF(ending.width() / 2, 0)).x()
    assert middle == pytest.approx(queue.list.width() / 2, abs=1)


def test_the_switch_can_be_reached_and_heard_without_a_mouse(queue):
    queue.play(20)
    switch = _shown(queue.window, "queueAutoplay")
    assert switch.property("activeFocusOnTab")
    assert _run(switch, "Accessible.name") == "Autoplay"
    assert "similar" in _run(switch, "Accessible.description")
    switch.forceActiveFocus(Qt.TabFocusReason)
    QTest.keyClick(queue.window, Qt.Key_Space)
    assert queue.player.autoplay


def _confirm(queue):
    return next(d for d in queue.window.findChildren(QObject)
                if d.property("title") == "Clear the queue?")


def test_clear_asks_first_when_nothing_is_up_next(queue):
    queue.play()
    _click(queue.window, _shown(queue.window, "clearQueue"))
    wait(300)

    assert not queue.window.findChild(QObject, "clearMenu").property("opened")
    assert _confirm(queue).property("opened")


def test_clear_offers_to_clear_only_up_next(queue):
    queue.play(4, added=2)
    button, menu = _shown(queue.window, "clearQueue"), queue.window.findChild(QObject, "clearMenu")

    def choose(text):
        _click(queue.window, button)
        wait(300)
        assert menu.property("opened")
        entries = [i for i in menu.findChildren(QQuickItem) if i.inherits("QQuickMenuItem")]
        assert [i.property("text") for i in entries] == ["Clear Up next", "Clear everything"]
        right = max(i.mapToScene(QPointF(i.width(), 0)).x() for i in entries)
        assert right <= button.mapToScene(QPointF(button.width(), 0)).x()
        _click(queue.window, next(i for i in entries if i.property("text") == text))
        wait(300)

    choose("Clear Up next")
    queue.settle()
    assert queue.vm.trackIds() == queue.songs[4:]
    assert not _confirm(queue).property("opened")
    queue.check()

    queue.add(1)
    queue.settle()
    choose("Clear everything")
    assert _confirm(queue).property("opened")
    assert queue.vm.rowCount() == 21, "it asks before it does anything"
    _confirm(queue).confirmed.emit()
    assert queue.vm.rowCount() == 0


# -------------------------------------------------------- in a panel of its own


@pytest.mark.skipif(not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")
def test_the_headings_fit_a_narrow_panel(backend, compiled):  # noqa: F811
    shell = Shell(backend, compiled)
    queue = Queue(shell.window, backend)
    queue.autoplay()
    session = backend.get_service("db_session")
    session.get(Album, queue.album).name = "Discovery (Deluxe Anniversary Edition) [Remastered]"
    session.commit()
    shell.lay("home", "details", "songs", "queue")
    queue.play(added=3)
    panel = shell.panel("queue")
    assert panel.width() < 320

    queue.check()
    assert set(queue.headings()) == {UP_NEXT, REST}
    for name in (UP_NEXT, REST):
        heading = queue.heading(name)
        label = next(i for i in _below(heading) if i.property("text"))
        left = heading.mapToItem(panel, QPointF(0, 0)).x()
        assert 0 < left and left + heading.width() < panel.width()
        assert label.width() <= heading.width()
        assert label.property("truncated") == (name == REST)

    queue.grab(2)
    queue.pull(3)
    assert queue.heading(REST).property("row") == 3
    queue.drop()
    queue.check()
    queue.scroll(300)
    queue.vm.insertNextEntries([{"id": 1}])
    queue.settle()
    queue.check()

    queue.vm.clearUpNext()
    queue.play(21, added=1)
    queue.player.next()
    queue.settle()
    queue.check()
    assert set(queue.headings()) == {REST, SIMILAR}
    queue.scroll(9999)
    switch, ending = (_shown(queue.window, name) for name in ("queueAutoplay", "queueEnding"))
    assert ending.property("text") == "Then more similar songs"
    places = [i.mapRectToItem(panel, i.boundingRect()) for i in (switch, ending)]
    assert not places[0].intersects(places[1])
    assert all(p.left() > 0 and p.right() < panel.width() for p in places)
    assert places[0].bottom() < panel.height()
    label = next(i for i in _below(queue.heading(SIMILAR)) if i.property("text"))
    assert label.width() <= queue.heading(SIMILAR).width() and label.property("truncated")
    shell.window.close()
    assert not shell.warnings
