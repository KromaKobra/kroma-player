"""Going places in a live workspace: click to navigate, drag to arrange.

One tab is for browsing. Whatever is clicked in the sidebar turns up there, and
what is moved out of it leaves the page before it behind. Driven with real input:
what matters is where a view lands and what is left where it was.
"""
import json

from PySide6.QtCore import QObject, QPoint, QPointF, Qt, QUrl
from PySide6.QtQml import QQmlComponent, QQmlExpression
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtTest import QTest
import pytest
import shiboken6

from app.gui.quilt import runtime_root
from app.models.track import Album, Artist, Track
from nocturne_shell import wait
from test_gui_bundle import rcc  # noqa: F401
from test_quilt_music_panels import Shell, below, settle
from test_quilt_shell import WORKSPACE, compiled  # noqa: F401
from test_tile_size import backend  # noqa: F401
from tests.fakes.providers import FakeRegistry, FakeTrackSource
from tests.fakes.providers import row as provided

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/build-quilt")

BESIDE = Qt.ControlModifier


def js(value):
    return value.toVariant() if hasattr(value, "toVariant") else value


def flat(node):
    """A layout tree as nested lists of the views in front, groups as tuples."""
    if not node:
        return []
    if "tabs" in node:
        return node["current"] if len(node["tabs"]) == 1 else tuple(node["tabs"])
    return [flat(child) for child in node.get("row") or node["column"]]


class Live(Shell):
    @property
    def tree(self):
        return flat(js(self.dock.saveLayout())["main"])

    @property
    def pending(self):
        return js(self.dock.property("pending"))

    @property
    def drop(self):
        return js(self.dock.property("drop"))

    @property
    def used(self):
        return self.dock.property("inUse")

    @property
    def main(self):
        """What the browsing tab shows."""
        return self.dock.property("mainViewId")

    @property
    def undos(self):
        return len(js(self.dock.property("undoStack")))

    def history(self, name):
        """The pages a view has been to, as views of the window, and which it is at."""
        panel = self.panel(name)
        read = QQmlExpression(self.engine.contextForObject(panel), panel,
                              "JSON.stringify([history.entries.map(one => one.view), history.cursor])")
        return tuple(json.loads(read.evaluate()[0]))

    def choose(self, view, text):
        """A command of a view's heading menu. False if it cannot be given."""
        self.click("options-" + view)
        row = self.row(text)
        if not row.isEnabled():
            self.key(Qt.Key_Escape)
            return False
        self.click(row)
        return True

    def row(self, text):
        """The row of an open menu that says this."""
        found, = [i for i in below(self.window.contentItem())
                  if i.isVisible() and i.property("text") == text and i.property("iconName") is not None]
        return found

    def vm(self, name):
        return self.engine.rootContext().contextProperty(name)

    def seen(self, name):
        found = [i for i in below(self.window.contentItem()) if i.objectName() == name and i.isVisible()]
        assert len(found) == 1, (name, len(found))
        return found[0]

    def there(self, name):
        return any(i.objectName() == name and i.isVisible() for i in below(self.window.contentItem()))

    def at(self, item, x=.5, y=.5):
        return item.mapToScene(QPointF(item.width() * x, item.height() * y)).toPoint()

    def click(self, name, modifiers=Qt.NoModifier, button=Qt.LeftButton):
        item = self.seen(name) if isinstance(name, str) else name
        QTest.mouseClick(self.window, button, modifiers, self.at(item))
        settle()

    def key(self, *args):
        QTest.keyClick(self.window, *args)
        settle()

    def type(self, text):
        for letter in text:
            QTest.keyClick(self.window, letter)
        settle()

    def drag(self, name, to, release=True):
        """Picks `name` up and takes it to a point of the window."""
        item = self.seen(name)
        start = self.at(item, .3)
        QTest.mousePress(self.window, Qt.LeftButton, Qt.NoModifier, start)
        for step in range(1, 7):
            QTest.mouseMove(self.window, start + (to - start) * step / 6)
            wait(5)
        if release:
            self.let_go(to)

    def let_go(self, at):
        QTest.mouseRelease(self.window, Qt.LeftButton, Qt.NoModifier, at)
        settle()

    def rect(self, name):
        item = self.panel(name)
        at = item.mapToItem(self.dock, QPointF(0, 0))
        return [round(n) for n in (at.x(), at.y(), item.width(), item.height())]

    def focused(self):
        """The view the keyboard is in."""
        item = self.window.activeFocusItem()
        while item is not None and item.property("panelId") is None:
            item = item.parentItem()
        return item.property("panelId") if item is not None else ""

    def text(self, name):
        return next(i.property("text") for i in below(self.window.contentItem())
                    if i.objectName() == name and i.isVisible())

    def saved(self):
        wait(380)
        return json.loads(self.settings.sessionValue(WORKSPACE, ""))

    def restart(self, backend, loaded):  # noqa: F811
        self.window.close()
        shiboken6.delete(self.window)
        again = type(self)(backend, loaded)
        settle()
        return again


@pytest.fixture
def live(backend, compiled):  # noqa: F811
    opened = Live(backend, compiled)
    opened.queue.append_track_ids([1, 2, 3])
    opened.play(1)
    yield opened
    if shiboken6.isValid(opened.window):
        opened.window.setProperty("quitApproved", True)
        opened.window.close()
    assert not opened.warnings


def test_panel_actions_follow_heading_hover_and_keyboard_focus(live):
    live.click("nav_Songs")
    live.click("nav_Queue", BESIDE)
    options = live.seen("options-queue")
    controls = options.parentItem()
    QTest.mouseMove(live.window, live.at(options))
    settle()
    assert controls.opacity() == 1
    QTest.mouseMove(live.window, live.at(live.panel("songs")))
    settle()
    assert controls.opacity() == 0
    options.forceActiveFocus(Qt.TabFocusReason)
    assert controls.opacity() == 1


def side_by_side(live):
    live.click("nav_Albums")
    live.click("nav_Queue", BESIDE)
    assert live.tree == ["albums", "queue"]


# --------------------------------------------------- the interaction it is all for


@pytest.fixture
def wall(backend):  # noqa: F811
    """Enough albums to scroll through."""
    session = backend.get_service("db_session")
    for number in range(40):
        track = Track(title=f"Wall {number}", duration_seconds=100, artists=[session.get(Artist, 1)])
        track.albums = [Album(name=f"Wall {number:02}")]
        session.add(track)
    session.commit()
    backend.get_service("albums_view_model").refresh()


class Albums:
    """The wall of albums: where it is scrolled to and what is selected on it."""

    def __init__(self, live):
        self.live = live
        self.model = live.vm("albumsVM")

    @property
    def grid(self):
        return self.live.item("albumCollectionView")

    @property
    def first(self):
        """The first album of the row at the top."""
        grid = self.grid
        row = round((grid.property("contentY") - grid.property("originY")) / grid.property("cellHeight"))
        return row * grid.property("columns")

    @property
    def selected(self):
        return js(self.model.selectedUids())

    def browse(self):
        """Scrolls down, and selects one with the pointer."""
        self.grid.setProperty("contentY", self.grid.property("originY") + 2 * self.grid.property("cellHeight"))
        settle()
        tile = QPointF(self.grid.property("cellWidth") * .5, self.grid.property("cellHeight") * .5)
        QTest.mouseClick(self.live.window, Qt.LeftButton, Qt.NoModifier, self.grid.mapToScene(tile).toPoint())
        wait(300)
        assert self.first and len(self.selected) == 1
        return self.first, self.selected


def away(live):
    """Uses another application for a moment."""
    other = QQuickWindow()
    other.show()
    other.requestActivate()
    wait(60)
    live.window.requestActivate()
    wait(60)
    other.close()


