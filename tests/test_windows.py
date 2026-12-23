"""Several windows together: which one a page opens in, Back, questions, keys and moving between them.

What one window is, and closing it, is in test_quilt_windows.py.
"""
import io
import time

import pytest
from PIL import Image
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtTest import QTest

from app.artwork import THUMB_SIZE
from app.artwork.cover_store import CoverStore
from app.gui.quilt import runtime_root
from app.models.track import Album
from app.utils.library_paths import covers_db_path
from nocturne_shell import active, wait
from test_panels import answer, guard, js
from test_player_bar import _run
from test_quilt_music_panels import below, settle
from test_quilt_shell import WORKSPACE, compiled  # noqa: F401
from test_quilt_windows import dialogs, live, together  # noqa: F401
from test_tile_size import backend  # noqa: F401
from test_track_drop import LINES, Drops
from test_track_sweep import Hand
from test_window_drag import Desktop, guides

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")


def rows(live, win):  # noqa: F811
    """The menu open in a window, as {text: whether it can be chosen}."""
    return {text: item.isEnabled() for text, item in live.menu(win).items()}


def choose(live, win, text):  # noqa: F811
    item = live.menu(win)[text]
    QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, live.at(item))
    settle()


def ways(live, win=None):  # noqa: F811
    """What a window's Back goes through."""
    windowId = win.property("windowId") if win else "main"
    found = live.content.property("routes").ways(-1, windowId)
    return [one["label"] for one in js(found)]


# ------------------------------------------------------------- where a page opens


def test_a_link_stays_in_its_window(live):  # noqa: F811
    win = together(live, "home", "queue")
    live.link("home", "openAlbum", 1)
    assert live.inside(win) == ["album", "queue"] and live.tree == "songs"
    # A link in Queue goes to the library panel beside it, and not to the main window.
    live.link("queue", "openArtist", 1)
    assert live.inside(win) == ["artist", "queue"] and live.tree == "songs"
    # Details is of Queue's kind.
    live.link("artist", "openDetails")
    assert live.inside(win) == ["artist", "details"] and live.tree == "songs"
    live.everywhere()


def test_a_link_with_no_place_there_opens_in_the_main_window(live):  # noqa: F811
    live.lay("songs", "queue")
    win = live.detach("queue")
    assert active(win)
    live.link("queue", "openArtist", 1)
    assert live.inside(win) == ["queue"] and live.tree == "artist"
    assert live.window.isActive() and live.focused() == "artist"


def test_the_sidebar_never_changes_another_window(live):  # noqa: F811
    win = together(live, "home", "lyrics")
    for name, tree in (("Albums", "albums"), ("Queue", "queue"), ("Details", "details"), ("Artists", "artists")):
        live.click("nav_" + name)
        assert live.tree == tree and live.inside(win) == ["home", "lyrics"]
    # Its search box neither.
    live.click("globalSearchField")
    live.type("on")
    assert live.tree == "search" and live.inside(win) == ["home", "lyrics"]


@pytest.mark.parametrize("minimized", [False, True])
def test_a_page_on_screen_elsewhere_brings_its_window_forward(live, minimized):  # noqa: F811
    live.lay("songs", "queue", "home")
    win = live.detach("queue")
    assert active(live.window)
    if minimized:
        win.showMinimized()
        wait(20)
    live.click("nav_Queue")
    assert win.isActive() and win.visibility() == win.Visibility.Windowed
    assert live.inside(win) == ["queue"] and live.tree == ["songs", "home"]
    assert live.used == "queue" and live.item("outline-queue").opacity() > 0


def test_searching_from_the_main_window_finds_the_page_elsewhere(live):  # noqa: F811
    live.lay("songs", "search")
    win = live.detach("search")
    assert active(live.window)
    live.click("globalSearchField")
    live.type("on")
    assert live.window.isActive() and live.item("globalSearchField").hasActiveFocus(), "typing goes on"
    assert live.item("searchView").property("query") == "on" and live.tree == "songs"
    live.key(Qt.Key_Return)
    assert win.isActive() and live.tree == "songs"
    # And putting the search box away leaves the keyboard in the main window.
    assert active(live.window)
    live.click("globalSearchField")
    live.key(Qt.Key_Escape)
    live.key(Qt.Key_Escape)
    assert live.window.isActive() and live.focused() == "songs"


