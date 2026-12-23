"""Panels are places. A click changes what one shows, and only arranging changes them.

Every panel is equal and always has one page. Driven with real input: what matters is
which panel a page turns up in, and that the others stay as they were.
"""
import json
from pathlib import Path

from PySide6.QtCore import QObject, QPointF, Qt
from PySide6.QtQml import QQmlExpression
from PySide6.QtTest import QTest
import pytest
import shiboken6

from app.gui.quilt import runtime_root
from test_quilt_music_panels import settle
from test_quilt_navigation import Albums, Live, answer, guard, js, wall  # noqa: F401
from test_quilt_shell import PAGES, WORKSPACE, compiled  # noqa: F401
from test_tile_size import backend  # noqa: F401

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")

SAVED = json.loads((Path(__file__).parent / "fixtures/panels-v2.json").read_text(encoding="utf-8"))
RAIL = ["Home", "Statistics", "Queue", "Search", "Lyrics", "Details", "Songs", "Albums",
        "Artists", "Playlists", "Import", "Settings"]


def version2(name):
    """A layout as version 2 saved it, every page it does not show listed as closed."""
    state = json.loads(json.dumps(SAVED[name]))
    shown = [one for group in state["layout"]["main"]["row"] for one in group["tabs"]]
    state["layout"]["closed"] = [one for one in PAGES if one not in shown]
    return state


class Panels(Live):
    def open(self, name):
        self.put_up(version2(name))

    def link(self, page, command, *args):
        """Follows a link on a page, as the page itself does."""
        run = QQmlExpression(self.engine.contextForObject(self.content), self.content,
                             f"from({json.dumps(page)}, () => {command}({', '.join(map(json.dumps, args))}))")
        run.evaluate()
        assert not run.hasError(), run.error().toString()
        settle()

    def middle(self, page):
        return self.at(self.panel(page))

    def side(self, page, side):
        """A point near one side of a panel, but not so near the window's that it is an edge."""
        x, y = {"left": (.15, .5), "right": (.85, .5), "top": (.5, .12), "bottom": (.5, .88)}[side]
        return self.at(self.panel(page), x, y)

    def edge(self, side):
        near = {"left": (4, .4), "right": (-4, .4), "top": (.4, 4), "bottom": (.4, -4)}[side]
        size = self.dock.width(), self.dock.height()
        point = [part * whole if 0 < part < 1 else part % whole for part, whole in zip(near, size)]
        return self.dock.mapToScene(QPointF(*point)).toPoint()

    @property
    def outline(self):
        """What is drawn over the panels during a drag, as its rectangle and its words."""
        marker = self.item("dropPreview")
        if not marker.isVisible():
            return None
        return [round(n) for n in (marker.x(), marker.y(), marker.width(), marker.height())], marker.property("label")

    def sound(self):
        """No panel is empty, no page is in two, and together they are the whole canvas."""
        shows, ids = self.state("shows")["shows"], self.ids
        assert 1 <= len(ids) <= 10 and sorted(shows) == sorted(ids)
        assert all(shows.values()) and len(set(shows.values())) == len(ids), shows
        for one in ids:
            body = self.dock.panel(one).property("body")
            pages = [item for item in body.childItems() if item.isVisible() and item.width() > 0]
            assert body.isVisible() and pages, (one, shows[one])
        assert not js(self.content.property("routes").property("bereft")), "a page about nothing"
        area = sum(w * h for _, _, w, h in self.places())
        whole = self.dock.width() * self.dock.height()
        assert area == pytest.approx(whole, rel=.05), self.places()


@pytest.fixture
def live(backend, compiled):  # noqa: F811
    opened = Panels(backend, compiled)
    opened.queue.appendEntries([{"id": i} for i in [1, 2, 3]])
    opened.play(1)
    yield opened
    if shiboken6.isValid(opened.window):
        opened.window.setProperty("quitApproved", True)
        opened.window.close()
    assert not opened.warnings


# --------------------------------------------------------------- where a page opens


@pytest.mark.parametrize("name", ["narrow", "three"])
def test_a_click_never_changes_the_panels(live, name):
    live.open(name)
    before, undos = (live.ids, live.places()), live.undos
    for page in RAIL:
        for button, how in ((Qt.LeftButton, Qt.NoModifier), (Qt.LeftButton, Qt.ControlModifier),
                            (Qt.MiddleButton, Qt.NoModifier)):
            live.click("nav_" + page, how, button)
            assert (live.ids, live.places()) == before, (page, how)
            live.sound()
    assert live.undos == undos


def test_pages_that_share_a_panel_take_turns(live):
    live.open("three")
    live.click("nav_Lyrics")
    assert live.tree == ["songs", "queue", "lyrics"]
    live.click("nav_Details")
    assert live.tree == ["songs", "queue", "details"]
    live.click("nav_Artists")
    assert live.tree == ["artists", "queue", "details"]


