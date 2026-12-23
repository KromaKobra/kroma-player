"""Several artists, albums and playlists on screen at once.

There is one page for each kind of record, and an extra one for every further record
on screen. Each has a selection and a scroll position of its own, over one library.
What matters is that they stay apart while browsing, stay together when the library
changes, come back after a restart, and leave nothing behind when closed.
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
from test_quilt_music_panels import Shell, below, columns, row, settle
from test_quilt_navigation import js
from test_quilt_shell import WORKSPACE, compiled  # noqa: F401
from test_tile_size import backend  # noqa: F401

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")

ROW = 56
QML_TYPES = (TrackQuery, *LIBRARY_TYPES, ScrollGestureController, WheelForwarder)


class Browse(Shell):
    """The shell, and its extra pages. Those are what `panel` means in this file."""

    def beside(self, *records, page="home"):
        """Puts these records on extra pages to the right of a page."""
        copies = [dict(id=f"browse-{number + 1}", kind=kind, entity=entity, scroll=0, selected=[])
                  for number, (kind, entity) in enumerate(records)]
        self.put_up(columns((page,), *[(one["id"],) for one in copies], copies=copies))
        found = self.shown()
        assert [(one.property("kind"), one.property("entity")) for one in found] == list(records)
        return found

    def open(self, kind, entity):
        """Opens one more, as the menu of a record does."""
        self.engine.singletonInstance("App", "BrowsePanels").open(kind, entity)
        settle()

    def shown(self):
        """The extra pages on screen, from the left."""
        return [one for one in map(self.dock.browserAt, self.pages) if one is not None]

    def name(self, panel):
        return panel.property("key")

    def table(self, panel):
        # Resolve the page's own table without wrapping every visual delegate.
        expression = QQmlExpression(self.engine.contextForObject(panel), panel, "page.table")
        table, undefined = expression.evaluate()
        assert not undefined and table is not None, expression.error().toString()
        assert table.property("keepPlace")
        return table

    def rows(self, panel):
        found, = [i for i in self.table(panel).childItems() if i.objectName() == "trackList"]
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
        found, = [i for i in panel.findChildren(QQuickItem, name) if i.isVisible()]
        return found

    def choose(self, name):
        """A row of the open menu."""
        entry, = [i for i in self.window.findChildren(QQuickItem, name) if i.isVisible()]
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
    one, two = shell.beside(("artist", 1), ("artist", 2))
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
    # The panel beside them goes about its own business.
    shell.window.openArtist(3)
    settle()
    assert shell.pages[0] == "artist"
    assert [p.property("entity") for p in (one, two)] == [1, 2]
    # And closing one is nothing to the other.
    shell.press(shell.item("close-" + shell.name(one)))
    assert shell.pages == ["artist", shell.name(two)] and shell.shown() == [two]
    assert shell.scroll(two) == 700 and shell.selected(two) == second
    assert two.isVisible() and shell.tracks(two)


def test_the_menus_open_them(shell):
    """The menu of a record opens that one, beside the page it was on."""
    shell.show("artists")
    first = next(i for i in below(shell.panel("artists")) if i.objectName() == "artistCell" and i.isVisible())
    cell = first.mapToScene(first.boundingRect().center()).toPoint()
    QTest.mouseClick(shell.window, Qt.RightButton, Qt.NoModifier, cell)
    wait(200)
    shell.choose("openInNewPanel")
    assert shell.pages == ["artists", "artist"]
    shown = shell.engine.rootContext().contextProperty("artistVM")
    other = 1 if shown.artistId != 1 else 2
    shell.open("artist", other)
    panel, = shell.shown()
    assert shell.pages == ["artists", "artist", shell.name(panel)]
    assert panel.property("entity") == other and panel.property("kind") == "artist"
    # The page that can do more takes the place of the one it was asked from.
    shell.close("artist")
    shell.press(next(i for i in below(panel) if i.property("implicitWidth") == 32 and i.property("iconName") == "more"))
    wait(200)
    shell.choose("openFullPage")
    assert shell.pages == ["artists", "artist"] and not shell.shown()
    assert shown.artistId == other


def test_entry_hides_without_a_dock(shell):
    """The row hides itself where there is no dock."""
    entry = next(i for i in shell.window.findChildren(QQuickItem, "openInNewPanel"))
    singleton = shell.engine.singletonInstance("App", "BrowsePanels")
    assert singleton.property("available")
    singleton.setProperty("dock", None)
    assert not entry.isVisible()
    singleton.open("artist", 1)
    assert shell.pages == ["home"]


def test_an_album_leads_to_its_artists_and_back(shell):
    panel, = shell.beside(("album", 1))
    shell.scroll(panel, 400)
    shell.select(panel, shell.tracks(panel)[5])
    chosen = shell.selected(panel)
    chips = next(i for i in below(panel) if i.objectName() == "contributorChips")
    assert chips.isVisible() and chips.property("shown") == 1
    chips.artistOpened.emit(1)
    settle()
    # A link is followed in the panel it is in, and Back there goes back.
    assert shell.shown() == [panel] and shell.pages[0] == "home"
    assert (panel.property("kind"), panel.property("entity"), panel.property("title")) == ("artist", 1, "Artist 0")
    shell.key(Qt.Key_Left, Qt.AltModifier)
    assert (panel.property("kind"), panel.property("entity")) == ("album", 1)
    assert shell.scroll(panel) == 400 and shell.selected(panel) == chosen
    shell.key(Qt.Key_Right, Qt.AltModifier)
    assert panel.property("kind") == "artist"


def test_a_playlist_panel_reorders_the_playlist_everywhere(shell):
    shell.window.openPlaylist(1)
    one, two = shell.beside(("playlist", 1), ("playlist", 1))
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
    """The table used to ask for the full page's playlist, whichever one it was showing."""
    playlists = library.get_service("playlist_service")
    other = playlists.create_playlist("Other")
    playlists.add_tracks(other, [1, 2, 3])
    shell.window.openPlaylist(other)
    panel, = shell.beside(("playlist", 1))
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
    one, two = shell.beside(("artist", 1), ("artist", 2))
    for panel in (one, two):
        shell.select(panel, *shell.tracks(panel)[:2])
    shell.press(shell.rows(one), QPointF(200, 20))
    assert one.hasActiveFocus() and not two.hasActiveFocus()
    assert len(shell.selected(one)) == 1
    shell.key(Qt.Key_Escape)
    assert not shell.selected(one) and len(shell.selected(two)) == 2
    shell.press(shell.rows(two), QPointF(200, 20))
    shell.key(Qt.Key_Escape)
    assert two.hasActiveFocus() and not shell.selected(two)


