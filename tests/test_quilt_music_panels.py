"""Queue, Lyrics, Details and Artwork on panels.

There is one view of each, or one without a state of its own, so what matters is
what survives being moved, taking turns with another page, closing and coming back,
and what does not pile up when that is done over and over.
"""
import json

from PySide6.QtCore import SIGNAL, QCoreApplication, QEvent, QObject, QPointF, Qt
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
import pytest
import shiboken6

import js_library
from app.gui.quilt import runtime_root
from nocturne_shell import edited, wait
from test_quilt_shell import MUSIC_PANELS, WORKSPACE, compiled, load_workspace  # noqa: F401
from test_tile_size import backend  # noqa: F401

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")

VIEWS = dict(lyrics=0, queue=1, search=2, playlists=3, settings=5, home=13, details=18, artwork=19)
MODES = ["songs", "artists", "albums"]
LYRICS = "[00:01.00]One\n[00:06.00]Two\n[00:12.00]Three"


def row(*groups, closed=()):
    """A layout from version 1: one row of tab groups, the first of each in front."""
    return dict(version=1, windows=[], closed=list(closed), main={"row": [
        dict(tabs=list(tabs), current=tabs[0], size=1 / len(groups)) for tabs in groups]})


def leaves(*ids, size=1.0):
    """A row of panels as Quilt saves it, or the one panel."""
    made = [dict(tabs=[one], current=one, size=size / len(ids)) for one in ids]
    return {"row": made} if len(made) > 1 else dict(tabs=[ids[0]], current=ids[0])


def columns(*groups, **changes):
    """A session: equal columns, each showing the first of its pages and remembering the rest."""
    ids = [f"panel-{number + 1}" for number in range(len(groups))]
    return {**dict(version=3, preset="", rail=240, collapsed=False, routes={}, copies=[], recent=ids,
                   layout=dict(version=1, windows=[], closed=[], main=leaves(*ids)),
                   shows={one: pages[0] for one, pages in zip(ids, groups)},
                   homes={page: one for one, pages in zip(ids, groups) for page in pages}), **changes}


class Shell:
    def __init__(self, backend, loaded):  # noqa: F811
        self.window, self.dock = load_workspace(loaded)
        self.engine = loaded[0]
        self.settings, self.warnings = loaded[2], loaded[3]
        self.player = backend.get_service("player_view_model")
        self.queue = backend.get_service("queue_view_model")
        self.lyrics = backend.get_service("lyrics_view_model")
        self.sidebar = backend.get_service("sidebar_view_model")
        self.store = backend.get_service("lyrics_service")
        self.content = self.item("contentArea")
        self.window.resize(1440, 900)

    def item(self, name):
        found, = self.window.findChildren(QQuickItem, name)
        return found

    def panel(self, page):
        """The panel showing a page, or None."""
        return self.dock.panel(self.dock.panelOf(page))

    def lay(self, *groups):
        """Show these pages in equal columns. A tuple is one column that remembers them all."""
        self.put_up(columns(*[(one,) if isinstance(one, str) else one for one in groups]))

    def put_up(self, state):
        """Opens a saved session, from any version, as going back to an unsaved layout does."""
        self.settings.setSessionValue(WORKSPACE + ".unsaved", json.dumps(state))
        assert self.dock.reopenUnsaved()
        settle()

    def show(self, page):
        """Goes to a page the way the sidebar does."""
        self.window.goLibrary(MODES.index(page)) if page in MODES else self.window.go(VIEWS[page])
        settle()

    def close(self, page):
        """Closes the panel a page is on."""
        self.dock.dismiss(self.dock.panelOf(page), False)
        settle()

    @property
    def pages(self):
        """The page of each panel in the main window, in order."""
        shows = self.dock.property("shows").toVariant()
        return [shows[one] for one in self.dock.property("order").toVariant()]

    def play(self, track):
        self.player.load_track(track)
        settle()

    def words(self):
        draft = self.item("lyricsEditor").draftWords()
        return draft.toVariant() if hasattr(draft, "toVariant") else draft


