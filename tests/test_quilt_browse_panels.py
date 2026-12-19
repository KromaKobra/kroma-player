"""Several artists, albums and playlists on screen at once, in a compiled bundle.

Each browse panel keeps a route, a selection and a scroll position of its own,
over one library that all of them and Main share. What matters is that they stay
apart while browsing, stay together when the library changes, come back after a
restart, and leave nothing behind when closed.
"""
import gc
import json

from PySide6.QtCore import QObject, QPointF, Qt
from PySide6.QtQml import QQmlExpression
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
import pytest
import shiboken6

from app.gui.quilt import runtime_root
from app.gui.scroll_gesture import ScrollGestureController
from app.gui.wheel_forwarder import WheelForwarder
from app.library.track_query import TrackQuery
from app.models.track import Album, Artist, Track
from app.viewmodels.library_types import LIBRARY_TYPES
from nocturne_shell import wait
from test_gui_bundle import rcc  # noqa: F401
from test_quilt_music_panels import Shell, below, row, settle
from test_quilt_shell import WORKSPACE, click_action, compiled  # noqa: F401
from test_tile_size import backend  # noqa: F401

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/build-quilt")

ROW = 56
QML_TYPES = (TrackQuery, *LIBRARY_TYPES, ScrollGestureController, WheelForwarder)


def js(value):
    return value.toVariant() if hasattr(value, "toVariant") else value


class Browse(Shell):
    """The shell, and its browse panels by number."""

    def open(self, kind, entity):
        made = self.dock.browse(kind, entity)
        settle()
        return made

    def shown(self):
        return [p for p in js(self.dock.property("browsers")) if p.property("isOpen")]

    def ids(self):
        return [p.property("panelId") for p in self.shown()]

    def table(self, panel):
        table, = [i for i in below(panel) if i.property("keepPlace")]
        return table

    def rows(self, panel):
        found, = [i for i in below(self.table(panel)) if i.objectName() == "trackList"]
        return found

    def scroll(self, panel, to=None):
        rows = self.rows(panel)
        if to is not None:
            rows.setProperty("contentY", to)
            settle()
        return rows.property("contentY")

    def select(self, panel, *tracks):
        self.table(panel).property("listVM").setSelectedMultiple(list(tracks))
        settle()

    def selected(self, panel):
        return self.table(panel).property("listVM").selectedUids()

    def tracks(self, panel):
        return self.table(panel).property("listVM").trackIds()

    def press(self, item, at=None, modifiers=Qt.NoModifier):
        point = at or item.boundingRect().center()
        QTest.mouseClick(self.window, Qt.LeftButton, modifiers, item.mapToScene(point).toPoint())
        settle()

    def button(self, panel, name):
        found, = [i for i in below(panel) if i.objectName() == name and i.isVisible()]
        return found

    def choose(self, panel, name):
        """A row of the page's own menu."""
        entry, = [i for i in self.window.findChildren(QQuickItem, name)
                  if i.isEnabled() and i.window() is self.window and i.isVisible()]
        self.press(entry)

    def key(self, *args):
        QTest.keyClick(self.window, *args)
        settle()

    def saved(self):
        wait(380)
        return json.loads(self.settings.sessionValue(WORKSPACE, ""))

    def restart(self, backend, loaded):  # noqa: F811
        self.window.close()
        shiboken6.delete(self.window)
        again = Browse(backend, loaded)
        settle()
        return again


@pytest.fixture
def library(backend):  # noqa: F811
    """Two artists, an album and a playlist long enough to scroll."""
    session = backend.get_service("db_session")
    artists = [session.get(Artist, number) for number in (1, 2)]
    album = session.get(Album, 1)
    for artist in artists:
        for number in range(40):
            track = Track(title=f"{artist.name} song {number}", duration_seconds=100, artists=[artist])
            if artist.id == 1:
                track.albums = [album]
            session.add(track)
            session.flush()
    session.commit()
    playlists = backend.get_service("playlist_service")
    playlists.add_tracks(playlists.create_playlist("Evening"), list(range(1, 41)))
    return backend


@pytest.fixture
def shell(library, compiled):  # noqa: F811
    opened = Browse(library, compiled)
    settle()
    yield opened
    if shiboken6.isValid(opened.window):
        opened.window.close()
    assert not opened.warnings


# ------------------------------------------------------------- independent views


