"""Queue, Lyrics and Artwork as dock panels, in a compiled bundle.

Each panel borrows the one view there is or builds a stateless one, so what
matters is what survives being moved, tabbed behind something, closed and
reopened, and what does not pile up when that is done over and over.
"""
import json

from PySide6.QtCore import SIGNAL, QCoreApplication, QEvent, QObject, Qt
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
import pytest
import shiboken6

from app.gui.quilt import runtime_root
from nocturne_shell import wait
from test_gui_bundle import rcc  # noqa: F401
from test_quilt_shell import MUSIC_PANELS, WORKSPACE, click_action, compiled, load_workspace  # noqa: F401
from test_tile_size import backend  # noqa: F401

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/build-quilt")

LYRICS = "[00:01.00]One\n[00:06.00]Two\n[00:12.00]Three"


def row(*groups, closed=()):
    """A layout: one row of tab groups, the first of each in front, Main widest."""
    shares = [6 if "main" in tabs else 1 for tabs in groups]
    return dict(version=1, windows=[], closed=list(closed), main={"row": [
        dict(tabs=list(tabs), current=tabs[0], size=share / sum(shares))
        for tabs, share in zip(groups, shares)]})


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

    def panel(self, name):
        return next(p for p in self.window.findChildren(QQuickItem)
                    if p.property("panelId") == name)

    def lay(self, *groups):
        """Show exactly these tab groups, and go back to using the window."""
        shown = {name for tabs in groups for name in tabs}
        closed = [n for n in ("nav", "details", *MUSIC_PANELS) if n not in shown]
        if not self.dock.property("editing"):
            self.dock.customize()
        assert self.dock.restoreLayout(json.dumps(row(*groups, closed=closed)))
        self.dock.done()
        settle()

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
    opened.queue.append_track_ids([1, 2, 3])
    opened.play(1)
    yield opened
    opened.window.close()
    assert not opened.warnings


# ------------------------------------------------------------ opening them


def test_the_familiar_row_has_none_of_them(shell):
    assert shell.dock.property("panelCount") == 2
    assert not any(shell.panel(name).property("isOpen") for name in MUSIC_PANELS)
    assert not shell.window.findChildren(QQuickItem, "artworkPanel")


@pytest.mark.parametrize("name", MUSIC_PANELS)
def test_a_panel_is_added_from_the_title_bar(shell, name):
    click_action(shell.window, "Customize Layout")
    click_action(shell.window, "Add Panel")
    settle()
    menu = shell.window.findChild(QObject, "addPanelMenu")
    assert menu.property("opened")
    entry, = [item for item in menu.findChildren(QQuickItem)
              if item.property("text") == name.capitalize() and item.property("iconName")]
    QTest.mouseClick(shell.window, Qt.LeftButton, Qt.NoModifier,
                     entry.mapToScene(entry.boundingRect().center()).toPoint())
    settle()
    assert shell.panel(name).isVisible()
    click_action(shell.window, "Done")
    assert shell.panel(name).isVisible()
    wait(400)
    assert json.loads(shell.settings.sessionValue(WORKSPACE, ""))["custom"]
    # Reset is the way back to the familiar row.
    click_action(shell.window, "Customize Layout")
    click_action(shell.window, "Reset Layout")
    click_action(shell.window, "Done")
    settle()
    assert not shell.panel(name).property("isOpen")


def test_a_session_from_before_the_panels_still_loads(backend, compiled):  # noqa: F811
    settings = compiled[2]
    old = row(["main", "details"], ["nav"])
    settings.setSessionValue(WORKSPACE, json.dumps(dict(
        version=1, custom=True, collapsed=False, rail=240, details=340, layout=old)))
    window, dock = load_workspace(compiled)
    assert dock.property("custom") and dock.property("panelCount") == 3
    assert dock.saveLayout().toVariant()["closed"] == MUSIC_PANELS
    window.close()