def below(item):
    """Every item drawn under this one, rows a list made included."""
    for child in item.childItems():
        yield child
        yield from below(child)


def settle():
    wait(40)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.fixture
def shell(backend, compiled):  # noqa: F811
    opened = Shell(backend, compiled)
    opened.store.save(1, LYRICS, "manual", write_tag=False)
    opened.store.save(2, "[00:02.00]Other", "manual", write_tag=False)
    opened.queue.appendEntries([{"id": i} for i in [1, 2, 3]])
    opened.play(1)
    yield opened
    opened.window.close()
    assert not opened.warnings


# ------------------------------------------------------------ opening them


def test_the_default_layout_has_none_of_them(shell):
    assert shell.pages == ["home"]
    assert not any(shell.panel(name) for name in MUSIC_PANELS)
    assert not shell.window.findChildren(QQuickItem, "artworkPanel")


def test_a_session_from_before_the_panels_still_loads(backend, compiled):  # noqa: F811
    settings = compiled[2]
    old = row(["main", "details"], ["nav"])
    settings.setSessionValue(WORKSPACE, json.dumps(dict(
        version=1, custom=True, collapsed=False, rail=240, details=340, layout=old)))
    shell = Shell(backend, compiled)
    assert shell.pages == ["home"]
    shell.lay(["home"], ["queue"])
    shell.window.close()


def test_panels_come_back_after_a_restart(backend, compiled):  # noqa: F811
    first = Shell(backend, compiled)
    first.store.save(1, LYRICS, "manual", write_tag=False)
    first.play(1)
    first.lay(["home"], ["queue"], ["lyrics", "artwork"])
    before = first.dock.saveLayout().toVariant()
    first.window.close()
    # The window is rebuilt in the same engine, which owns the cover provider.
    shiboken6.delete(first.window)

    second = Shell(backend, compiled)
    settle()
    assert second.pages == ["home", "queue", "lyrics"]
    assert second.dock.saveLayout().toVariant() == before
    assert second.item("queueView").isVisible() and second.item("queueView").property("active")
    assert second.lyrics.active and second.item("lyricsEditor").isVisible()
    assert not second.window.findChildren(QQuickItem, "artworkPanel")
    second.show("artwork")
    assert second.pages == ["home", "queue", "artwork"]
    second.window.close()
    assert not compiled[3]


@pytest.mark.parametrize("layout", [
    row(["nav"], ["main"], ["details"], ["queue", "queue"]),
    row(["nav"], ["main"], ["details"], ["radio"]),
    row(["nav"], ["main"], closed=["queue"]),
    row(["nav"], ["main", "queue"], ["details"], closed=["queue"]),
], ids=["twice", "unknown", "details-missing", "open-and-closed"])
def test_a_layout_that_does_not_add_up_is_refused(backend, compiled, layout):  # noqa: F811
    compiled[2].setSessionValue(WORKSPACE, json.dumps(dict(
        version=1, custom=True, collapsed=False, rail=240, details=340, layout=layout)))
    shell = Shell(backend, compiled)
    assert shell.pages == ["home"]
    shell.window.close()


# -------------------------------------------------- moved, taking turns, closed, back


def test_the_queue_keeps_its_rows_and_selection_everywhere(shell):
    view = shell.item("queueView")
    shell.lay(["home"], ["queue"])
    assert shell.panel("queue").isAncestorOf(view) and view.isVisible()
    assert view.width() == shell.panel("queue").width()
    table, = [t for t in view.findChildren(QQuickItem) if t.property("listVM") is shell.queue]
    uid = shell.queue.uidAt(1)
    table.handleClick(uid, False, False)

    shell.show("details")                                   # its panel shows another page
    assert shell.pages == ["home", "details"]
    assert not view.isVisible() and not view.property("active")
    shell.queue.appendEntries([{"id": i} for i in [4]])
    shell.show("queue")
    assert shell.pages == ["home", "queue"]
    assert view.isVisible() and view.property("active")
    assert table.property("count") == 4
    assert shell.queue.selectedUids() == [uid]

    shell.close("queue")
    assert not view.isVisible() and not view.property("active")
    shell.show("queue")
    assert view.isVisible() and shell.queue.selectedUids() == [uid]
    assert len(shell.window.findChildren(QQuickItem, "queueView")) == 1


