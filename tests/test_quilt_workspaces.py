"""Named workspaces: the built-in ones and a user's own.

A workspace is a way to arrange the window. Opening one has to leave everything
else alone: what is playing, what is being typed, and the arrangement on screen
if the new one turns out not to work. Saved ones are preferences, so they have to
outlast the session, and nothing may replace one by accident.
"""
from collections import Counter
import gc
import json

from PySide6.QtCore import QObject, QPointF, Qt
from PySide6.QtQml import QQmlComponent, QQmlExpression
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
import pytest
import shiboken6

from app.gui.quilt import runtime_root
from app.settings.store import SettingsStore
from nocturne_shell import edited, wait
from test_quilt_browse_panels import Browse, js, library  # noqa: F401
from test_quilt_music_panels import LYRICS, below, leaves, row, settle
from test_quilt_navigation import flat
from test_quilt_shell import MUSIC_PANELS, WORKSPACE, compiled  # noqa: F401
from test_tile_size import backend  # noqa: F401

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")

KEY = "workspaces"
UNSAVED = "window.workspace.unsaved"
BUILT_IN = ["Default", "Listening", "Library Management"]


class Spaces(Browse):
    def go(self, name):
        opened = self.dock.openWorkspace(name)
        settle()
        return opened

    @property
    def now(self):
        return self.dock.property("workspaceId")

    @property
    def spaces(self):
        return self.window.findChild(QObject, "workspaceStore")

    def names(self):
        return [one["name"] for one in js(self.spaces.property("all"))]

    def stored(self):
        raw = self.settings.value(KEY, "")
        return json.loads(raw)["items"] if raw else []

    def keep(self, *items):
        """Put these in the store as though an earlier run had."""
        self.settings.setValue(KEY, json.dumps(dict(version=1, items=list(items))))
        self.spaces.load(self.settings)

    def tree(self):
        return js(self.dock.saveLayout())["main"]

    @property
    def layout(self):
        """The page of each panel, as they are arranged."""
        return flat(self.tree(), js(self.dock.property("shows")))

    def places(self):
        """Where every panel on screen is, by its page."""
        found = {}
        for page in self.pages:
            panel = self.panel(page)
            at = panel.mapToScene(QPointF())
            found[page] = tuple(round(n) for n in (at.x(), at.y(), panel.width(), panel.height()))
        return found

    def said(self):
        """Messages at the bottom of the window."""
        return [i.property("message") for i in self.window.findChildren(QQuickItem)
                if i.property("shown") is True and i.property("message")]

    # ---------------------------------------------------- through the interface

    def seen(self, match):
        return [i for i in below(self.window.contentItem()) if i.isVisible() and match(i)]

    def menu(self, text=None):
        """Open the workspace menu, and choose from it."""
        self.press(self.item("workspacesButton"))
        wait(60)
        rows = self.seen(lambda i: i.inherits("QQuickMenuItem"))
        if text is not None:
            self.press(next(i for i in rows if i.property("text") == text))
            wait(60)
        return rows

    def button(self, text):
        """The button of whichever dialog is on top."""
        wait(250)
        self.press(self.seen(lambda i: i.property("primary") is not None and i.property("text") == text)[-1])
        wait(250)

    def type_name(self, name):
        wait(250)
        QTest.keyClick(self.window, Qt.Key_A, Qt.ControlModifier)
        for letter in name:
            QTest.keyClick(self.window, letter)
        settle()

    def manage(self, space, action):
        line, = self.seen(lambda i: i.objectName() == f"workspaceRow_{space}")
        self.press(next(i for i in below(line) if i.objectName() == action and i.isVisible()))


@pytest.fixture
def shell(library, compiled):  # noqa: F811
    opened = Spaces(library, compiled)
    opened.window.resize(1280, 780)
    settle()
    yield opened
    if shiboken6.isValid(opened.window):
        opened.window.close()
    assert not opened.warnings


