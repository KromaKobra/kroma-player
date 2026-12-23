"""Putting tracks down in the queue or a playlist, in the real window.

Picking them up is test_track_carry's. Here they are over a list that takes them, which
shows with a line where they would go, and they have to go there.
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import QCoreApplication, QPoint, QPointF, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtQml import QQmlEngine

from app.gui.nocturne import gui_root
from nocturne_shell import wait
from test_panels import live as panels  # noqa: F401 (fixture)
from test_player_bar import _run
from test_quilt_music_panels import below, settle
from test_quilt_navigation import js
from test_quilt_shell import compiled  # noqa: F401 (fixture)
from test_tile_size import backend  # noqa: F401 (fixture)
from test_track_carry import Carried
from test_track_sweep import GAP, ROW, Hand


class Drops:
    """Lists side by side, one hand, and what it carries between them."""

    def __init__(self, panels, backend):  # noqa: F811
        self.panels, self.window = panels, panels.window
        self.windows = [panels.window]
        self.queue, self.player = panels.queue, panels.player
        self.mgr = backend.get_service("queue_manager")
        self.playlists = backend.get_service("playlist_service")
        self.tracks = backend.get_service("track_service")
        self.carried = Carried(panels.window, panels.engine)
        self.kept = []          # a found item is gone once Python lets go of the one it is in

    def play(self, up_next=2, rest=3):
        """A song of an album of 1 + *rest*, and *up_next* others after it."""
        self.empty()
        self.player.playCollection([{"id": i, "sourceType": "album", "sourceId": 1}
                                    for i in range(1, rest + 2)], 0, False)
        if up_next:
            self.queue.appendEntries([{"id": 1 + i % 8} for i in range(up_next)])
        self.rest()

    def empty(self):
        self.player.stop_player()
        self.queue.clearAll()

    def playlist(self, name, *ids):
        made = self.playlists.create_playlist(name)
        self.playlists.add_tracks(made, list(ids))
        return made

    def list(self, mode):
        found, = [i for win in self.windows for i in below(win.contentItem()) if i.isVisible()
                  and i.objectName() == "trackList" and i.parentItem().property("mode") == mode]
        self.kept += [found, found.parentItem()]
        return found

    def table(self, mode):
        return self.list(mode).parentItem()

    def rest(self):
        wait(450)
        settle()

    def ids(self):
        return [entry["id"] for entry in self.mgr.queue_entries()]

    def uids(self):
        return [self.queue.uidAt(row) for row in range(self.queue.rowCount())]

    # ---- the hand

    def pick_up(self, mode, *rows, by=QPointF(-60, 0)):
        """The first of *rows* is the one it takes hold of. The others are selected with it."""
        table = self.table(mode)
        model = table.property("listVM")
        model.setSelectedMultiple([model.uidAt(row) for row in rows] if len(rows) > 1 else [])
        self.hand = Hand(table)
        self.hand.press(QPointF(300, self.hand.middle(rows[0]).y()))
        self.hand.move(self.hand.at + by)
        assert len(self.carried.uids) == len(rows)

    def over(self, mode, y, x=300):
        """Takes what is carried to a height of another list."""
        rows = self.list(mode)
        self.hand.move(self.hand.list.mapFromScene(rows.mapToScene(QPointF(x, y))))

    def let_go(self):
        self.hand.release()
        assert self.carried.what is None
        self.rest()

    def drop(self, mode, y):
        self.over(mode, y)
        self.let_go()

    # ---- what can be seen

    def top(self, mode, row):
        """Where a row is drawn."""
        return Hand(self.table(mode)).middle(row).y() - ROW / 2

    def line(self, mode):
        """Where the line is that says where they go, or None."""
        rows = self.list(mode)
        found, = [i for i in below(rows) if i.objectName() == "dropLine"]
        return found.mapToItem(rows, QPointF(0, found.height() / 2)).y() if found.isVisible() else None

    def tint(self):
        """From where to where the part of the queue is tinted that they go to, or None."""
        rows = self.list("queue")
        found, = [i for i in below(rows) if i.objectName() == "dropSection"]
        top = found.mapToItem(rows, QPointF(0, 0)).y()
        return (top, top + found.height()) if found.isVisible() else None

    def hint(self):
        """What the label at the top of the queue says, or None."""
        found, = [i for i in below(self.table("queue")) if i.objectName() == "dropHint"]
        return found.property("text") if found.isVisible() else None

    def outline(self, mode):
        found, = [i for i in below(self.table(mode)) if i.objectName() == "dropOutline"]
        return found.isVisible()

    @property
    def taken(self):
        """Whether the covers say that letting go would do something."""
        return self.carried.pile.property("wanted")

    @property
    def said(self):
        """The messages that are showing."""
        return [i.property("message") for i in below(self.window.contentItem())
                if i.property("message") and i.property("shown") and i.isVisible()]


@pytest.fixture
def drops(panels, backend):  # noqa: F811
    made = Drops(panels, backend)
    panels.lay("songs", "queue")
    made.play()
    yield made
    assert made.carried.what is None, "a drag was left behind"


@pytest.fixture
def evening(drops):
    """A playlist of five beside the queue."""
    drops.evening = drops.playlist("Evening", 1, 2, 3, 4, 5)
    drops.panels.lay("queue", "playlists")
    drops.window.openPlaylist(drops.evening)
    drops.rest()
    return drops


def in_playlist(drops):
    return drops.playlists.get_track_ids(drops.evening)


# ----------------------------------------------------------------- to the queue


def test_songs_to_the_queue(drops):
    songs = drops.table("library").property("listVM")
    before, listed = drops.ids(), songs.trackIds()
    drops.pick_up("library", 5, 6, 7)
    carried = [songs.trackIdAt(row) for row in (5, 6, 7)]
    drops.drop("queue", drops.top("queue", 3) - GAP - 10)
    assert drops.ids() == before[:3] + carried + before[3:]
    assert songs.trackIds() == listed and songs.selectedRows() == [5, 6, 7]


# Where the line is over 1 playing, 2 up next and 3 of an album, by the row they go to.
LINES = {1: ROW + GAP, 2: 2 * ROW + GAP, 3: 3 * ROW + GAP,
         4: 4 * ROW + 2 * GAP, 5: 5 * ROW + 2 * GAP, 6: 6 * ROW + 2 * GAP}


def test_the_line_is_where_they_land(drops):
    """In Up next, wherever they are held. Over what is below it, that is the end of it."""
    for held in LINES:
        to = min(held, 3)
        drops.play()
        drops.pick_up("library", 6, 7)
        # From both sides: the lower half of the row before, and the upper half of the next.
        before = drops.top("queue", held - 1) + ROW - 5
        after = drops.top("queue", held) + 5 if held < 6 else before + 80
        for y in (before, after):
            drops.over("queue", y)
            assert drops.table("queue").property("dropRow") == to
            assert drops.line("queue") == pytest.approx(LINES[to], abs=1), held
            assert drops.taken and drops.hint() is None
        old = drops.uids()
        drops.let_go()
        assert drops.line("queue") is None
        assert drops.uids()[:to] + drops.uids()[to + 2:] == old
        assert drops.queue.partRows == [1, 5, 0], "they are all up next"
        assert drops.top("queue", to) == pytest.approx(LINES[to], abs=1), held


def test_up_next_is_tinted_while_they_are_held_below_it(drops):
    """From its heading to the line, because the line is not where the hand is."""
    drops.pick_up("library", 6)
    for to in (1, 2, 3):
        drops.over("queue", LINES[to] + 5 if to < 3 else LINES[3] - 5)
        assert drops.tint() is None, to
    for to in (4, 5, 6):
        drops.over("queue", LINES[to] + 5)
        assert drops.tint() == pytest.approx((ROW, LINES[3]), abs=1), to
    drops.let_go()
    assert drops.tint() is None


def test_similar_songs_are_below_it_too(drops):
    drops.play(up_next=1, rest=1)
    drops.player.setProperty("autoplay", True)
    drops.queue.add_similar(drops.mgr.similar_wanted(), [5, 6, 7], True)
    drops.rest()
    assert drops.queue.partRows == [1, 2, 3]
    drops.pick_up("library", 6)
    drops.over("queue", drops.top("queue", 4) + 5)
    assert drops.table("queue").property("dropRow") == 2 and drops.tint()
    drops.let_go()
    assert drops.queue.partRows == [1, 3, 4]


@pytest.fixture
def long(drops):
    """Two up next and forty of a playlist after them, more than the view has room for."""
    drops.empty()
    drops.player.playCollection([{"id": 1 + i % 8, "sourceType": "playlist", "sourceId": 1}
                                 for i in range(41)], 0, False)
    drops.queue.appendEntries([{"id": 1}, {"id": 2}])
    drops.rest()
    assert drops.queue.partRows == [1, 3, 0] and len(drops.ids()) == 43
    return drops


def test_a_label_when_up_next_is_out_of_view(long):
    rows = long.list("queue")
    _run(rows, "contentY = 900")
    long.rest()
    long.pick_up("library", 6)
    long.over("queue", rows.height() / 2)
    assert long.hint() == "Add to Up next" and long.taken
    assert long.line("queue") is None and long.tint() is None, "it would be somewhere else"
    _run(rows, "contentY = originY")
    settle()
    assert long.hint() is None and long.line("queue") == pytest.approx(LINES[3], abs=1)
    _run(rows, "contentY = 900")
    settle()
    assert long.hint() == "Add to Up next"
    old = long.uids()
    long.let_go()
    assert long.hint() is None
    assert long.uids()[:3] + long.uids()[4:] == old and long.queue.partRows == [1, 4, 0]


def test_it_does_not_scroll_away_from_up_next(long):
    """There is nothing further down for them. Back up there is."""
    rows = long.list("queue")
    long.pick_up("library", 6)
    long.over("queue", rows.height() - 8)
    wait(300)
    assert rows.property("contentY") == rows.property("originY")
    _run(rows, "contentY = 900")
    long.over("queue", rows.height() / 2)
    long.over("queue", 8)
    wait(300)
    assert rows.property("contentY") < 900
    long.hand.escape()
    long.hand.release()


def test_the_queue_moves_on_while_held_below_up_next(drops):
    drops.pick_up("library", 6)
    drops.over("queue", LINES[5] + 5)
    assert drops.table("queue").property("dropRow") == 3
    drops.player.next()
    drops.rest()
    old = drops.uids()
    assert drops.table("queue").property("dropRow") == 2
    assert drops.line("queue") == pytest.approx(LINES[2], abs=1)
    assert drops.tint() == pytest.approx((ROW, LINES[2]), abs=1)
    drops.player.next()                 # and now there is nothing in it
    drops.rest()
    assert drops.table("queue").property("dropRow") == 1
    assert drops.line("queue") == pytest.approx(ROW, abs=1) and drops.tint() is None
    drops.let_go()
    assert drops.uids()[:1] + drops.uids()[2:] == old[1:] and drops.queue.partRows == [1, 2, 0]


def test_a_queue_built_by_hand_takes_them_anywhere(drops):
    drops.empty()
    drops.queue.appendEntries([{"id": i} for i in (1, 2, 3, 4, 5)])
    drops.rest()
    assert drops.queue.partRows == [0, 0, 0]
    drops.pick_up("library", 6)
    for to in (2, 4):
        drops.over("queue", to * ROW + 5)
        assert drops.table("queue").property("dropRow") == to
        assert drops.line("queue") == pytest.approx(to * ROW, abs=1)
        assert drops.tint() is None and drops.hint() is None
    old = drops.uids()
    drops.let_go()
    assert drops.uids()[:4] + drops.uids()[5:] == old


def test_over_a_heading_it_is_the_line_beside_it(drops):
    drops.pick_up("library", 6)
    drops.over("queue", drops.top("queue", 3) - GAP / 2)
    assert drops.table("queue").property("dropRow") == 3
    drops.over("queue", drops.top("queue", 1) - GAP / 2)
    assert drops.table("queue").property("dropRow") == 1
    drops.let_go()


def test_without_up_next(drops):
    """They get a heading of their own, above the one that was there."""
    for y in (ROW + 5, 3 * ROW + GAP + 5):
        drops.play(up_next=0)
        drops.pick_up("library", 6, 7)
        drops.over("queue", y)
        assert drops.line("queue") == pytest.approx(ROW, abs=1)
        assert drops.tint() is None, "there is nothing to tint"
        drops.let_go()
        assert drops.queue.partRows == [1, 3, 0]
        assert drops.top("queue", 1) == pytest.approx(ROW + GAP, abs=1)


def test_not_above_the_playing_track(drops):
    drops.pick_up("library", 6)
    drops.over("queue", 5)
    assert drops.table("queue").property("dropRow") == 1
    first = drops.ids()[0]
    drops.let_go()
    assert drops.ids()[0] == first and len(drops.ids()) == 7


def test_below_the_last_row_is_the_end(evening):
    """Of a playlist, that is. In the queue it is the end of Up next."""
    evening.queue.appendEntries([{"id": 7}])
    evening.rest()
    evening.pick_up("queue", 3)
    evening.over("playlist", evening.table("playlist").height() - 60)
    assert evening.table("playlist").property("dropRow") == 5
    evening.let_go()
    assert in_playlist(evening) == [1, 2, 3, 4, 5, 7]

    evening.pick_up("playlist", 0)
    evening.over("queue", evening.table("queue").height() - 60)
    assert evening.table("queue").property("dropRow") == 4
    evening.let_go()
    assert evening.queue.partRows == [1, 5, 0] and evening.ids()[4] == 1


def test_an_empty_queue(drops):
    drops.empty()
    drops.rest()
    drops.pick_up("library", 2, 3)
    drops.over("queue", 200)
    assert drops.outline("queue") and drops.line("queue") is None and drops.taken
    drops.let_go()
    assert len(drops.ids()) == 2 and not drops.outline("queue")


def test_a_tile_to_the_queue(drops):
    songs = drops.table("library")
    _run(songs, "gridMode = true")
    drops.rest()
    grid = songs.property("songGrid")
    tile = grid.mapToScene(QPointF(90, 90))
    drops.hand = Hand(drops.table("queue"))
    drops.hand.press(drops.hand.list.mapFromScene(tile))
    drops.over("queue", LINES[2])
    track = drops.carried.what["trackIds"]
    drops.let_go()
    assert [drops.ids()[2]] == track


# --------------------------------------------------------------- within the queue


def test_within_the_queue_it_moves(drops):
    for rows, y, after, line in (
        # Down and up, past the ones that stay.
        ((1,), LINES[6] + 60, [0, 2, 3, 4, 5, 1], LINES[6]),
        ((5,), LINES[1] + 5, [0, 5, 1, 2, 3, 4], LINES[1]),
        ((1, 4), LINES[3] - 5, [0, 2, 1, 4, 3, 5], LINES[3]),
        # Where they are already.
        ((2,), LINES[2] + 5, [0, 1, 2, 3, 4, 5], LINES[2]),
        ((4,), LINES[5] + 5, [0, 1, 2, 3, 4, 5], LINES[5]),
    ):
        drops.play()
        old = drops.uids()
        drops.pick_up("queue", *rows)
        drops.over("queue", y)
        assert drops.line("queue") == pytest.approx(line, abs=1), rows
        drops.let_go()
        assert drops.uids() == [old[row] for row in after]


def test_within_the_queue_nothing_snaps(drops):
    """Whoever moves a song into the album means it."""
    drops.pick_up("queue", 1)
    drops.over("queue", LINES[5] + 5)
    assert drops.line("queue") == pytest.approx(LINES[5], abs=1)
    assert drops.tint() is None and drops.hint() is None
    drops.let_go()
    assert drops.queue.partRows == [1, 2, 0]


def test_many_tracks_are_moved_in_one_go(drops):
    """The model moves them one by one, and the list does not read all its rows each time."""
    drops.play(up_next=30)
    drops.pick_up("queue", *range(8, 20), by=QPointF(-60, 0))
    drops.over("queue", ROW + GAP + 5)
    before = _run(drops.table("queue"), "_revision")
    old = drops.uids()
    drops.let_go()
    assert drops.uids() == old[:1] + old[8:20] + old[1:8] + old[20:]
    assert _run(drops.table("queue"), "_revision") == before + 1


def test_on_a_heading_a_moved_track_keeps_to_its_part(drops):
    """As when it is moved by its number. The line is on the side of its part."""
    for row, line, parts in ((3, LINES[3] + GAP, [1, 3, 0]), (2, LINES[3], [1, 3, 0])):
        drops.pick_up("queue", row)
        drops.over("queue", LINES[3] + GAP / 2)
        assert drops.line("queue") == pytest.approx(line, abs=1), row
        old = drops.uids()
        drops.let_go()
        assert drops.uids() == old and drops.queue.partRows == parts


def test_the_playing_track_stays_where_it_is(drops):
    """There is nowhere in the queue to put it, and the queue does not pretend there is."""
    old = drops.uids()
    drops.pick_up("queue", 0)
    drops.over("queue", LINES[4] + 5)
    assert drops.line("queue") is None and not drops.taken
    drops.let_go()
    assert drops.uids() == old

    drops.pick_up("queue", 1, 0)
    drops.drop("queue", LINES[4] - 5)
    assert drops.uids() == [old[row] for row in (0, 2, 3, 1, 4, 5)]


def test_the_queue_moves_on_while_carrying(drops):
    old = drops.uids()
    drops.pick_up("queue", 3, 1)
    drops.over("queue", LINES[5] + 5)
    drops.player.next()                 # row 1 is the one that plays now
    drops.rest()
    assert drops.uids() == old[1:]
    drops.let_go()
    assert drops.uids() == [old[row] for row in (1, 2, 4, 5, 3)]


# A row that is in view before and after, wherever the list begins by then.
STAYS = 20


@pytest.fixture
def scrolled(drops):
    """The queue some way down, with room above for rows to come and go."""
    drops.play(up_next=40)
    _run(drops.list("queue"), "contentY = 900")
    drops.rest()
    return drops


def change_above(drops, change):
    if change == "two are taken out":
        drops.queue.removeAtRows([1, 2])
    elif change == "two are added":
        drops.queue.insertEntriesAt([{"id": 1}, {"id": 2}], 1)
    else:
        drops.player.next()
        drops.player.next()
    drops.rest()


ABOVE = ["two are taken out", "two are added", "two have played"]


@pytest.mark.parametrize("change", ABOVE)
def test_a_hand_finds_its_row_after_a_change_above(scrolled, change):
    """The list leaves what is in view where it is, and begins somewhere else instead."""
    change_above(scrolled, change)
    top = scrolled.top("queue", STAYS)
    hand = Hand(scrolled.table("queue"))
    hand.drag(QPointF(300, top + 15), QPointF(300, top + ROW + 15))
    assert scrolled.queue.selectedRows() == [STAYS, STAYS + 1]

    # And at the top of the list, whose first row is not at 0 now.
    _run(scrolled.list("queue"), "contentY = originY")
    scrolled.rest()
    top = scrolled.top("queue", 2)
    hand.drag(QPointF(300, top + 15), QPointF(300, top + ROW + 15))
    assert scrolled.queue.selectedRows() == [2, 3]


@pytest.mark.parametrize("change", ABOVE)
def test_the_line_is_right_after_a_change_above(scrolled, change):
    change_above(scrolled, change)
    top, old = scrolled.top("queue", STAYS), scrolled.uids()
    scrolled.pick_up("library", 6)
    scrolled.over("queue", top + 5)
    assert scrolled.table("queue").property("dropRow") == STAYS
    assert scrolled.line("queue") == pytest.approx(top, abs=1)
    scrolled.let_go()
    assert scrolled.uids()[:STAYS] + scrolled.uids()[STAYS + 1:] == old


@pytest.mark.parametrize("change", ABOVE)
def test_a_change_above_under_a_still_hand(scrolled, change):
    """Nothing moves but the numbers of the rows, so the line stays, and so does what it means."""
    table, model = scrolled.table("queue"), scrolled.queue
    scrolled.pick_up("library", 6)
    scrolled.over("queue", scrolled.top("queue", STAYS) + 5)
    line, below_it = scrolled.line("queue"), model.uidAt(STAYS)
    change_above(scrolled, change)
    assert scrolled.line("queue") == pytest.approx(line, abs=1)
    row = table.property("dropRow")
    assert model.uidAt(row) == below_it
    scrolled.let_go()
    assert model.uidAt(row + 1) == below_it


def test_a_playlist_changes_above_under_a_still_hand(drops):
    """It has no headings, for which the queue looks where its rows are after every change."""
    drops.evening = drops.playlist("Evening", *range(1, 9))
    drops.panels.lay("queue", "playlists")
    drops.window.resize(1200, 640)
    drops.window.openPlaylist(drops.evening)
    drops.rest()
    rows, table = drops.list("playlist"), drops.table("playlist")
    model = table.property("listVM")
    _run(rows, "contentY = originY + contentHeight - height")
    drops.rest()
    assert rows.property("contentY") >= 2 * ROW
    drops.pick_up("playlist", 7)
    drops.over("playlist", rows.height() / 2)       # away from both ends, where it would scroll
    line, row = drops.line("playlist"), table.property("dropRow")
    below_it = model.uidAt(row)
    model.removeAtRows([0, 1])
    drops.rest()
    assert drops.line("playlist") == pytest.approx(line, abs=1)
    assert table.property("dropRow") == row - 2 and model.uidAt(row - 2) == below_it
    drops.let_go()
    left = [3, 4, 5, 6, 7]
    assert in_playlist(drops) == left[:row - 2] + [8] + left[row - 2:]


@pytest.mark.parametrize("change", ABOVE)
def test_below_the_last_row_after_a_change_above(scrolled, change):
    """A sweep can begin there too, with the last row. The list has become a short one."""
    change_above(scrolled, change)
    scrolled.queue.removeAtRows(list(range(5, scrolled.queue.rowCount())))
    scrolled.rest()
    rows = scrolled.list("queue")
    last = scrolled.top("queue", 4)
    Hand(scrolled.table("queue")).drag(QPointF(300, rows.height() - 10), QPointF(300, last - 20))
    assert scrolled.queue.selectedRows() == [3, 4]


def test_what_is_in_view_is_read_after_a_change_above(scrolled):
    """The model reads the details of the rows it is told are in view, and no others."""
    scrolled.queue.removeAtRows(list(range(1, 11)))
    scrolled.rest()
    rows = scrolled.list("queue")
    _run(rows, "contentY += 30")
    scrolled.rest()
    drawn = [i.property("index") for i in rows.property("contentItem").childItems()
             if i.property("rowUid") is not None and i.property("index") >= 0 and not i.property("_pooled")
             and 0 <= i.mapToItem(rows, QPointF(0, ROW / 2)).y() <= rows.height()]
    assert len(drawn) > 8
    assert scrolled.queue._visible_first <= min(drawn) and max(drawn) <= scrolled.queue._visible_last


@pytest.mark.parametrize("change", ["nothing", *ABOVE])
def test_new_rows_are_shown_after_a_change_above(scrolled, change):
    """revealAdded() leaves one of the old rows above them. The heading is above that here."""
    if change != "nothing":
        change_above(scrolled, change)
    _run(scrolled.table("queue"), "revealAdded(26, 2)")
    wait(200)
    scrolled.rest()
    assert scrolled.top("queue", 25) == pytest.approx(GAP, abs=1)


# ----------------------------------------------------------- to and from a playlist


def test_queue_to_playlist(evening):
    evening.queue.appendEntries([{"id": 7}, {"id": 8}])
    evening.rest()
    queued = evening.uids()
    evening.pick_up("queue", 3, 4)
    evening.over("playlist", ROW + 10)
    assert evening.line("playlist") == pytest.approx(ROW, abs=1)
    evening.let_go()
    assert in_playlist(evening) == [1, 7, 8, 2, 3, 4, 5]
    assert evening.uids() == queued
    assert not evening.said, "the list shows it"


def test_playlist_to_queue(evening):
    evening.pick_up("playlist", 3, 4)
    evening.drop("queue", LINES[2] + 5)
    assert evening.ids()[2:4] == [4, 5] and in_playlist(evening) == [1, 2, 3, 4, 5]
    entry = evening.mgr.queue_entries()[2]
    assert (entry["sourceType"], entry["sourceId"]) == ("playlist", evening.evening)


def test_above_the_first_track_of_a_playlist(evening):
    evening.queue.appendEntries([{"id": 7}])
    evening.rest()
    evening.pick_up("queue", 3)
    evening.over("playlist", 5)
    # All of it is in the list.
    assert evening.line("playlist") == 1
    evening.let_go()
    assert in_playlist(evening) == [7, 1, 2, 3, 4, 5]


def test_within_a_playlist_it_moves(evening):
    evening.pick_up("playlist", 0, 2)
    evening.drop("playlist", 5 * ROW + 40)
    assert in_playlist(evening) == [2, 4, 5, 1, 3]
    assert not evening.said


def test_an_empty_playlist(evening):
    empty = evening.playlist("Empty")
    evening.window.openPlaylist(empty)
    evening.rest()
    table = evening.table("playlist")
    assert table.property("emptyText") == (
        "This playlist is empty — drag tracks here, or right-click one to add it")
    evening.pick_up("queue", 1, 2)
    evening.over("playlist", 150)
    assert evening.outline("playlist") and evening.line("playlist") is None
    evening.let_go()
    assert evening.playlists.get_track_ids(empty) == [1, 2]


def test_a_track_that_is_there_already(evening):
    evening.queue.appendEntries([{"id": 7}, {"id": 8}])
    evening.rest()
    evening.pick_up("queue", 3, 4, 5)       # 7, 8 and one of the album
    evening.drop("playlist", 5 * ROW + 40)
    assert in_playlist(evening) == [1, 2, 3, 4, 5, 7, 8]
    assert evening.said == ["Added 2 tracks to Evening. 1 was already there"]

    evening.pick_up("queue", 5, 6)
    evening.drop("playlist", 10)
    assert in_playlist(evening) == [1, 2, 3, 4, 5, 7, 8]
    assert evening.said == ["Already in Evening"]


def test_a_track_that_the_queue_has_twice(evening):
    evening.queue.appendEntries([{"id": 7}, {"id": 7}])
    evening.rest()
    evening.pick_up("queue", 3, 4)
    evening.drop("playlist", 5 * ROW + 40)
    assert in_playlist(evening) == [1, 2, 3, 4, 5, 7]
    assert not evening.said


def test_what_is_said(qt_app):
    engine = QQmlEngine()
    engine.addImportPath(str(gui_root()))
    fmt = engine.singletonInstance("App", "Fmt")
    for added, asked, said in (
        (1, 1, "Added 1 track to Evening"),
        (3, 3, "Added 3 tracks to Evening"),
        (2, 3, "Added 2 tracks to Evening. 1 was already there"),
        (1, 3, "Added 1 track to Evening. 2 were already there"),
        (0, 1, "Already in Evening"),
        (0, 4, "Already in Evening"),
    ):
        assert _run(fmt, f"tracksAdded({added}, {asked}, 'Evening')") == said


# ---------------------------------------------------------------- nothing is taken


def test_history_and_albums_take_nothing(drops):
    toggle, = [i for i in below(drops.table("queue").parentItem())
               if i.metaObject().className().startswith("SegmentedButton")]
    drops.player.next()
    drops.rest()
    toggle.setProperty("value", "History")
    drops.rest()
    old = drops.uids()
    drops.pick_up("library", 6)
    drops.over("history", 20)
    assert not drops.taken and drops.line("history") is None
    drops.let_go()
    assert drops.uids() == old

    toggle.setProperty("value", "Queue")
    drops.panels.lay("queue", "albums")
    drops.window.openAlbum(3)
    drops.rest()
    drops.pick_up("queue", 1)
    drops.over("album", 20)
    assert not drops.taken and drops.line("album") is None
    drops.let_go()
    assert drops.uids() == old


def test_a_drag_that_is_stopped_drops_nothing(drops):
    old = drops.uids()
    drops.pick_up("library", 6)
    drops.over("queue", LINES[2] + 5)
    assert drops.line("queue") is not None
    drops.hand.escape()
    assert drops.line("queue") is None
    drops.hand.release()
    drops.rest()
    assert drops.uids() == old


def test_a_track_that_is_deleted_meanwhile(drops):
    songs = drops.table("library").property("listVM")
    drops.pick_up("library", 6, 7)
    kept = songs.trackIdAt(6)
    gone = songs.trackIdAt(7)
    drops.tracks.delete_track(gone)
    drops.rest()
    old = drops.ids()
    drops.drop("queue", LINES[2] + 5)
    assert drops.ids() == old[:2] + [kept] + old[2:]


# ---------------------------------------------------------------------- scrolling


def test_it_scrolls_near_the_edges_and_with_the_wheel(drops):
    drops.play(up_next=40)
    table = drops.table("queue")
    rows = drops.list("queue")
    drops.pick_up("library", 6)
    drops.over("queue", rows.height() - 8)
    first = table.property("dropRow")
    for _ in range(100):
        wait(20)
        if rows.property("contentY") > 300:
            break
    assert rows.property("contentY") > 300
    assert table.property("dropRow") > first, "the pointer has not moved, but the rows have"

    # In the middle it stops, and there the wheel scrolls.
    drops.over("queue", rows.height() / 2)
    wait(60)
    at, row = rows.property("contentY"), table.property("dropRow")
    wait(150)
    assert rows.property("contentY") == at
    wheel(drops, 240)
    assert rows.property("contentY") < at
    assert table.property("dropRow") < row

    row = table.property("dropRow")
    old = drops.uids()
    drops.let_go()
    assert drops.uids()[:row] + drops.uids()[row + 1:] == old


def test_picking_up_at_the_edge_scrolls_nothing(drops):
    """A track at the top is on its way out of the list, and not to what is above it."""
    drops.play(up_next=40)
    rows = drops.list("queue")
    _run(rows, "contentY = 700")
    wait(60)
    first = next(row for row in range(8, 16) if drops.top("queue", row) >= -ROW / 2)
    drops.pick_up("queue", first, by=QPointF(-150, 0))
    at = rows.property("contentY")
    wait(300)
    assert rows.property("contentY") == at
    # Once it has been elsewhere, the edge is an edge.
    drops.over("queue", rows.height() / 2)
    drops.over("queue", 8)
    wait(300)
    assert rows.property("contentY") < at
    drops.hand.escape()
    drops.hand.release()


# ------------------------------------------------------- pinned playlists and cards


@pytest.fixture
def pinned(drops, backend):  # noqa: F811
    """Evening in the sidebar, among pins of other kinds."""
    drops.evening = drops.playlist("Evening", 1, 2)
    pins = backend.get_service("pins_view_model")
    for kind, which in (("playlist", drops.evening), ("track", 1), ("album", 1), ("artist", 1)):
        assert pins.pin(kind, which)
    drops.rest()
    return drops


def reach(drops, name, x=.5):
    """Takes what is carried to a place of that name."""
    item = drops.panels.seen(name)
    drops.kept.append(item)
    drops.hand.move(drops.hand.list.mapFromScene(item.mapToScene(
        QPointF(item.width() * x, item.height() / 2))))
    return item


def outlined(drops, item):
    drops.kept.append(item)
    return any(i.objectName() == "dropOutline" and i.isVisible() for i in below(item))


@pytest.mark.parametrize("collapsed", [False, True])
def test_a_pinned_playlist_takes_tracks(pinned, collapsed):
    pinned.panels.seen("navRail").setProperty("collapsed", collapsed)
    pinned.rest()
    pinned.pick_up("library", 0, 1, 2)
    pin = reach(pinned, f"pinned_playlist_{pinned.evening}")
    assert pinned.taken and outlined(pinned, pin)
    pinned.let_go()
    assert in_playlist(pinned) == [1, 2, 8, 7, 6]
    assert pinned.said == ["Added 3 tracks to Evening"]
    assert not outlined(pinned, pinned.panels.seen(f"pinned_playlist_{pinned.evening}"))

    pinned.pick_up("library", 7)
    reach(pinned, f"pinned_playlist_{pinned.evening}")
    pinned.let_go()
    assert in_playlist(pinned) == [1, 2, 8, 7, 6]
    assert pinned.said == ["Already in Evening"]


def test_other_pins_do_not(pinned):
    old = pinned.uids()
    pinned.pick_up("library", 5)
    for name in ("pinned_track_1", "pinned_album_1", "pinned_artist_1", "nav_Queue", "nav_Playlists"):
        place = reach(pinned, name)
        assert not pinned.taken and not outlined(pinned, place), name
        wait(200)
        assert not place.property("hovered"), "it would light up as if it did"
        assert js(pinned.panels.dock.property("hint")) is None, "nothing is going to open"
    pinned.let_go()
    assert pinned.uids() == old and not pinned.said


@pytest.mark.parametrize("as_grid", [True, False])
def test_a_playlist_card_takes_tracks(drops, as_grid):
    drops.evening = drops.playlist("Evening", 1, 2)
    drops.playlist("Morning")
    prefs = drops.panels.engine.singletonInstance("App", "ViewPrefs")
    prefs.setProperty("playlistGrid", as_grid)
    drops.panels.lay("songs", "playlists")
    drops.rest()

    def card(name):
        found, = [i for i in below(drops.window.contentItem()) if i.isVisible()
                  and i.objectName() == "playlistCell" and i.property("displayTitle") == name]
        drops.kept.append(found)
        return found

    drops.pick_up("library", 0, 1, 2)
    evening = card("Evening")
    drops.hand.move(drops.hand.list.mapFromScene(evening.mapToScene(
        QPointF(evening.width() / 2, evening.height() / 2))))
    assert drops.taken and outlined(drops, evening) and not outlined(drops, card("Morning"))
    drops.let_go()
    assert in_playlist(drops) == [1, 2, 8, 7, 6]
    assert drops.said == ["Added 3 tracks to Evening"]
    assert card("Evening").property("count") == 5
    assert drops.panels.tree == ["songs", "playlists"]
    assert drops.panels.item("playlistsView").property("openId") == -1


def wheel(drops, by):
    """The wheel, with the button down and the pointer where it is."""
    point = QPointF(drops.hand._point(drops.hand.at))
    QCoreApplication.sendEvent(drops.window, QWheelEvent(
        point, drops.window.mapToGlobal(point), QPoint(), QPoint(0, by), Qt.LeftButton,
        Qt.NoModifier, Qt.NoScrollPhase, False))
    wait(500)


def test_pins_further_down_are_scrolled_to(drops, backend):  # noqa: F811
    """With the wheel, or by holding them near the end of the sidebar."""
    pins = backend.get_service("pins_view_model")
    made = [drops.playlist(f"List {n}") for n in range(16)]
    assert all(pins.pin("playlist", one) for one in made)
    drops.rest()
    first = drops.panels.seen(f"pinned_playlist_{made[0]}")
    scroll = first.parentItem().parentItem().parentItem()
    drops.kept += [first, scroll]
    height, end = scroll.height(), _run(scroll, "contentHeight - height")
    assert end > 300 and _run(scroll, "contentY") == 0

    def at(y):
        drops.hand.move(drops.hand.list.mapFromScene(scroll.mapToScene(QPointF(120, y))))

    drops.pick_up("library", 0)
    at(height - 10)
    for _ in range(150):
        wait(20)
        if _run(scroll, "contentY") >= end:
            break
    assert _run(scroll, "contentY") == pytest.approx(end)
    # At the end it is the last pin that is there, also for a pointer that has not moved.
    wait(60)
    assert outlined(drops, drops.panels.seen(f"pinned_playlist_{made[-1]}"))
    at(height / 2)
    wheel(drops, 120)
    assert 0 < _run(scroll, "contentY") < end
    # The pointer has not moved, and the pin that is under it now takes them.
    under, = [one for one in made if any(
        i.objectName() == f"pinned_playlist_{one}" and outlined(drops, i) for i in below(scroll))]
    item = next(i for i in below(scroll) if i.objectName() == f"pinned_playlist_{under}")
    assert 0 <= item.mapFromItem(scroll, QPointF(120, height / 2)).y() <= item.height()
    at(10)
    wait(60)
    assert not drops.taken, "it scrolls there, and takes nothing"
    top = _run(scroll, "contentY")
    wait(100)
    assert _run(scroll, "contentY") < top
    drops.let_go()
    assert not any(drops.playlists.get_track_ids(one) for one in made) and not drops.said


def test_playlists_further_down_are_scrolled_to(drops):
    for number in range(60):
        drops.playlist(f"List {number}")
    drops.panels.lay("songs", "playlists")
    drops.rest()
    cells = [i for i in below(drops.window.contentItem()) if i.objectName() == "playlistCell" and i.isVisible()]
    grid = cells[0].parentItem().parentItem()
    drops.kept += [*cells, grid]
    drops.pick_up("library", 0)
    drops.hand.move(drops.hand.list.mapFromScene(grid.mapToScene(QPointF(120, grid.height() - 8))))
    assert not drops.taken
    wait(400)
    assert _run(grid, "contentY - originY") > 60
    drops.hand.escape()
    at = _run(grid, "contentY")
    wait(100)
    assert _run(grid, "contentY") == at
    drops.hand.release()


def test_a_drop_opens_nothing(pinned):
    """And what a pin did before, it still does."""
    pinned.pick_up("library", 5)
    name = f"pinned_playlist_{pinned.evening}"
    reach(pinned, name)
    pinned.let_go()
    assert pinned.panels.tree == ["songs", "queue"]
    pinned.panels.drag(name, pinned.panels.at(pinned.panels.panel("queue")))
    assert pinned.panels.tree[0] == "songs" and pinned.panels.tree[1] != "queue"
    pinned.panels.lay("songs", "queue")
    pinned.panels.click(name)
    assert pinned.panels.tree != ["songs", "queue"]
