"""What playing one song in a list does to everything after it.

An album, an artist, a playlist and the Songs page are lists somebody plays
through, so a song chosen there is followed by the rest of its list. A search
result stands alone. The real window over a throwaway vault, and real clicks.
"""
from __future__ import annotations

import pytest
from PySide6.QtCore import QObject, QPointF, Qt
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest

from app.models.track import Album, Artist, Track
from nocturne_shell import edited, wait
from test_album_search_rows import backend  # noqa: F401 (fixture)
from test_player_bar import QUEUE, SEARCH, _below, _run, _shown, bar  # noqa: F401 (fixture)
from test_tab_navigation import _call, app  # noqa: F401 (fixture)

# Added by hand. It is on none of the pages but Songs, where it is at the top.
EXTRA = 4


class Lists:
    """An album of eight songs, the pages it can be played from, and a mouse."""

    def __init__(self, bar):  # noqa: F811
        self.bar, self.window, self.registry = bar, bar.window, bar.registry
        self.player, self.queue = bar.player, bar.queue
        self.mgr = bar.player.queue_manager
        self.session = self.registry.get_service("db_session")
        self.artist, self.album = Artist(name="Daft Punk"), Album(name="Discovery")
        self.session.add_all([self.artist, self.album])
        self.songs = [Track(title=f"Song {i}", duration_seconds=200, artists=[self.artist],
                            albums=[self.album], created_at=20200100 + i)
                      for i in range(1, 9)]
        self.session.add_all(self.songs)
        self.session.commit()
        self.ids = [track.id for track in self.songs]
        for track in self.songs:
            self.registry.get_service("event_bus").emit("track.added", track)
        self.window.resize(1200, 900)

    # ---- the pages

    def open(self, kind):
        """Go to a page and return what it lists, in its own order."""
        def call(name, value):
            _call(self.window, self.bar.qt_app, name, value)

        if kind == "songs":
            call("goLibrary", 0)
        elif kind == "album":
            call("openAlbum", self.album.id)
        elif kind == "artist":
            call("openArtist", self.artist.id)
        elif kind == "playlist":
            call("openPlaylist", self.playlist("Evening", self.ids[::-1]))
        elif kind == "queue":
            call("go", QUEUE)
        else:
            call("go", SEARCH)
            self.registry.get_service("search_view_model").query = "song"
            wait(200)
        self.list = _shown(self.window, "trackList")
        self.table = self.list.parentItem()
        return self.shows()

    def shows(self):
        return list(self.table.property("listVM").trackIds())

    def playlist(self, name, ids):
        service = self.registry.get_service("playlist_service")
        made = service.create_playlist(name)
        service.add_tracks(made, ids)
        return made

    # ---- the mouse

    def row(self, n):
        return _run(self.list, f"itemAtIndex({n})")

    def point(self, item, x=0.5):
        return item.mapToScene(QPointF(item.width() * x, item.height() / 2)).toPoint()

    def double_click(self, n):
        QTest.mouseDClick(self.window, Qt.LeftButton, Qt.NoModifier, self.point(self.row(n)))
        wait(60)

    def press_play(self, n):
        """The button in the row's artwork, or in its number where it shows none."""
        row = self.row(n)
        if self.table.property("showArt"):
            button, = [i for i in _below(row) if i.objectName() == "songArtworkPlayButton"]
            at = self.point(button)
        else:
            at = row.mapToScene(QPointF(self.table.property("sideMargin") + 13,
                                        row.height() / 2)).toPoint()
        QTest.mouseMove(self.window, at)
        wait(40)
        QTest.mouseClick(self.window, Qt.LeftButton, Qt.NoModifier, at)
        wait(60)

    def select(self, *rows):
        for n in rows:
            QTest.mouseClick(self.window, Qt.LeftButton, Qt.ControlModifier,
                             self.point(self.row(n)))
            wait(30)

    # ---- the right-click menu

    def menu(self, n):
        """What the menu on a row offers, down to the first line across it."""
        QTest.mouseClick(self.window, Qt.RightButton, Qt.NoModifier, self.point(self.row(n)))
        wait(200)
        self.items = {}
        menu = self.table.findChild(QObject, "trackContextMenu")
        for i in range(menu.property("count")):
            item = _run(menu, f"itemAt({i})")
            if item.property("text") is None:
                break
            if item.isVisible():
                self.items[item.property("text")] = item
        return [text for text in self.items if "sidebar" not in text and "panel" not in text]

    def choose(self, text):
        item = self.items[text]
        assert item.isEnabled()
        QTest.mouseClick(item.window(), Qt.LeftButton, Qt.NoModifier, self.point(item))
        wait(200)

    def row_named(self, name, text):
        """Choose a row that is below the first line across the menu."""
        menu = self.table.findChild(QObject, "trackContextMenu")
        item, = [i for i in menu.findChildren(QQuickItem, name) if i.isVisible()]
        assert item.property("text") == text and item.isEnabled()
        QTest.mouseClick(item.window(), Qt.LeftButton, Qt.NoModifier, self.point(item))
        wait(200)

    # ---- what came of it

    def entries(self):
        return [(e["id"], e["via"]) for e in self.mgr.queue_entries()]

    def heard(self):
        """Listen to the song playing for long enough that it counts."""
        self.registry.get_service("audio_backend").position_changed.emit(60.0)