def test_lyrics_stop_while_hidden_and_catch_up(shell):
    pane = shell.item("lyricsEditor")
    shell.show("songs")
    assert not shell.lyrics.active
    shell.lay(["home"], ["lyrics"])
    assert shell.lyrics.active and pane.isVisible()
    assert list(shell.lyrics.synced_lines) == ["One", "Two", "Three"]

    shell.show("details")
    assert not shell.lyrics.active and not pane.isVisible()
    changes = []
    shell.lyrics.lyrics_changed.connect(lambda: changes.append(1))
    shell.play(2)
    assert not changes
    shell.show("lyrics")
    assert list(shell.lyrics.synced_lines) == ["Other"]
    # And at once while it can be seen.
    shell.player.load_track(1)
    assert list(shell.lyrics.synced_lines) == ["One", "Two", "Three"]
    shell.play(3)
    assert shell.item("lyricsEmptyState").isVisible()

    shell.close("lyrics")
    assert not shell.lyrics.active
    shell.show("lyrics")
    assert shell.pages == ["lyrics"] and shell.lyrics.active


def test_lyrics_follow_the_song_until_someone_scrolls(shell):
    shell.store.save(1, "\n".join(f"[00:{i:02}.00]Line {i}" for i in range(1, 40)), "manual", write_tag=False)
    shell.store.save(3, "Only\nwords", "manual", write_tag=False)
    shell.lay(["home"], ["lyrics"])
    shell.play(1)
    scroller, sync = shell.item("lyricsScroller"), shell.item("lyricsSync")
    reader = scroller.parentItem()

    def lines():
        return [item for item in below(scroller) if item.objectName() == "lyricsLine"]

    def words():
        return [item.property("text") for item in lines()]

    def click(item):
        QTest.mouseClick(shell.window, Qt.LeftButton, Qt.NoModifier,
                         item.mapToScene(QPointF(item.width() / 2, item.height() / 2)).toPoint())
        wait(700)

    assert words()[:2] == ["Line 1", "Line 2"]
    size, = {item.property("font").pixelSize() for line in lines() for item in line.childItems()
             if item.inherits("QQuickText")}
    room = js_library.load("LyricsLayout", folder="components/playback")(
        "LyricsLayout.measure", shell.panel("lyrics").width(), reader.height(), True)
    assert size == room["size"] > 25
    assert scroller.width() == shell.panel("lyrics").width(), "the whole panel, to its edges"

    scroller.setProperty("contentY", scroller.property("contentY") + 600)
    wait(700)
    left = scroller.property("contentY")
    shell.player.seek(12)
    wait(700)
    assert lines()[11].property("isCurrent")
    assert scroller.property("contentY") == left and sync.isVisible()

    near = min(lines(), key=lambda line: abs(line.mapToItem(scroller, QPointF(0, 0)).y() - scroller.height() / 3))
    number = int(near.property("text").split()[1])
    click(near)
    assert shell.player.position == number and near.property("isCurrent")
    assert reader.property("following") and not sync.isVisible()

    scroller.setProperty("contentY", 0)
    assert not reader.property("following")
    shell.play(2)
    assert words() == ["Other"] and reader.property("following")
    shell.play(3)
    assert words() == ["Only", "words"] and scroller.isVisible()


def test_lyrics_uses_the_whole_page_even_without_words(shell):
    shell.show("lyrics")
    shell.play(3)
    pane = shell.item("lyricsEditor")
    assert pane.isVisible() and shell.item("lyricsEmptyState").isVisible()
    assert pane.width() == shell.panel("lyrics").width()
    assert not shell.item("queueView").isVisible()
    assert not shell.window.findChildren(QQuickItem, "artworkPanel")