def test_a_link_opens_in_its_own_library_panel_but_never_over_the_queue(live):
    live.open("three")
    live.link("songs", "openAlbum", 1)
    assert live.tree == ["album", "queue", "details"]
    live.link("queue", "editTrack", 1)
    assert live.tree == ["trackEditor", "queue", "details"]


def test_a_link_stays_in_the_panel_it_was_in(live):
    """Two library panels: the one that was clicked is the one that goes there."""
    live.lay("songs", "home")
    live.link("home", "openAlbum", 1)
    assert live.tree == ["songs", "album"]
    live.link("songs", "openAlbum", 2)
    assert live.tree[0].startswith("browse-") and live.tree[1] == "album"
    assert live.vm("albumVM").albumId == 1
    # One that is on screen is shown where it is.
    live.link("album", "openAlbum", 2)
    assert live.tree[1] == "album" and live.vm("albumVM").albumId == 1
    assert live.used.startswith("browse-")


def test_a_page_on_screen_is_shown_where_it_is(live):
    live.open("three")
    outline = live.item("outline-queue")
    live.click("nav_Queue")
    assert live.used == "queue" and live.focused() == "queue" and outline.opacity() > 0
    assert live.tree == ["songs", "queue", "details"]


def test_now_playing_goes_over_the_library_only_when_there_is_nothing_else(live):
    live.lay("songs")
    live.click("nav_Queue")
    assert live.tree == "queue"
    live.click("nav_Songs")
    assert live.tree == "songs"


def test_clicking_twice_is_one_step(live):
    live.open("three")
    before = live.history("songs")
    item = live.seen("nav_Albums")
    for _ in range(2):
        QTest.mouseClick(live.window, Qt.LeftButton, Qt.NoModifier, live.at(item))
    settle()
    assert live.tree == ["albums", "queue", "details"]
    assert live.history("albums") == (before[0] + [4], before[1] + 1)


def test_a_page_keeps_its_place_when_it_is_away(live, wall):  # noqa: F811
    live.open("three")
    live.click("nav_Albums")
    albums = Albums(live)
    top, chosen = albums.browse()
    live.click("nav_Artists")
    assert live.tree == ["artists", "queue", "details"]
    live.click("nav_Albums")
    assert (albums.first, albums.selected) == (top, chosen)


# --------------------------------------------------------------- closing and going back


def test_every_panel_can_close_but_the_last(live):
    live.open("three")
    live.click("close-songs")
    live.click("close-queue")
    assert live.tree == "details" and not live.there("close-details")
    live.dock.dismiss(live.ids[0], False)
    settle()
    assert live.tree == "details"
    live.sound()


def test_a_closed_panel_is_not_where_its_pages_go(live):
    live.open("three")
    live.click("close-details")
    live.click("nav_Lyrics")
    assert live.tree == ["songs", "lyrics"]


def test_back_belongs_to_the_panel(live):
    live.open("three")
    live.click("nav_Lyrics")
    live.click("nav_Albums")
    live.click("back-lyrics")
    assert live.tree == ["albums", "queue", "details"]
    live.click("back-albums")
    assert live.tree == ["songs", "queue", "details"]
    live.click("forward-songs")
    assert live.tree == ["albums", "queue", "details"]
    assert not live.there("back-queue")


def test_alt_left_goes_back_in_the_panel_in_use(live):
    live.open("three")
    live.click("nav_Lyrics")
    live.click("nav_Albums")
    live.click("heading-lyrics")
    live.key(Qt.Key_Left, Qt.AltModifier)
    assert live.tree == ["albums", "queue", "details"]
    live.click("heading-albums")
    live.key(Qt.Key_Left, Qt.AltModifier)
    assert live.tree == ["songs", "queue", "details"]
    live.key(Qt.Key_Right, Qt.AltModifier)
    assert live.tree == ["albums", "queue", "details"]


def test_back_passes_over_what_is_on_screen_elsewhere(live):
    """Or it would take the page from the panel it is in."""
    live.lay(("songs",), ("queue", "songs"))
    live.click("nav_Albums")
    live.click("nav_Artists")
    live.click("nav_Songs")
    assert live.tree == ["artists", "songs"]
    live.click("back-artists")
    assert live.tree == ["albums", "songs"]
    # The arrow is not lit for a page it would not go to.
    assert not live.seen("back-albums").isEnabled()
    live.click("back-songs")
    assert live.tree == ["albums", "queue"]
    live.click("back-albums")
    assert live.tree == ["songs", "queue"]


@pytest.mark.parametrize("shared", [True, False], ids=["the page", "an extra one"])
def test_a_deleted_record_gives_way(live, backend, shared):  # noqa: F811
    albums = backend.get_service("album_service")
    live.lay("songs", "queue")
    if not shared:
        live.lay("songs", "home")
        live.link("home", "openAlbum", 2)
        assert live.tree == ["songs", "album"]
    live.link("songs", "openAlbum", 1)
    page = live.tree[0]
    assert (page == "album") == shared
    remove_album(albums, 1)
    settle()
    assert live.tree[0] == "songs"
    live.sound()
    # Forward does not lead back to it, and nothing says it is gone.
    assert not live.there("forward-songs") and not live.window.findChildren(QObject, "browseMissing")