def test_two_artists_side_by_side_keep_to_themselves(shell):
    one, two = shell.open("artist", 1), shell.open("artist", 2)
    assert shell.ids() == ["browse-1", "browse-2"]
    assert [p.property("title") for p in (one, two)] == ["Artist 0", "Artist 1"]
    assert one.isVisible() and two.isVisible()
    assert not set(shell.tracks(one)) & set(shell.tracks(two))
    shell.scroll(one, 300)
    shell.scroll(two, 700)
    first, second = shell.tracks(one)[2], shell.tracks(two)[:2]
    shell.select(one, first)
    shell.select(two, *second)
    assert (shell.scroll(one), shell.scroll(two)) == (300, 700)
    assert shell.selected(one) == [first] and shell.selected(two) == second
    # Main goes about its own business.
    shell.window.openArtist(3)
    settle()
    assert shell.window.property("viewIndex") == 9
    assert [p.property("entity") for p in (one, two)] == [1, 2]
    # And closing one is nothing to the other.
    shell.press(shell.button(one, "heroClose"))
    assert shell.ids() == ["browse-2"]
    assert shell.scroll(two) == 700 and shell.selected(two) == second
    assert two.isVisible() and shell.tracks(two)


def test_the_menus_open_them(shell):
    shell.window.openArtist(1)
    settle()
    page = shell.item("artistView")
    shell.press(next(i for i in below(page) if i.property("icon") == "more"))
    shell.choose(page, "openInNewPanel")
    panel, = shell.shown()
    assert panel.property("entity") == 1 and panel.property("kind") == "artist"
    # From the panel itself, back into Main.
    shell.window.goLibrary(0)
    settle()
    shell.press(next(i for i in below(panel) if i.property("icon") == "more" and i.property("diameter") == 32))
    shell.choose(panel, "openInMain")
    assert shell.window.property("viewIndex") == 9
    assert shell.content.hasActiveFocus()


def test_the_fixed_shell_has_nowhere_to_open_one(shell):
    """The row hides itself where there is no dock."""
    entry = next(i for i in shell.window.findChildren(QQuickItem, "openInNewPanel"))
    singleton = shell.engine.singletonInstance("Nocturne", "BrowsePanels")
    assert singleton.property("available")
    singleton.setProperty("dock", None)
    assert not entry.isVisible()
    singleton.open("artist", 1)
    assert not shell.shown()


def test_an_album_leads_to_its_artists_and_back(shell):
    panel = shell.open("album", 1)
    table = shell.table(panel)
    shell.scroll(panel, 400)
    shell.select(panel, shell.tracks(panel)[5])
    chosen = shell.selected(panel)
    chips = next(i for i in below(panel) if i.objectName() == "contributorChips")
    assert chips.isVisible() and chips.property("shown") == 1
    chips.artistOpened.emit(1)
    settle()
    assert (panel.property("kind"), panel.property("entity")) == ("artist", 1)
    assert panel.property("title") == "Artist 0"
    assert not shiboken6.isValid(table)
    shell.scroll(panel, 120)
    shell.key(Qt.Key_Left, Qt.AltModifier)
    assert (panel.property("kind"), panel.property("entity")) == ("album", 1)
    assert shell.scroll(panel) == 400 and shell.selected(panel) == chosen
    shell.key(Qt.Key_Right, Qt.AltModifier)
    assert panel.property("kind") == "artist" and shell.scroll(panel) == 120
    shell.press(shell.button(panel, "heroBack"))
    assert panel.property("kind") == "album"
    assert not [i for i in below(panel) if i.objectName() == "heroBack" and i.isVisible()]


def test_a_playlist_panel_reorders_the_playlist_everywhere(shell):
    one, two = shell.open("playlist", 1), shell.open("playlist", 1)
    shell.window.openPlaylist(1)
    settle()
    shell.scroll(two, 300)
    shell.table(one).property("listVM").moveRows([0], 3)
    settle()
    assert shell.tracks(one)[:4] == shell.tracks(two)[:4] == [2, 3, 4, 1]
    main = shell.engine.rootContext().contextProperty("playlistTracksVM")
    assert main.trackIds()[:4] == [2, 3, 4, 1]
    assert shell.scroll(two) == 300
    shell.select(one, 2, 3)
    shell.table(one).property("listVM").removeSelectedFromPlaylist()
    settle()
    assert 2 not in shell.tracks(two) and 3 not in main.trackIds()