def test_artwork_is_only_made_while_it_is_on_a_panel(shell, backend):  # noqa: F811
    from app.models.track import Track
    session = backend.get_service("db_session")
    for track, digest in ((1, "a" * 64), (2, "b" * 64)):
        session.get(Track, track).cover_hash = digest
    session.commit()
    shell.play(3)
    shell.play(1)
    shell.lay(["home"], ["details", "artwork"])
    assert not shell.window.findChildren(QQuickItem, "artworkPanel")
    shell.show("artwork")
    assert shell.item("artworkPanel").property("coverHash") == "a" * 64
    for leave in (lambda: shell.show("details"), lambda: shell.close("artwork")):
        leave()
        assert not shell.window.findChildren(QQuickItem, "artworkPanel")
        shell.play(2)
        shell.show("artwork")
        assert shell.item("artworkPanel").property("coverHash") == "b" * 64


# -------------------------------------------------------------- unsaved work


def test_a_lyric_draft_outlives_every_move_and_saves_to_its_own_track(shell):
    pane = shell.item("lyricsEditor")
    shell.show("lyrics")
    pane.beginEdit()
    draft = shell.window.findChild(QObject, "lyricsDraft")
    assert draft.rowCount() == 3
    words = next(role for role, name in draft.roleNames().items() if bytes(name) == b"words")
    assert draft.setData(draft.index(0), "Changed", words)
    edited = ["Changed", "Two", "Three"]

    shell.show("songs")                                    # another page in its place
    shell.lay(["home"], ["lyrics"])                        # a panel of its own
    assert shell.words() == edited and pane.property("editing")
    shell.show("details")                                  # which shows another page
    shell.play(2)                                          # with the queue moving on
    shell.play(3)                                          # to a track without any
    shell.show("lyrics")
    shell.close("lyrics")                                  # and closes
    shell.show("lyrics")
    assert shell.words() == edited and pane.property("editing")
    assert shell.item("draftNotice").isVisible()
    assert "Track 0" in shell.item("draftNotice").property("text")

    pane.saveDraft()
    assert not pane.property("editing")
    assert "Changed" in shell.store.get(1)
    assert shell.store.get(2) == "[00:02.00]Other"
    assert not shell.store.get(3)


def test_a_draft_for_a_deleted_track_stays_open(shell, backend):  # noqa: F811
    pane = shell.item("lyricsEditor")
    shell.show("lyrics")
    pane.beginEdit()
    shell.play(2)
    backend.get_service("track_service").delete_track(1)
    refused = []
    shell.lyrics.edit_failed.connect(refused.append)
    pane.saveDraft()
    assert len(refused) == 1 and "library" in refused[0]
    assert pane.property("editing") and shell.words() == ["One", "Two", "Three"]
    assert shell.store.get(2) == "[00:02.00]Other"


def test_a_metadata_edit_outlives_moving_its_panel(shell, backend):  # noqa: F811
    edit = backend.get_service("track_edit_view_model")
    shell.lay(["songs"], ["queue"])
    shell.content.editTrack(1)
    settle()
    edit.title = "Renamed, not saved"
    # Another track's editor is the same editor, so it asks first.
    asked = []
    shell.content.unsavedAsked.connect(lambda *args: asked.append(args))
    shell.content.editTrack(2)
    settle()
    assert asked and edit.trackId == 1
    assert shell.dock.swap(*shell.dock.property("order").toVariant())
    settle()
    assert shell.pages == ["queue", "songs"] and edited(shell.window) == ("songs", "track", 1)
    assert edit.title == "Renamed, not saved" and edit.isDirty
    assert shell.item("trackEditView").isVisible()


# ---------------------------------------------------- who the details describe


