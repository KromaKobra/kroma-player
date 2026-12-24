"""Using the window day to day: links, records, editors, search, Details and the session.

Where a page opens is in test_panels.py, and moving panels about in test_arranging.py.
Here it is what is on the pages that matters. Driven with real input.
"""
import json

from PySide6.QtCore import QObject, QPoint, QPointF, Qt, QUrl
from PySide6.QtGui import QCursor
from PySide6.QtQml import QQmlComponent, QQmlExpression
from PySide6.QtQuick import QQuickItem, QQuickWindow
from PySide6.QtTest import QTest
import pytest
import shiboken6

from app.gui.quilt import runtime_root
from app.models.track import Album, Artist, Track
from nocturne_shell import edited, wait
from test_quilt_music_panels import Shell, below, settle
from test_quilt_shell import WORKSPACE, compiled  # noqa: F401
from test_tile_size import backend  # noqa: F401
from tests.fakes.providers import FakeRegistry, FakeTrackSource
from tests.fakes.providers import row as provided

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")

def js(value):
    return value.toVariant() if hasattr(value, "toVariant") else value


def flat(node, shows=None):
    """A layout tree as nested lists of what each panel shows, or of the panels."""
    if not node:
        return []
    if "tabs" in node:
        assert node["tabs"] == [node["current"]], "a panel shares its place"
        return shows[node["current"]] if shows else node["current"]
    return [flat(child, shows) for child in node.get("row") or node["column"]]


def spread(tree):
    """The same without the nesting."""
    return [tree] if isinstance(tree, str) else [one for part in tree for one in spread(part)]


class Live(Shell):
    @property
    def tree(self):
        """The pages in the main window, as its panels are arranged."""
        return flat(js(self.dock.saveLayout())["main"], js(self.dock.property("shows")))

    @property
    def ids(self):
        """The panels of the main window, in order."""
        return spread(flat(js(self.dock.saveLayout())["main"]))

    def state(self, *names):
        """What the dock holds: `shows`, `homes` and `recent`, or some of those."""
        return {name: js(self.dock.property(name)) for name in names or ("shows", "homes", "recent")}

    @property
    def editor(self):
        return edited(self.window)

    @property
    def drop(self):
        return js(self.dock.property("drop"))

    @property
    def used(self):
        """The page of the panel in use."""
        return self.state("shows")["shows"].get(self.dock.property("inUse"), "")

    @property
    def undos(self):
        return len(js(self.dock.property("undoStack")))

    def history(self, page):
        """The pages a panel has been to, as views of the window, and which it is at."""
        panel = self.panel(page)
        read = QQmlExpression(self.engine.contextForObject(panel), panel,
                              "JSON.stringify([history.entries.map(one => one.view), history.cursor])")
        return tuple(json.loads(read.evaluate()[0]))

    def choose(self, view, text):
        """A command of a view's heading menu. False if it cannot be given."""
        self.click("heading-" + view, Qt.NoModifier, Qt.RightButton)
        row = self.row(text)
        if not row.isEnabled():
            self.key(Qt.Key_Escape)
            return False
        self.click(row)
        return True

    def row(self, text):
        """The row of an open menu that says this."""
        found, = [i for i in below(self.window.contentItem())
                  if i.isVisible() and i.property("text") == text and i.inherits("QQuickMenuItem")]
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

    def back(self):
        self.click("navigationBackButton")

    def forward(self):
        self.click("navigationForwardButton")

    def can(self, way):
        """Whether "Back" or "Forward" has somewhere to go."""
        return self.seen(f"navigation{way}Button").isEnabled()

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

    def rect(self, page):
        return self.place(self.dock.panelOf(page))

    def place(self, panel):
        """Where a panel is in the dock, by its id."""
        item = self.dock.panel(panel)
        at = item.mapToItem(self.dock, QPointF(0, 0))
        return [round(n) for n in (at.x(), at.y(), item.width(), item.height())]

    def places(self):
        return [self.place(one) for one in self.ids]

    def focused(self):
        """The page of the panel the keyboard is in."""
        item = self.window.activeFocusItem()
        while item is not None and item.property("panelId") is None:
            item = item.parentItem()
        return self.state("shows")["shows"][item.property("panelId")] if item is not None else ""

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
    opened.queue.appendEntries([{"id": i} for i in [1, 2, 3]])
    opened.play(1)
    yield opened
    if shiboken6.isValid(opened.window):
        opened.window.setProperty("quitApproved", True)
        opened.window.close()
    assert not opened.warnings