def test_panels_come_back_after_a_restart(backend, compiled):  # noqa: F811
    first = Shell(backend, compiled)
    first.store.save(1, LYRICS, "manual", write_tag=False)
    first.play(1)
    first.lay(["nav"], ["main"], ["queue"], ["lyrics", "artwork"])
    before = first.dock.saveLayout().toVariant()
    first.window.close()
    # The window is rebuilt in the same engine, which owns the cover provider.
    shiboken6.delete(first.window)

    second = Shell(backend, compiled)
    settle()
    after = second.dock.saveLayout().toVariant()
    assert json.loads(json.dumps(after["main"]["row"][3]))["tabs"] == ["lyrics", "artwork"]
    assert after["closed"] == before["closed"]
    assert second.item("queueView").parentItem() is second.panel("queue")
    assert second.item("queueView").isVisible() and second.item("queueView").property("active")
    assert second.lyrics.active and second.item("lyricsEditor").isVisible()
    assert not second.window.findChildren(QQuickItem, "artworkPanel")
    second.window.close()
    assert not compiled[3]


@pytest.mark.parametrize("layout", [
    row(["nav"], ["main"], ["details"], ["queue", "queue"]),
    row(["nav"], ["main"], ["details"], ["radio"]),
    row(["nav"], ["main"], closed=["queue"]),
    row(["nav"], ["main", "queue"], ["details"], closed=["queue"]),
], ids=["twice", "unknown", "details-missing", "open-and-closed"])
def test_a_layout_that_does_not_add_up_is_refused(compiled, layout):  # noqa: F811
    compiled[2].setSessionValue(WORKSPACE, json.dumps(dict(
        version=1, custom=True, collapsed=False, rail=240, details=340, layout=layout)))
    window, dock = load_workspace(compiled)
    assert not dock.property("custom")
    assert dock.saveLayout().toVariant()["closed"] == ["details", *MUSIC_PANELS]
    window.close()


# -------------------------------------------------- docked, tabbed, hidden, back


def test_the_queue_keeps_its_rows_and_selection_everywhere(shell):
    view = shell.item("queueView")
    page = view.parentItem()
    shell.lay(["nav"], ["main"], ["queue"])
    assert view.parentItem() is shell.panel("queue") and view.isVisible()
    assert view.width() == shell.panel("queue").width()
    table, = [t for t in view.findChildren(QQuickItem) if t.property("listVM") is shell.queue]
    uid = shell.queue.uidAt(1)
    table.handleClick(uid, False, False)

    shell.lay(["nav"], ["main"], ["details", "queue"])
    assert not view.isVisible() and not view.property("active")
    shell.queue.append_track_ids([4])
    shell.dock.openPanel("queue")
    settle()
    assert view.isVisible() and view.property("active")
    assert table.property("count") == 4
    assert shell.queue.selectedUids() == [uid]

    shell.dock.closePanel("queue")
    settle()
    assert view.parentItem() is page and not view.isVisible()
    shell.window.go(1)
    settle()
    assert view.isVisible() and shell.queue.selectedUids() == [uid]


def test_choosing_queue_raises_the_panel_and_history_is_not_a_trap(shell):
    shell.window.go(1)
    shell.window.go(0)
    shell.lay(["nav"], ["main"], ["details", "queue"])
    QTest.keyClick(shell.window, Qt.Key_2, Qt.ControlModifier)
    settle()
    assert shell.item("queueView").isVisible()
    assert shell.window.property("viewIndex") == 0

    shell.window.go(1)
    settle()
    assert shell.item("queueElsewhere").isVisible()
    assert shell.item("queueView").parentItem() is shell.panel("queue")
    shell.dock.closePanel("queue")
    settle()
    assert not shell.item("queueElsewhere").isVisible()
    assert shell.item("queueView").isVisible()