def test_a_deleted_record_with_nothing_before_it_gives_way_to_its_collection(live, backend):  # noqa: F811
    live.window.openAlbum(1)
    settle()
    name = live.dock.saveWorkspace("One album")
    live.dock.reset()
    settle()
    assert live.dock.openWorkspace(name)
    settle()
    assert live.tree == "album"
    remove_album(backend.get_service("album_service"), 1)
    settle()
    assert live.tree == "albums"
    live.sound()
    # A layout that names it opens the same.
    live.dock.reset()
    settle()
    assert live.dock.openWorkspace(name)
    settle()
    assert live.tree == "albums"


def remove_album(service, number):
    """An album goes when its last track does. In this library each has the one."""
    service.remove_tracks(number, [number])


# --------------------------------------------------------------------- unsaved edits


def editing(live):
    live.open("three")
    live.link("songs", "editTrack", 1)
    live.vm("editVM").title = "Half typed"
    assert live.tree == ["trackEditor", "queue", "details"]


@pytest.mark.parametrize("act", ["nav_Songs", "back-trackEditor", "close-trackEditor"])
def test_keeping_edits_changes_nothing(live, act):
    editing(live)
    before = live.state(), live.history("trackEditor"), live.places()
    live.click(act)
    answer(live, False)
    assert (live.state(), live.history("trackEditor"), live.places()) == before
    assert live.vm("editVM").title == "Half typed"
    live.click(act)
    answer(live, True)
    assert live.tree == (["queue", "details"] if act.startswith("close") else ["songs", "queue", "details"])
    assert not live.vm("editVM").isDirty


def test_typing_a_search_keeps_staged_edits(live):
    live.lay("songs")
    live.link("songs", "editTrack", 1)
    live.vm("editVM").title = "Half typed"
    live.key(Qt.Key_F, Qt.ControlModifier)
    live.type("a")
    assert live.tree == "search" and not guard(live)
    assert live.item("searchView").property("query") == "a"
    live.click("back-search")
    assert live.tree == "trackEditor" and not guard(live)
    assert live.vm("editVM").title == "Half typed" and live.vm("editVM").isDirty


# ------------------------------------------------------------------------- the session


@pytest.mark.parametrize("name", ["narrow", "three"])
def test_old_layouts_open_and_the_originals_are_kept(backend, compiled, name):  # noqa: F811
    settings = compiled[2]
    raw = json.dumps(version2(name))
    named = dict(version2(name), id="own-1", name="Mine")
    listed = json.dumps({"version": 2, "items": [named]})
    settings.setSessionValue(WORKSPACE, raw)
    settings.setSessionValue(WORKSPACE + ".unsaved", raw)
    settings.setValue("workspaces", listed)
    live = Panels(backend, compiled)
    settle()
    assert live.tree == {"narrow": ["queue", "home"], "three": ["songs", "queue", "details"]}[name]
    live.sound()
    assert live.saved()["version"] == 3
    assert settings.sessionValue(WORKSPACE + ".v2", "") == raw
    assert settings.sessionValue(WORKSPACE + ".unsaved.v2", "") == raw
    assert json.loads(settings.sessionValue(WORKSPACE + ".unsaved", ""))["version"] == 3
    assert settings.value("workspaces.v2", "") == listed
    kept = json.loads(settings.value("workspaces", ""))
    assert kept["version"] == 3 and kept["items"][0]["version"] == 3
    live.window.close()
    assert not live.warnings


def test_a_restart_brings_everything_back(live, backend, compiled):  # noqa: F811
    live.open("three")
    live.click("nav_Lyrics")
    live.link("songs", "openAlbum", 3)
    before = live.saved()
    again = live.restart(backend, compiled)
    assert again.tree == ["album", "queue", "lyrics"] and again.vm("albumVM").albumId == 3
    after = again.saved()
    assert all(after[key] == before[key] for key in ("shows", "homes", "recent", "layout")), (before, after)
    # It still knows whose turn it is.
    again.click("nav_Details")
    assert again.tree == ["album", "queue", "details"]
    again.window.close()


def test_a_panel_in_its_own_window_is_left_alone(live):
    live.window.setProperty("quiltWindows", True)
    live.lay("songs", "queue", ("lyrics", "details"))
    lyrics = live.dock.panelOf("lyrics")
    live.dock.popOut(lyrics)
    settle()
    assert live.tree == ["songs", "queue"] and live.dock.panel(lyrics).property("isPoppedOut")
    live.click("nav_Lyrics")
    assert live.tree == ["songs", "queue"] and live.state("shows")["shows"][lyrics] == "lyrics"
    live.click("nav_Details")
    assert live.tree == ["songs", "details"], "its panel is in another window"
    live.click("nav_Queue")
    assert live.tree == ["songs", "queue"]
    live.click("close-songs")
    # The last one of the main window stays there.
    assert not live.there("close-queue")