def test_panel_actions_follow_heading_hover_and_keyboard_focus(live):
    live.lay("songs", "queue")
    close = live.seen("close-queue")
    controls = close.parentItem()
    QTest.mouseMove(live.window, live.at(close))
    settle()
    assert controls.opacity() == 1
    QTest.mouseMove(live.window, live.at(live.panel("songs")))
    settle()
    assert controls.opacity() == 0
    close.forceActiveFocus(Qt.TabFocusReason)
    assert controls.opacity() == 1


def side_by_side(live):
    live.lay("albums", "queue")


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


def beside(live, how):
    """Queue in a panel of its own to the right of Albums, which is by itself."""
    assert live.tree == "albums"
    if how == "drag":
        live.drag("nav_Queue", live.at(live.panel("albums"), .97))
    elif how == "sidebar menu":
        live.click("nav_Queue", Qt.NoModifier, Qt.RightButton)
        live.click(live.row("Open in new panel"))
    elif how == "heading menu":
        assert live.choose("albums", "Open to the right")
        live.click(live.row("Queue"))
    elif how == "layout":
        live.click("workspacesButton")
        live.click(live.row("Two columns"))
    else:
        live.seen("nav_Queue").forceActiveFocus(Qt.TabFocusReason)
        live.key(Qt.Key_F10, Qt.ShiftModifier)
        live.key(Qt.Key_Down)
        live.key(Qt.Key_Return)
    wait(200)


WAYS = ["drag", "sidebar menu", "heading menu", "layout", "keyboard"]


@pytest.mark.parametrize("how", WAYS)
def test_the_queue_is_kept_in_sight_while_browsing(live, wall, how):
    """The whole of it. Queue goes beside Albums in one gesture, whichever way,
    and after that the sidebar goes on working as it did."""
    heard = []
    for signal in (live.player.current_track_changed, live.player.is_playing_changed, live.player.seeked):
        signal.connect(lambda *_: heard.append(1))
    live.lay("albums")
    undos = live.undos
    albums = Albums(live)
    top, chosen = albums.browse()
    beside(live, how)
    assert live.tree == ["albums", "queue"] and live.undos == undos + 1
    left, right = live.places()
    assert left[2] == pytest.approx(right[2], abs=2)
    assert albums.selected == chosen
    # The columns are fewer, so the row it is at is found by what is in it.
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

    live.click("nav_Artists")
    assert live.tree == ["artists", "queue"] and live.focused() == "artists"
    live.click("nav_Queue")
    assert live.tree == ["artists", "queue"] and live.focused() == "queue"
    assert js(live.queue.selectedUids()) == picked
    live.back()
    assert live.tree == ["albums", "queue"] and albums.selected == chosen
    live.click("close-queue")
    assert live.tree == "albums" and live.rect("albums")[2] == round(live.dock.width())
    assert not heard and live.player.current_track_id == 1


def test_a_click_on_what_is_on_screen_points_it_out(live):
    side_by_side(live)
    queue = live.panel("queue")
    outline = live.item("outline-queue")
    assert outline.opacity() == 0
    live.click("nav_Queue")
    assert QCursor.pos() == queue.mapToGlobal(queue.boundingRect().center()).toPoint()
    assert 0 < outline.opacity() <= 1
    wait(750)
    assert outline.opacity() == 0
    before = QCursor.pos()
    live.click("nav_Songs")
    assert QCursor.pos() == before and live.item("outline-songs").opacity() == 0


def test_an_album_is_not_the_wall_of_albums(live):
    """They light the same entry, and each is gone to by itself."""
    live.lay("songs", "home")
    live.item("homeView").openAlbumRequested.emit(1)
    settle()
    live.drag("nav_Albums", live.at(live.panel("songs")))
    assert live.tree == ["albums", "album"] and live.vm("albumVM").albumId == 1
    live.window.openAlbum(1)
    settle()
    assert live.tree == ["albums", "album"] and live.focused() == "album"
    # Another one is not that one either.
    live.window.openAlbum(2)
    settle()
    assert live.tree[1] == "album" and live.vm("albumVM").albumId == 1
    assert live.dock.browserAt(live.tree[0]).property("entity") == 2