@pytest.mark.parametrize("last", ["albums", "queue"])
@pytest.mark.parametrize("how", ["heading", "rail", "menu"])
def test_the_queue_is_kept_in_sight_while_browsing(live, wall, how, last):
    """The whole of it. Queue goes beside Albums in one gesture, whichever way,
    and after that the sidebar goes on working as it did."""
    heard = []
    for signal in (live.player.current_track_changed, live.player.is_playing_changed, live.player.seeked):
        signal.connect(lambda *_: heard.append(1))
    live.click("nav_Albums")
    albums = Albums(live)
    top, chosen = albums.browse()
    right = live.at(live.dock, .97)
    if how == "rail":
        live.drag("nav_Queue", right)
    else:
        live.click("nav_Queue")
        assert (live.tree, live.main, live.undos) == ("queue", "queue", 0) and not live.pending
        if how == "heading":
            live.drag("heading-queue", right)
        else:
            assert live.choose("queue", "Move to right")
    assert live.tree == ["albums", "queue"] and not live.pending
    assert live.main == "albums" and live.focused() == "queue" and live.undos == 1
    assert albums.selected == chosen
    if how != "rail":
        # It was out of sight, and comes back at the row it was left at.
        columns = albums.grid.property("columns")
        assert albums.first <= top < albums.first + columns

    # Using the queue, and then something else altogether.
    rows, = [i for i in below(live.panel("queue")) if i.objectName() == "trackList" and i.isVisible()]
    QTest.mouseClick(live.window, Qt.LeftButton, Qt.NoModifier, rows.mapToScene(QPointF(200, 80)).toPoint())
    settle()
    picked = js(live.queue.selectedUids())
    assert len(picked) == 1
    away(live)
    assert live.tree == ["albums", "queue"] and live.focused() == "queue"

    live.click("heading-" + last)
    live.click("nav_Artists")
    assert live.tree == ["artists", "queue"] and not live.pending
    assert live.main == live.focused() == "artists"
    live.click("nav_Queue")
    assert live.tree == ["artists", "queue"] and live.focused() == "queue" and live.main == "artists"
    assert js(live.queue.selectedUids()) == picked
    live.click("back-artists")
    assert live.tree == ["albums", "queue"] and live.main == "albums"
    assert albums.selected == chosen
    live.click("close-queue")
    assert live.tree == "albums" and live.rect("albums")[2] == round(live.dock.width())
    assert not heard and live.player.current_track_id == 1


# --------------------------------------------------------------- the browsing tab


def test_the_browsing_tab_is_the_same_one_whatever_is_used(live):
    """It goes by its place. Focus, size and which tab is in front say nothing."""
    side_by_side(live)
    live.click("nav_Settings", Qt.NoModifier, Qt.MiddleButton)
    assert live.tree == [("albums", "settings"), "queue"]
    for name in ("heading-queue", "heading-settings", "switch-settings-albums", "switch-albums-settings",
                 "heading-queue"):
        live.click(name)
        assert live.main == "albums"
    left = live.panel("settings")
    live.dock.adjust("settings", -60, 0)
    settle()
    live.dock.reorder("settings", -1)
    assert live.tree == [("settings", "albums"), "queue"] and left.isVisible() and live.main == "albums"
    # Going somewhere brings it forward, where it is, and leaves the other tab.
    live.click("heading-queue")
    live.click("nav_Artists")
    assert live.tree == [("settings", "artists"), "queue"] and live.main == "artists"
    assert live.panel("artists").isVisible() and live.undos == 4


def test_moving_the_whole_group_takes_the_browsing_tab_with_it(live):
    side_by_side(live)
    live.click("nav_Settings", Qt.NoModifier, Qt.MiddleButton)
    both = live.dock.property("mainStackId")
    manager = live.dock.property("manager")
    manager = manager.toQObject() if hasattr(manager, "toQObject") else manager
    manager.movePanels(["albums", "settings"], "settings", live.dock,
                       {"kind": "edge", "side": "right", "fraction": .5})
    settle()
    assert live.tree == ["queue", ("albums", "settings")] and live.main == "albums"
    assert both and live.dock.property("mainStackId")


# -------------------------------------------------------------- clicking about


def test_a_click_always_goes_to_the_browsing_tab(live):
    side_by_side(live)
    live.click("heading-queue")
    for name in ("Songs", "Artists", "Albums"):
        live.click("nav_" + name)
        assert live.tree == [name.lower(), "queue"] and live.main == name.lower()
        assert not live.pending and live.undos == 1
        live.click("heading-queue")
    assert live.history("albums") == ([13, 4, 4, 4, 4], 4)
    # Once more to where it is already is not another step.
    live.click("nav_Albums")
    live.click("nav_Albums")
    assert live.history("albums") == ([13, 4, 4, 4, 4], 4)


def test_a_view_behind_another_is_brought_forward_where_it_is(live):
    side_by_side(live)
    live.dock.request("queue", "tab", "")
    live.dock.reset()
    live.click("nav_Queue", BESIDE)
    # With the words in front of it.
    live.dock.add("lyrics")
    live.dock.place(live.dock.moving("lyrics"), {
        "kind": "tab", "stackId": live.panel("queue").property("_stackId")}, False)
    settle()
    assert live.tree == ["home", ("queue", "lyrics")] and not live.panel("queue").isVisible()
    before = live.history("queue")
    live.click("nav_Queue")
    assert live.tree == ["home", ("queue", "lyrics")] and live.panel("queue").isVisible()
    assert live.main == "home" and live.focused() == "queue" and live.history("queue") == before


def test_an_album_is_not_the_wall_of_albums(live):
    """They light the same entry, and each is gone to by itself."""
    live.window.openAlbum(1)
    settle()
    live.dock.moveTo("album", "right")
    settle()
    assert live.tree == ["home", "album"] and live.main == "home"
    live.click("nav_Albums")
    assert live.tree == ["albums", "album"] and live.main == "albums"
    assert live.vm("albumVM").albumId == 1
    live.window.openAlbum(1)
    settle()
    assert live.tree == ["albums", "album"] and live.focused() == "album"
    # Another one is not that one either.
    live.window.openAlbum(2)
    settle()
    assert live.tree == ["browse-1", "album"] and live.main == "browse-1"
    assert live.vm("albumVM").albumId == 1 and live.panel("browse-1").property("entity") == 2


def test_the_playlists_leave_an_open_one_where_it_is(live, backend):  # noqa: F811
    playlists = backend.get_service("playlist_service")
    first = playlists.create_playlist("First")
    live.window.openPlaylist(first)
    settle()
    live.dock.moveTo("playlists", "right")
    settle()
    assert live.tree == ["home", "playlists"] and live.text("title-playlists") == "First"
    live.click("nav_Playlists")
    assert live.tree == ["playlists", "browse-1"] and live.main == "playlists"
    assert live.item("playlistsView").property("openId") == -1
    assert (live.panel("browse-1").property("kind"), live.panel("browse-1").property("entity")) == ("playlist", first)


def test_back_goes_past_what_is_open_somewhere_else(live):
    """Or the arrow would stop there for good."""
    live.click("nav_Artists")
    live.click("nav_Songs")
    live.click("nav_Artists", BESIDE)
    assert live.tree == ["songs", "artists"]
    live.click("back-songs")
    assert live.tree == ["home", "artists"] and live.main == "home"
    live.click("forward-home")
    assert live.tree == ["songs", "artists"] and live.main == "songs"


# ---------------------------------------------------- moving it out of the main area


def right(live):
    return live.at(live.dock, .97)


def test_the_page_before_it_is_left_with_its_own_history(live):
    live.click("nav_Albums")
    live.click("nav_Queue")
    assert live.history("queue") == ([13, 4, 1], 2)
    live.drag("heading-queue", right(live), release=False)
    shown = live.drop
    # What goes and what stays are both said before anything has happened.
    assert shown["label"] == "Split right" and shown["left"]["label"] == "Albums"
    assert live.item("leftPreview").isVisible()
    assert live.tree == "queue" and live.history("queue") == ([13, 4, 1], 2)
    QTest.keyClick(live.window, Qt.Key_Escape)
    live.let_go(right(live))
    assert live.tree == "queue" and live.main == "queue" and live.history("queue") == ([13, 4, 1], 2)
    assert live.undos == 0
    live.drag("heading-queue", right(live))
    assert live.tree == ["albums", "queue"]
    assert [shown[k] for k in "xywh"] == pytest.approx(live.rect("queue"), abs=2)
    assert [shown["left"][k] for k in "xywh"] == pytest.approx(live.rect("albums"), abs=2)
    # Forward does not open it a second time.
    assert live.history("albums") == ([13, 4], 1) and live.history("queue") == ([1], 0)
    live.click("back-albums")
    assert live.tree == ["home", "queue"]