def test_a_row_is_removed_from_the_list_it_is_in(shell, library):
    """The table used to ask for Main's playlist, whichever one it was showing."""
    playlists = library.get_service("playlist_service")
    other = playlists.create_playlist("Other")
    playlists.add_tracks(other, [1, 2, 3])
    shell.window.openPlaylist(other)
    panel = shell.open("playlist", 1)
    shell.select(panel, 2)
    main = shell.engine.rootContext().contextProperty("playlistTracksVM")
    main.setSelectedMultiple([2])
    table = shell.table(panel)
    table.openTrackMenu(2, 2, 1, "Track 1", "track", 2)
    settle()
    entry, = [i for i in shell.window.findChildren(QQuickItem)
              if i.isVisible() and i.property("text") == "Remove from playlist"
              and i.property("iconName")]
    shell.press(entry)
    assert playlists.get_track_ids(1)[:3] == [1, 3, 4]
    assert playlists.get_track_ids(other) == [1, 2, 3]


# ------------------------------------------------------- keyboard and selection


def test_keys_go_to_the_panel_that_was_pressed(shell):
    one, two = shell.open("artist", 1), shell.open("artist", 2)
    shell.window.openArtist(3)
    shell.window.openArtist(4)
    settle()
    for panel in (one, two):
        shell.select(panel, *shell.tracks(panel)[:2])
    shell.press(shell.rows(one), QPointF(200, 90))
    assert one.property("hasKeys") and not two.property("hasKeys")
    assert len(shell.selected(one)) == 1
    shell.key(Qt.Key_Escape)
    assert not shell.selected(one) and len(shell.selected(two)) == 2
    # Alt+Left is this panel's, and it has been nowhere else.
    shell.key(Qt.Key_Left, Qt.AltModifier)
    assert shell.engine.rootContext().contextProperty("artistVM").artistId == 4
    # Pressing Main gives it back.
    shell.press(shell.content, QPointF(shell.content.width() / 2, 60))
    assert shell.content.hasActiveFocus() and not one.property("hasKeys")
    shell.key(Qt.Key_Left, Qt.AltModifier)
    assert shell.engine.rootContext().contextProperty("artistVM").artistId == 3
    shell.key(Qt.Key_Escape)
    assert not shell.selected(two)


def test_playback_keys_still_work_from_a_panel(shell):
    heard = []
    shell.player.volume_changed.connect(lambda *_: heard.append(round(shell.player.volume, 2)))
    shell.player.set_volume(0.5)
    panel = shell.open("artist", 1)
    assert panel.property("hasKeys")
    shell.key(Qt.Key_Up)
    assert shell.player.volume == pytest.approx(0.55)
    # Closing the panel with the keyboard must not leave it nowhere.
    panel.close()
    settle()
    shell.key(Qt.Key_Up)
    assert shell.player.volume == pytest.approx(0.6)


def test_the_details_follow_the_list_in_use(shell):
    shell.window.showDetails(True)
    one, two = shell.open("artist", 1), shell.open("artist", 2)
    assert shell.panel("details").isVisible()
    shell.press(shell.rows(one), QPointF(200, 20))
    assert shell.sidebar.trackId == shell.selected(one)[0]
    shell.press(shell.rows(two), QPointF(200, 20))
    assert shell.sidebar.trackId == shell.selected(two)[0]
    # Opening one, or closing the one in use, is not choosing a track.
    two.close()
    settle()
    assert len(shell.selected(one)) == 1 and shell.sidebar.trackId == -1


def test_edits_are_made_in_main(shell):
    panel = shell.open("artist", 2)
    shell.window.goLibrary(0)
    shell.press(shell.button(panel, "heroPlay"), None)
    page = next(i for i in below(panel) if i.property("docked") and i.property("artistId") == 2)
    page.editArtistRequested.emit(2)
    settle()
    assert shell.window.property("viewIndex") == 10
    assert shell.content.hasActiveFocus()
    editor = shell.engine.rootContext().contextProperty("artistVM")
    editor.name = "Half typed"
    # Unsaved work is asked about, and not thrown away by a panel.
    page.editArtistRequested.emit(1)
    settle()
    assert editor.artistId == 2 and editor.name == "Half typed"
    assert shell.window.findChild(QObject, "replaceEditorDialog").property("visible")