def test_a_panel_of_its_own_is_beside_the_one_that_asked(live):  # noqa: F811
    live.lay("songs", "home")
    win = live.detach("home")
    win.resize(700, 560)
    assert active(win)
    live.engine.singletonInstance("App", "BrowsePanels").open("album", 1)
    settle()
    assert live.inside(win) == ["home", "album"] and live.tree == "songs"
    assert active(live.window)
    live.engine.singletonInstance("App", "BrowsePanels").open("album", 2)
    settle()
    assert len(live.ids) == 2 and len(live.inside(win)) == 2
    live.everywhere()


# --------------------------------------------------------------- Back and Forward


def test_back_is_for_its_own_window(live):  # noqa: F811
    live.lay("songs", "home")
    win = live.detach("home")
    live.click("nav_Albums")
    live.link("home", "openAlbum", 1)
    live.click("nav_Artists")
    assert ways(live) == ["Albums", "Songs"] and ways(live, win) == ["Home"]
    live.press(win, "navigationBackButton")
    assert live.inside(win) == ["home"] and live.tree == "artists"
    live.back()
    live.back()
    assert live.tree == "songs" and live.inside(win) == ["home"]
    live.press(win, "navigationForwardButton")
    assert live.inside(win) == ["album"] and live.tree == "songs"
    # The keys and the mouse's buttons go to the window they are pressed in.
    assert active(win)
    QTest.keyClick(win, Qt.Key_Left, Qt.AltModifier)
    settle()
    assert live.inside(win) == ["home"] and live.tree == "songs"
    QTest.mouseClick(win, Qt.ForwardButton, Qt.NoModifier, live.at(live.panel("home")))
    settle()
    assert live.inside(win) == ["album"] and live.tree == "songs"
    assert active(live.window)
    live.key(Qt.Key_Right, Qt.AltModifier)
    settle()
    assert live.tree == "albums" and live.inside(win) == ["album"]


def test_a_panel_takes_its_history_along(live):  # noqa: F811
    live.lay("songs", "home")
    live.link("home", "openAlbum", 1)
    assert ways(live) == ["Home"]
    win = live.detach("album")
    assert ways(live) == [] and ways(live, win) == ["Home"]
    live.press(win, "navigationBackButton")
    assert live.inside(win) == ["home"]
    live.press(win, "returnButton")
    assert not live.apart and live.tree == ["songs", "home"]
    live.forward()
    assert live.tree == ["songs", "album"]


def test_something_new_leaves_the_other_windows_forward_alone(live):  # noqa: F811
    live.lay("songs", "home")
    win = live.detach("home")
    live.link("home", "openAlbum", 1)
    live.press(win, "navigationBackButton")
    live.click("nav_Albums")
    live.press(win, "navigationForwardButton")
    assert live.inside(win) == ["album"]
    # In its own it is gone.
    live.press(win, "navigationBackButton")
    live.link("home", "openArtist", 1)
    assert not live.find(win, "navigationForwardButton").isEnabled()


def test_a_panel_closed_in_a_window_opens_there_again(live):  # noqa: F811
    win = together(live, "queue", "lyrics")
    live.press(win, live.find(win, "close-lyrics"))
    assert live.inside(win) == ["queue"] and ways(live, win) == ["Lyrics"] and ways(live) == []
    live.press(win, "navigationBackButton")
    assert live.inside(win) == ["queue", "lyrics"] and live.tree == "songs"
    live.press(win, "navigationForwardButton")
    assert live.inside(win) == ["queue"]
    # Once the window has gone, it is the main one's to open.
    live.press(win, "returnButton")
    assert live.tree == ["songs", "queue"] and ways(live)[0] == "Lyrics"
    live.back()
    assert live.tree == ["songs", "queue", "lyrics"]