def test_the_first_page_leaves_home(live):
    live.dock.openWorkspace("listening")
    settle()
    assert live.main == "playing" and live.tree == [["artwork", "queue"], ("lyrics", "playing")]
    live.dock.add("queue")
    live.click("nav_Now Playing")
    assert live.choose("playing", "Move below")
    assert live.main == "home" and live.history("home") == ([13], 0)
    assert live.tree == [["artwork", "queue"], [("lyrics", "home"), "playing"]]


def test_what_is_gone_or_open_elsewhere_is_not_left(live, backend):  # noqa: F811
    playlists = backend.get_service("playlist_service")
    first = playlists.create_playlist("First")
    live.click("nav_Songs")
    live.click("nav_Artists")
    live.window.openPlaylist(first)
    settle()
    live.click("nav_Queue")
    playlists.delete_playlist(first)
    settle()
    live.click("nav_Artists", BESIDE)
    assert live.tree == ["queue", "artists"]
    live.dock.moveTo("queue", "bottom")
    settle()
    # Past the playlist, which was deleted, and Artists, which is beside it.
    assert live.main == "songs" and live.tree == [["songs", "queue"], "artists"]
    assert live.history("songs") == ([13, 4], 1)


def test_a_record_is_left_as_it_was(live):
    live.window.openArtist(1)
    settle()
    live.window.openArtist(2)
    settle()
    assert live.tree == "artist"
    assert live.choose("artist", "Move to right")
    # There is one such page, and it goes with the second of them.
    assert live.tree == ["browse-1", "artist"] and live.main == "browse-1"
    assert live.panel("browse-1").property("entity") == 1 and live.vm("artistVM").artistId == 2
    live.dock.undo()
    settle()
    assert live.tree == live.main == "artist" and live.vm("artistVM").artistId == 2
    live.click("back-artist")
    assert live.vm("artistVM").artistId == 1


def test_with_everything_open_there_is_still_a_browsing_tab(live, backend, compiled):  # noqa: F811
    live.window.resize(1900, 900)
    wait(60)
    for name in ("Songs", "Albums", "Artists", "Playlists"):
        live.click("nav_" + name, Qt.NoModifier, Qt.MiddleButton)
    live.click("switch-playlists-home")
    assert live.main == "home" and live.choose("home", "Move to right")
    assert live.main == "start" and live.tree == [("start", "songs", "albums", "artists", "playlists"), "home"]
    assert not live.dock.trial(live.dock.moving("start"), {
        "kind": "split", "stackId": live.dock.property("mainStackId"), "side": "left", "fraction": .5})
    again = live.restart(backend, compiled)
    again.window.resize(1900, 900)
    settle()
    assert again.main == "start" and again.item("startView").isVisible()
    # A link shows what is open and takes the tab for what is not.
    again.click("start_Home")
    assert again.focused() == "home" and again.main == "start"
    again.click("start_Search")
    assert again.main == "search" and not again.window.findChildren(QQuickItem, "startView")
    again.dock.undo()
    again.window.close()


def test_only_the_browsing_tab_leaves_something(live):
    side_by_side(live)
    live.click("nav_Settings", Qt.NoModifier, Qt.MiddleButton)
    # Out of a group of several: the tab stays with the others.
    live.click("switch-settings-albums")
    live.drag("heading-albums", live.at(live.panel("albums"), .5, .95))
    assert live.tree == [[("home", "settings"), "albums"], "queue"] and live.main == "home"
    # And one that was never in it just goes.
    live.drag("heading-queue", live.at(live.panel("home"), .05, .5))
    assert live.tree == [["queue", ("home", "settings")], "albums"]
    assert live.main == "home" and live.undos == 4


@pytest.mark.parametrize("how", ["drag", "menu"])
def test_it_can_join_another_group(live, how):
    live.click("nav_Albums")
    live.click("nav_Settings", BESIDE)
    live.click("nav_Queue")
    assert live.tree == ["queue", "settings"] and live.main == "queue"
    if how == "drag":
        live.drag("heading-queue", live.at(live.panel("settings")))
    else:
        assert live.choose("queue", "Move to group")
    assert live.tree == ["albums", ("settings", "queue")] and live.main == "albums"
    assert live.panel("queue").isVisible() and live.focused() == "queue" and live.there("close-queue")
    live.click("nav_Artists")
    assert live.tree == ["artists", ("settings", "queue")]
    live.click("nav_Settings")
    assert live.tree == ["artists", ("settings", "queue")] and live.panel("settings").isVisible()


def test_put_down_on_itself_it_is_as_it_was(live):
    live.click("nav_Queue")
    for at in (.5, .5), (.3, .4):
        live.drag("heading-queue", live.at(live.panel("queue"), *at), release=False)
        assert not live.drop
        live.let_go(live.at(live.panel("queue"), *at))
    assert live.tree == live.main == "queue" and live.undos == 0
    # A tab of its own has to be asked for.
    assert live.choose("queue", "Move to new tab")
    assert live.tree == ("home", "queue") and live.main == "home" and live.panel("queue").isVisible()


def test_undo_puts_it_back_with_what_was_behind_it(live):
    live.click("nav_Albums")
    live.click("nav_Queue")
    live.drag("heading-queue", right(live))
    track = live.player.current_track_id
    live.dock.undo()
    settle()
    assert live.tree == live.main == "queue" and live.history("queue") == ([13, 4, 1], 2)
    assert live.undos == 0 and live.focused() == "queue" and live.player.current_track_id == track
    live.click("back-queue")
    assert live.tree == "albums"


def test_undo_after_going_somewhere_only_moves_views(live):
    live.click("nav_Albums")
    live.click("nav_Queue")
    live.drag("heading-queue", right(live))
    live.click("nav_Artists")
    live.dock.undo()
    settle()
    # The arrangement was one view, and this is the page it has got to.
    assert live.tree == live.main == "artists" and live.undos == 0
    live.click("back-artists")
    assert live.tree == "albums"


@pytest.mark.parametrize("how", ["gone", "refused"])
def test_a_move_that_fails_changes_nothing(live, backend, how):  # noqa: F811
    """What was to be left goes while it is being dragged, or Quilt will not have it."""
    playlists = backend.get_service("playlist_service")
    first = playlists.create_playlist("First")
    live.click("nav_Albums")
    if how == "gone":
        live.window.openPlaylist(first)
        settle()
    live.click("nav_Queue")
    action = live.dock.moving("queue")
    spot = {"kind": "split", "stackId": live.dock.property("mainStackId"), "side": "right", "fraction": .5}
    assert live.dock.trial(action, spot)
    before, saved = live.history("queue"), js(live.dock.snapshot())
    if how == "gone":
        playlists.delete_playlist(first)
        settle()
    else:
        action.property("leaves").setProperty("id", "nowhere")
    assert not live.dock.place(action, spot, False)
    settle()
    assert live.tree == live.main == "queue" and live.history("queue") == before
    assert live.undos == 0 and live.dock.property("ready") and js(live.dock.snapshot()) == saved
    assert live.focused() == "queue"
    assert [i for i in below(live.window.contentItem()) if i.isVisible() and i.property("message")
            and "Nothing was changed" in i.property("message")]
    # And asked again, it leaves what there is.
    assert live.choose("queue", "Move to right") and live.tree == ["albums", "queue"]