def test_the_playlists_leave_an_open_one_where_it_is(live, backend):  # noqa: F811
    playlists = backend.get_service("playlist_service")
    first = playlists.create_playlist("First")
    live.lay("queue", "home")
    live.window.openPlaylist(first)
    settle()
    assert live.tree == ["queue", "playlists"] and live.panel("playlists").property("title") == "First"
    live.drag("nav_Playlists", live.at(live.panel("queue")))
    assert live.tree[0] == "playlists" and live.item("playlistsView").property("openId") == -1
    other = live.dock.browserAt(live.tree[1])
    assert (other.property("kind"), other.property("entity")) == ("playlist", first)


@pytest.mark.parametrize("how", WAYS)
def test_every_way_of_opening_a_panel_does_the_same(live, how):
    live.lay("albums")
    beside(live, how)
    assert live.tree == ["albums", "queue"]
    left, right = live.places()
    assert (left[2], right[2]) == (600, 600)
    assert live.history("queue") == ([1], 0) and live.history("albums") == ([4], 0)
    if how != "layout":
        assert live.focused() == "queue"


def test_the_narrow_rail_can_be_dragged_from(live):
    live.lay("albums")
    live.key(Qt.Key_B, Qt.ControlModifier)
    wait(60)
    assert live.item("navRail").width() == 64
    live.drag("nav_Queue", live.at(live.panel("albums"), .97))
    assert live.tree == ["albums", "queue"]


def test_a_heading_can_be_gone_through_with_the_keyboard(live):
    side_by_side(live)

    def reached(start, steps):
        live.seen(start).forceActiveFocus(Qt.TabFocusReason)
        names = [live.window.activeFocusItem().objectName()]
        for _ in range(steps):
            live.key(Qt.Key_Tab)
            names.append(live.window.activeFocusItem().objectName())
        return names

    assert reached("heading-albums", 2) == ["heading-albums", "detach-albums", "close-albums"]
    assert reached("heading-queue", 2) == ["heading-queue", "detach-queue", "close-queue"]
    live.key(Qt.Key_Space)
    assert live.tree == "albums"


def test_the_arrows_can_be_used_with_the_keyboard(live):
    side_by_side(live)
    live.click("nav_Artists")
    live.back()
    back, forward = (live.seen(f"navigation{way}Button") for way in ("Back", "Forward"))
    live.seen("globalSearchField").forceActiveFocus(Qt.BacktabFocusReason)
    live.key(Qt.Key_Backtab)
    assert forward.hasActiveFocus()
    live.key(Qt.Key_Space)
    assert live.tree == ["artists", "queue"] and live.focused() == "artists"
    live.seen("globalSearchField").forceActiveFocus(Qt.BacktabFocusReason)
    live.key(Qt.Key_Backtab)
    assert back.hasActiveFocus(), "the one that is dimmed is passed over"


@pytest.mark.parametrize("how", ["escape", "right", "outside"])
def test_a_drag_is_given_up(live, how):
    side_by_side(live)
    undos = live.undos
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
    assert live.undos == undos


# ---------------------------------------------------------------------- links


def test_links_are_followed_in_the_panel_they_are_in(live):
    live.lay("home", "queue")
    live.item("homeView").openAlbumRequested.emit(1)
    settle()
    assert live.tree == ["album", "queue"]
    live.item("albumView").openArtistRequested.emit(1)
    settle()
    assert live.tree == ["artist", "queue"]
    live.back()
    live.back()
    assert live.tree == ["home", "queue"]
    # Editing is no link, and happens where it is asked for.
    live.item("queueView").editTrackRequested.emit(1)
    settle()
    assert live.tree == ["home", "queue"] and live.editor == ("queue", "track", 1)
    live.back()
    assert live.tree == ["home", "queue"] and live.editor is None