def test_lyrics_stop_while_hidden_and_catch_up(shell):
    pane = shell.item("lyricsEditor")
    shell.window.go(4)
    settle()
    assert not shell.lyrics.active
    shell.lay(["nav"], ["main"], ["lyrics"])
    assert shell.lyrics.active and pane.isVisible()
    assert list(shell.lyrics.synced_lines) == ["One", "Two", "Three"]

    shell.lay(["nav"], ["main"], ["details", "lyrics"])
    assert not shell.lyrics.active and not pane.isVisible()
    changes = []
    shell.lyrics.lyrics_changed.connect(lambda: changes.append(1))
    shell.play(2)
    assert not changes
    shell.dock.openPanel("lyrics")
    settle()
    assert list(shell.lyrics.synced_lines) == ["Other"]
    # And at once while it can be seen.
    shell.player.load_track(1)
    assert list(shell.lyrics.synced_lines) == ["One", "Two", "Three"]
    shell.play(3)
    assert shell.item("lyricsEmptyState").isVisible()

    shell.dock.closePanel("lyrics")
    settle()
    assert not shell.lyrics.active
    shell.window.go(0)
    settle()
    assert shell.lyrics.active and pane.parentItem() is not shell.panel("lyrics")


def test_now_playing_shows_the_queue_while_the_words_are_elsewhere(shell):
    shell.window.go(0)
    settle()
    assert shell.item("rightSide").isAncestorOf(shell.item("lyricsEditor"))
    shell.lay(["nav"], ["main"], ["lyrics"])
    assert not shell.item("rightSide").isAncestorOf(shell.item("lyricsEditor"))
    up_next, = [t for t in shell.item("rightSide").findChildren(QQuickItem)
                if t.property("text") == "UP NEXT"]
    assert up_next.isVisible()


def test_artwork_holds_its_cover_while_hidden_and_goes_when_closed(shell, backend):  # noqa: F811
    from app.models.track import Track
    session = backend.get_service("db_session")
    for track, digest in ((1, "a" * 64), (2, "b" * 64)):
        session.get(Track, track).cover_hash = digest
    session.commit()
    shell.play(3)
    shell.play(1)
    shell.lay(["nav"], ["main"], ["details", "artwork"])
    assert not shell.window.findChildren(QQuickItem, "artworkPanel")   # never seen yet
    shell.dock.openPanel("artwork")
    settle()
    art = shell.item("artworkPanel")
    assert art.property("coverHash") == "a" * 64
    shell.dock.openPanel("details")
    shell.play(2)
    assert art.property("coverHash") == "a" * 64
    shell.dock.openPanel("artwork")
    settle()
    assert art.property("coverHash") == "b" * 64
    shell.dock.closePanel("artwork")
    settle()
    assert not shell.window.findChildren(QQuickItem, "artworkPanel")
    shell.dock.openPanel("artwork")
    settle()
    assert shell.item("artworkPanel").property("coverHash") == "b" * 64


# -------------------------------------------------------------- unsaved work


def test_a_lyric_draft_outlives_every_move_and_saves_to_its_own_track(shell):
    pane = shell.item("lyricsEditor")
    shell.window.go(0)
    pane.beginEdit()
    draft = shell.window.findChild(QObject, "lyricsDraft")
    assert draft.rowCount() == 3
    words = next(role for role, name in draft.roleNames().items() if bytes(name) == b"words")
    assert draft.setData(draft.index(0), "Changed", words)
    edited = ["Changed", "Two", "Three"]

    shell.window.go(4)                                     # another page
    shell.lay(["nav"], ["main"], ["lyrics"])               # its own panel
    assert shell.words() == edited and pane.property("editing")
    shell.lay(["nav"], ["lyrics", "main"])                 # tabbed, in front
    shell.lay(["nav"], ["main", "lyrics"])                 # tabbed, behind
    shell.play(2)                                          # with the queue moving on
    shell.play(3)                                          # to a track without any
    shell.dock.closePanel("lyrics")
    settle()
    shell.dock.openPanel("lyrics")
    settle()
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
    shell.window.go(0)
    pane.beginEdit()
    shell.play(2)
    backend.get_service("track_service").delete_track(1)
    refused = []
    shell.lyrics.edit_failed.connect(refused.append)
    pane.saveDraft()
    assert len(refused) == 1 and "library" in refused[0]
    assert pane.property("editing") and shell.words() == ["One", "Two", "Three"]
    assert shell.store.get(2) == "[00:02.00]Other"