def restart(shell, library, compiled, clear=False):  # noqa: F811
    """Close the window, and start again from what is on disk."""
    shell.window.close()
    shiboken6.delete(shell.window)
    if clear:
        from app.session import session_path
        session_path().unlink()
    compiled[2].store.__init__()
    again = Spaces(library, compiled)
    again.window.resize(1280, 780)
    settle()
    return again


# ---------------------------------------------------------------- the built-in ones


def test_default_is_home(shell):
    assert shell.pages == ["home"]
    assert shell.now == "default" and not shell.dock.unsaved()
    for other in ("listening", "library"):
        assert shell.go(other)
        assert shell.go("default")
        assert shell.pages == ["home"]
        shell.key(Qt.Key_B, Qt.ControlModifier)
        assert shell.item("navRail").width() == 64
        shell.key(Qt.Key_B, Qt.ControlModifier)


@pytest.mark.parametrize("name, layout, homes", [
    ("listening", [["artwork", "queue"], "lyrics"], {"artwork": 0, "queue": 1, "lyrics": 2}),
    ("library", ["songs", "details"], {"songs": 0, "details": 1, "queue": 1}),
])
def test_what_the_others_are_made_of(shell, name, layout, homes):
    shell.go(name)
    assert shell.layout == layout
    order = js(shell.dock.property("order"))
    assert js(shell.dock.property("homes")) == {page: order[at] for page, at in homes.items()}
    assert (shell.window.width(), shell.window.height()) == (1280, 780)
    for page in shell.pages:
        assert shell.panel(page).property("movable") and shell.panel(page).property("closable")
    # Going to another page is using the workspace, not changing it.
    shell.show("queue")
    assert "queue" in shell.pages and not shell.dock.unsaved()


def test_the_space_bar_still_pauses(shell, monkeypatch):
    """The page that had the keyboard may be on no panel any more."""
    presses = []
    monkeypatch.setattr(shell.player, "toggle_playback", lambda: presses.append(1))
    shell.window.goLibrary(0)
    wait(250)
    shell.press(shell.seen(lambda i: i.objectName() == "trackList")[0], QPointF(200, 80))
    assert shell.window.activeFocusItem() is not shell.content
    shell.menu("Listening")
    wait(60)
    assert shell.now == "listening" and "songs" not in shell.pages
    assert shell.window.activeFocusItem().isVisible()
    shell.key(Qt.Key_Space)
    assert presses == [1]
    assert not shell.seen(lambda i: i.objectName().startswith("workspace_"))
    shell.menu("Default")
    wait(60)
    assert shell.panel("home").hasActiveFocus()


# --------------------------------------------------------- a user's own, by hand


def test_saving_renaming_duplicating_and_deleting(shell):
    one, = shell.beside(("artist", 1))
    shell.scroll(one, 300)
    shell.select(one, *shell.tracks(one)[:2])
    shell.menu("Save as new workspace…")
    shell.type_name("Mixing")
    shell.button("Save")
    assert shell.names() == [*BUILT_IN, "Mixing"]
    assert shell.now == "own-1" and not shell.dock.unsaved()
    mixing, = shell.stored()
    # The panels and the extra pages are numbered from the first, whatever they are now.
    assert mixing["layout"] == dict(version=1, windows=[], closed=[], main=leaves("panel-1", "panel-2"))
    assert mixing["shows"] == {"panel-1": "home", "panel-2": "browse-1"}
    assert mixing["copies"] == [dict(id="browse-1", kind="artist", entity=1)]
    assert {k: mixing[k] for k in ("id", "name", "version")} == dict(id="own-1", name="Mixing", version=3)

    marked = [i.property("text") for i in shell.menu() if i.property("iconName") == "check"]
    assert marked == ["Mixing"]
    shell.key(Qt.Key_Escape)
    shell.menu("Manage workspaces…")
    wait(250)
    shell.manage("own-1", "duplicateWorkspace")
    shell.button("Duplicate")
    shell.manage("own-2", "renameWorkspace")
    shell.type_name("Other")
    shell.button("Rename")
    assert shell.names() == [*BUILT_IN, "Mixing", "Other"]
    assert {**shell.stored()[1], "id": "own-1", "name": "Mixing"} == mixing
    shell.manage("own-1", "deleteWorkspace")
    shell.button("Delete")
    assert shell.names() == [*BUILT_IN, "Other"]
    # Deleting the open one moves nothing. It is an arrangement without a name.
    assert shell.shown() == [one] and shell.scroll(one) == 300
    assert shell.now == "" and shell.dock.unsaved()
    shell.key(Qt.Key_Escape)
    assert not shell.said()