@pytest.fixture
def lists(bar):  # noqa: F811
    made = Lists(bar)
    made.queue.clearUpNext()
    return made


COLLECTIONS = ["songs", "album", "artist", "playlist"]


# --------------------------------------------------------------- one gesture


@pytest.mark.parametrize("kind, way", [
    # A double-click on the Songs page opens the editor.
    ("songs", "press_play"),
    ("album", "double_click"), ("album", "press_play"),
    ("artist", "double_click"), ("artist", "press_play"),
    ("playlist", "double_click"), ("playlist", "press_play"),
])
def test_the_rest_of_the_list_follows_the_song(lists, kind, way):
    songs = lists.open(kind)
    lists.queue.appendEntries([{"id": EXTRA}])

    getattr(lists, way)(2)

    # The song asked for counts as chosen, and the rest as having come with it.
    assert lists.entries() == [
        (songs[2], "direct"), (EXTRA, "queued"), *((i, "context") for i in songs[3:])]
    assert lists.player.shuffle is False
    named = {"songs": ("library", None), "album": ("album", lists.album.id),
             "artist": ("artist", lists.artist.id)}.get(kind)
    sources = {(e.get("sourceType"), e.get("sourceId")) for e in lists.mgr.queue_entries()
               if e["id"] != EXTRA}
    assert len(sources) == 1 and (named is None or sources == {named})
    # Repeat has the songs before it too: the whole list is what is playing.
    assert lists.mgr.known_ids() >= set(songs)


def test_the_artwork_of_an_album_page_plays_the_same_way(lists):
    lists.open("album")
    lists.table.setProperty("showArt", True)
    wait(60)
    lists.press_play(4)
    assert lists.queue.trackIds() == lists.ids[4:]


def test_a_song_tile_plays_the_same_way(lists):
    songs = lists.open("songs")
    lists.table.setProperty("gridMode", True)
    wait(100)
    grid = next(i for i in _below(lists.table) if i.objectName() == "songGridView")
    grid.setProperty("currentIndex", 1)
    wait(60)
    tile = grid.property("currentItem")
    button, = [i for i in _below(tile) if i.objectName() == "collectionPlayButton"]
    QTest.mouseMove(lists.window, lists.point(button))
    wait(40)
    QTest.mouseClick(lists.window, Qt.LeftButton, Qt.NoModifier, lists.point(button))
    wait(60)
    assert lists.queue.trackIds() == songs[1:]


def test_a_double_click_on_the_songs_page_still_opens_the_editor(lists):
    lists.open("songs")
    before = lists.queue.trackIds()
    lists.double_click(1)
    wait(200)
    page, kind, track = edited(lists.window)
    assert (page, kind) == ("songs", "track") and track > 0
    assert lists.queue.trackIds() == before


def test_with_shuffle_on_the_song_is_first_and_the_others_are_mixed(lists):
    songs = lists.open("album")
    lists.player.shuffle = True
    orders = set()
    for _ in range(5):
        lists.double_click(3)
        ids = lists.queue.trackIds()
        assert ids[0] == songs[3] and sorted(ids) == sorted(songs)
        orders.add(tuple(ids))
        lists.double_click(0)
    assert lists.player.shuffle is True
    assert len(orders) > 1