def test_there_is_no_side_without_room(live):
    live.window.resize(940, 640)
    wait(60)
    side_by_side(live)
    live.click("heading-albums")
    live.click("options-albums")
    row = live.row("Move to right")
    assert not row.isEnabled() and row.property("shortcutHint") == "No room"
    assert live.row("Move to new tab").isEnabled()
    live.key(Qt.Key_Escape)
    live.drag("heading-albums", live.at(live.panel("albums"), .95), release=False)
    assert live.drop["label"] == "No room to the right" and live.drop["spot"] is None
    live.let_go(live.at(live.panel("albums"), .95))
    assert live.tree == ["albums", "queue"] and live.main == "albums" and live.undos == 1
    assert not live.dock.moveTo("albums", "left")
    # Ctrl+click has the tab to fall back on.
    live.click("nav_Albums", BESIDE)
    assert live.tree == [("home", "albums"), "queue"] and live.main == "home"
    assert live.panel("albums").isVisible()


def test_every_way_of_moving_it_does_the_same(live):
    def from_albums():
        live.dock.reset()
        live.click("nav_Albums")
        assert live.tree == "albums"

    def outcome():
        state = js(live.dock.snapshot())
        return (live.tree, live.main, live.history("albums"), live.history("queue"), live.focused(),
                [live.rect(name) for name in ("albums", "queue")], state["layout"]["main"])

    found = []
    for how in ("title", "rail", "menu", "keys", "ctrl"):
        from_albums()
        if how in ("title", "menu"):
            live.click("nav_Queue")
        if how == "title":
            live.drag("heading-queue", right(live))
        elif how == "rail":
            live.drag("nav_Queue", right(live))
        elif how == "menu":
            assert live.choose("queue", "Move to right")
        elif how == "keys":
            live.seen("nav_Queue").forceActiveFocus(Qt.TabFocusReason)
            live.key(Qt.Key_F10, Qt.ShiftModifier)
            live.click(live.row("Open beside"))
        else:
            live.seen("nav_Queue").forceActiveFocus(Qt.TabFocusReason)
            live.key(Qt.Key_Return, Qt.ControlModifier)
        found.append(outcome())
    assert found[0][0] == ["albums", "queue"]
    assert all(one == found[0] for one in found[1:]), found


def test_a_view_is_moved_about_from_its_menu(live):
    side_by_side(live)
    live.click("options-queue")
    assert live.row("Move to right").property("shortcutHint") == "Already there"
    live.key(Qt.Key_Escape)
    for text, tree in (("Move below", ["albums", "queue"]), ("Move above", ["queue", "albums"]),
                       ("Move to left", ["queue", "albums"]), ("Move to right", ["albums", "queue"])):
        assert live.choose("queue", text)
        assert live.tree == tree and live.main == "albums"
        split = js(live.dock.saveLayout())["main"]
        assert ("column" in split) == (text in ("Move below", "Move above"))
    assert live.undos == 5


def test_a_tab_is_opened_with_the_middle_button(live):
    live.click("nav_Albums")
    live.click("nav_Queue", Qt.NoModifier, Qt.MiddleButton)
    assert live.tree == ("albums", "queue") and live.main == "albums" and live.focused() == "queue"
    live.click("switch-queue-albums")
    # There is one queue, so this is how to get to it and not a second one.
    live.click("nav_Queue", Qt.NoModifier, Qt.MiddleButton)
    assert live.tree == ("albums", "queue") and live.panel("queue").isVisible() and live.undos == 1
    live.drag("heading-queue", right(live))
    live.click("nav_Queue", Qt.NoModifier, Qt.MiddleButton)
    assert live.tree == ["albums", "queue"]
    # Nor does it close anything.
    live.click("heading-albums", Qt.NoModifier, Qt.MiddleButton)
    live.click("heading-queue", Qt.NoModifier, Qt.MiddleButton)
    assert live.tree == ["albums", "queue"]
    live.seen("nav_Songs").forceActiveFocus(Qt.TabFocusReason)
    live.key(Qt.Key_Menu)
    live.click(live.row("Open in new tab"))
    assert live.tree == [("albums", "songs"), "queue"] and live.main == "albums"


def test_the_narrow_rail_can_be_dragged_from(live):
    live.click("nav_Albums")
    live.key(Qt.Key_B, Qt.ControlModifier)
    wait(60)
    assert live.item("navRail").width() == 64
    live.drag("nav_Queue", right(live))
    assert live.tree == ["albums", "queue"] and live.main == "albums"


# --------------------------------------------------------------- telling it apart


def test_the_main_controls_stay_where_they_are(live):
    """Focus goes about. The house, the arrows and the other headings do not."""
    side_by_side(live)

    def places():
        names = ("back-albums", "forward-albums", "title-albums", "options-albums", "title-queue", "close-queue")
        return {name: live.seen(name).mapToScene(QPointF()) for name in names}

    before = places()
    assert not live.seen("forward-albums").isEnabled() and live.seen("back-albums").isEnabled()
    assert not live.there("close-albums") and not live.there("back-queue")
    for name in ("queue", "albums", "queue"):
        live.click("heading-" + name)
        assert live.used == name and places() == before
        assert live.seen("navigationBackButton").property("text") == "Back in " + name.capitalize()
    where = before["back-albums"]
    # Wherever it goes, and whatever else is on top of it.
    for name in ("artists", "home", "songs"):
        live.click("nav_" + name.capitalize())
        assert live.seen("back-" + name).mapToScene(QPointF()) == where
    live.click("close-queue")
    live.click("nav_Queue")
    assert live.main == "queue" and live.seen("back-queue").mapToScene(QPointF()) == where
    live.click("nav_Settings", Qt.NoModifier, Qt.MiddleButton)
    assert live.seen("back-settings").mapToScene(QPointF()) == where
    assert not live.seen("back-settings").isEnabled()


@pytest.mark.parametrize("width", [1440, 940])
def test_the_browsing_tab_can_be_found_behind_another(live, width):
    live.window.resize(width, 780)
    wait(60)
    side_by_side(live)
    for name in ("Settings", "Songs", "Playlists", "Search"):
        live.click("nav_" + name, Qt.NoModifier, Qt.MiddleButton)
    assert live.main == "albums" and live.panel("search").isVisible()
    icons = [i.objectName() for i in below(live.panel("search")) if i.isVisible()
             and i.objectName().startswith("switch-search-")]
    # First of them, and there when the others have gone into the menu.
    assert icons[0] == "switch-search-albums" and (len(icons) == 1) == (width == 940)
    house = live.seen("switch-search-albums")
    QTest.mouseMove(live.window, live.at(live.panel("queue")))
    settle()
    assert house.parentItem().opacity() == 1
    assert house.property("icon") == "mainTab" and house.property("tooltip").startswith("Main browsing tab")
    live.click("options-search")
    assert live.row("Switch to Albums").property("shortcutHint") == "Main browsing tab"
    live.key(Qt.Key_Escape)
    house.forceActiveFocus(Qt.TabFocusReason)
    live.key(Qt.Key_Return)
    assert live.panel("albums").isVisible() and live.focused() == "albums"
    assert live.window.activeFocusItem().objectName() == "options-albums"


def test_the_main_heading_can_be_gone_through_with_the_keyboard(live):
    side_by_side(live)
    live.click("nav_Artists")
    live.click("back-artists")
    live.click("nav_Songs", Qt.NoModifier, Qt.MiddleButton)
    live.click("switch-songs-albums")

    def reached(start, steps):
        live.seen(start).forceActiveFocus(Qt.TabFocusReason)
        names = [live.window.activeFocusItem().objectName()]
        for _ in range(steps):
            live.key(Qt.Key_Tab)
            names.append(live.window.activeFocusItem().objectName())
        return names

    assert reached("back-albums", 3) == ["back-albums", "forward-albums", "switch-albums-songs", "options-albums"]
    live.seen("forward-albums").forceActiveFocus(Qt.TabFocusReason)
    live.key(Qt.Key_Space)
    assert live.main == "artists" and live.tree == [("artists", "songs"), "queue"]
    live.click("switch-artists-songs")
    # With nowhere to go back to, the arrows are passed over and the house is not.
    assert reached("switch-songs-artists", 2) == ["switch-songs-artists", "options-songs", "close-songs"]