def test_the_dialog_works_from_the_keyboard(shell):
    shell.dock.saveWorkspace("Mine")
    shell.menu("Manage workspaces…")
    wait(250)
    shell.key(Qt.Key_F2)
    shell.type_name("Ours")
    shell.key(Qt.Key_Return)
    wait(250)
    assert shell.names()[-1] == "Ours"
    shell.item("workspaceList").forceActiveFocus()
    for _ in range(2):
        shell.key(Qt.Key_Up)
    shell.key(Qt.Key_F2)
    shell.key(Qt.Key_Delete)
    assert shell.names() == [*BUILT_IN, "Ours"]
    shell.key(Qt.Key_Return)
    wait(250)
    assert shell.now == "listening"
    assert not shell.seen(lambda i: i.objectName() == "workspaceList")
    assert shell.window.activeFocusItem() in [shell.panel(page) for page in shell.pages]


@pytest.mark.parametrize("name", ["Mixing", " mixing ", "MIXING", "Default", "library management", "x" * 61])
def test_a_name_that_will_not_do_is_refused(shell, name):
    shell.dock.saveWorkspace("Mixing")
    before = shell.stored()
    shell.go("listening")
    shell.menu("Save as new workspace…")
    shell.type_name(name)
    complaint, = shell.seen(lambda i: i.objectName() == "nameComplaint")
    assert complaint.property("text")
    shell.key(Qt.Key_Return)
    shell.button("Save")
    assert shell.stored() == before
    # Still open, with what was typed, for another go.
    shell.type_name("Something else")
    shell.button("Save")
    assert shell.names()[-1] == "Something else"
    # And not by asking the dock either.
    assert not shell.dock.saveWorkspace(name) and not shell.spaces.rename("own-2", name)
    assert not shell.spaces.duplicate("own-2", name)
    assert len(shell.stored()) == 2


def test_names_that_are_free(shell):
    for _ in range(3):
        assert shell.spaces.duplicate("listening", shell.spaces.copyName("listening"))
    assert shell.names()[3:] == ["Listening copy", "Listening copy 2", "Listening copy 3"]
    # Its own name in another case is not taken, and a copy opens like the original.
    assert shell.spaces.rename("own-1", "listening COPY")
    shell.go("listening")
    original = shell.tree()
    assert shell.go("own-1") and shell.tree() == original
    assert not shell.dock.unsaved()


@pytest.mark.parametrize("name", ["default", "listening", "library"])
def test_the_built_in_ones_stay_as_they_are(shell, name):
    before = js(shell.spaces.find(name))
    shell.go(name)
    assert shell.dock.shape("columns-4")
    settle()
    assert shell.now == name and shell.dock.unsaved()
    assert not shell.dock.updateWorkspace(name) and not shell.dock.removeWorkspace(name)
    assert not shell.spaces.rename(name, "Mine")
    assert not shell.stored()
    texts = [i.property("text") for i in shell.menu()]
    assert not [t for t in texts if t.startswith("Update")]
    shell.key(Qt.Key_Escape)
    assert js(shell.spaces.find(name)) == before
    # Choosing it again is the way back to it.
    shell.go(name)
    assert not shell.dock.unsaved()


def test_only_update_replaces_one(shell):
    shell.lay(["home"], ["queue"])
    shell.dock.saveWorkspace("Mixing")
    before = shell.stored()
    shell.close("queue")
    wait(400)
    assert shell.dock.unsaved() and shell.stored() == before
    hint = [i.property("shortcutText") for i in shell.menu() if i.property("text") == "Mixing"]
    assert hint == ["changed"]
    shell.key(Qt.Key_Escape)
    shell.menu("Update “Mixing”…")
    shell.button("Cancel")
    assert shell.stored() == before
    shell.menu("Update “Mixing”…")
    shell.button("Update")
    after, = shell.stored()
    assert after["id"] == "own-1" and after["layout"]["main"] == shell.tree()
    assert after["shows"] == {"panel-1": "home"}
    assert not shell.dock.unsaved()