def test_an_artist_stays_open_beside_another(live):
    live.lay("home", "artists")
    live.item("artistCollection").openRequested.emit(1, "")
    settle()
    live.item("homeView").openArtistRequested.emit(2)
    settle()
    extra = live.tree[0]
    assert live.tree == [extra, "artist"] and live.vm("artistVM").artistId == 1
    assert live.dock.browserAt(extra).property("entity") == 2
    live.back()
    assert live.tree == ["home", "artist"]
    live.forward()
    assert live.dock.browserAt(live.tree[0]).property("entity") == 2 and live.vm("artistVM").artistId == 1


def test_an_editor_goes_back_to_what_it_was_opened_from(live):
    live.lay("home", "queue")
    live.window.openArtist(1)
    settle()
    live.item("artistView").editArtistRequested.emit(1)
    settle()
    assert live.tree == ["artist", "queue"] and live.editor == ("artist", "artist", 1)
    live.vm("artistEditVM").name = "Half typed"
    live.back()
    assert live.editor == ("artist", "artist", 1)
    answer(live, True)
    assert live.tree == ["artist", "queue"] and not live.editor and not live.vm("artistEditVM").isDirty


def test_the_page_of_one_record_survives_editing_another(live):
    live.lay("home", "artists")
    live.item("homeView").openArtistRequested.emit(1)
    settle()
    assert live.tree == ["artist", "artists"]
    live.item("artistCollection").editRequested.emit(2)
    settle()
    assert live.vm("artistEditVM").artistId == 2
    assert live.tree[0] == "artist" and live.vm("artistVM").artistId == 1


def test_typing_in_an_editor_leaves_the_page_alone(live):
    live.lay("home", "artists")
    live.item("homeView").openArtistRequested.emit(1)
    settle()
    live.item("artistCollection").editRequested.emit(1)
    settle()
    page, editor = live.vm("artistVM"), live.vm("artistEditVM")
    was = page.name
    editor.name = "Half typed"
    settle()
    assert page.name == was and live.panel("artist").property("title") == was and not page.isDirty
    editor.save()
    settle()
    assert page.name == "Half typed" and live.panel("artist").property("title") == "Half typed"


def test_any_artist_opens_while_one_is_edited(live):
    live.lay("home", "artists")
    live.item("artistCollection").editRequested.emit(2)
    settle()
    live.item("homeView").openArtistRequested.emit(1)
    settle()
    assert live.tree[0] == "artist" and live.vm("artistVM").artistId == 1
    assert live.vm("artistEditVM").artistId == 2
    assert not live.window.findChild(QObject, "navigationToast").property("shown")


# --------------------------------------------------------------- unsaved edits


def guard(live):
    """The question about unsaved edits, while it is asked."""
    asked = live.window.findChild(QObject, "unsavedDialog")
    return asked if asked.property("visible") else None


def answer(live, yes):
    """Throws the edits away, or keeps editing."""
    asked = guard(live)
    assert asked
    if yes:
        asked.discarded.emit()
    asked.close()
    wait(250)


def editing(live):
    side_by_side(live)
    live.content.editTrack(1)
    settle()
    live.vm("editVM").title = "Half typed"
    assert live.tree == ["albums", "queue"] and live.editor == ("albums", "track", 1)


def test_another_track_in_the_editor_asks_first(live):
    editing(live)
    edit = live.vm("editVM")
    live.content.editTrack(2)
    settle()
    answer(live, False)
    assert edit.title == "Half typed" and live.editor == ("albums", "track", 1)
    live.content.editTrack(2)
    settle()
    answer(live, True)
    assert not edit.isDirty and live.editor == ("albums", "track", 2) and live.tree == ["albums", "queue"]


def test_a_workspace_without_the_editor_keeps_the_edits(live):
    editing(live)
    edit = live.vm("editVM")
    assert live.dock.openWorkspace("listening")
    settle()
    assert edit.isDirty and not live.editor and not guard(live)
    live.content.editTrack(1)
    settle()
    assert live.editor and edit.title == "Half typed"


def test_nothing_is_started_until_there_is_a_place_for_it(live):
    backing = live.vm("backingVM")
    editing(live)
    live.content.generateBackingFor([1])
    settle()
    answer(live, False)
    assert backing.rowCount() == 0 and live.tree == ["albums", "queue"] and live.editor
    live.content.generateBackingFor([1])
    settle()
    answer(live, True)
    assert backing.rowCount() == 1 and live.tree == ["backing", "queue"]