# --------------------------------------------------------------- shared library


def test_changes_reach_every_panel_without_moving_it(shell, library):
    one, two = shell.open("artist", 1), shell.open("artist", 2)
    shell.scroll(one, 300)
    shell.scroll(two, 500)
    chosen = shell.tracks(two)[3]
    shell.select(two, chosen)
    library.get_service("artist_service").update(2, name="Renamed")
    library.get_service("track_service").update_track_metadata(chosen, {"title": "Retitled"})
    settle()
    assert two.property("title") == "Renamed"
    assert (shell.scroll(one), shell.scroll(two)) == (300, 500)
    assert shell.selected(two) == [chosen]
    # A refresh somebody asked for starts the list over, and it stays put too.
    shell.table(two).property("listVM").refresh()
    settle()
    assert shell.scroll(two) == 500 and shell.selected(two) == [chosen]
    # A track changes hands: one list loses it, the other gains it.
    library.get_service("track_service").update_track_metadata(chosen, {"artists": "Artist 0"})
    settle()
    assert chosen in shell.tracks(one) and chosen not in shell.tracks(two)
    assert (shell.scroll(one), shell.scroll(two)) == (300, 500)


def test_columns_are_one_choice_at_two_widths(shell):
    one, two = shell.open("artist", 1), shell.open("artist", 2)
    layouts = [shell.table(p).property("columnLayout") for p in (one, two)]
    main = QQmlExpression(shell.engine.contextForObject(shell.content), shell.content,
                          "columnLayouts.library").evaluate()[0]
    assert layouts[0] is not layouts[1]
    before = js(main.property("order"))
    layouts[0].toggle("album" if "album" in before else before[0])
    settle()
    after = js(main.property("order"))
    assert after != before
    assert [js(l.property("order")) for l in layouts] == [after, after]
    assert json.loads(shell.settings.value("columns.library", ""))["order"] == after
    budgets = {l.property("rawBudget") for l in (*layouts, main)}
    assert len(budgets) >= 2


def test_rapid_steps_end_where_they_were_sent(shell):
    panel = shell.open("album", 1)
    for number in range(1, 9):
        panel.browse("artist", number)
        panel.browse("album", number)
    for by in (-1, -1, -1, 1, -1):
        panel.step(by)
    settle()
    assert (panel.property("kind"), panel.property("entity")) == ("artist", 7)
    assert shell.tracks(panel) == [7] and panel.property("title") == "Artist 6"
    # Only the page it ended on is left.
    assert len([i for i in below(panel) if i.property("keepPlace")]) == 1


# ------------------------------------------------------------------ going missing


def test_a_deleted_playlist_says_so_and_stays_gone(shell, library):
    panel, other = shell.open("playlist", 1), shell.open("artist", 1)
    shell.window.openPlaylist(1)
    settle()
    library.get_service("playlist_service").delete_playlist(1)
    settle()
    missing = next(i for i in below(panel) if i.objectName() == "browseMissing")
    assert missing.isVisible() and not panel.property("page")
    assert shell.item("playlistsView").property("openId") == -1
    assert shell.tracks(other)
    assert shell.saved()["panels"][0]["entity"] == 0
    # An id can be given out again, and this panel was never showing that one.
    again = library.get_service("playlist_service").create_playlist("Another")
    settle()
    assert missing.isVisible()
    assert again >= 1
    shell.press(next(i for i in below(missing) if i.property("text") == "Close panel"
                     and i.property("variant")))
    assert shell.ids() == ["browse-2"]


def test_a_step_back_to_something_deleted(shell, library):
    panel = shell.open("playlist", 1)
    panel.browse("artist", 1)
    settle()
    library.get_service("playlist_service").delete_playlist(1)
    panel.step(-1)
    settle()
    assert not panel.property("exists")
    panel.step(1)
    settle()
    assert panel.property("exists") and shell.tracks(panel)


# -------------------------------------------------------------------- the layout