def test_the_list_used_last_owns_the_details(shell):
    seen = []
    original = shell.sidebar._on_inputs_changed
    shell.sidebar._on_inputs_changed = lambda: (seen.append(list(shell.sidebar._selected_ids)), original())
    shell.show("songs")
    library, songs = shell.item("libraryTable"), shell.window.findChild(QObject, "libraryTracks")
    library.handleClick(songs.uidAt(0), False, False)
    picked = list(shell.sidebar._selected_ids)
    assert len(picked) == 1

    shell.lay(['songs'], ["queue"], ["details"])   # opening it changes nothing
    assert shell.sidebar._selected_ids == picked
    table, = [t for t in shell.item("queueView").findChildren(QQuickItem)
              if t.property("listVM") is shell.queue]
    other = next(i for i in range(3) if [1, 2, 3][i] != picked[0])
    seen.clear()
    table.handleClick(shell.queue.uidAt(other), False, False)
    assert shell.sidebar._selected_ids == [other + 1]
    assert len(seen) == 1
    assert songs.selectedUids()                            # each keeps its own

    shell.close("queue")                                   # falls back to the page
    assert shell.sidebar._selected_ids == picked
    shell.lay(["songs"], ["queue"], ["details"])
    settle()
    shell.content.forceActiveFocus()
    QTest.keyClick(shell.window, Qt.Key_Escape)
    assert not songs.selectedUids() and not shell.queue.selectedUids()
    assert shell.sidebar._selected_ids == []


def test_the_editor_leaves_the_details_to_the_lists(shell):
    """It is over a page, which goes on being what it was."""
    shell.lay(["songs"], ["queue"], ["details"])
    table, = [t for t in shell.item("queueView").findChildren(QQuickItem)
              if t.property("listVM") is shell.queue]
    table.handleClick(shell.queue.uidAt(2), False, False)
    assert shell.sidebar._selected_ids == [3]
    shell.content.editTrack(1)
    settle()
    assert edited(shell.window) and shell.sidebar._selected_ids == [3]
    shell.content.step(-1)
    settle()
    assert not edited(shell.window) and shell.sidebar._selected_ids == [3]


def test_details_stop_while_away_and_the_shortcut_shows_them(shell):
    shell.lay(["home"], ["queue", "details"])
    assert not shell.sidebar.active
    QTest.keyClick(shell.window, Qt.Key_I, Qt.ControlModifier)
    settle()
    assert shell.sidebar.active and shell.item("infoPanel").isVisible()
    QTest.keyClick(shell.window, Qt.Key_I, Qt.ControlModifier)
    settle()
    assert shell.sidebar.active and not shell.item("queueView").isVisible()


# ------------------------------------------------------------- keys and focus


def test_playback_keys_work_from_a_panel_and_fire_once(shell):
    shell.lay(["home"], ["lyrics"], ["queue"])
    volumes = []
    shell.player.volume_changed.connect(lambda: volumes.append(shell.player.volume))
    shell.player.set_volume(0.5)
    volumes.clear()
    for target in ("queueView", "lyricsEditor"):
        shell.item(target).forceActiveFocus()
        QTest.keyClick(shell.window, Qt.Key_Down)
    assert volumes == pytest.approx([0.45, 0.4])
    # Closing the panel with the focus must not leave the keyboard nowhere.
    shell.close("lyrics")
    QTest.keyClick(shell.window, Qt.Key_Down)
    assert volumes == pytest.approx([0.45, 0.4, 0.35])


def test_typing_stops_when_another_page_takes_the_place_of_the_draft(shell):
    shell.lay(["home"], ["lyrics", "queue"])
    shell.item("lyricsEditor").beginEdit()
    settle()
    field = next(i for i in below(shell.item("lyricsTimeline"))
                 if i.inherits("QQuickTextInput") and i.property("text") == "One")
    field.forceActiveFocus()
    QTest.keyClick(shell.window, Qt.Key_X)
    typed = shell.words()[0]
    assert len(typed) == 4
    shell.show("queue")
    QTest.keyClick(shell.window, Qt.Key_Y)
    assert not field.hasActiveFocus()
    assert shell.words() == [typed, "Two", "Three"]