def test_playback_keys_still_work_from_a_panel(shell):
    heard = []
    shell.player.volume_changed.connect(lambda *_: heard.append(round(shell.player.volume, 2)))
    shell.player.set_volume(0.5)
    panel, = shell.beside(("artist", 1))
    shell.press(shell.rows(panel), QPointF(200, 20))
    assert panel.hasActiveFocus()
    shell.key(Qt.Key_Up)
    assert shell.player.volume == pytest.approx(0.55)
    # Closing the panel with the keyboard must not leave it nowhere.
    shell.close(shell.name(panel))
    shell.key(Qt.Key_Up)
    assert shell.player.volume == pytest.approx(0.6)


def test_the_details_follow_the_list_in_use(shell):
    one, two = shell.beside(("artist", 1), ("artist", 2), page="details")
    shell.press(shell.rows(one), QPointF(200, 20))
    assert shell.sidebar.trackId == shell.selected(one)[0]
    shell.press(shell.rows(two), QPointF(200, 20))
    assert shell.sidebar.trackId == shell.selected(two)[0]
    # Closing the one in use is not choosing a track.
    shell.close(shell.name(two))
    assert len(shell.selected(one)) == 1 and shell.sidebar.trackId == -1


# --------------------------------------------------------------- shared library


def test_changes_reach_every_panel_without_moving_it(shell, library):
    one, two = shell.beside(("artist", 1), ("artist", 2))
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
    one, two = shell.beside(("artist", 1), ("artist", 2))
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
    panel, = shell.beside(("album", 1))
    at = shell.dock.panelOf(shell.name(panel))
    for number in range(1, 9):
        panel.browse("artist", number)
        panel.browse("album", number)
    for by in (-1, -1, -1, 1, -1):
        shell.content.step(by, at)
    settle()
    assert shell.shown() == [panel]
    assert (panel.property("kind"), panel.property("entity")) == ("artist", 7)
    assert panel.property("title") == "Artist 6"
    assert len([i for i in below(panel) if i.property("keepPlace")]) == 1


# ------------------------------------------------------------------ going missing


def test_a_new_playlist_is_not_the_one_that_was_deleted(shell, library):
    """An id can be given out again, and Back must not take it for the old one."""
    playlists = library.get_service("playlist_service")
    panel, other = shell.beside(("playlist", 1), ("artist", 1))
    playlists.delete_playlist(1)
    settle()
    assert shell.pages == ["home", "playlists", shell.name(other)]
    assert shell.tracks(other)
    playlists.create_playlist("Another")
    shell.content.step(-1, shell.dock.panelOf("playlists"))
    settle()
    assert shell.pages == ["home", "playlists", shell.name(other)]
    assert shell.item("playlistsView").property("openId") == -1