def test_with_less_motion_it_is_there_at_once(live):
    """Nothing about the browsing tab is told by something moving."""
    theme = QQmlComponent(live.engine)
    theme.setData(b"import QtQuick\nimport Nocturne\nQtObject { property QtObject prefs: Theme.prefs }", QUrl())
    holder = theme.create()
    holder.property("prefs").setProperty("reducedMotion", True)
    live.click("nav_Albums")
    live.click("nav_Queue")
    live.drag("heading-queue", right(live), release=False)
    assert live.drop and live.there("dropPreview") and live.there("leftPreview")
    live.let_go(right(live))
    assert live.tree == ["albums", "queue"] and live.main == "albums"
    assert live.there("present_Queue") and live.seen("nav_Albums").property("selected")
    at = live.rect("albums"), live.rect("queue"), live.seen("back-albums").mapToScene(QPointF())
    wait(300)
    assert at == (live.rect("albums"), live.rect("queue"), live.seen("back-albums").mapToScene(QPointF()))


def test_the_sidebar_says_where_browsing_is_and_what_else_is_there(live):
    side_by_side(live)

    def marks():
        return ([name for name in ("Home", "Queue", "Artists", "Albums") if live.seen("nav_" + name).property("selected")],
                [name for name in ("Home", "Queue", "Artists", "Albums") if live.there("present_" + name)])

    QTest.mouseMove(live.window, QPoint(700, 20))
    settle()
    assert marks() == (["Albums"], ["Queue"])
    live.click("heading-queue")
    assert marks() == (["Albums"], ["Queue"]), "focus is something else"
    live.click("nav_Artists")
    QTest.mouseMove(live.window, QPoint(700, 20))
    settle()
    assert marks() == (["Artists"], ["Queue"])


# ------------------------------------------------------- where a view is opened


@pytest.mark.parametrize("last", ["playing", "queue"])
def test_the_view_used_last_does_not_decide_what_is_replaced(live, last):
    """Playing and queue beside each other, then Albums: whichever had the
    keyboard, it is the browsing tab that goes there."""
    live.click("nav_Now Playing")
    live.click("nav_Queue", BESIDE)
    live.click("heading-" + last)
    assert live.used == last and live.focused() == last
    live.click("nav_Albums")
    assert live.tree == ["albums", "queue"] and not live.pending
    assert live.main == live.focused() == "albums" and live.undos == 1
    # Back puts the page back where it was, in that view alone.
    live.click("back-albums")
    assert live.tree == ["playing", "queue"] and live.main == "playing"


def three(live):
    """The browsing tab, and two others it can be asked to choose between."""
    side_by_side(live)
    live.click("nav_Artists", BESIDE)
    assert live.tree == ["albums", "artists", "queue"] and live.main == "albums"


def test_the_question_can_be_answered_from_the_keyboard(live):
    three(live)
    assert live.choose("queue", "Move to group")
    assert set(live.pending["spots"]) == {"albums", "artists"}
    assert live.text("choose-albums") == "Stack Queue here"
    assert live.focused() == "albums"
    live.key(Qt.Key_Tab)
    live.key(Qt.Key_Tab)
    assert live.window.activeFocusItem().objectName() == "choose-artists"
    live.key(Qt.Key_Return)
    assert live.tree == ["albums", ("artists", "queue")] and live.focused() == "queue"


@pytest.mark.parametrize("how", ["cancel", "escape", "elsewhere"])
def test_giving_up_the_question_gives_the_keyboard_back(live, how):
    three(live)
    options = live.seen("options-queue")
    options.forceActiveFocus(Qt.TabFocusReason)
    live.dock.request("queue", "tab", "")
    settle()
    assert live.pending
    if how == "cancel":
        live.click("cancel-artists")
    elif how == "escape":
        live.key(Qt.Key_Escape)
    else:
        # Going somewhere is an answer of a kind. It is never left half asked.
        live.click("nav_Songs")
        assert live.tree == ["songs", "artists", "queue"] and not live.pending
        return
    assert not live.pending and live.window.activeFocusItem() is options
    assert live.tree == ["albums", "artists", "queue"]


def test_a_choice_shows_where_it_would_go(live):
    three(live)
    assert live.choose("queue", "Split right")
    QTest.mouseMove(live.window, live.at(live.panel("albums"), .5, .3))
    wait(20)
    shown = live.drop
    live.click("choose-albums")
    assert live.tree == ["albums", "queue", "artists"]
    assert [shown[k] for k in "xywh"] == pytest.approx(live.rect("queue"), abs=2)


def test_a_view_that_is_open_is_shown_where_it_is(live):
    side_by_side(live)
    live.click("heading-albums")
    live.click("nav_Queue")
    assert live.tree == ["albums", "queue"] and live.focused() == "queue" and not live.pending
    live.drag("nav_Artists", live.at(live.panel("queue")))
    assert live.tree == ["albums", ("queue", "artists")]
    live.click("nav_Queue")
    assert live.panel("queue").isVisible() and live.tree == ["albums", ("queue", "artists")]


def test_the_only_view_can_be_put_beside_what_was_before_it(live):
    """Even Home, which leaves the next page there is."""
    assert live.tree == live.main == "home"
    live.click("nav_Home")
    assert live.tree == "home" and live.undos == 0
    live.click("nav_Home", BESIDE)
    assert live.tree == ["songs", "home"] and live.main == "songs" and live.focused() == "home"
    live.dock.undo()
    settle()
    assert live.tree == live.main == "home" and live.undos == 0


def test_a_view_is_not_offered_its_own_place(live):
    side_by_side(live)
    assert live.dock.request("queue", "tab", "")
    assert live.tree == ("albums", "queue") and live.focused() == "queue"
    live.dock.request("queue", "right", "queue")
    assert live.tree == ["albums", "queue"]


def test_no_room_for_a_split_stacks_instead(live):
    live.window.resize(940, 640)
    wait(60)
    live.click("nav_Albums")
    live.click("nav_Queue", BESIDE)
    live.click("nav_Artists", BESIDE)
    assert live.tree == [("albums", "artists"), "queue"] and live.main == "albums"
    assert live.focused() == "artists" and not live.pending


def test_the_main_area_is_never_empty(live):
    """There is nothing to close it with, and asking for it does nothing."""
    assert not live.there("close-home") and not live.panel("home").property("closable")
    live.click("options-home")
    assert not [i for i in below(live.window.contentItem())
                if i.isVisible() and i.property("text") == "Close" and i.property("iconName") is not None]
    live.key(Qt.Key_Escape)
    live.dock.dismiss("home", True)
    assert live.tree == "home"
    # A layout that was put up behind its back is given one.
    live.dock.closePanel("home")
    settle()
    assert live.tree == live.main == "home" and live.undos == 0


def test_nothing_is_started_until_there_is_a_place_for_it(live):
    backing = live.vm("backingVM")
    editing(live)
    live.content.generateBackingFor([1])
    settle()
    answer(live, False)
    assert backing.rowCount() == 0 and live.tree == ["trackEditor", "queue"]
    live.content.generateBackingFor([1])
    settle()
    answer(live, True)
    assert backing.rowCount() == 1 and live.tree == ["backing", "queue"]


# ------------------------------------------------------------------- dragging


def test_a_heading_goes_where_the_preview_says(live):
    side_by_side(live)
    live.drag("nav_Artists", live.at(live.panel("queue"), .5, .95))
    assert live.tree == ["albums", ["queue", "artists"]]
    target = live.panel("albums")
    for x, y, side, tree in ((.5, .05, "top", [["artists", "albums"], "queue"]),
                             (.5, .5, "tab", ["albums", "queue"])):
        to = live.at(target, x, y)
        live.drag("heading-artists", to, release=False)
        shown = live.drop
        assert shown["side"] == side
        live.let_go(to)
        assert [shown[k] for k in "xywh"] == pytest.approx(live.rect("artists"), abs=2)
        if side == "top":
            assert live.tree == tree
    assert live.tree == [("albums", "artists"), "queue"]