def test_a_workspace_has_no_editor_and_leaves_the_edits(live):
    live.content.editTrack(1)
    settle()
    name = live.dock.saveWorkspace("Fixing tags")
    live.content.editTrack(2)
    settle()
    edit = live.vm("editVM")
    edit.title = "Half typed"
    for one in ("listening", name):
        assert live.dock.openWorkspace(one)
        settle()
        assert live.editor is None and not guard(live)
        assert (edit.trackId, edit.title, edit.isDirty) == (2, "Half typed", True)
    # Nor are they lost by thinking better of editing another one.
    live.content.editTrack(1)
    settle()
    answer(live, False)
    assert live.editor is None and edit.title == "Half typed"
    live.content.editTrack(2)
    settle()
    assert live.editor == ("home", "track", 2) and edit.title == "Half typed" and not guard(live)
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


@pytest.fixture
def restarted(monkeypatch):
    """How often Kroma was told to start again, without this process doing it."""
    from app.system import restart
    from app.viewmodels import plugins_view_model

    calls = []
    monkeypatch.setattr(restart, "request", lambda: calls.append(1))
    monkeypatch.setattr(plugins_view_model.QCoreApplication, "quit", staticmethod(lambda: None))
    return calls


@pytest.mark.parametrize("answer", ["keep editing", "discard"])
def test_restarting_asks_too(live, restarted, answer):
    editing(live)
    live.vm("pluginsVM").restart()
    settle()
    asked = live.window.findChild(QObject, "quitGuard")
    assert asked.property("visible") and live.window.isVisible() and restarted == []
    if answer == "discard":
        asked.confirmed.emit()
        settle()
        assert not live.window.isVisible() and restarted == [1]
        return
    asked.close()
    live.vm("editVM").revert()
    live.window.close()                 # later, and only to quit
    settle()
    assert not live.window.isVisible() and restarted == []


# --------------------------------------------------------------------- search


def search(live, text):
    live.key(Qt.Key_F, Qt.ControlModifier)
    live.type(text)


def test_typing_a_search_replaces_the_only_view(live):
    search(live, "track")
    assert live.tree == "search" and live.item("searchView").property("query") == "track"
    live.type("s")
    assert live.item("searchView").property("query") == "tracks"
    live.back()
    assert live.tree == "home"


def test_typing_a_search_goes_to_the_library_and_not_over_the_queue(live):
    side_by_side(live)
    live.click("heading-queue")
    search(live, "track")
    assert live.tree == ["search", "queue"]
    assert live.item("searchView").property("query") == "track" and live.item("searchView").isVisible()
    # And to the one there is, when it is on screen.
    live.drag("nav_Songs", live.at(live.panel("queue"), .5, .9))
    assert live.tree == ["search", ["queue", "songs"]]
    live.click("heading-songs")
    search(live, "other")
    assert live.tree == ["search", ["queue", "songs"]]
    assert live.item("searchView").property("query") == "other"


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
    assert live.tree == ["search", "queue"]
    assert live.item("searchView").property("query") == "track"
    live.back()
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


def test_there_is_one_heading_for_each_panel(live):
    """However many pages it has shown, and a menu only while it is open."""
    def built():
        return sorted(i.objectName() for i in live.window.findChildren(QQuickItem)
                      if i.objectName().startswith("heading-"))

    def menus():
        heading = live.window.findChild(QObject, "heading-songs").parentItem()
        return [o for o in heading.findChildren(QObject) if o.inherits("QQuickMenu")]

    assert built() == ["heading-home"]
    live.click("nav_Albums")
    live.click("nav_Songs")
    assert built() == ["heading-songs"] and not menus()
    for _ in range(2):
        live.click("heading-songs", Qt.NoModifier, Qt.RightButton)
        assert menus()
        live.key(Qt.Key_Escape)
        wait(200)
        settle()
        assert not menus()


# -------------------------------------------------------------------- details


def test_details_shows_the_selection_of_the_page_it_replaces(live):
    live.lay("songs")
    songs = live.window.findChild(QObject, "libraryTracks")
    live.item("libraryTable").handleClick(songs.uidAt(0), False, False)
    picked = list(live.sidebar._selected_ids)
    assert len(picked) == 1
    live.click("nav_Details")
    assert live.tree == "details"
    assert live.sidebar.active and live.sidebar.trackId == picked[0]
    live.back()
    assert live.tree == "songs" and not live.sidebar.active