def test_a_window_and_a_panel_closed_in_it_come_back_in_turn(live):  # noqa: F811
    win = together(live, "queue", "lyrics")
    live.press(win, live.find(win, "close-lyrics"))
    win.close()
    settle()
    assert len(ways(live)) == 1, "the panel is the window's to open"
    live.back()
    again, = live.apart
    assert live.inside(again) == ["queue"] and ways(live, again) == ["Lyrics"]
    live.press(again, "navigationBackButton")
    assert live.inside(again) == ["queue", "lyrics"]


def test_the_list_behind_an_arrow(live):  # noqa: F811
    live.lay("songs", "home")
    win = live.detach("home")
    for album in (1, 2):
        live.link(live.inside(win)[0], "openAlbum", album)
    live.press(win, "navigationBackButton", Qt.RightButton)
    listed = list(rows(live, win))
    assert len(listed) == 2 and listed[-1] == "Home"
    choose(live, win, "Home")
    assert live.inside(win) == ["home"] and live.tree == "songs"
    wait(20)
    assert win.isActive() and win.activeFocusItem().window() == win


# --------------------------------------------------------- questions and messages


def shown(live, name):  # noqa: F811
    """The window a dialog or message is showing in, or None."""
    for win in (live.window, *live.apart):
        for item in below(win.contentItem()):
            if item.objectName() == name and item.isVisible() and item.opacity() > 0:
                return win
    found, = [one for one in dialogs(live.window) if one.objectName() == name]
    return found.property("contentItem").window() if found.property("visible") else None


def test_questions_open_where_they_are_asked(live):  # noqa: F811
    live.lay("songs", "home", "queue")
    live.link("home", "editTrack", 1)
    win = live.detach("trackEditor")
    live.vm("editVM").title = "Half typed"
    assert active(win)
    live.link("trackEditor", "leaveEditor", 7)
    assert shown(live, "discardEditsDialog") == win
    QTest.keyClick(win, Qt.Key_Escape)
    wait(200)
    # Asked from the main window, about the same edits.
    assert active(live.window)
    live.content.editTrack(2)
    settle()
    assert shown(live, "replaceEditorDialog") == live.window
    live.key(Qt.Key_Escape)
    wait(200)
    # About a window that is not the one in use. It comes forward.
    win.close()
    settle()
    assert shown(live, "closeGuard") == win and win.isActive()
    answer(live, False)


def test_messages_and_refusals_are_in_the_window_in_use(live):  # noqa: F811
    live.lay("songs", "home")
    win = live.detach("home")
    assert active(win)
    live.content.openAlbum(999)
    settle()
    assert shown(live, "navigationToast") == win
    live.vm("sourceVM").download_blocked.emit(1, "It has no plugin")
    settle()
    assert shown(live, "downloadBlockedDialog") == win
    QTest.keyClick(win, Qt.Key_Escape)
    wait(200)
    live.vm("pluginsVM").consent_required.emit("one", "One", "Its terms")
    settle()
    assert shown(live, "consentDialog") == win
    QTest.keyClick(win, Qt.Key_Escape)
    wait(200)
    assert active(live.window)
    live.vm("sourceVM").download_blocked.emit(1, "It has no plugin")
    settle()
    assert shown(live, "downloadBlockedDialog") == live.window


def test_the_window_goes_under_a_question(live):  # noqa: F811
    """One about the window's own edits goes on in the main window, and no dialog is left behind."""
    live.lay("songs", "home")
    win = live.detach("home")
    assert active(win)
    live.vm("sourceVM").download_blocked.emit(1, "It has no plugin")
    settle()
    assert shown(live, "downloadBlockedDialog") == win
    win.close()
    settle()
    assert not live.apart and shown(live, "downloadBlockedDialog") == live.window
    assert active(live.window)
    live.key(Qt.Key_Escape)
    wait(200)
    assert shown(live, "downloadBlockedDialog") is None