def test_the_outer_edge_is_beside_everything(live):
    side_by_side(live)
    to = live.at(live.dock, .4, .99)
    live.drag("nav_Artists", to, release=False)
    assert live.drop["label"] == "Dock at the bottom"
    live.let_go(to)
    assert live.tree == [["albums", "queue"], "artists"]


def test_a_stacked_view_is_dragged_out_of_its_own_group(live):
    live.drag("nav_Queue", live.at(live.panel("home")))
    assert live.tree == ("home", "queue")
    live.drag("heading-queue", live.at(live.panel("queue")))
    assert live.tree == ("home", "queue") and live.undos == 1
    live.drag("heading-queue", live.at(live.panel("queue"), .9, .5))
    assert live.tree == ["home", "queue"]


@pytest.mark.parametrize("how", ["escape", "right", "outside"])
def test_a_drag_is_given_up(live, how):
    side_by_side(live)
    to = live.at(live.panel("albums"))
    for name in ("heading-queue", "nav_Artists"):
        live.drag(name, to, release=False)
        assert live.drop
        if how == "escape":
            QTest.keyClick(live.window, Qt.Key_Escape)
        elif how == "right":
            QTest.mousePress(live.window, Qt.RightButton, Qt.NoModifier, to)
            QTest.mouseRelease(live.window, Qt.RightButton, Qt.NoModifier, to)
        else:
            to = QPoint(700, 5)
            QTest.mouseMove(live.window, to)
        assert not live.drop
        live.let_go(to)
        assert live.tree == ["albums", "queue"] and not live.dock.property("carried")
        to = live.at(live.panel("albums"))
    assert live.undos == 1


def test_the_heading_menu_does_what_a_drag_does(live):
    choose = live.choose
    assert not choose("home", "Split right") and not choose("home", "Move to group")
    live.drag("nav_Queue", live.at(live.panel("home")))
    assert choose("queue", "Move earlier") and live.tree == ("queue", "home")
    assert choose("queue", "Split below") and live.tree == ["home", "queue"]
    tall = live.panel("queue").height()
    assert choose("queue", "Grow") and live.panel("queue").height() == pytest.approx(tall + 32, abs=1)
    assert choose("queue", "Shrink") and live.panel("queue").height() == pytest.approx(tall, abs=1)
    assert choose("queue", "Move to group") and live.tree == ("home", "queue")
    assert choose("queue", "Switch to Home") and live.panel("home").isVisible()
    assert live.window.activeFocusItem().objectName() == "options-home"
    assert choose("home", "Switch to Queue") and choose("queue", "Close") and live.tree == "home"
    assert live.window.activeFocusItem().objectName() == "options-home"


# -------------------------------------------------------------------- history


def test_every_view_has_a_history_of_its_own(live):
    live.click("nav_Artists")
    live.click("nav_Queue", BESIDE)
    live.item("artistCollection").openRequested.emit(1, "")
    settle()
    assert live.tree == ["artist", "queue"]
    assert not live.there("back-queue")
    live.click("heading-queue")
    live.key(Qt.Key_Left, Qt.AltModifier)
    assert live.tree == ["artist", "queue"], "that view has been nowhere"
    live.click("heading-artist")
    live.key(Qt.Key_Left, Qt.AltModifier)
    assert live.tree == ["artists", "queue"]
    live.key(Qt.Key_Right, Qt.AltModifier)
    assert live.tree == ["artist", "queue"] and live.vm("artistVM").artistId == 1
    live.click("navigationBackButton")
    live.click("navigationBackButton")
    assert live.tree == ["home", "queue"]


def test_a_link_stays_in_the_view_it_is_in(live):
    live.click("nav_Queue", BESIDE)
    live.click("heading-queue")
    live.item("homeView").openAlbumRequested.emit(1)
    settle()
    assert live.tree == ["album", "queue"] and not live.pending
    live.item("albumView").openArtistRequested.emit(1)
    settle()
    assert live.tree == ["artist", "queue"]
    live.click("back-artist")
    live.click("back-album")
    assert live.tree == ["home", "queue"]


def test_a_second_record_gets_a_view_of_its_own(live):
    live.window.openArtist(1)
    settle()
    live.click("nav_Home", BESIDE)
    live.item("homeView").openArtistRequested.emit(2)
    settle()
    assert live.tree == ["artist", "browse-1"]
    assert live.vm("artistVM").artistId == 1 and live.panel("browse-1").property("entity") == 2
    live.click("back-browse-1")
    assert live.tree == ["artist", "home"]
    live.click("forward-home")
    assert live.panel("browse-1").property("entity") == 2


def test_an_editor_goes_back_to_what_it_was_opened_from(live):
    live.window.openArtist(1)
    settle()
    live.click("nav_Queue", BESIDE)
    live.item("artistView").editArtistRequested.emit(1)
    settle()
    assert live.tree == ["artistEditor", "queue"]
    live.vm("artistVM").name = "Half typed"
    live.click("back-artistEditor")
    assert live.tree == ["artistEditor", "queue"]
    answer(live, True)
    assert live.tree == ["artist", "queue"] and not live.vm("artistVM").isDirty


def test_the_page_of_one_record_survives_editing_another(live):
    live.window.openArtist(1)
    settle()
    live.click("nav_Artists", BESIDE)
    live.item("artistCollection").editRequested.emit(2)
    settle()
    assert live.vm("artistVM").artistId == 2
    # It is another panel in the same place, so it is the browsing tab still.
    assert live.tree == ["browse-1", "artistEditor"] and live.main == "browse-1"
    assert live.panel("browse-1").property("entity") == 1
    live.click("back-browse-1")
    assert live.tree == ["home", "artistEditor"] and live.main == "home"


# --------------------------------------------------------------- unsaved edits


def guard(live):
    found = [d for d in live.window.findChildren(QObject)
             if str(d.property("title") or "").startswith("Discard unsaved") and d.property("visible")]
    return found[0] if found else None


def answer(live, yes):
    asked = guard(live)
    assert asked
    if yes:
        asked.confirmed.emit()
    asked.close()
    wait(250)


def editing(live):
    side_by_side(live)
    live.content.editTrack(1)
    settle()
    live.vm("editVM").title = "Half typed"
    assert live.tree == ["trackEditor", "queue"]


@pytest.mark.parametrize("act", ["replace", "close", "back", "other", "workspace-keeps"])
def test_unsaved_edits_are_asked_about(live, act):
    editing(live)
    edit = live.vm("editVM")
    before = ["trackEditor", "queue"]
    if act == "close":
        # Moved out of the browsing tab as it is, it can be closed there.
        assert live.choose("trackEditor", "Move to right")
        before = ["albums", "trackEditor", "queue"]
        assert live.tree == before and not guard(live) and edit.isDirty

    def go():
        if act == "replace":
            live.click("nav_Artists")
        elif act == "close":
            live.click("close-trackEditor")
        elif act == "back":
            live.click("back-trackEditor")
        elif act == "other":
            live.content.editTrack(2)
            settle()

    if act == "workspace-keeps":
        assert live.dock.openWorkspace("library")
        settle()
        assert edit.isDirty and not guard(live)
        live.content.editTrack(1)
        settle()
        assert edit.title == "Half typed"
        return
    go()
    answer(live, False)
    assert edit.title == "Half typed" and live.tree == before
    go()
    answer(live, True)
    assert live.tree == {"replace": ["artists", "queue"], "close": ["albums", "queue"],
                         "back": ["albums", "queue"], "other": ["trackEditor", "queue"]}[act]
    assert not edit.isDirty and (edit.trackId == 2) == (act == "other")


def test_unsaved_edits_win_over_the_record_a_workspace_had(live):
    live.content.editTrack(1)
    settle()
    name = live.dock.saveWorkspace("Fixing tags")
    live.content.editTrack(2)
    settle()
    edit = live.vm("editVM")
    edit.title = "Half typed"
    assert live.dock.openWorkspace("listening")
    settle()
    assert live.dock.openWorkspace(name)
    settle()
    assert live.tree == "trackEditor" and not guard(live)
    assert (edit.trackId, edit.title, edit.isDirty) == (2, "Half typed", True)
    # Nor is it lost by thinking better of replacing it.
    live.click("nav_Artists")
    answer(live, False)
    assert live.tree == "trackEditor" and edit.title == "Half typed"
    edit.revert()