def test_playing_a_selected_song_keeps_it_selected(lists):
    """A second click on it drops the selection a moment later, unless it is played."""
    songs = lists.open("artist")
    for _ in range(2):
        QTest.mouseClick(lists.window, Qt.LeftButton, Qt.NoModifier, lists.point(lists.row(2)))
        QTest.qWait(1)
    lists.press_play(2)
    wait(400)
    assert lists.queue.trackIds() == songs[2:]
    assert list(lists.table.property("listVM").selectedUids()) == [songs[2]]


# ------------------------------------------------------ a song by itself


@pytest.mark.parametrize("heard", [False, True])
def test_a_search_result_plays_and_the_album_carries_on(lists, heard):
    songs = lists.open("album")
    lists.double_click(2)
    if heard:
        lists.heard()

    lists.open("search")
    found = lists.shows()
    lists.double_click(found.index(songs[7]))
    back = songs[3:] if heard else songs[2:]
    assert lists.queue.trackIds() == [songs[7], *back]

    lists.player.next()
    assert lists.player.current_track_id == back[0]
    assert lists.queue.collectionName == "Discovery"


def test_only_lists_that_are_played_through_play_that_way(lists):
    """One property decides it, and a new page has to ask for it."""
    plays = {}
    for table in lists.window.findChildren(QQuickItem):
        if table.property("playsAsCollection") is not None and table.property("listVM"):
            name = table.objectName() or table.property("sourceType") or table.property("mode")
            plays[name] = table.property("playsAsCollection")
    assert {name for name, on in plays.items() if on} == {
        "libraryTable", "albumTable", "artist", "playlist"}
    assert {name for name, on in plays.items() if not on} >= {
        "searchTable", "sourceTable", "importResultsTable", "queue"}


# ------------------------------------------------------------------ the menu


@pytest.mark.parametrize("kind", COLLECTIONS)
def test_the_menu_offers_the_list_or_the_song(lists, kind):
    songs = lists.open(kind)
    assert lists.menu(2) == ["Play from here", "Play only this song", "Play next", "Add to queue"]
    lists.choose("Play from here")
    assert lists.entries() == [(songs[2], "direct"), *((i, "context") for i in songs[3:])]

    lists.heard()
    lists.menu(6)
    lists.choose("Play only this song")
    assert lists.queue.trackIds() == [songs[6], *songs[3:]], "and then back to where it was"
    assert lists.entries()[0] == (songs[6], "direct")


@pytest.mark.parametrize("kind", COLLECTIONS)
def test_several_songs_play_without_the_rest(lists, kind):
    songs = lists.open(kind)
    lists.press_play(0)
    lists.heard()
    lists.select(5, 2, 4)
    assert lists.menu(4) == ["Play 3 tracks", "Play next", "Add all to queue"]
    lists.choose("Play 3 tracks")
    assert lists.queue.trackIds() == [songs[2], songs[4], songs[5], *songs[1:]]


def test_a_search_result_keeps_play_now(lists):
    lists.open("album")
    lists.double_click(2)
    lists.heard()
    lists.open("search")
    found = lists.shows()
    assert lists.menu(1) == ["Play now", "Play next", "Add to queue"]
    lists.choose("Play now")
    assert lists.queue.trackIds() == [found[1], *lists.ids[3:]]


def test_a_queue_row_keeps_play(lists):
    lists.open("album")
    lists.double_click(2)
    lists.open("queue")
    assert lists.menu(3)[0] == "Play"
    lists.choose("Play")
    assert lists.queue.trackIds() == [lists.ids[i] for i in (5, 2, 3, 4, 6, 7)]


def test_play_from_here_means_the_row_that_was_clicked(lists):
    """An import can add a song above it while the menu is open."""
    songs = lists.open("songs")
    lists.menu(2)
    new = Track(title="Just in", duration_seconds=10, artists=[lists.artist],
                albums=[lists.album], created_at=20990101)
    lists.session.add(new)
    lists.session.commit()
    lists.registry.get_service("event_bus").emit("track.added", new)
    wait(200)
    assert lists.shows()[3] == songs[2], "it moved down a row"
    lists.choose("Play from here")
    assert lists.queue.trackIds() == songs[2:]


# ------------------------------------------------- an album, artist or playlist


CARDS = ["album", "artist", "playlist"]