def test_the_window_goes_under_a_dialog_of_its_page(live):  # noqa: F811
    """It goes on in the main window too, so that nothing typed or running in it is lost."""
    live.lay("songs", "home")
    win = live.detach("home")
    page = next(i for i in live.panel("home").property("body").childItems() if i.isVisible())
    one = dialogs(page)[0]
    one.open()
    wait(20)
    assert one.property("contentItem").window() == win
    win.close()
    settle()
    assert not live.apart and one.property("visible") and one.property("contentItem").window() == live.window
    assert active(live.window)
    live.click(next(i for i in below(live.window.contentItem()) if i.property("text") == "Cancel" and i.isVisible()))
    wait(200)
    assert not one.property("visible")
    live.back()
    assert live.inside(live.apart[0]) == ["home"]


# --------------------------------------------------------------------------- keys


def test_keys_in_every_window(live):  # noqa: F811
    live.lay("songs", "queue", "home")
    win = live.detach("queue")
    player = live.player

    def key(name, modifiers=Qt.NoModifier):
        assert active(win)
        QTest.keyClick(win, name, modifiers)
        settle()

    shuffled, repeat, volume = player.shuffle, player.repeatMode, player.volume
    key(Qt.Key_S, Qt.ControlModifier)
    assert player.shuffle != shuffled
    key(Qt.Key_R, Qt.ControlModifier)
    assert player.repeatMode != repeat
    key(Qt.Key_Down)
    assert player.volume == pytest.approx(volume - .05)
    assert win.isActive()
    # These are the main window's.
    key(Qt.Key_5, Qt.ControlModifier)
    assert live.window.isActive() and live.tree == ["songs", "home"]
    key(Qt.Key_I, Qt.ControlModifier)
    assert live.window.isActive() and "details" in live.tree and live.inside(win) == ["queue"]
    key(Qt.Key_F, Qt.ControlModifier)
    assert live.window.isActive() and live.item("globalSearchField").hasActiveFocus()
    # Undo is for all of them. That was Queue leaving, so there is no window to let go of
    # the key in.
    assert active(win)
    QTest.keyPress(win, Qt.Key_Z, Qt.ControlModifier)
    settle()
    assert not live.apart


# ------------------------------------------------------------- moving from a menu


def test_move_to_lists_the_other_windows(live):  # noqa: F811
    win = together(live, "queue", "lyrics")
    third = live.detach("lyrics")
    live.press(win, "heading-queue", Qt.RightButton)
    assert "Open in new window" not in rows(live, win), "it is alone there"
    choose(live, win, "Move to")
    listed = rows(live, win)
    assert listed["Main window"] and listed["Lyrics"] and "Queue" not in listed
    choose(live, win, "Lyrics")
    assert live.apart == [third] and live.inside(third) == ["lyrics", "queue"] and live.tree == "songs"
    # One window apart has a name of both.
    assert active(live.window)
    live.click("heading-songs", Qt.NoModifier, Qt.RightButton)
    live.click(live.row("Move to"))
    assert live.row("Lyrics and Queue").isEnabled()
    live.key(Qt.Key_Escape)
    live.key(Qt.Key_Escape)
    wait(120)
    # It is off when there is no room.
    third.resize(480, 300)
    wait(20)
    live.click("heading-songs", Qt.NoModifier, Qt.RightButton)
    live.click(live.row("Move to"))
    assert not live.row("Lyrics and Queue").isEnabled()


def test_with_one_window_there_is_nowhere_to_move_to(live):  # noqa: F811
    live.lay("songs", "queue")
    live.click("heading-songs", Qt.NoModifier, Qt.RightButton)
    listed = list(rows(live, live.window))
    assert "Open in new window" in listed and "Move to" not in listed