def test_the_width_of_the_sidebar_is_saved_too(shell):
    shell.item("navRail").setProperty("expandedWidth", 340)
    settle()
    wide = shell.places()
    shell.dock.saveWorkspace("Wide")
    assert shell.stored()[0]["rail"] == 340
    shell.go("listening")
    shell.go("own-1")
    assert shell.places() == wide
    # The sidebar is part of this one, so moving it changes it.
    shell.item("navRail").setProperty("expandedWidth", 250)
    settle()
    assert shell.dock.unsaved()


# --------------------------------------------------------------- older ones


def split(*groups, kind="row"):
    """A layout of these tab groups, the first of each in front, all as wide."""
    if len(groups) == 1:
        return dict(tabs=groups[0], current=groups[0][0])
    return {kind: [dict(tabs=tabs, current=tabs[0], size=1 / len(groups)) for tabs in groups]}


def older(main, **more):
    """A session or workspace of version 2, when a panel was a page and could have tabs."""
    return dict(version=2, preset="", rail=240, collapsed=False, details=320, routes={},
                layout=dict(version=1, windows=[], closed=[], main=main), **more)


ARTIST = dict(kind="artist", scroll=0, selected=[])
OLD = {
    # Nothing at all, which a window could be closed with, or only the start page.
    "empty": (older(None), "queue"),
    "start": (older(split(["start"], ["queue"]), mainView="start"), ["songs", "queue"]),
    # Each group is a panel, and shows the page that was in front.
    "aside": (older(split(["queue"], ["lyrics", "artwork"])), ["queue", "lyrics"]),
    "below": (older(split(["queue"], ["lyrics"], kind="column")), ["queue", "lyrics"]),
    "main": (older(split(["songs", "home"], ["queue"]), mainView="songs"), ["songs", "queue"]),
    "editor": (older(split(["trackEditor"], ["queue"])) | dict(routes={"trackEditor": dict(view=7, entityId=5)}),
               ["songs", "queue"]),
    "browse": (older(split(["queue"], ["browse-3"]), panels=[dict(ARTIST, id="browse-3", entity=1)]),
               ["queue", "browse-3"]),
    "combined": (older(split(["queue"], ["lyrics", "playing"]), mainView="playing"), ["queue", "lyrics"]),
    # One that says which was the main one, but not something that can be.
    "odd": (older(split(["queue"], ["songs"]), mainView=dict(a=1)), ["queue", "songs"]),
    # And records that went since. The panel stays where it was, with their collection.
    "deleted": (older(split(["queue"], ["artist"]), mainView="artist")
                | dict(routes={"artist": dict(view=9, entityId=999)}), ["queue", "artists"]),
    "deleted-browse": (older(split(["queue"], ["browse-1"]), mainView="browse-1",
                             panels=[dict(ARTIST, id="browse-1", entity=999)]), ["queue", "artists"]),
}


@pytest.mark.parametrize("name", OLD)
def test_an_older_layout_opens_and_stays(library, compiled, name):  # noqa: F811
    state, layout = OLD[name]
    settings = compiled[2]
    settings.setSessionValue(WORKSPACE, json.dumps(state))
    shell = Spaces(library, compiled)
    for _ in range(3):
        assert shell.layout == layout
        assert not js(shell.dock.property("undoStack"))
        shell = restart(shell, library, compiled)
    # The same from a workspace somebody had saved.
    shell.settings.setValue(KEY, json.dumps(dict(version=2, items=[dict(state, id="own-1", name="Old")])))
    shell.spaces.load(shell.settings)
    assert shell.go("own-1") and shell.now == "own-1"
    assert len(shell.pages) == len(layout if isinstance(layout, list) else [layout])
    # Opening it is no change, whatever a panel had to show instead.
    assert not shell.dock.unsaved()
    shell.window.close()
    assert not compiled[3]