def test_a_metadata_edit_outlives_moving_and_hiding_main(shell, backend):  # noqa: F811
    edit = backend.get_service("track_edit_view_model")
    shell.content.editTrack(1)
    settle()
    edit.title = "Renamed, not saved"
    shell.lay(["main", "queue"], ["nav"])
    shell.dock.openPanel("queue")
    settle()
    assert not shell.content.isVisible()
    # Another track's editor is the same editor, so it asks first.
    asked = []
    shell.content.replaceRequested.connect(lambda *args: asked.append(args))
    shell.content.editTrack(2)
    settle()
    assert asked and edit.trackId == 1
    shell.lay(["nav"], ["queue"], ["main"])
    assert edit.title == "Renamed, not saved" and edit.isDirty
    assert shell.window.property("viewIndex") == 7


# ---------------------------------------------------- who the details describe


def test_the_list_used_last_owns_the_details(shell):
    seen = []
    original = shell.sidebar._on_inputs_changed
    shell.sidebar._on_inputs_changed = lambda: (seen.append(list(shell.sidebar._selected_ids)), original())
    shell.window.go(4)
    settle()
    library, songs = shell.item("libraryTable"), shell.window.findChild(QObject, "libraryTracks")
    library.handleClick(songs.uidAt(0), False, False)
    picked = list(shell.sidebar._selected_ids)
    assert len(picked) == 1

    shell.lay(["nav"], ["main"], ["queue"], ["details"])   # opening it changes nothing
    assert shell.sidebar._selected_ids == picked
    table, = [t for t in shell.item("queueView").findChildren(QQuickItem)
              if t.property("listVM") is shell.queue]
    other = next(i for i in range(3) if [1, 2, 3][i] != picked[0])
    seen.clear()
    table.handleClick(shell.queue.uidAt(other), False, False)
    assert shell.sidebar._selected_ids == [other + 1]
    assert len(seen) == 1
    assert songs.selectedUids()                            # each keeps its own

    shell.dock.closePanel("queue")                         # falls back to the page
    settle()
    assert shell.sidebar._selected_ids == picked
    shell.dock.openPanel("queue")
    settle()
    shell.content.forceActiveFocus()
    QTest.keyClick(shell.window, Qt.Key_Escape)
    assert not songs.selectedUids() and not shell.queue.selectedUids()
    assert shell.sidebar._selected_ids == []


def test_the_track_editor_gets_the_details_back(shell):
    shell.content.editTrack(1)
    shell.lay(["nav"], ["main"], ["queue"], ["details"])
    assert shell.sidebar._selected_ids == [1]
    table, = [t for t in shell.item("queueView").findChildren(QQuickItem)
              if t.property("listVM") is shell.queue]
    table.handleClick(shell.queue.uidAt(2), False, False)
    assert shell.sidebar._selected_ids == [3]
    shell.dock.closePanel("queue")
    settle()
    assert shell.sidebar._selected_ids == [1]


def test_details_stop_behind_a_tab_and_the_shortcut_raises_them(shell):
    shell.lay(["nav"], ["main"], ["queue", "details"])
    assert not shell.sidebar.active
    QTest.keyClick(shell.window, Qt.Key_I, Qt.ControlModifier)
    settle()
    assert shell.sidebar.active and shell.item("infoPanel").isVisible()
    QTest.keyClick(shell.window, Qt.Key_I, Qt.ControlModifier)
    settle()
    assert not shell.sidebar.active and shell.item("queueView").isVisible()


# ------------------------------------------------------------- keys and focus