def test_return_goes_back_to_where_it_was(live):  # noqa: F811
    live.window.resize(1700, 900)
    live.lay("songs", "queue", "home")
    before = live.places()
    win = live.detach("queue")
    assert live.tree == ["songs", "home"]
    undos = live.undos
    live.press(win, "returnButton")
    assert not live.apart and live.tree == ["songs", "queue", "home"] and live.undos == undos + 1
    assert all(now == pytest.approx(then, abs=3) for now, then in zip(live.places(), before))
    assert live.window.isActive() and live.used == "queue"
    # Its neighbours have gone, so it is on the right.
    win = live.detach("songs")
    for page in ("queue", "home"):
        if len(live.ids) > 1:
            live.dock.dismiss(live.dock.panelOf(page), False)
            settle()
    live.click("nav_Artists")
    live.press(win, "returnButton")
    assert len(live.ids) == 2 and "songs" in live.tree
    live.everywhere()


def test_a_whole_window_returns_in_one_step(live):  # noqa: F811
    win = together(live, "queue", "lyrics")
    undos = live.undos
    live.press(win, "returnButton")
    assert not live.apart and sorted(live.tree) == ["lyrics", "queue", "songs"] and live.undos == undos + 1
    live.dock.undo()
    settle()
    assert live.inside(live.apart[0]) == ["queue", "lyrics"] and live.tree == "songs"


def test_no_room_to_return(live):  # noqa: F811
    live.window.resize(1000, 640)
    live.lay("songs", "home")
    win = live.detach("home")
    assert active(win)
    for page in ("queue", "lyrics", "artwork", "details", "albums", "artists"):
        if live.dock.roomToAdd():
            live.dock.add({"view": ["lyrics", "queue"].index(page) if page in ("lyrics", "queue") else
                           {"artwork": 19, "details": 18, "albums": 17, "artists": 16}[page]})
            settle()
    assert not live.dock.roomToAdd()
    before = live.saved()["layout"]
    assert active(win)
    live.press(win, "returnButton")
    assert live.apart == [win] and live.saved()["layout"] == before
    assert len(live.told) == 1 and shown(live, "navigationToast") == win


def test_the_heading_menu_is_the_same_everywhere(live):  # noqa: F811
    win = together(live, "queue", "home")
    win.resize(900, 700)
    wait(20)
    live.press(win, "heading-queue", Qt.RightButton)
    assert list(rows(live, win)) == ["Move right", "Open to the right", "Open below", "Open in new window",
                                     "Move to", "Close panel"]
    choose(live, win, "Move right")
    assert live.inside(win) == ["home", "queue"]
    live.press(win, "heading-queue", Qt.RightButton)
    choose(live, win, "Open below")
    choose(live, win, "Lyrics")
    assert live.inside(win) == ["home", "queue", "lyrics"] and live.tree == "songs"
    live.press(win, "heading-home", Qt.RightButton)
    choose(live, win, "Close panel")
    assert live.inside(win) == ["queue", "lyrics"]
    live.press(win, "heading-queue", Qt.RightButton)
    choose(live, win, "Open in new window")
    assert [live.inside(one) for one in live.apart] == [["lyrics"], ["queue"]]
    live.everywhere()


def test_open_in_new_window_from_the_sidebar(live):  # noqa: F811
    live.lay("songs")
    live.click("nav_Queue", Qt.NoModifier, Qt.RightButton)
    live.click(live.row("Open in new window"))
    win, = live.apart
    assert live.inside(win) == ["queue"] and live.tree == "songs"
    # One that is on screen goes there with what it has.
    panel = live.panel("songs")
    live.click("nav_Songs", Qt.NoModifier, Qt.RightButton)
    live.click(live.row("Open in new window"))
    assert panel.window() == live.apart[1] and live.tree == "home"
    live.everywhere()


def test_open_in_new_window_from_a_pin(live):  # noqa: F811
    live.vm("pinsVM").pin("album", 1)
    settle()
    live.lay("songs")
    live.click("pinned_album_1", Qt.NoModifier, Qt.RightButton)
    live.click(live.row("Open in new window"))
    win, = live.apart
    assert live.inside(win) == ["album"] and live.vm("albumVM").albumId == 1