@pytest.mark.parametrize("name", ["default", "listening", "library"])
def test_the_pages_are_saved_with_the_rest(shell, library, compiled, name):  # noqa: F811
    shell.go(name)
    pages, tree = shell.layout, shell.tree()
    assert shell.spaces.duplicate(name, "Copy") and shell.dock.saveWorkspace("Mine")
    for _ in range(2):
        shell = restart(shell, library, compiled)
        assert shell.layout == pages and shell.tree() == tree and not shell.dock.unsaved()
    for other in ("own-1", "default", "own-2"):
        assert shell.go(other) and shell.layout == ("home" if other == "default" else pages)
    shell.dock.undo()
    assert shell.pages == ["home"]
    shell.window.close()


def test_browsing_is_not_rearranging(shell):
    shell.beside(("artist", 1), page="songs")
    shell.dock.saveWorkspace("Mine")
    undos = len(js(shell.dock.property("undoStack")))
    for go in (lambda: shell.window.goLibrary(2), lambda: shell.window.openArtist(3), lambda: shell.window.editArtist(3)):
        go()
        settle()
        assert not shell.dock.unsaved()
    assert "artist" in shell.pages and edited(shell.window)[1:] == ("artist", 3)
    assert len(js(shell.dock.property("undoStack"))) == undos
    assert shell.go("default") and not shell.settings.sessionValue(UNSAVED, "")
    # Where they are does count, and so does choosing a panel for a page.
    assert shell.go("own-1")
    assert shell.dock.swap(*js(shell.dock.property("order")))
    settle()
    assert shell.dock.unsaved()


# ------------------------------------------------------------- what is not saved


def test_an_arrangement_left_unsaved_can_be_had_back(shell, library, compiled):  # noqa: F811
    one, = shell.beside(("artist", 2))
    shell.scroll(one, 300)
    chosen = shell.tracks(one)[6]
    shell.select(one, chosen)
    shell.dock.saveWorkspace("Mine")
    shell.dock.swap(*js(shell.dock.property("order")))
    settle()
    shell.settings.removeSession(UNSAVED)
    before = shell.tree()
    assert "Back to unsaved layout" not in [i.property("text") for i in shell.menu()]
    shell.key(Qt.Key_Escape)
    shell.go("listening")
    assert not shell.shown()
    # Passing through saved ones does not lose it, and neither does a restart.
    shell.go("library")
    again = restart(shell, library, compiled)
    assert again.now == "library"
    again.menu("Back to unsaved layout")
    wait(60)
    assert again.now == "own-1" and again.dock.unsaved()
    panel, = again.shown()
    assert again.pages == [again.name(panel), "home"]
    assert [leaf["size"] for leaf in again.tree()["row"]] == [leaf["size"] for leaf in before["row"]]
    assert again.scroll(panel) == 300 and again.selected(panel) == [chosen]
    assert not again.settings.sessionValue(UNSAVED, "")
    again.window.close()


def test_reset_is_undoable(shell):
    shell.lay("home", "queue")
    before = shell.tree()
    shell.dock.reset()
    assert shell.pages == ["home"]
    shell.dock.undo()
    settle()
    assert shell.tree() == before and shell.pages == ["home", "queue"]


def test_a_page_both_have_stays_as_it_is(shell):
    one, two = shell.beside(("artist", 1), ("playlist", 1))
    shell.dock.saveWorkspace("Both")
    shell.close(shell.name(one))
    shell.dock.saveWorkspace("List")
    shell.scroll(two, 400)
    shell.go("own-1")
    first, second = shell.shown()
    assert first.property("kind") == "artist" and second == two and shell.scroll(two) == 400
    assert not shell.dock.unsaved()
    # A panel the workspace does not have is a change to it, and does not follow
    # into the next one.
    shell.go("own-2")
    assert shell.shown() == [two]
    shell.show("artists")
    shell.open("artist", 2)
    assert shell.dock.unsaved()
    shell.go("own-1")
    assert [(p.property("kind"), p.property("entity")) for p in shell.shown()] == [("artist", 1), ("playlist", 1)]
    assert len(js(shell.dock.property("browsers"))) == 2