def test_playback_keys_work_from_a_panel_and_fire_once(shell):
    shell.lay(["nav"], ["main"], ["lyrics"], ["queue"])
    volumes = []
    shell.player.volume_changed.connect(lambda: volumes.append(shell.player.volume))
    shell.player.set_volume(0.5)
    volumes.clear()
    for target in ("queueView", "lyricsEditor"):
        shell.item(target).forceActiveFocus()
        QTest.keyClick(shell.window, Qt.Key_Down)
    assert volumes == pytest.approx([0.45, 0.4])
    # Closing the panel with the focus must not leave the keyboard nowhere.
    shell.dock.closePanel("lyrics")
    settle()
    QTest.keyClick(shell.window, Qt.Key_Down)
    assert volumes == pytest.approx([0.45, 0.4, 0.35])


def test_typing_stops_when_the_draft_goes_behind_a_tab(shell):
    shell.lay(["nav"], ["main"], ["lyrics", "queue"])
    shell.item("lyricsEditor").beginEdit()
    settle()
    field = next(i for i in below(shell.item("lyricsTimeline"))
                 if i.inherits("QQuickTextInput") and i.property("text") == "One")
    field.forceActiveFocus()
    QTest.keyClick(shell.window, Qt.Key_X)
    typed = shell.words()[0]
    assert len(typed) == 4
    shell.dock.openPanel("queue")
    settle()
    QTest.keyClick(shell.window, Qt.Key_Y)
    assert not field.hasActiveFocus()
    assert shell.words() == [typed, "Two", "Three"]


def test_a_narrow_editor_shows_where_a_line_begins(shell):
    shell.store.save(1, "[00:01.00]" + "A long line of words " * 8 + "\n[00:06.00]Two",
                     "manual", write_tag=False)
    shell.lay(["nav"], ["main"], ["lyrics"])
    shell.item("lyricsEditor").beginEdit()
    settle()
    field = next(i for i in below(shell.item("lyricsTimeline"))
                 if i.inherits("QQuickTextInput") and str(i.property("text")).startswith("A long"))
    assert field.property("contentWidth") > field.width()
    assert field.property("cursorPosition") == 0


def test_home_rests_while_main_is_behind_a_tab(shell):
    shell.window.go(13)
    settle()
    home = shell.item("homeView")
    assert home.property("active")
    shell.lay(["nav"], ["queue", "main"])
    assert not home.property("active")
    shell.dock.openPanel("main")
    settle()
    assert home.property("active") and home.isVisible()


def test_the_wheel_passes_the_docked_queue_by(shell):
    shell.window.go(0)
    shell.lay(["nav"], ["main"], ["queue"])
    rail = shell.item("navRail")
    stepper, = [i for i in rail.findChildren(QQuickItem) if "WheelSteps" in i.metaObject().className()]
    stepper.stepped.emit(1)
    settle()
    assert shell.window.property("viewIndex") == 2
    stepper.stepped.emit(-1)
    settle()
    assert shell.window.property("viewIndex") == 0


def test_a_hidden_retime_does_not_take_the_space_bar(shell):
    shell.lay(["nav"], ["main"], ["lyrics", "queue"])
    shell.lyrics.beginRetime()
    assert shell.lyrics.is_retiming and shell.content.property("retiming")
    shell.dock.openPanel("queue")
    settle()
    assert shell.lyrics.is_retiming and not shell.content.property("retiming")
    shell.dock.openPanel("lyrics")
    settle()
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
        shell.lay(["nav"], ["main"], ["queue"], ["lyrics"], ["artwork"])
        shell.lay(["nav"], ["main"], ["queue", "lyrics", "artwork"])
        for name in MUSIC_PANELS:
            shell.dock.openPanel(name)
            settle()
        shell.play(2)
        for name in MUSIC_PANELS:
            shell.dock.closePanel(name)
        shell.play(1)

    cycle()
    cycle()
    before = counts()
    for _ in range(8):
        cycle()
    assert counts() == before
    assert before["queues"] == before["lyrics"] == 1

    shell.lay(["nav"], ["main"], ["queue"], ["lyrics"], ["artwork"])
    loads = []
    shell.player.current_track_changed.connect(lambda: loads.append(shell.player.current_track_id))
    shell.item("queueView").forceActiveFocus()
    QTest.keyClick(shell.window, Qt.Key_Right, Qt.ControlModifier)
    assert loads == [2]