def test_a_record_in_two_windows(live):  # noqa: F811
    """An album in each, and one is deleted."""
    live.lay("songs", "home")
    live.link("home", "openAlbum", 1)
    win = live.detach("album")
    live.link("songs", "openAlbum", 2)
    assert live.tree.startswith("browse-")
    session = live.backend.get_service("db_session")
    session.delete(session.get(Album, 1))
    session.commit()
    live.backend.get_service("event_bus").emit("album.deleted", 1)
    settle()
    assert live.inside(win) == ["home"] and live.tree.startswith("browse-")
    live.everywhere()


# --------------------------------------------------------------- tracks between them


class Tracks(Desktop):
    """Tracks that the desktop has been given. See test_track_drop for a drag without it."""

    def __init__(self, live):  # noqa: F811
        super().__init__(live, "application/x-kroma-tracks", Qt.CopyAction)
        self.drops = Drops(live, live.backend)
        self.drops.windows = [live.window, *live.apart]
        self.drops.play()

    def carry(self, mode, row, *steps, by=QPoint(-60, 0)):
        """Picks a track of a list up, and does the steps once the desktop has it."""
        table = self.drops.table(mode)
        self.source, given = table.window(), []
        covers, = [i for i in below(self.source.contentItem()) if i.metaObject().indexOfSignal("handedOver()") >= 0
                   and i.metaObject().className().startswith("CarriedTracks")]
        self.drops.kept.append(covers)

        def go():
            given.append(True)
            self.track = self.drops.carried.what["trackIds"][0]
            for step in steps:
                step()

        covers.handedOver.connect(go)
        self.start = table.property("rowLayer").mapToScene(QPointF(300, row * 58 + 29)).toPoint()
        QTest.mousePress(self.source, Qt.LeftButton, Qt.NoModifier, self.start)
        for at in (self.start + by / 2, self.start + by, self.start + by * 1.2):
            QTest.mouseMove(self.source, at)
            wait(40)
        return given

    def list_at(self, mode, y):
        """A point over a list, in its window."""
        rows = self.drops.list(mode)
        return rows.window(), rows.mapToScene(QPointF(300, y)).toPoint()

    def done(self):
        QTest.mouseRelease(self.source, Qt.LeftButton, Qt.NoModifier, self.start)
        settle()
        assert self.drops.carried.what is None
        self.drops.rest()


def test_tracks_to_the_queue_in_another_window(live):  # noqa: F811
    live.lay("songs", "queue")
    win = live.detach("queue")
    win.resize(700, 800)
    tracks = Tracks(live)
    old, seen = tracks.drops.ids(), []

    def look():
        seen.append((tracks.drops.line("queue"), tracks.drops.table("queue").property("dropRow")))

    # Under Up next, as a drag within one window.
    given = tracks.carry("library", 5, lambda: tracks.over(*tracks.list_at("queue", LINES[1] + 5)), look,
                         lambda: tracks.drop(*tracks.list_at("queue", LINES[1] + 5)))
    tracks.done()
    assert given == [True] and tracks.dropped
    assert seen == [(pytest.approx(LINES[1], abs=1), 1)]
    assert tracks.drops.ids() == old[:1] + [tracks.track] + old[1:]
    assert tracks.drops.line("queue") is None
    # And again from there, to a pin in the first window.
    evening = tracks.drops.playlist("Evening", 1)
    live.backend.get_service("pins_view_model").pin("playlist", evening)
    tracks.drops.rest()
    pin = live.at(live.find(live.window, f"pinned_playlist_{evening}"))
    tracks.carry("queue", 0, lambda: tracks.over(None, None), lambda: tracks.drop(live.window, pin))
    tracks.done()
    assert tracks.drops.playlists.get_track_ids(evening) == [1] and tracks.drops.said == ["Already in Evening"]