def test_the_first_goes_beside_main_and_leaves_the_sidebars(shell):
    nav, main = shell.panel("nav"), shell.panel("main")
    assert nav.width() == 240 and not shell.dock.property("freeLayout")
    one = shell.open("artist", 1)
    assert shell.dock.property("freeLayout") and not shell.dock.property("custom")
    assert nav.width() == pytest.approx(240, abs=4)
    assert one.mapToScene(QPointF()).x() > main.mapToScene(QPointF()).x() + main.width() - 1
    two = shell.open("artist", 2)
    assert two.mapToScene(QPointF()).y() > one.mapToScene(QPointF()).y()
    assert two.mapToScene(QPointF()).x() == one.mapToScene(QPointF()).x()
    three = shell.open("album", 1)
    assert three.isVisible() and not two.isVisible()
    assert three.parentItem() is two.parentItem()
    # The row comes back as it was when the last of them goes.
    for panel in (one, two, three):
        panel.close()
        settle()
    assert not shell.dock.property("freeLayout") and not shell.dock.property("custom")
    assert nav.width() == 240 and main.width() == shell.window.width() - 240


def test_customizing_no_longer_moves_the_sidebar(shell):
    nav = shell.panel("nav")
    before = nav.width()
    shell.dock.customize()
    settle()
    assert nav.width() == pytest.approx(before, abs=4)
    shell.dock.done()
    settle()
    assert not shell.dock.property("custom") and nav.width() == before


def test_a_customized_arrangement_outlives_them(shell):
    shell.lay(["main"], ["nav"], ["queue"])
    shell.open("artist", 1).close()
    settle()
    assert shell.dock.property("custom")
    assert shell.panel("queue").property("isOpen")
    assert shell.panel("nav").mapToScene(QPointF()).x() > 300


def test_cancel_brings_back_one_closed_while_editing(shell):
    one = shell.open("artist", 1)
    shell.scroll(one, 300)
    shell.dock.customize()
    two = shell.open("artist", 2)
    one.close()
    settle()
    assert not one.property("isOpen") and shiboken6.isValid(one)
    shell.dock.cancel()
    settle()
    assert shell.ids() == ["browse-1"] and not shiboken6.isValid(two)
    assert shell.scroll(one) == 300
    # Done means it, and so does Reset.
    shell.dock.customize()
    one.close()
    shell.dock.done()
    settle()
    assert not shiboken6.isValid(one) and not js(shell.dock.property("browsers"))
    shell.open("artist", 1)
    shell.dock.customize()
    shell.dock.reset()
    shell.dock.done()
    settle()
    assert not js(shell.dock.property("browsers")) and not shell.dock.property("freeLayout")


def test_there_is_a_limit(shell):
    for _ in range(9):
        shell.open("artist", 1)
    assert len(shell.ids()) == 8
    shell.shown()[0].close()
    settle()
    assert shell.open("artist", 2)
    assert len(shell.ids()) == 8


# ------------------------------------------------------------------ the session


def test_two_artists_come_back_after_a_restart(shell, library, compiled):  # noqa: F811
    one, two = shell.open("album", 1), shell.open("artist", 2)
    one.browse("artist", 1)
    settle()
    shell.scroll(one, 10 * ROW)
    shell.scroll(two, 450)
    chosen = [shell.tracks(one)[12], shell.tracks(one)[14]], [shell.tracks(two)[9]]
    shell.select(one, *chosen[0])
    shell.select(two, *chosen[1])
    before = js(shell.dock.saveLayout())
    saved = shell.saved()
    assert [(p["kind"], p["entity"], p["scroll"]) for p in saved["panels"]] == [
        ("artist", 1, 10 * ROW), ("artist", 2, 450)]
    assert "browse-1" in json.dumps(saved["layout"]["main"])

    again = shell.restart(library, compiled)
    assert js(again.dock.saveLayout()) == before
    first, second = again.shown()
    assert [p.property("title") for p in (first, second)] == ["Artist 0", "Artist 1"]
    assert (again.scroll(first), again.scroll(second)) == (10 * ROW, 450)
    assert (again.selected(first), again.selected(second)) == chosen
    assert not first.property("canGoBack")
    first.close()
    settle()
    assert again.scroll(second) == 450 and again.ids() == ["browse-2"]
    assert again.open("artist", 3).property("panelId") == "browse-1"
    again.window.close()