def test_a_deleted_record_gives_way(shell, library, compiled):  # noqa: F811
    shell.beside(("playlist", 1), ("artist", 2))
    shell.dock.saveWorkspace("Evening")
    shell.go("default")
    library.get_service("playlist_service").delete_playlist(1)
    again = restart(shell, library, compiled)
    assert again.go("own-1")
    artist, = again.shown()
    assert again.pages == ["home", "playlists", again.name(artist)] and again.tracks(artist)
    assert again.dock.updateWorkspace("own-1")
    assert again.stored()[0]["copies"] == [dict(id="browse-1", kind="artist", entity=2)]
    again.window.close()


# ------------------------------------------------------------ what cannot be opened


def type_of(thing):
    return thing.metaObject().className()


def good(**changes):
    return {**dict(id="own-1", name="Broken", custom=True,
                   layout=row(["nav"], ["main"], closed=["details", *MUSIC_PANELS])), **changes}


@pytest.mark.parametrize("item", [
    good(layout=None),
    good(layout={}),
    good(custom="yes"),
    good(layout=row(["nav"], ["queue"], closed=["details"])),
    good(layout=row(["nav"], ["main", "main"], closed=["details"])),
    good(layout=row(["nav"], ["main"], closed=["details"]) | {"version": 2}),
    good(layout=row(["nav"], ["main"], closed=["details"]) | {"windows": [{}]}),
    good(layout=dict(version=1, windows=[], closed=["details"], main={"row": [
        dict(tabs=["nav"], current="nav", size=-1), dict(tabs=["main"], current="main", size=2)]})),
    good(panels=[dict(id="browse-1", kind="artist", entity=1)]),
    good(panels="browse-1"),
    good(panels=[dict(id="main", kind="artist", entity=1)]),
    good(layout=row(["nav"], ["main"], ["browse-1"], closed=["details"]),
         panels=[dict(id="browse-1", kind="radio", entity=1)]),
], ids=["no-layout", "empty", "custom", "no-main", "twice", "version", "windows", "size",
        "unplaced", "not-a-list", "stolen-id", "kind"])
def test_one_that_does_not_add_up_changes_nothing(shell, item):
    shell.keep(item)
    item, = shell.stored()
    shell.go("library")
    panel, = shell.beside(("artist", 2))
    shell.scroll(panel, 300)
    before, tree, kept = shell.places(), shell.tree(), shell.settings.sessionValue(UNSAVED, "")
    assert not shell.go("own-1")
    assert shell.said() == ["“Broken” could not be opened. Nothing was changed."]
    assert shell.places() == before and shell.tree() == tree
    assert shell.shown() == [panel] and shell.scroll(panel) == 300
    assert shell.now == "" and shell.dock.property("ready")
    assert shell.settings.sessionValue(UNSAVED, "") == kept
    # It is still there to be renamed or deleted.
    assert shell.spaces.rename("own-1", "Old") and shell.stored() == [{**item, "name": "Old"}]
    assert shell.dock.removeWorkspace("own-1") and not shell.stored()


@pytest.mark.parametrize("already", [0, 1])
def test_a_panel_that_cannot_be_made_changes_nothing(shell, already):
    """The one failure that only shows once the switch is under way."""
    shell.beside(("artist", 1), ("album", 1))
    shell.dock.saveWorkspace("Two")
    shell.go("default")
    kept, = shell.beside(("artist", 2))
    shell.scroll(kept, 300)
    before, tree = shell.places(), shell.tree()
    objects = Counter(type_of(o) for o in shell.window.findChildren(QObject))
    working = shell.dock.property("browser")
    broken = QQmlComponent(shell.engine)
    broken.setData(b"import QtQuick\nItem { required property int missing; property string key }", "broken.qml")
    if already:
        # The first of the two is made, and has to go again.
        shell.dock.browsersChanged.connect(lambda: shell.dock.setProperty("browser", broken))
    else:
        shell.dock.setProperty("browser", broken)
    assert not shell.go("own-1")
    assert shell.said() and shell.places() == before and shell.tree() == tree
    assert shell.shown() == [kept] and shell.scroll(kept) == 300
    assert js(shell.dock.property("browsers")) == [kept]
    # Qt adds small objects of its own as things are first used. Parts of a page
    # or a panel would be types declared in QML or by the application.
    more = Counter(type_of(o) for o in shell.window.findChildren(QObject)) - objects
    assert not [name for name in more if not name.startswith("QQuick")]
    shell.warnings.clear()
    if already:
        shell.dock.browsersChanged.disconnect()
    shell.dock.setProperty("browser", working)
    assert shell.go("own-1") and len(shell.shown()) == 2