# -------------------------------------------------------------------- the layout


def test_there_is_a_limit(shell, library):
    """Eight extra pages. A ninth is refused, and nothing on screen changes."""
    session = library.get_service("db_session")
    many = [Artist(name=f"Many {number}") for number in range(10)]
    session.add_all(many)
    session.commit()
    first, *others, last = [one.id for one in many]
    copies = [dict(id=f"browse-{n + 1}", kind="artist", entity=one, scroll=0, selected=[])
              for n, one in enumerate(others)]
    state = columns(("artist",), *[(one["id"],) for one in copies], ("songs",), copies=copies,
                    routes=dict(artist=dict(view=9, entityId=first)))
    leaves = state["layout"]["main"]["row"]
    for leaf in leaves:
        leaf["size"] = 1 / 5
    state["layout"]["main"] = dict(column=[dict(row=leaves[:5], size=.5), dict(row=leaves[5:], size=.5)])
    shell.put_up(state)
    before = shell.pages
    assert len(shell.shown()) == 8 and before[-1] == "songs"
    said = []
    shell.content.navigationFailed.connect(said.append)
    open_from_songs = QQmlExpression(shell.engine.contextForObject(shell.content), shell.content,
                                     f'from("songs", () => openArtist({last}))')
    open_from_songs.evaluate()
    settle()
    assert shell.pages == before and said == ["Close a panel to make room for another"]
    shell.close(before[1])
    open_from_songs.evaluate()
    settle()
    assert len(shell.shown()) == 8 and shell.shown()[-1].property("entity") == last


# ------------------------------------------------------------------ the session


def test_two_artists_come_back_after_a_restart(shell, library, compiled):  # noqa: F811
    one, two = shell.beside(("artist", 1), ("artist", 2))
    one.browse("album", 1)
    settle()
    shell.scroll(one, 10 * ROW)
    shell.scroll(two, 450)
    chosen = [shell.tracks(one)[12], shell.tracks(one)[14]], [shell.tracks(two)[9]]
    shell.select(one, *chosen[0])
    shell.select(two, *chosen[1])
    before = js(shell.dock.saveLayout())
    saved = shell.saved()
    assert [(p["kind"], p["entity"], p["scroll"]) for p in saved["copies"]] == [
        ("album", 1, 10 * ROW), ("artist", 2, 450)]

    again = shell.restart(library, compiled)
    assert js(again.dock.saveLayout()) == before
    first, second = again.shown()
    assert first.property("kind") == "album" and second.property("title") == "Artist 1"
    assert (again.scroll(first), again.scroll(second)) == (10 * ROW, 450)
    assert (again.selected(first), again.selected(second)) == chosen
    again.close(again.name(first))
    assert again.shown() == [second] and again.scroll(second) == 450
    again.window.close()


def test_a_record_that_went_in_between_gives_way_after_a_restart(shell, library, compiled):  # noqa: F811
    shell.beside(("playlist", 1), ("artist", 2))
    shell.saved()
    shell.window.close()
    shiboken6.delete(shell.window)
    library.get_service("playlist_service").delete_playlist(1)
    again = Browse(library, compiled)
    settle()
    artist, = again.shown()
    assert again.pages == ["home", "playlists", again.name(artist)] and again.tracks(artist)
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
    assert not opened.shown()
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
        # Qt makes what `Window.window` reads from when a binding first asks, whenever that is.
        # It belongs to an item, so one left behind has an item left behind with it.
        return (sum(not one.metaObject().className().endswith("Attached") for one in shell.window.findChildren(QObject)),
                sum(len(handlers) for handlers in bus._subscribers.values()), len(cache._lists),
                len(js(shell.engine.singletonInstance("App", "TrackSelection").property("tables"))))

    def cycle():
        one, two = shell.beside(("artist", 1), ("playlist", 1))
        one.browse("album", 1)
        settle()
        shell.select(one, 1)
        for panel in (one, two):
            shell.close(shell.name(panel))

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
    # PySide keeps the Python half of each object QML made, so it has to be empty.
    kept = [o for o in gc.get_objects() if type(o) in QML_TYPES and not shiboken6.isValid(o)]
    assert {type(o) for o in kept} == set(QML_TYPES)
    assert not [o for o in kept if vars(o)]