def test_details_follows_playback_after_leaving_the_track_editor(live):
    live.window.editTrack(2)
    settle()
    live.click("nav_Home")
    live.click("nav_Details")
    assert live.sidebar.trackId == live.player.current_track_id == 1


def test_the_details_shortcut_shows_it_where_it_is(live):
    live.lay("lyrics", "details")
    live.click("heading-lyrics")
    live.key(Qt.Key_I, Qt.ControlModifier)
    assert live.tree == ["lyrics", "details"] and live.used == "details"
    live.click("close-details")
    assert live.tree == "lyrics"


# ----------------------------------------------------------------------- undo


def test_each_change_is_undone_by_itself(live):
    live.lay("albums", "artists", "queue")
    undos = live.undos
    for name in ("artists", "queue"):
        live.click("close-" + name)
    assert live.tree == "albums" and live.undos == undos + 2
    live.dock.undo()
    assert live.tree == ["albums", "queue"]
    live.dock.undo()
    assert live.tree == ["albums", "artists", "queue"]
    settle()
    assert live.undos == undos


def test_undo_moves_panels_and_not_what_is_in_them(live):
    live.lay("home", "artists", "queue")
    live.item("artistCollection").openRequested.emit(1, "")
    settle()
    live.item("homeView").openArtistRequested.emit(2)
    settle()
    extra = live.dock.browserAt(live.tree[0])
    assert extra.property("entity") == 2
    live.click("close-queue")
    extra.show({"view": 11, "entityId": 1})
    settle()
    track = live.player.property("current_track_id")
    live.dock.undo()
    settle()
    assert live.tree[1:] == ["artist", "queue"] and live.vm("artistVM").artistId == 1
    assert (extra.property("kind"), extra.property("entity")) == ("album", 1)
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
    live.back()
    assert live.tree == "playlists" and live.panel("playlists").property("title") == "First"
    # Deleted from its own page, which then goes back to what was before it.
    playlists.delete_playlist(first)
    settle()
    assert live.tree == "home" and live.item("playlistsView").property("openId") == -1


# -------------------------------------------------------------------- session


def test_default_keeps_the_sidebars_it_was_left_with(live, backend, compiled):  # noqa: F811
    live.item("navRail").setProperty("expandedWidth", 300)
    live.dock.openWorkspace("library")
    settle()
    again = live.restart(backend, compiled)
    assert "songs" in json.dumps(again.tree)
    again.dock.openWorkspace("default")
    settle()
    assert again.tree == "home" and again.item("navRail").width() == 300
    # Reset is how it first was.
    again.dock.reset()
    settle()
    assert again.tree == "home" and again.item("navRail").width() == 240
    again.window.close()


@pytest.mark.parametrize("opened", [True, False])
def test_first_launch_ignores_retired_sidebar_settings(backend, compiled, opened):  # noqa: F811
    for key, value in dict(sidebarWidth=300, infoOpen=opened, infoWidth=420).items():
        compiled[2].setSessionValue("window." + key, value)
    live = Live(backend, compiled)
    settle()
    assert live.tree == "home"
    assert live.item("navRail").width() == 300
    live.window.close()
    assert not compiled[3]


def test_the_recovery_shell_gets_the_sidebars_default_was_left_with(live):
    live.item("navRail").setProperty("expandedWidth", 300)
    live.key(Qt.Key_I, Qt.ControlModifier)
    wait(400)
    assert live.settings.sessionValue("window.sidebarWidth", 0) == 300
    assert not live.settings.sessionValue("window.infoOpen", False)
    live.dock.openWorkspace("listening")
    settle()
    live.item("navRail").setProperty("expandedWidth", 220)
    wait(400)
    assert live.settings.sessionValue("window.sidebarWidth", 0) == 300


def test_records_come_back_and_bad_ones_do_not(live, backend, compiled):  # noqa: F811
    live.window.openArtist(2)
    settle()
    live.dock.add({"view": 11, "entityId": 1})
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
        backend.get_service("artist_view_model").load(0)
        again = Live(backend, compiled)
        settle()
        assert again.tree == ["artists", "album"], broken
    again.window.close()