def test_a_panel_behind_a_tab_is_not_built_until_seen(shell, library, compiled):  # noqa: F811
    one, two, three = (shell.open(*what) for what in (("artist", 1), ("artist", 2), ("playlist", 1)))
    shell.scroll(three, 600)
    shell.dock.openPanel("browse-2")
    settle()
    shell.scroll(two, 250)
    shell.dock.openPanel("browse-3")
    again = shell.restart(library, compiled)
    one, two, three = again.shown()
    assert two.property("title") == "Artist 1" and not two.property("page")
    assert again.scroll(three) == 600
    # Never seen, and still saved as it was left.
    assert again.saved()["panels"][1]["scroll"] == 250
    again.dock.openPanel("browse-2")
    settle()
    assert again.scroll(two) == 250
    again.window.close()


def test_a_missing_entity_is_a_message_after_a_restart(shell, library, compiled):  # noqa: F811
    shell.open("playlist", 1)
    two = shell.open("artist", 2)
    assert two
    shell.saved()
    shell.window.close()
    shiboken6.delete(shell.window)
    library.get_service("playlist_service").delete_playlist(1)
    again = Browse(library, compiled)
    settle()
    missing, artist = again.shown()
    assert not missing.property("exists") and again.tracks(artist)
    again.window.close()


def test_a_customized_arrangement_of_them_comes_back(shell, library, compiled):  # noqa: F811
    shell.open("artist", 1)
    shell.open("artist", 2)
    shell.dock.customize()
    mixed = row(["nav"], ["main", "browse-2"], ["browse-1", "queue"],
                closed=["details", "lyrics", "artwork"])
    assert shell.dock.restoreLayout(json.dumps(mixed))
    shell.dock.done()
    settle()
    before = js(shell.dock.saveLayout())
    again = shell.restart(library, compiled)
    assert again.dock.property("custom")
    assert js(again.dock.saveLayout()) == before
    one, two = again.shown()
    assert one.isVisible() and again.tracks(one) and not two.isVisible()
    again.window.close()


GOOD = dict(id="browse-1", kind="artist", entity=1, scroll=0, selected=[])


@pytest.mark.parametrize("panels, placed", [
    ([], ["browse-1"]),
    ([GOOD], []),
    ([GOOD, GOOD], ["browse-1"]),
    ([{**GOOD, "kind": "radio"}], ["browse-1"]),
    ([{**GOOD, "entity": "1"}], ["browse-1"]),
    ([{**GOOD, "scroll": -1}], ["browse-1"]),
    ([{**GOOD, "selected": ["x"]}], ["browse-1"]),
    ([{**GOOD, "id": "main"}], ["browse-1"]),
    ([{**GOOD, "id": f"browse-{n}"} for n in range(1, 10)], [f"browse-{n}" for n in range(1, 10)]),
    ("browse-1", ["browse-1"]),
], ids=["undescribed", "unplaced", "twice", "kind", "entity", "scroll", "selection", "name",
        "too-many", "not-a-list"])
def test_descriptors_that_do_not_add_up_are_refused(library, compiled, panels, placed):  # noqa: F811
    layout = row(["nav"], ["main"], *[[p] for p in placed], closed=["details"])
    compiled[2].setSessionValue(WORKSPACE, json.dumps(dict(
        version=1, custom=False, collapsed=False, rail=240, details=340, layout=layout, panels=panels)))
    opened = Browse(library, compiled)
    assert not opened.shown() and not opened.dock.property("freeLayout")
    opened.window.close()
    assert not compiled[3]


# ---------------------------------------------------------------------- the cost


def test_opening_and_closing_leaves_nothing_behind(shell, library):
    bus, cache = library.get_service("event_bus"), library.get_service("row_cache")

    def count():
        shell.engine.collectGarbage()
        settle()
        gc.collect()
        cache.watch(shell.queue)
        return (len(shell.window.findChildren(QObject)),
                sum(len(handlers) for handlers in bus._subscribers.values()), len(cache._lists),
                len(js(shell.engine.singletonInstance("Nocturne", "TrackSelection").property("tables"))))

    def cycle():
        one, two = shell.open("artist", 1), shell.open("playlist", 1)
        one.browse("album", 1)
        settle()
        shell.select(one, 1)
        for panel in (one, two):
            panel.close()
        settle()

    cycle()
    before = count()
    for _ in range(6):
        cycle()
    assert count() == before
    # PySide keeps the Python half of each object QML made, so it has to be empty.
    kept = [o for o in gc.get_objects() if type(o) in QML_TYPES and not shiboken6.isValid(o)]
    assert {type(o) for o in kept} == set(QML_TYPES)
    assert not [o for o in kept if vars(o)]
