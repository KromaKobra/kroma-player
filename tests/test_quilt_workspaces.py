"""Named workspaces in a compiled bundle: the built-in ones and a user's own.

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
from nocturne_shell import wait
from test_gui_bundle import rcc  # noqa: F401
from test_quilt_browse_panels import Browse, js, library  # noqa: F401
from test_quilt_music_panels import LYRICS, below, row, settle
from test_quilt_navigation import flat
from test_quilt_shell import MUSIC_PANELS, WORKSPACE, compiled  # noqa: F401
from test_tile_size import backend  # noqa: F401

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")

KEY = "workspaces"
UNSAVED = "window.workspace.unsaved"
PANELS = ("home", "songs", "details", *MUSIC_PANELS)
BUILT_IN = ["Default", "Listening", "Library Management"]


class Spaces(Browse):
    def go(self, name):
        opened = self.dock.openWorkspace(name)
        settle()
        return opened

    @property
    def main(self):
        """What the browsing tab shows."""
        return self.dock.property("mainViewId")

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

    def places(self):
        """Where every panel on screen is."""
        found = {}
        for panel in [self.panel(name) for name in PANELS] + self.shown():
            if panel.isVisible():
                at = panel.mapToScene(QPointF())
                found[panel.property("panelId")] = tuple(
                    round(n) for n in (at.x(), at.y(), panel.width(), panel.height()))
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
        rows = self.seen(lambda i: i.property("iconName") is not None and i.property("shortcutHint") is not None)
        if text is not None:
            self.press(next(i for i in rows if i.property("text") == text))
            wait(60)
        return rows

    def button(self, text):
        """The button of whichever dialog is on top."""
        wait(250)
        self.press(self.seen(lambda i: i.property("variant") and i.property("text") == text)[-1])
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
    assert set(shell.places()) == {"home"}
    assert shell.now == "default" and not shell.dock.unsaved()
    for other in ("listening", "library"):
        assert shell.go(other)
        assert shell.go("default")
        assert set(shell.places()) == {"home"}
        shell.key(Qt.Key_B, Qt.ControlModifier)
        assert shell.item("navRail").width() == 64
        shell.key(Qt.Key_B, Qt.ControlModifier)


@pytest.mark.parametrize("name, shown, behind, main", [
    ("listening", {"artwork", "queue", "lyrics"}, set(), "lyrics"),
    ("library", {"songs", "details"}, {"queue"}, "songs"),
])
def test_what_the_others_are_made_of(shell, name, shown, behind, main):
    shell.go(name)
    assert shell.main == main
    assert set(shell.places()) == shown
    assert {p for p in PANELS if shell.panel(p).property("isOpen")} == shown | behind
    assert (shell.window.width(), shell.window.height()) == (1280, 780)
    for panel in map(shell.panel, shown | behind):
        assert panel.property("movable") and panel.property("closable") == (panel.property("panelId") != main)
    if behind:
        shell.dock.openPanel(next(iter(behind)))
    # Choosing a tab is using the workspace, not changing it.
    assert not shell.dock.unsaved()


def test_the_space_bar_still_pauses(shell, monkeypatch):
    """Main may be behind a tab, with a row in it that had the keyboard."""
    presses = []
    monkeypatch.setattr(shell.player, "toggle_playback", lambda: presses.append(1))
    shell.window.goLibrary(0)
    wait(250)
    shell.press(shell.seen(lambda i: i.objectName() == "trackList")[0], QPointF(200, 80))
    assert shell.window.activeFocusItem() is not shell.content
    shell.menu("Listening")
    wait(60)
    assert shell.now == "listening" and not shell.panel("songs").isVisible()
    assert shell.window.activeFocusItem().isVisible()
    shell.key(Qt.Key_Space)
    assert presses == [1]
    assert not shell.seen(lambda i: i.objectName().startswith("workspace_"))
    shell.menu("Default")
    wait(60)
    assert shell.content.isVisible() and shell.content.hasActiveFocus()


# --------------------------------------------------------- a user's own, by hand


def test_saving_renaming_duplicating_and_deleting(shell):
    one = shell.open("artist", 1)
    shell.scroll(one, 300)
    shell.select(one, *shell.tracks(one)[:2])
    shell.menu("Save as new workspace…")
    shell.type_name("Mixing")
    shell.button("Save")
    assert shell.names() == [*BUILT_IN, "Mixing"]
    assert shell.now == "own-1" and not shell.dock.unsaved()
    mixing, = shell.stored()
    # Quilt's layout is as Quilt wrote it, and what it is called is beside it.
    layout = js(shell.dock.saveLayout())
    layout["closed"].remove("start")
    assert mixing["layout"] == layout and mixing["mainView"] == "home"
    assert set(mixing["layout"]) == {"version", "main", "windows", "closed"}
    assert mixing["panels"] == [dict(id="browse-1", kind="artist", entity=1)]
    assert {k: mixing[k] for k in ("id", "name", "version")} == dict(id="own-1", name="Mixing", version=2)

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
    assert shell.ids() == ["browse-1"] and shell.scroll(one) == 300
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
    assert shell.content.hasActiveFocus()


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
    shell.lay(["home"], ["queue"])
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
    shell.lay(["home"], ["lyrics"])
    wait(400)
    assert shell.dock.unsaved() and shell.stored() == before
    hint = [i.property("shortcutHint") for i in shell.menu() if i.property("text") == "Mixing"]
    assert hint == ["changed"]
    shell.key(Qt.Key_Escape)
    shell.menu("Update “Mixing”…")
    shell.button("Cancel")
    assert shell.stored() == before
    shell.menu("Update “Mixing”…")
    shell.button("Update")
    after, = shell.stored()
    assert after["id"] == "own-1" and after["layout"]["main"] == shell.tree()
    assert not shell.dock.unsaved()


def test_the_familiar_row_can_be_saved_with_its_sidebars(shell):
    shell.item("navRail").setProperty("expandedWidth", 340)
    settle()
    wide = shell.places()
    shell.dock.saveWorkspace("Wide")
    assert shell.stored()[0]["rail"] == 340
    shell.go("listening")
    shell.go("own-1")
    assert shell.places() == wide
    # The sidebars are part of this one, so moving them changes it.
    shell.item("navRail").setProperty("expandedWidth", 250)
    settle()
    assert shell.dock.unsaved()


# --------------------------------------------------------------- the browsing tab


def split(*groups, kind="row"):
    """A layout of these tab groups, the first of each in front, all as wide."""
    if len(groups) == 1:
        return dict(tabs=groups[0], current=groups[0][0])
    return {kind: [dict(tabs=tabs, current=tabs[0], size=1 / len(groups)) for tabs in groups]}


def before_it(main, **more):
    """A session or workspace from when no view was the main one."""
    return dict(version=2, preset="", rail=240, collapsed=False, details=320, routes={},
                layout=dict(version=1, windows=[], closed=[], main=main), **more)


ARTIST = dict(kind="artist", scroll=0, selected=[])
OLD = {
    # Nothing at all, which a window could be closed with.
    "empty": (before_it(None), "home", "home"),
    # Nothing to browse in. Home gets a group of its own, or a tab where it is narrow.
    "aside": (before_it(split(["queue"], ["lyrics", "artwork"])), "home", ["home", "queue", ("lyrics", "artwork")]),
    "below": (before_it(split(["queue"], ["lyrics"], kind="column")), "home", ["home", ["queue", "lyrics"]]),
    "narrow": (before_it(split(["queue"], ["lyrics"], ["artwork"])), "home",
               [("home", "queue"), "lyrics", "artwork"]),
    "editor": (before_it(split(["trackEditor"], ["queue"])) | dict(routes={"trackEditor": dict(view=7, entityId=5)}),
               "home", ["home", "trackEditor", "queue"]),
    # Home wherever it is, or the first that is for browsing, or any other page.
    "home": (before_it(split(["songs"], ["queue", "home"])), "home", ["songs", ("queue", "home")]),
    "first": (before_it(split(["playing"], ["queue"], ["albums", "songs"])), "albums",
              ["lyrics", "queue", ("albums", "songs")]),
    "page": (before_it(split(["queue"], ["settings"])), "settings", ["queue", "settings"]),
    "browse": (before_it(split(["queue"], ["browse-3"]), panels=[dict(ARTIST, id="browse-3", entity=1)]),
               "browse-3", ["queue", "browse-3"]),
    # One that says, but not something that can be.
    "missing": (before_it(split(["queue"], ["songs"]), mainView="albums"), "songs", ["queue", "songs"]),
    "lyrics": (before_it(split(["lyrics"], ["songs"]), mainView="lyrics"), "lyrics", ["lyrics", "songs"]),
    "combined": (before_it(split(["queue"], ["lyrics", "playing"]), mainView="playing"),
                 "lyrics", ["queue", "lyrics"]),
    "odd": (before_it(split(["queue"], ["songs"]), mainView=dict(a=1)), "songs", ["queue", "songs"]),
    # And records that went since. The tab stays, where it was, at what there is.
    "deleted": (before_it(split(["artists", "queue"], ["artist"]), mainView="artist")
                | dict(routes={"artist": dict(view=9, entityId=999)}), "artists", ["queue", "artists"]),
    "deleted-browse": (before_it(split(["queue"], ["browse-1"]), mainView="browse-1",
                                 panels=[dict(ARTIST, id="browse-1", entity=999)]), "artists", ["queue", "artists"]),
}


@pytest.mark.parametrize("name", OLD)
def test_every_layout_has_a_browsing_tab(library, compiled, name):  # noqa: F811
    state, main, tree = OLD[name]
    settings = compiled[2]
    settings.setSessionValue(WORKSPACE, json.dumps(state))
    shell = Spaces(library, compiled)
    for _ in range(3):
        assert shell.main == main and flat(shell.tree()) == tree
        assert shell.panel(main).property("isOpen") and not shell.panel(main).property("closable")
        assert not js(shell.dock.property("undoStack"))
        shell = restart(shell, library, compiled)
    # The same from a workspace somebody had saved.
    shell.settings.setValue(KEY, json.dumps(dict(version=2, items=[dict(state, id="own-1", name="Old")])))
    shell.spaces.load(shell.settings)
    assert shell.go("own-1") and shell.now == "own-1"
    assert shell.panel(shell.main).property("isOpen")
    # Opening it is no change, unless something in it had to go.
    assert shell.dock.unsaved() == (name == "deleted")
    shell.window.close()
    assert not compiled[3]


@pytest.mark.parametrize("name", ["default", "listening", "library"])
def test_the_browsing_tab_is_saved_with_the_rest(shell, library, compiled, name):  # noqa: F811
    shell.go(name)
    main, tree = shell.main, shell.tree()
    assert shell.spaces.duplicate(name, "Copy") and shell.dock.saveWorkspace("Mine")
    assert [one["mainView"] for one in shell.stored()] == [main, main]
    for _ in range(2):
        shell = restart(shell, library, compiled)
        assert shell.main == main and shell.tree() == tree and not shell.dock.unsaved()
    for other in ("own-1", "default", "own-2"):
        assert shell.go(other) and shell.main == ("home" if other == "default" else main)
    assert shell.tree() == tree
    shell.dock.undo()
    assert shell.main == "home"
    shell.window.close()


def test_browsing_is_not_rearranging(shell):
    shell.open("artist", 1)
    shell.dock.saveWorkspace("Mine")
    undos = len(js(shell.dock.property("undoStack")))
    shell.window.goLibrary(2)
    settle()
    assert flat(shell.tree()) == ["albums", "browse-1"] and not shell.dock.unsaved()
    # A record in the browsing tab does not take the number of the one beside it.
    shell.window.openArtist(1)
    shell.window.openArtist(2)
    settle()
    assert shell.main == "artist" and not shell.dock.unsaved()
    shell.item("artistView").editArtistRequested.emit(2)
    settle()
    assert shell.main == "artistEditor" and not shell.dock.unsaved()
    assert len(js(shell.dock.property("undoStack"))) == undos
    assert shell.go("default") and not shell.settings.sessionValue(UNSAVED, "")
    # What is beside it does count, and so does which of them it is.
    assert shell.go("own-1")
    shell.dock.moveTo("home", "right")
    settle()
    assert shell.main == "songs" and shell.dock.unsaved()


def test_a_browsing_tab_with_a_number_of_its_own_already(shell, library, compiled):  # noqa: F811
    """Saved as the second browse panel, and opened where that one is taken."""
    state = before_it(split(["browse-1"], ["browse-2"]), mainView="browse-2",
                      panels=[dict(ARTIST, id="browse-1", entity=1), dict(ARTIST, id="browse-2", entity=2)])
    shell.settings.setValue(KEY, json.dumps(dict(version=2, items=[dict(state, id="own-1", name="Two")])))
    shell.spaces.load(shell.settings)
    two, one = shell.open("album", 1), shell.open("artist", 2)
    assert [p.property("panelId") for p in (two, one)] == ["browse-1", "browse-2"]
    assert shell.go("own-1")
    assert shell.main == "browse-2" and shell.panel("browse-2") == one
    assert one.property("entity") == 2 and not shell.dock.unsaved()
    other, = [p for p in shell.shown() if p != one]
    assert other.property("entity") == 1 and other.property("panelId") == "browse-3"
    for _ in range(2):
        shell = restart(shell, library, compiled)
        assert shell.panel(shell.main).property("entity") == 2 and not shell.dock.unsaved()
    shell.window.close()


def test_a_record_that_goes_while_it_is_being_browsed(shell, library):
    """The panel cannot be closed, so it says how to go on instead."""
    playlists = library.get_service("playlist_service")
    other = playlists.create_playlist("Other")
    shell.window.openPlaylist(1)
    shell.dock.moveTo("playlists", "right")
    shell.window.openPlaylist(other)
    settle()
    assert shell.main == "browse-1" and shell.panel("browse-1").property("entity") == other
    playlists.delete_playlist(other)
    settle()
    button, = shell.seen(lambda i: i.property("text") == "Back to browsing" and i.property("variant"))
    shell.press(button)
    assert shell.main == "home" and flat(shell.tree()) == ["home", "playlists"]


# ------------------------------------------------------------- what is not saved


def test_an_arrangement_left_unsaved_can_be_had_back(shell, library, compiled):  # noqa: F811
    one = shell.open("artist", 2)
    shell.scroll(one, 300)
    chosen = shell.tracks(one)[6]
    shell.select(one, chosen)
    shell.lay(["home", "queue"], ["browse-1"])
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
    assert again.tree() == before and again.now == "default" and again.dock.unsaved()
    panel, = again.shown()
    assert again.scroll(panel) == 300 and again.selected(panel) == [chosen]
    assert not again.settings.sessionValue(UNSAVED, "")
    again.window.close()


def test_reset_is_undoable(shell):
    shell.dock.openPanel("queue")
    settle()
    before = shell.tree()
    shell.dock.reset()
    shell.dock.undo()
    assert shell.tree() == before


def test_a_panel_both_have_stays_as_it_is(shell):
    one, two = shell.open("artist", 1), shell.open("playlist", 1)
    shell.dock.saveWorkspace("Both")
    one.close()
    settle()
    shell.dock.saveWorkspace("List")
    # In this one the playlist is the first panel. On screen it is the second.
    assert shell.stored()[1]["panels"] == [dict(id="browse-1", kind="playlist", entity=1)]
    shell.scroll(two, 400)
    shell.go("own-1")
    first, second = shell.shown()
    assert {p.property("kind") for p in (first, second)} == {"artist", "playlist"}
    assert two in (first, second) and shell.scroll(two) == 400
    assert not shell.dock.unsaved()
    # A panel the workspace does not have is a change to it, and does not follow
    # into the next one. (A panel's own link opens in Main, so it cannot be
    # turned into a different record in place.)
    shell.go("own-2")
    shell.open("artist", 2)
    assert shell.dock.unsaved()
    shell.go("own-1")
    assert sorted((p.property("kind"), p.property("entity")) for p in shell.shown()) == [
        ("artist", 1), ("playlist", 1)]
    assert len(js(shell.dock.property("browsers"))) == 2


def test_a_deleted_entity_is_a_message(shell, library, compiled):  # noqa: F811
    shell.open("playlist", 1)
    shell.open("artist", 2)
    shell.dock.saveWorkspace("Evening")
    shell.go("default")
    library.get_service("playlist_service").delete_playlist(1)
    again = restart(shell, library, compiled)
    assert again.go("own-1")
    gone, artist = again.shown()
    assert not gone.property("exists") and again.tracks(artist)
    assert [i for i in below(gone) if i.objectName() == "browseMissing" and i.isVisible()]
    gone.close()
    settle()
    assert again.dock.updateWorkspace("own-1")
    assert again.stored()[0]["panels"] == [dict(id="browse-1", kind="artist", entity=2)]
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
    panel = shell.open("artist", 1)
    shell.scroll(panel, 300)
    shell.go("library")
    panel = shell.open("artist", 2)
    shell.scroll(panel, 300)
    before, tree, kept = shell.places(), shell.tree(), shell.settings.sessionValue(UNSAVED, "")
    assert not shell.go("own-1")
    assert shell.said() == ["“Broken” could not be opened. Nothing was changed."]
    assert shell.places() == before and shell.tree() == tree
    assert shell.shown() == [panel] and shell.scroll(panel) == 300
    assert shell.now == "library" and shell.dock.property("ready")
    assert shell.settings.sessionValue(UNSAVED, "") == kept
    # It is still there to be renamed or deleted.
    assert shell.spaces.rename("own-1", "Old") and shell.stored() == [{**item, "name": "Old"}]
    assert shell.dock.removeWorkspace("own-1") and not shell.stored()


@pytest.mark.parametrize("already", [0, 1])
def test_a_panel_that_cannot_be_made_changes_nothing(shell, already):
    """The one failure that only shows once the switch is under way."""
    shell.open("artist", 1)
    shell.open("album", 1)
    shell.dock.saveWorkspace("Two")
    shell.go("default")
    kept = shell.open("artist", 2)
    shell.scroll(kept, 300)
    before, tree = shell.places(), shell.tree()
    objects = Counter(type_of(o) for o in shell.window.findChildren(QObject))
    working = shell.dock.property("browser")
    broken = QQmlComponent(shell.engine)
    broken.setData(b"import QtQuick\nItem { required property int missing; property string panelId }", "broken.qml")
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


def test_panels_that_came_and_went_since(shell):
    """A panel nobody knows any more leaves no gap. A newer one is closed."""
    shell.keep(good(layout=dict(version=1, windows=[], closed=["details", "radio"], main={"row": [
        dict(tabs=["nav"], current="nav", size=0.2),
        {"column": [dict(tabs=["main", "visualizer"], current="visualizer", size=0.5),
                    dict(tabs=["equalizer"], current="equalizer", size=0.5)], "size": 0.4},
        dict(tabs=["queue"], current="queue", size=0.2),
        dict(tabs=["mixer"], current="mixer", size=0.2)]})))
    before = shell.stored()
    assert shell.go("own-1") and not shell.said()
    groups = shell.tree()["row"]
    assert [g["current"] for g in groups] == ["home","queue"]
    assert groups[0]["size"] == pytest.approx(2/3, abs=.001)
    assert {"details","lyrics","artwork"} <= set(js(shell.dock.saveLayout())["closed"])
    assert shell.stored() == before


# ------------------------------------------------------------------- the two files


def test_named_ones_outlast_the_session(shell, library, compiled):  # noqa: F811
    shell.lay(["home"], ["lyrics", "queue"])
    shell.dock.saveWorkspace("Mixing")
    kept, tree = shell.stored(), shell.tree()
    again = restart(shell, library, compiled)
    assert again.now == "own-1" and again.tree() == tree and not again.dock.unsaved()
    cleared = restart(again, library, compiled, clear=True)
    assert cleared.now == "default"
    assert set(cleared.places()) == {"home"}
    assert cleared.names() == [*BUILT_IN, "Mixing"] and cleared.stored() == kept
    assert cleared.go("own-1") and cleared.tree() == tree
    cleared.window.close()
    # One file each.
    disk, package = SettingsStore(), cleared.settings.guiPackage
    assert json.loads(disk.gui_get(package, KEY))["items"] == kept
    assert disk.session_gui_get(package, KEY) is None
    assert disk.gui_get(package, WORKSPACE) is None
    assert "Mixing" not in disk.session_gui_get(package, WORKSPACE)


@pytest.mark.parametrize("raw", ['{"version":3,"items":[{"id":"own-1","name":"Later"}]}', "{", '{"version":1}'])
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
    tree = shell.tree()
    # It has no name, so trying a workspace must not cost it.
    shell.go("listening")
    assert shell.dock.reopenUnsaved()
    settle()
    assert shell.tree() == tree and shell.now == ""
    shell.window.close()
    assert not compiled[3]


# ------------------------------------------------------- everything that is not layout


def test_typing_and_playback_carry_on(shell, library):
    shell.store.save(1, LYRICS, "manual", write_tag=False)
    shell.queue.append_track_ids([1, 2, 3])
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
        assert shell.words() == draft
    assert editor.isDirty and editor.title == "Half typed" and editor.trackId == 5
    shell.window.editTrack(5)
    shell.dock.choose("queue")
    assert shell.window.property("viewIndex") == 7
    assert editor.title == "Half typed"
    assert not heard and js(shell.queue.trackIds()) == order
    assert shell.player.current_track_id == 1


def test_switching_over_and_over_leaves_nothing_behind(shell, library):
    one = shell.open("artist", 1)
    assert one
    shell.open("playlist", 1)
    shell.dock.saveWorkspace("Panels")
    bus, cache = library.get_service("event_bus"), library.get_service("row_cache")
    priority = shell.engine.singletonInstance("Nocturne", "ScrollBarPriority")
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
                len(js(shell.engine.singletonInstance("Nocturne", "TrackSelection").property("tables"))))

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