def test_updating_a_workspace_keeps_the_records_in_it(live):
    live.window.openArtist(1)
    settle()
    name = live.dock.saveWorkspace("One band")
    live.window.openArtist(2)
    settle()
    live.dock.reset()
    settle()
    assert live.dock.openWorkspace(name)
    settle()
    assert live.tree == "artist" and live.vm("artistVM").artistId == 1
    live.window.openArtist(2)
    settle()
    assert live.dock.updateWorkspace(name)
    live.dock.reset()
    settle()
    assert live.tree == "home"
    assert live.dock.openWorkspace(name)
    settle()
    assert live.tree == "artist" and live.vm("artistVM").artistId == 2


def test_quitting_asks_too(live):
    editing(live)
    live.window.close()
    settle()
    assert live.window.isVisible() and live.vm("editVM").title == "Half typed"
    asked = live.window.findChild(QObject, "quitGuard")
    assert asked.property("visible")
    asked.close()


# --------------------------------------------------------------------- search


def search(live, text):
    live.key(Qt.Key_F, Qt.ControlModifier)
    live.type(text)


def test_typing_a_search_replaces_the_only_view(live):
    search(live, "track")
    assert live.tree == "search" and live.item("searchView").property("query") == "track"
    live.type("s")
    assert live.item("searchView").property("query") == "tracks"
    live.click("back-search")
    assert live.tree == "home"


def test_typing_a_search_goes_to_the_browsing_tab(live):
    side_by_side(live)
    live.click("heading-queue")
    search(live, "track")
    assert live.tree == ["search", "queue"] and live.main == "search" and not live.pending
    assert live.item("searchView").property("query") == "track" and live.item("searchView").isVisible()
    # And to the one there is, when it is open.
    live.drag("heading-search", live.at(live.dock, .5, .98))
    assert live.main == "albums"
    live.click("heading-queue")
    search(live, "other")
    assert live.main == "albums" and live.panel("albums").isVisible()
    assert live.item("searchView").property("query") == "other"


def test_typing_a_search_leaves_unsaved_edits(live):
    live.content.editTrack(1)
    settle()
    live.vm("editVM").title = "Half typed"
    search(live, "track")
    assert live.tree == ("trackEditor", "search") and not guard(live)
    assert live.vm("editVM").title == "Half typed"


@pytest.fixture
def source(backend):  # noqa: F811
    """A plugin's track source, and what it has been asked."""
    fake = FakeTrackSource({"seven": [provided("Seven Nation Army", "The White Stripes", duration=231)]})
    sources = backend.get_service("track_source_view_model")
    sources._registry = FakeRegistry(sources=[fake])
    sources._on_providers_changed()
    return fake


def asked(live, source):
    vm = live.vm("sourceVM")
    for _ in range(100):
        if vm.state != "searching" and vm._request_thread is None:
            break
        wait(20)
    return source.calls


def test_typing_leaves_a_source_where_it_is(live, source):
    side_by_side(live)
    live.window.go(2)
    settle()
    live.item("searchView").sourceRequested.emit(source.key, "seven")
    assert asked(live, source) == ["seven"] and live.tree == ["source", "queue"]
    live.click("heading-queue")
    search(live, "track")
    assert live.tree == ["search", "queue"] and not live.pending
    assert live.item("searchView").property("query") == "track"
    live.click("back-search")
    assert live.tree == ["source", "queue"] and asked(live, source) == ["seven"]


def test_a_source_is_not_asked_by_opening_a_layout(live, source, backend, compiled):  # noqa: F811
    live.window.go(2)
    settle()
    live.item("searchView").sourceRequested.emit(source.key, "seven")
    assert asked(live, source) == ["seven"] and live.tree == "source"
    live.window.close()
    shiboken6.delete(live.window)
    # As it is when the application has only just started.
    vm = backend.get_service("track_source_view_model")
    vm.source, vm.query = "", ""
    vm._answers.clear()
    vm._states.clear()
    again = Live(backend, compiled)
    settle()
    assert again.tree == "source" and asked(again, source) == ["seven"]
    again.click("sourceAsk")
    assert asked(again, source) == ["seven", "seven"] and vm.rowCount() == 1
    # With its plugin gone there is nothing to show.
    again.window.close()
    shiboken6.delete(again.window)
    vm.source = ""
    vm._registry = FakeRegistry()
    vm._on_providers_changed()
    again = Live(backend, compiled)
    settle()
    assert again.tree == "search"
    again.window.close()


def test_a_view_that_never_opens_has_no_heading(live):
    """Twenty-one headings, each with a menu, were a third of the window's objects."""
    def built():
        return sorted(i.objectName() for i in live.window.findChildren(QQuickItem)
                      if i.objectName().startswith("heading-"))

    def menus():
        heading = live.window.findChild(QObject, "heading-songs").parentItem()
        return [o for o in heading.findChildren(QObject) if "NocturneMenu" in o.metaObject().className()]

    assert built() == ["heading-home"]
    live.window.goLibrary(0)
    settle()
    assert built() == ["heading-home", "heading-songs"] and not menus()
    for _ in range(2):
        live.click("options-songs")
        assert [menu.property("visible") for menu in menus()] == [True]
        live.key(Qt.Key_Escape)


# -------------------------------------------------------------------- details


def edge(live):
    return live.seen("infoResizeHandle")


def test_details_open_at_the_edge_without_asking(live):
    side_by_side(live)
    live.click("heading-queue")
    live.key(Qt.Key_I, Qt.ControlModifier)
    assert live.tree == ["albums", "queue", "details"] and not live.pending
    assert live.focused() == "queue"
    assert live.rect("details")[2] == live.window.property("infoWidth")
    before = live.rect("albums")[2]
    live.key(Qt.Key_I, Qt.ControlModifier)
    assert live.tree == ["albums", "queue"] and live.focused() == "queue"
    assert live.undos == 3
    # The views keep their shares of the width, however often that is done.
    assert live.rect("albums")[2] == pytest.approx(live.rect("queue")[2], abs=2)
    live.key(Qt.Key_I, Qt.ControlModifier)
    assert live.rect("albums")[2] == before


def test_details_are_pulled_out_of_the_edge(live):
    side_by_side(live)
    width, undos = live.window.width(), live.undos
    grip = edge(live)
    start = live.at(grip)

    def pull(to):
        QTest.mouseMove(live.window, QPoint(to, start.y()))
        wait(40)

    QTest.mousePress(live.window, Qt.LeftButton, Qt.NoModifier, start)
    pull(width - 30)
    assert live.tree == ["albums", "queue"]
    pull(width - 300)
    assert live.tree == ["albums", "queue", "details"]
    wait(250)
    assert live.rect("details")[2] == pytest.approx(300, abs=8)
    pull(width - 3)
    assert live.tree == ["albums", "queue"], "pushed back in"
    pull(width - 320)
    QTest.keyClick(live.window, Qt.Key_Escape)
    settle()
    assert live.tree == ["albums", "queue"], "given up"
    QTest.mouseRelease(live.window, Qt.LeftButton, Qt.NoModifier, start)
    settle()
    assert live.tree == ["albums", "queue"] and live.undos == undos

    wait(250)
    QTest.mousePress(live.window, Qt.LeftButton, Qt.NoModifier, start)
    pull(width - 100)
    pull(width - 330)
    live.let_go(QPoint(width - 330, start.y()))
    assert live.tree == ["albums", "queue", "details"] and live.undos == undos + 1
    wait(300)
    wide = live.window.property("infoWidth")
    assert wide == pytest.approx(330, abs=8)

    # And pushed shut, which is only said until it is let go of.
    grip = live.at(edge(live))
    QTest.mousePress(live.window, Qt.LeftButton, Qt.NoModifier, grip)
    pull(width - 40)
    assert edge(live).property("previewCollapsed") and live.tree == ["albums", "queue", "details"]
    QTest.keyClick(live.window, Qt.Key_Escape)
    settle()
    QTest.mouseRelease(live.window, Qt.LeftButton, Qt.NoModifier, grip)
    wait(300)
    assert live.tree == ["albums", "queue", "details"] and live.window.property("infoWidth") == wide
    grip = live.at(edge(live))
    QTest.mousePress(live.window, Qt.LeftButton, Qt.NoModifier, grip)
    pull(width - 40)
    live.let_go(QPoint(width - 40, grip.y()))
    assert live.tree == ["albums", "queue"] and live.window.property("infoWidth") == wide
    assert live.undos == undos + 2