def test_a_narrow_editor_shows_where_a_line_begins(shell):
    shell.store.save(1, "[00:01.00]" + "A long line of words " * 8 + "\n[00:06.00]Two",
                     "manual", write_tag=False)
    shell.lay(["home"], ["lyrics"])
    shell.item("lyricsEditor").beginEdit()
    settle()
    field = next(i for i in below(shell.item("lyricsTimeline"))
                 if i.inherits("QQuickTextInput") and str(i.property("text")).startswith("A long"))
    assert field.property("contentWidth") > field.width()
    assert field.property("cursorPosition") == 0


def test_home_rests_while_another_page_has_its_place(shell):
    home = shell.item("homeView")
    assert home.property("active")
    shell.show("songs")
    assert shell.pages == ["songs"] and not home.property("active")
    shell.show("home")
    assert home.property("active") and home.isVisible()


def test_wheel_visits_visible_peers(shell):
    shell.window.go(0)
    shell.lay(["lyrics"], ["queue"])
    rail = shell.item("navRail")
    stepper, = [i for i in rail.findChildren(QQuickItem) if "WheelSteps" in i.metaObject().className()]
    # Queue comes before Lyrics in the rail.
    stepper.stepped.emit(-1)
    settle()
    assert shell.window.property("viewIndex") == 1
    stepper.stepped.emit(1)
    settle()
    assert shell.window.property("viewIndex") == 0


def test_a_hidden_retime_does_not_take_the_space_bar(shell):
    shell.lay(["home"], ["lyrics", "queue"])
    shell.lyrics.beginRetime()
    assert shell.lyrics.is_retiming and shell.content.property("retiming")
    shell.show("queue")
    assert shell.lyrics.is_retiming and not shell.content.property("retiming")
    shell.show("lyrics")
    assert shell.content.property("retiming")
    shell.content.forceActiveFocus()
    QTest.keyClick(shell.window, Qt.Key_Escape)
    assert not shell.lyrics.is_retiming


# ----------------------------------------------------------------- piling up


def test_repeated_use_multiplies_nothing(shell):
    def counts():
        # Rows a list has let go of stay subscribed until QML collects them,
        # with or without panels. Collecting first leaves what is really held.
        shell.engine.collectGarbage()
        settle()
        signals = {
            shell.player: ("current_track_changed()", "position_changed()", "volume_changed()"),
            shell.lyrics: ("lyrics_changed()", "current_line_changed()"),
            shell.queue: ("modelReset()", "rowsInserted(QModelIndex,int,int)"),
        }
        found = {name: source.receivers(SIGNAL(name))
                 for source, names in signals.items() for name in names}
        found["objects"] = len(shell.window.findChildren(QObject))
        found["queues"] = len(shell.window.findChildren(QQuickItem, "queueView"))
        found["lyrics"] = len(shell.window.findChildren(QQuickItem, "lyricsEditor"))
        return found

    def cycle():
        shell.lay(["home"], ["queue"], ["lyrics"], ["artwork"])
        shell.lay(["home"], ["queue", "lyrics", "artwork"])
        for name in MUSIC_PANELS:
            shell.show(name)
            assert shell.pages == ["home", name]
        shell.play(2)
        shell.close("artwork")
        shell.play(1)

    cycle()
    cycle()
    before = counts()
    for _ in range(8):
        cycle()
    assert counts() == before
    assert before["queues"] == before["lyrics"] == 1

    shell.lay(["home"], ["queue"], ["lyrics"], ["artwork"])
    loads = []
    shell.player.current_track_changed.connect(lambda: loads.append(shell.player.current_track_id))
    shell.item("queueView").forceActiveFocus()
    QTest.keyClick(shell.window, Qt.Key_Right, Qt.ControlModifier)
    assert loads == [2]