def test_tracks_let_go_outside_change_nothing(live):  # noqa: F811
    live.lay("songs", "queue")
    win = live.detach("queue")
    win.resize(700, 800)
    tracks = Tracks(live)
    before = tracks.drops.uids(), live.dock.snapshot().toVariant()["layout"], live.undos
    over = lambda: tracks.over(*tracks.list_at("queue", LINES[2] + 5))  # noqa: E731
    nowhere = lambda: tracks.over(None, None)  # noqa: E731
    # Past the other window, and then let go of, or Escape. For the desktop those are the same.
    for steps in ((over, nowhere), (nowhere,), ()):
        assert tracks.carry("library", 3, *steps) == [True]
        tracks.done()
        assert (tracks.drops.uids(), live.dock.snapshot().toVariant()["layout"], live.undos) == before
        assert tracks.drops.line("queue") is None
    # The next drag is one like any other.
    tracks.carry("library", 3, over, lambda: tracks.drop(*tracks.list_at("queue", LINES[2] + 5)))
    tracks.done()
    assert len(tracks.drops.uids()) == len(before[0]) + 1


def test_tracks_out_of_the_only_window_and_back(live):  # noqa: F811
    """With no other window it is only outside of it that the desktop has them."""
    live.lay("songs", "queue")
    tracks = Tracks(live)
    old = tracks.drops.ids()
    assert tracks.carry("library", 5) == []
    tracks.drops.hand = Hand(tracks.drops.table("queue"))
    assert tracks.drops.carried.stack.isVisible()
    QTest.mouseMove(live.window, tracks.list_at("queue", 200)[1])
    assert tracks.drops.line("queue") is not None
    tracks.done()
    assert tracks.drops.ids() == old

    given = tracks.carry("library", 5, lambda: tracks.over(None, None),
                         lambda: tracks.drop(*tracks.list_at("queue", LINES[2] + 5)),
                         by=QPoint(live.window.width() * 2, 0))
    tracks.done()
    assert given == [True] and tracks.dropped
    assert tracks.drops.ids() == old[:2] + [tracks.track] + old[2:]


def test_a_hand_that_waits_can_drag_again(live):  # noqa: F811
    """The desktop gets them when their picture is ready, which no movement tells of. It also
    keeps the release to itself."""
    live.lay("songs", "queue")
    live.detach("queue")
    tracks = Tracks(live)
    gestures, = [i for i in tracks.drops.table("library").childItems() if i.property("startEdge") is not None]
    tracks.drops.kept.append(gestures)
    assert tracks.carry("library", 3) == [True]
    settle()
    assert tracks.drops.carried.what is None and gestures.property("mode") == ""
    tracks.done()


def test_a_track_from_the_top_row_in_the_hands_of_the_desktop(live):  # noqa: F811
    """On its way out it scrolls nothing. Once it has been elsewhere the edge is an edge."""
    live.lay("songs", "queue")
    win = live.detach("queue")
    win.resize(700, 700)
    tracks, seen = Tracks(live), []
    tracks.drops.play(up_next=40)
    rows = tracks.drops.list("queue")
    _run(rows, "contentY = 58 * 10 + 40")
    wait(60)

    def look():
        wait(200)
        seen.append(rows.property("contentY"))

    def over(y):
        return lambda: tracks.over(*tracks.list_at("queue", y))

    # The row that is first on screen. carry() counts from the first of all.
    given = tracks.carry("queue", 10 + 40 / 58, over(20), look, over(300), over(20), look,
                         lambda: tracks.over(None, None), over(20), look)
    tracks.done()
    assert given == [True]
    assert seen[0] == 620 and seen[2] < seen[1] < 620


def test_the_covers_are_the_desktops_to_draw(live):  # noqa: F811
    live.lay("songs", "queue")
    live.detach("queue")
    tracks, seen = Tracks(live), []
    stack = tracks.drops.carried.stack
    tracks.drops.kept.append(stack)

    def look():
        covers = stack.parentItem()
        seen.append((stack.isVisible(), str(covers.property("picture").toString()).startswith("itemgrabber:")))

    tracks.carry("library", 3, look)
    tracks.done()
    assert seen == [(False, True)]


def artwork(monkeypatch, letter):
    """A cover that takes a while to read. Qt remembers one that it has, in other tests too."""
    data, read = io.BytesIO(), CoverStore.get
    Image.new("RGB", (THUMB_SIZE, THUMB_SIZE), "#c03020").save(data, "PNG")
    CoverStore(covers_db_path()).put(letter * 32, THUMB_SIZE, data.getvalue(), "png")
    monkeypatch.setattr(CoverStore, "get", lambda *what: time.sleep(.3) or read(*what))
    return letter * 32