def test_pages_that_went_since(shell):
    """A page of version 1 that nobody knows any more leaves no gap."""
    shell.keep(good(layout=dict(version=1, windows=[], closed=["details", "radio"], main={"row": [
        dict(tabs=["nav"], current="nav", size=0.2),
        {"column": [dict(tabs=["main", "visualizer"], current="visualizer", size=0.5),
                    dict(tabs=["equalizer"], current="equalizer", size=0.5)], "size": 0.4},
        dict(tabs=["queue"], current="queue", size=0.2),
        dict(tabs=["mixer"], current="mixer", size=0.2)]})))
    before = shell.stored()
    assert shell.go("own-1") and not shell.said()
    assert shell.layout == ["home", "queue"]
    assert shell.tree()["row"][0]["size"] == pytest.approx(2/3, abs=.001)
    assert shell.stored() == before


# ------------------------------------------------------------------- the two files


def test_named_ones_outlast_the_session(shell, library, compiled):  # noqa: F811
    shell.lay(["home"], ["lyrics", "queue"])
    shell.dock.saveWorkspace("Mixing")
    kept, tree = shell.stored(), shell.tree()
    again = restart(shell, library, compiled)
    assert again.now == "own-1" and again.tree() == tree and not again.dock.unsaved()
    cleared = restart(again, library, compiled, clear=True)
    assert cleared.now == "default" and cleared.pages == ["home"]
    assert cleared.names() == [*BUILT_IN, "Mixing"] and cleared.stored() == kept
    assert cleared.go("own-1") and cleared.tree() == tree
    cleared.window.close()
    # One file each.
    disk = SettingsStore()
    assert json.loads(disk.gui_get(KEY))["items"] == kept
    assert disk.session_gui_get(KEY) is None
    assert disk.gui_get(WORKSPACE) is None
    assert "Mixing" not in disk.session_gui_get(WORKSPACE)


@pytest.mark.parametrize("raw", ['{"version":4,"items":[{"id":"own-1","name":"Later"}]}', "{", '{"version":1}'])
def test_a_list_this_version_cannot_read_is_put_aside(shell, raw):
    shell.settings.setValue(KEY, raw)
    shell.spaces.load(shell.settings)
    assert shell.names() == BUILT_IN and shell.go("listening")
    assert shell.settings.value(KEY, "") == raw
    assert shell.dock.saveWorkspace("Mine")
    assert shell.settings.value(KEY + ".unread", "") == raw
    assert [one["name"] for one in shell.stored()] == ["Mine"]
    shell.dock.saveWorkspace("Another")
    assert shell.settings.value(KEY + ".unread", "") == raw


def test_entries_it_cannot_read_are_written_back(shell):
    odd = [None, 7, {"name": "No id"}, dict(id="default", name="Not this")]
    shell.keep(*odd)
    assert shell.names() == BUILT_IN
    assert shell.dock.saveWorkspace("Mine")
    assert shell.stored()[:4] == odd and shell.names() == [*BUILT_IN, "Mine"]


def test_a_session_from_before_workspaces(library, compiled):  # noqa: F811
    settings = compiled[2]
    layout = row(["main", "details"], ["nav"], closed=["queue", "lyrics", "artwork"])
    settings.setSessionValue(WORKSPACE, json.dumps(dict(
        version=1, custom=True, collapsed=False, rail=240, details=340, layout=layout)))
    shell = Spaces(library, compiled)
    assert shell.now == ""
    pages = shell.pages
    # It has no name, so trying a workspace must not cost it.
    shell.go("listening")
    assert shell.dock.reopenUnsaved()
    settle()
    assert shell.pages == pages and shell.now == ""
    shell.window.close()
    assert not compiled[3]