class Cards:
    def __init__(self, lists, kind):
        self.lists, self.window, self.kind = lists, lists.window, kind
        self.model = lists.registry.get_service(kind + "s_view_model")
        if kind == "playlist":
            lists.playlist("Evening", lists.ids[::-1])
            lists.playlist("Morning", lists.ids[:3])
        else:
            self.model.refresh()
        index = {"artist": 1, "album": 2}.get(kind)
        if index is None:
            _call(self.window, lists.bar.qt_app, "go", 3)
        else:
            _call(self.window, lists.bar.qt_app, "goLibrary", index)
        self.view = _shown(self.window, kind + "CollectionView")

    def uid(self, songs):
        """The card that holds this many songs."""
        rows = [self.model.uidAt(i) for i in range(self.model.rowCount())]
        return next(uid for uid in rows if self.model.entity(uid)["trackCount"] == songs)

    def cell(self, uid):
        rows = [self.model.uidAt(i) for i in range(self.model.rowCount())]
        self.view.setProperty("currentIndex", rows.index(uid))
        wait(60)
        return self.view.property("currentItem")

    def play(self, uid, way):
        cell = self.cell(uid)
        if way == "button":
            button, = [i for i in _below(cell) if i.objectName() == "collectionPlayButton"]
            QTest.mouseMove(self.window, self.lists.point(cell))
            wait(60)
            QTest.mouseClick(self.window, Qt.LeftButton, Qt.NoModifier, self.lists.point(button))
        else:
            QTest.mouseClick(self.window, Qt.RightButton, Qt.NoModifier, self.lists.point(cell))
            wait(200)
            menu = self.window.findChild(QObject, self.kind + "CollectionMenu")
            item = _run(menu, "itemAt(0)")
            assert item.property("text") == "Play"
            QTest.mouseClick(item.window(), Qt.LeftButton, Qt.NoModifier, self.lists.point(item))
        wait(200)


@pytest.mark.parametrize("way", ["button", "menu"])
@pytest.mark.parametrize("kind", CARDS)
def test_play_on_a_card_takes_the_place_of_the_last_list(lists, kind, way):
    cards = Cards(lists, kind)
    lists.queue.appendEntries([{"id": EXTRA}])
    uid = cards.uid(8)
    order = [e["id"] for e in cards.model.playbackEntries([uid])]
    assert sorted(order) == sorted(lists.ids)

    cards.play(uid, way)
    # It used to go in front of the last one, which was still there afterwards.
    assert lists.entries() == [
        (order[0], "context"), (EXTRA, "queued"), *((i, "context") for i in order[1:])]
    assert lists.mgr.source == (kind, uid)

    # A card names no order, so a lit shuffle button has to mean something here.
    lists.player.shuffle = True
    orders = set()
    for _ in range(4):
        cards.play(uid, way)
        ids = [i for i, via in lists.entries() if via == "context"]
        assert sorted(ids) == sorted(order)
        orders.add(tuple(ids))
    assert lists.player.shuffle is True and len(orders) > 1


@pytest.mark.parametrize("kind", CARDS)
def test_several_cards_are_one_selection(lists, kind):
    cards = Cards(lists, kind)
    rows = [cards.model.uidAt(i) for i in range(cards.model.rowCount())][:2]
    cards.model.setSelectedMultiple(rows)
    wait(60)
    cards.play(rows[0], "menu")

    expected = [e["id"] for e in cards.model.playbackEntries(rows)]
    assert lists.queue.trackIds() == expected
    assert lists.queue.collectionName == "your selection"


# ------------------------------------------------- what the listener thinks of it


@pytest.mark.parametrize("kind", COLLECTIONS)
def test_the_menu_says_and_takes_back_what_is_thought_of_a_song(lists, kind):
    songs, opinions = lists.open(kind), lists.registry.get_service("track_service").opinions
    lists.menu(1)
    lists.row_named("favoriteRow", "Add to favorites")
    assert opinions() == {songs[1]: "favorite"}
    lists.menu(1)
    lists.row_named("suggestLessRow", "Suggest less")
    assert opinions() == {songs[1]: "less"}, "one or the other"
    lists.menu(1)
    lists.row_named("suggestLessRow", "Suggest as usual")
    assert opinions() == {}


def test_the_menu_of_a_selection_is_about_all_of_it(lists):
    songs, service = lists.open("album"), lists.registry.get_service("track_service")
    service.set_opinion([songs[0]], "favorite")
    lists.select(0, 2)
    lists.menu(2)
    lists.row_named("favoriteRow", "Add to favorites")
    assert service.opinions() == {songs[0]: "favorite", songs[2]: "favorite"}
    lists.menu(2)
    lists.row_named("favoriteRow", "Remove from favorites")
    assert service.opinions() == {}