def pictures(tracks):
    """How the first cover looks at each moment that a picture is made."""
    stack, cover, seen = tracks.drops.carried.stack, tracks.drops.carried.cover(0).childItems()[1], []
    covers = stack.parentItem()
    tracks.drops.kept += [stack, covers, cover]

    def look():
        if covers.property("picture").toString():
            effect, = [i for i in cover.childItems() if i.metaObject().className().startswith("QQuickMultiEffect")]
            seen.append((cover.property("hash"), cover.property("ready"), effect.opacity()))

    covers.pictureChanged.connect(look)
    return seen


def test_the_desktops_picture_has_the_artwork(live, monkeypatch):  # noqa: F811
    """It is taken once, so what only fades in on the covers would never be in it."""
    art = artwork(monkeypatch, "c")
    live.lay("songs", "queue")
    live.detach("queue")
    tracks = Tracks(live)
    tracks.drops.tracks.update_track_metadata(
        tracks.drops.table("library").property("listVM").trackIdAt(3), {"cover_hash": art})
    _run(live.window, "Appearance.reducedMotion = false")
    tracks.drops.rest()
    seen = pictures(tracks)
    assert tracks.carry("library", 3) == [True]
    tracks.done()
    assert seen == [(art, True, 1)]


def test_the_picture_waits_for_artwork(live, monkeypatch):  # noqa: F811
    """A tile shows a larger one than the covers do, which have to read theirs then."""
    art = artwork(monkeypatch, "d")
    live.lay("songs", "queue")
    tracks = Tracks(live)
    _run(live.window, "Appearance.reducedMotion = false")
    seen = pictures(tracks)
    what = "table: root, order: '', uids: [1], trackIds: [1], entries: [{ id: 1 }]"
    _run(tracks.drops.table("library"),
         f"TrackDrag.pickUp({{ {what}, covers: [{{ hash: '{art}', title: 'A' }}] }}, Qt.point(400, 300))")
    wait(150)
    assert seen == []
    wait(500)
    assert seen == [(art, True, 1)]
    _run(live.window, "TrackDrag.cancel()")
    tracks.drops.rest()


def test_a_panel_is_no_track_and_a_track_no_panel(live):  # noqa: F811
    live.lay("songs", "queue", "home")
    win = live.detach("queue")
    win.resize(700, 800)
    tracks, seen = Tracks(live), []
    before = tracks.drops.uids(), live.tree, live.inside(win)

    def look():
        seen.append((js(live.dock.property("carried")), live.drop, guides(live, win), guides(live, live.window)))

    tracks.carry("library", 3, lambda: tracks.over(live.window, live.at(live.panel("home"))), look,
                 lambda: tracks.over(win, live.at(live.panel("queue"), .5, .02)), look,
                 lambda: tracks.drop(live.window, live.at(live.panel("home"))))
    tracks.done()
    assert seen == [(None, None, (False, None), (False, None))] * 2
    assert not tracks.dropped and (tracks.drops.uids(), live.tree, live.inside(win)) == before

    # The queue's rows know nothing of a panel that is over them.
    desktop = Desktop(live)
    row = []
    desktop.carry(live.window, "heading-home",
                  lambda: desktop.over(*tracks.list_at("queue", LINES[2] + 5)),
                  lambda: row.append(tracks.drops.table("queue").property("dropRow")),
                  lambda: desktop.over(None, None), desktop.release)
    assert row == [-1]


def test_tracks_of_another_kroma(live):  # noqa: F811
    """They have the same name, and nothing is being carried here."""
    live.lay("songs", "queue")
    tracks = Tracks(live)
    before = tracks.drops.uids()
    tracks.source, tracks.start = live.window, QPoint(5, 5)
    tracks.drop(*tracks.list_at("queue", LINES[2] + 5))
    assert not tracks.dropped and tracks.drops.uids() == before