# ------------------------------------------------------- everything that is not layout


def test_typing_and_playback_carry_on(shell, library):
    shell.store.save(1, LYRICS, "manual", write_tag=False)
    shell.queue.appendEntries([{"id": i} for i in [1, 2, 3]])
    shell.play(1)
    context = shell.engine.rootContext()
    editor = context.contextProperty("editVM")
    shell.window.editTrack(5)
    settle()
    editor.title = "Half typed"
    shell.go("listening")
    shell.item("lyricsEditor").beginEdit()
    settle()
    lines = shell.window.findChild(QObject, "lyricsDraft")
    words = next(role for role, name in lines.roleNames().items() if bytes(name) == b"words")
    assert lines.setData(lines.index(0), "Uno", words)
    draft = shell.words()
    assert draft[0] == "Uno"
    heard = []
    for signal in (shell.player.current_track_changed, shell.player.is_playing_changed, shell.player.seeked,
                   shell.queue.modelReset, shell.queue.rowsInserted, shell.queue.rowsRemoved):
        signal.connect(lambda *_: heard.append(1))
    order = js(shell.queue.trackIds())
    for name in ("library", "default", "listening", "library", "listening"):
        assert shell.go(name)
        assert shell.words() == draft and not edited(shell.window)
    assert editor.isDirty and editor.title == "Half typed" and editor.trackId == 5
    shell.window.editTrack(5)
    settle()
    assert edited(shell.window)[1:] == ("track", 5)
    assert editor.title == "Half typed"
    assert not heard and js(shell.queue.trackIds()) == order
    assert shell.player.current_track_id == 1


def test_switching_over_and_over_leaves_nothing_behind(shell, library):
    shell.beside(("artist", 1), ("playlist", 1))
    shell.dock.saveWorkspace("Panels")
    bus, cache = library.get_service("event_bus"), library.get_service("row_cache")
    priority = shell.engine.singletonInstance("App", "ScrollBarPriority")
    # ScrollBarPriority.covers reads Window.window only for visible bars.
    # Create that lazy attached object for every bar at both measurements,
    # independent of which scrollbar has received a hit test by then.
    attach = QQmlExpression(shell.engine.contextForObject(priority), priority,
                            "_bars.forEach(bar => { if (bar) void bar.Window.window })")

    def count():
        shell.engine.collectGarbage()
        settle()
        gc.collect()
        cache.watch(shell.queue)
        attach.evaluate()
        assert not attach.hasError(), attach.error().toString()
        return (len(shell.window.findChildren(QObject)),
                sum(len(handlers) for handlers in bus._subscribers.values()), len(cache._lists),
                len(js(shell.engine.singletonInstance("App", "TrackSelection").property("tables"))))

    def cycle():
        for name in ("listening", "own-1", "library", "default"):
            assert shell.go(name)

    # Exercise the restored views before measuring.
    cycle()
    cycle()
    before = count()
    for _ in range(6):
        cycle()
    # Something on its way out can still be counted. What is left behind stays.
    for _ in range(10):
        if count() == before:
            break
        wait(50)
    assert count() == before
    assert not js(shell.dock.property("browsers"))


# ------------------------------------------------------------------- the title bar


@pytest.mark.parametrize("width, rail", [(1280, 240), (940, 240), (940, 360)])
def test_the_title_bar_has_room(shell, width, rail):
    shell.item("navRail").setProperty("expandedWidth", rail)
    shell.window.resize(width, 780)
    wait(120)
    field, controls = shell.item("globalSearchField"), shell.item("workspacesButton").parentItem()
    end = field.mapToScene(QPointF(field.width(), 0)).x()
    assert end + 60 <= controls.mapToScene(QPointF()).x()
    assert shell.item("workspacesButton").isVisible()