def test_details_stack_where_there_is_no_room(live):
    live.window.resize(940, 640)
    wait(60)
    side_by_side(live)
    live.key(Qt.Key_I, Qt.ControlModifier)
    assert live.tree == ["albums", ("queue", "details")] and live.panel("details").isVisible()


# ----------------------------------------------------------------------- undo


def test_each_change_is_undone_by_itself(live):
    three(live)
    for name in ("artists", "queue"):
        live.dock.dismiss(name, False)
    assert live.tree == "albums" and live.undos == 4
    live.dock.undo()
    assert live.tree == ["albums", "queue"]
    live.dock.undo()
    assert live.tree == ["albums", "artists", "queue"]
    live.dock.undo()
    live.dock.undo()
    settle()
    assert live.tree == "albums" and live.undos == 0


def test_undo_moves_views_and_not_what_is_in_them(live):
    live.window.openArtist(1)
    settle()
    live.click("nav_Queue", BESIDE)
    browse = live.dock.browse("artist", 2)
    settle()
    live.click("heading-queue")
    live.click("close-queue")
    browse.browse("album", 1)
    settle()
    track = live.player.property("current_track_id")
    live.dock.undo()
    settle()
    assert live.panel("queue").isVisible()
    assert (browse.property("kind"), browse.property("entity")) == ("album", 1)
    assert live.vm("artistVM").artistId == 1
    assert live.player.property("current_track_id") == track


def test_a_sidebar_drag_is_one_change(live):
    rail = live.item("navRail")
    start = live.at(live.seen("sidebarResizeHandle"))
    QTest.mousePress(live.window, Qt.LeftButton, Qt.NoModifier, start)
    for n in range(1, 8):
        QTest.mouseMove(live.window, start + QPoint(n * 8, 0))
        wait(60)
    live.let_go(start + QPoint(56, 0))
    wide = rail.property("expandedWidth")
    assert wide == pytest.approx(296, abs=2) and live.undos == 1
    live.dock.undo()
    assert rail.property("expandedWidth") == 240 and live.undos == 0


def test_a_divider_is_saved_once_and_undone_once(live):
    side_by_side(live)
    live.saved()
    writes, undos = [], live.undos
    live.settings.valueChanged.connect(lambda key: writes.append(key) if key == WORKSPACE else None)
    left = live.panel("albums")
    start = left.mapToScene(QPointF(left.width() + 3, 300)).toPoint()
    QTest.mousePress(live.window, Qt.LeftButton, Qt.NoModifier, start)
    for step in range(1, 9):
        QTest.mouseMove(live.window, start - QPoint(step * 10, 0))
        wait(45)
    assert live.dock.property("resizing") and not writes
    live.let_go(start - QPoint(80, 0))
    wide = live.rect("albums")[2]
    wait(380)
    assert len(writes) == 1 and live.undos == undos + 1
    live.dock.undo()
    settle()
    assert live.rect("albums")[2] == pytest.approx(wide + 80, abs=2) and live.undos == undos


def test_going_back_to_something_deleted(live, backend):  # noqa: F811
    playlists = backend.get_service("playlist_service")
    first, second = (playlists.create_playlist(name) for name in ("First", "Second"))
    live.window.openPlaylist(first)
    live.window.openPlaylist(second)
    live.click("nav_Albums")
    assert live.tree == "albums"
    playlists.delete_playlist(second)
    live.click("back-albums")
    assert live.tree == "albums", "it says so and stays"
    live.click("back-albums")
    assert live.tree == "playlists" and live.text("title-playlists") == "First"
    # Deleted from its own page, which then goes back to what was before it.
    playlists.delete_playlist(first)
    settle()
    assert live.tree == "home" and live.item("playlistsView").property("openId") == -1


# -------------------------------------------------------------------- session


def test_default_keeps_the_sidebars_it_was_left_with(live, backend, compiled):  # noqa: F811
    live.item("navRail").setProperty("expandedWidth", 300)
    live.window.setProperty("infoWidth", 400)
    live.key(Qt.Key_I, Qt.ControlModifier)
    home = live.rect("home")
    assert live.rect("details")[2] == 400
    live.dock.openWorkspace("library")
    settle()
    live.window.showDetails(False)
    settle()
    again = live.restart(backend, compiled)
    assert "songs" in json.dumps(again.tree) and not again.window.property("infoOpen")
    again.dock.openWorkspace("default")
    settle()
    assert again.tree == "home" and again.item("navRail").width() == 300
    again.key(Qt.Key_I, Qt.ControlModifier)
    assert again.rect("home") == home and again.rect("details")[2] == 400
    # A window with less room takes it from Details, and gives it back.
    again.window.resize(940, 640)
    wait(60)
    assert again.rect("home")[2] >= 320 and 240 <= again.rect("details")[2] < 400
    again.window.resize(1440, 900)
    wait(60)
    assert again.rect("details")[2] == 400
    # Reset is how it first was.
    again.dock.reset()
    settle()
    assert again.tree == "home" and again.item("navRail").width() == 240
    again.window.close()


@pytest.mark.parametrize("opened", [True, False])
def test_the_first_launch_opens_details_as_the_old_window_left_them(backend, compiled, opened):  # noqa: F811
    for key, value in dict(sidebarWidth=300, infoOpen=opened, infoWidth=420).items():
        compiled[2].setSessionValue("window." + key, value)
    live = Live(backend, compiled)
    settle()
    assert live.tree == (["home", "details"] if opened else "home")
    assert live.item("navRail").width() == 300 and live.window.property("infoWidth") == 420
    assert not opened or live.rect("details")[2] == 420
    live.window.close()
    assert not compiled[3]


def test_the_recovery_shell_gets_the_sidebars_default_was_left_with(live):
    live.item("navRail").setProperty("expandedWidth", 300)
    live.key(Qt.Key_I, Qt.ControlModifier)
    wait(400)
    assert live.settings.sessionValue("window.sidebarWidth", 0) == 300
    assert live.settings.sessionValue("window.infoOpen", False) in (True, "true")
    live.dock.openWorkspace("listening")
    settle()
    live.item("navRail").setProperty("expandedWidth", 220)
    wait(400)
    assert live.settings.sessionValue("window.sidebarWidth", 0) == 300


def test_records_come_back_and_bad_ones_do_not(live, backend, compiled):  # noqa: F811
    live.window.openArtist(2)
    settle()
    live.click("nav_Albums", BESIDE)
    live.item("albumCollection").openRequested.emit(1, "")
    settle()
    assert live.tree == ["artist", "album"]
    again = live.restart(backend, compiled)
    assert again.tree == ["artist", "album"]
    assert again.vm("artistVM").artistId == 2 and again.vm("albumVM").albumId == 1
    first = again.saved()
    again = again.restart(backend, compiled)
    assert again.saved() == first

    for broken in ({"view": 9, "entityId": "2"}, {"view": 11, "entityId": 2}, None, [1], {"view": 9, "entityId": 999}):
        state = json.loads(json.dumps(first))
        state["routes"]["artist"] = broken
        again.window.close()
        shiboken6.delete(again.window)
        compiled[2].setSessionValue(WORKSPACE, json.dumps(state))
        backend.get_service("artist_edit_view_model").load(0)
        again = Live(backend, compiled)
        settle()
        assert again.tree == ["artists", "album"], broken
    again.window.close()
