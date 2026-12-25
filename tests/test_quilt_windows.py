"""Panels in windows of their own: leaving, what the window is, closing it and coming back.

Which window a page opens in, and moving between windows, is in test_windows.py.
"""
import json
import sys

import pytest
import shiboken6
from PySide6.QtCore import QObject, QPointF, Qt
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest

from app.gui.quilt import runtime_root
from app.models.track import Album
from nocturne_shell import active, wait
from test_lyrics_menu_qml import asked
from test_narrow_pages import PAGES, library, show, source  # noqa: F401
from test_panels import Panels, answer, guard, js
from test_quilt_music_panels import LYRICS, below, settle
from test_quilt_shell import WORKSPACE, compiled  # noqa: F401
from test_tile_size import backend  # noqa: F401

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")


class Windows(Panels):
    def __init__(self, backend, compiled):  # noqa: F811
        super().__init__(backend, compiled)
        self.backend, self.told = backend, []
        self.content.navigationFailed.connect(self.told.append)

    def detach(self, page):
        """Gives the panel a page is on a window of its own, and returns the window."""
        assert self.dock.detach(self.dock.panelOf(page))
        settle()
        win = self.panel(page).window()
        assert win != self.window and win.isVisible()
        return win

    @property
    def apart(self):
        """The other windows there are, in the order they were made."""
        return [js(one) for one in js(self.dock.property("manager").property("windows"))]

    def inside(self, win):
        """The pages in a window, in order."""
        shows = self.state("shows")["shows"]
        return [shows[one] for one in self.panels_in(win)]

    def panels_in(self, win):
        def ids(node):
            return node.get("tabs") or [one for child in node.get("row") or node["column"] for one in ids(child)]

        saved = self.dock.snapshot().toVariant()["layout"]["windows"]
        return ids(next(one for one in saved if one["id"] == win.property("windowId"))["layout"])

    def find(self, win, name):
        found = [i for i in below(win.contentItem()) if i.objectName() == name and i.isVisible()]
        assert len(found) == 1, (name, len(found))
        return found[0]

    def press(self, win, name, button=Qt.LeftButton, x=.5, y=.5):
        item = self.find(win, name) if isinstance(name, str) else name
        QTest.mouseClick(win, button, Qt.NoModifier, self.at(item, x, y))
        settle()

    def menu(self, win):
        """What an open menu of a window says, and whether each row can be chosen."""
        return {i.property("text"): i for i in below(win.contentItem())
                if i.isVisible() and i.inherits("QQuickMenuItem")}

    def everywhere(self):
        """No panel is empty and no page is in two places, over all windows."""
        shows = self.state("shows")["shows"]
        ids = self.ids + [one for win in self.apart for one in self.panels_in(win)]
        assert self.ids and 1 <= len(ids) <= 10 and sorted(shows) == sorted(ids), (shows, ids)
        assert all(shows.values()) and len(set(shows.values())) == len(ids), shows
        for one in ids:
            body = self.dock.panel(one).property("body")
            assert body.isVisible() and body.childItems(), (one, shows[one])


def opened(backend, compiled):  # noqa: F811
    made = Windows(backend, compiled)
    made.queue.appendEntries([{"id": i} for i in [1, 2, 3]])
    made.play(1)
    return made


@pytest.fixture
def live(backend, compiled):  # noqa: F811
    made = opened(backend, compiled)
    yield made
    if shiboken6.isValid(made.window):
        made.window.setProperty("quitApproved", True)
        made.window.close()
        settle()
    assert not made.warnings


# ------------------------------------------------------------------------- leaving


@pytest.mark.parametrize("page", PAGES)
def test_every_page_can_leave_and_return(live, library, source, page):  # noqa: F811
    panel = show(live, page, 420, source)
    body = panel.property("body")
    shown = [item for item in body.childItems() if item.isVisible()]
    assert shown
    win = live.detach(panel.property("page"))
    assert panel.window() == win and all(i.window() == win and i.isVisible() for i in shown)
    wait(120)
    live.everywhere()
    live.dock.undo()
    settle()
    assert panel.window() == live.window and all(i.window() == live.window and i.isVisible() for i in shown)
    assert not live.apart


def test_the_button_in_the_heading(live):
    live.lay("songs", "queue")
    undos = live.undos
    QTest.mouseMove(live.window, live.at(live.seen("heading-queue")))
    wait(50)
    live.click("detach-queue")
    win = live.panel("queue").window()
    assert win in live.apart and live.tree == "songs"
    # It is alone there, so there is nothing to leave. In a window with another there is.
    assert not any(i.objectName() == "detach-queue" and i.isVisible() for i in below(win.contentItem()))
    assert live.undos == undos + 1


def test_what_was_going_on_goes_on(live):
    """Where a list was, what is selected, and words that are not saved yet."""
    live.store.save(1, LYRICS, "manual", write_tag=False)
    live.lay("queue", "lyrics")
    pane = live.item("lyricsEditor")
    pane.open("words")
    settle()
    live.type("Hm")
    words = live.words()
    assert "hm" in words[0].lower()
    win = live.detach("lyrics")
    assert pane.window() == win and pane.property("editing") and live.words() == words
    assert active(win)
    QTest.keyClick(win, Qt.Key_Z)                       # it takes a click to type again
    assert live.words() == words
    # A draft outlives its panel, so there is nothing to ask.
    win.close()
    settle()
    assert not live.apart and not asked(live) and not guard(live) and live.words() == words
    live.back()
    assert live.panel("lyrics").window() == live.apart[0] and live.words() == words


def test_an_open_menu_does_not_come_along(live):
    live.lay("songs", "queue")
    live.click("heading-queue", Qt.NoModifier, Qt.RightButton)
    live.click(live.row("Open in new window"))
    win = live.panel("queue").window()
    assert win in live.apart
    assert not [i for w in (win, live.window) for i in below(w.contentItem())
                if i.isVisible() and i.inherits("QQuickMenuItem")]


def test_the_only_panel_leaves_its_last_page_behind(live):
    live.lay("songs")
    live.click("nav_Queue")
    assert live.tree == "queue"
    win = live.detach("queue")
    assert live.tree == "songs" and live.inside(win) == ["queue"]
    live.everywhere()
    live.dock.undo()
    settle()
    assert live.tree == "queue" and not live.apart
    # With nowhere it has been, Home. And with Home gone, whatever comes first.
    live.lay("albums")
    live.detach("albums")
    assert live.tree == "home"
    live.detach("home")
    assert len(live.apart) == 2 and live.tree not in ("albums", "home")
    live.everywhere()


def test_the_page_left_behind_can_have_gone(live):
    live.lay("songs")
    live.content.openAlbum(1)
    settle()
    live.click("nav_Queue")
    session = live.backend.get_service("db_session")
    session.delete(session.get(Album, 1))
    session.commit()
    live.backend.get_service("event_bus").emit("album.deleted", 1)
    settle()
    live.detach("queue")
    assert live.tree == "songs"


def test_ten_panels_are_the_most_over_all_windows(live):
    live.window.resize(1900, 900)
    live.lay("songs", "queue", "lyrics", "artwork", "details", "albums", "artists")
    for page in ("queue", "lyrics", "artwork", "details", "albums", "artists"):
        live.detach(page)
    assert live.tree == "songs"
    for view in (13, 3, 21):                            # Home, Playlists, Statistics
        assert live.dock.add({"view": view})
        settle()
    live.everywhere()
    assert not live.dock.roomToAdd()
    # Two of the main window's leave, and then there is none for the place of the last.
    for page in ("home", "playlists", "statistics"):
        live.detach(page)
    assert live.tree == "songs" and len(live.apart) == 9
    before = live.saved()["layout"]
    assert not live.dock.detach(live.dock.panelOf("songs"))
    settle()
    assert live.saved()["layout"] == before and len(live.told) == 1 and live.tree == "songs"


# ---------------------------------------------------------------------- the window


def test_the_window_has_no_sidebar_search_or_player(live):
    live.lay("songs", "queue")
    win = live.detach("queue")
    names = {i.objectName() for i in below(win.contentItem()) if i.isVisible()}
    assert names >= {"appLogo", "navigationBackButton", "navigationForwardButton", "windowControls", "heading-queue"}
    assert not names & {"navRail", "globalSearchField", "playerBar", "workspacesButton", "navigationSurface"}
    # native_window.py has taken the flag off again on Windows.
    assert bool(win.flags() & Qt.FramelessWindowHint) == (sys.platform != "win32")
    assert win.color().alpha() == 0
    assert win.title() == "Queue — Kroma Player"
    assert win.width() >= 480 and win.height() >= 520
    assert win.transientParent() is None, "it is in the taskbar, and stays when the main one is minimized"
    # Drawn like the main one, artwork and all.
    assert win.grabWindow().size().width() > 0
    assert live.panel("queue").property("background").alpha() == 0


def test_the_size_is_the_panels(live):
    live.window.resize(1900, 1000)
    live.lay("songs", "queue")
    win = live.detach("songs")
    assert win.width() <= 960 and win.height() <= 760
    live.lay("songs", "queue", "lyrics", "artwork")
    wide = live.rect("queue")[2]
    win = live.detach("queue")
    assert win.width() == pytest.approx(max(480, wide), abs=2)


@pytest.mark.parametrize("flagged", [True, False])
def test_the_corners_are_rounded_until_maximized(live, flagged):
    """Also without FramelessWindowHint, which native_window.py takes off on Windows."""
    def corners(win):
        shot = win.grabWindow()
        right, bottom = shot.width() - 1, shot.height() - 1
        assert shot.pixelColor(right // 2, bottom // 2).alpha() == 255
        return [shot.pixelColor(x, y).alpha() for x in (0, right) for y in (0, bottom)]

    live.lay("songs", "queue")
    for win in (live.window, live.detach("queue")):
        if not flagged:
            win.setFlags(win.flags() & ~Qt.FramelessWindowHint)
            settle()
        assert corners(win) == [0] * 4
        win.showMaximized()
        settle()
        assert corners(win) == [255] * 4
        win.showNormal()
        settle()
        assert corners(win) == [0] * 4


def test_the_window_buttons(live):
    live.lay("songs", "queue")
    win = live.detach("queue")
    small, large, close = live.find(win, "windowControls").childItems()[:3]
    live.press(win, large)
    assert win.visibility() == win.Visibility.Maximized
    large.forceActiveFocus()
    QTest.keyClick(win, Qt.Key_Space)
    settle()
    assert win.visibility() == win.Visibility.Windowed
    live.press(win, small)
    assert win.visibility() == win.Visibility.Minimized
    win.showNormal()
    live.press(win, close)
    assert not live.apart and live.tree == "songs"


def test_pressing_its_background_deselects(live):
    live.lay("songs", "artwork")
    table = live.item("libraryTable")
    chosen = table.property("listVM").selectedUids
    win = live.detach("artwork")
    QTest.mouseClick(live.window, Qt.LeftButton, Qt.NoModifier, live.at(table, .3, .3))
    settle()
    assert len(chosen()) == 1
    QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, QPointF(win.width() / 2, 12).toPoint())
    settle()
    assert len(chosen()) == 1, "the title bar is not the background"
    QTest.mouseClick(win, Qt.LeftButton, Qt.NoModifier, live.at(live.panel("artwork"), .02, .98))
    settle()
    assert not chosen()


# --------------------------------------------------------------------- closing it


def together(live, *pages):
    """These pages in one other window, side by side, with Songs in the main one."""
    live.lay("songs", *pages)
    win = live.detach(pages[0])
    for page in pages[1:]:
        assert live.dock.moveTo([live.dock.panelOf(page)], win.property("windowId"))
        settle()
    assert live.tree == "songs" and live.inside(win) == list(pages)
    return win


def test_closing_a_window_is_one_step(live):
    win = together(live, "queue", "details")
    live.content.openAlbum(1)
    settle()
    size = win.width(), win.height()
    ids = [live.dock.panelOf(page) for page in ("queue", "details")]
    undos = live.undos
    win.close()
    settle()
    assert not live.apart and not shiboken6.isValid(win) and live.tree == "album"
    assert live.undos == undos + 1
    live.back()
    again, = live.apart
    assert live.inside(again) == ["queue", "details"] and (again.width(), again.height()) == size
    assert [live.dock.panelOf(page) for page in ("queue", "details")] == ids
    assert live.tree == "album", "nothing in the main window has moved"
    live.everywhere()
    assert active(live.window)
    live.forward()
    assert not live.apart and live.tree == "album"
    live.back()
    assert live.inside(live.apart[0]) == ["queue", "details"]
    # And as something to undo.
    live.apart[0].close()
    settle()
    live.dock.undo()
    settle()
    assert live.inside(live.apart[0]) == ["queue", "details"]


def test_a_window_opens_again_after_something_else_moved(live):
    win = together(live, "queue", "details")
    win.close()
    settle()
    live.dock.add({"view": 13})
    settle()
    live.back()                                         # out of the new panel's own way: it has none
    again, = live.apart
    assert live.inside(again) == ["queue", "details"] and live.tree == ["songs", "home"]


def test_unsaved_edits_are_one_question(live):
    live.lay("songs", "queue", "home")
    live.click("heading-songs")
    live.content.editTrack(1)
    settle()
    live.vm("editVM").title = "Half typed"
    win = live.detach("songs")
    assert live.dock.moveTo([live.dock.panelOf("queue")], win.property("windowId"))
    settle()
    win.close()
    settle()
    assert live.apart == [win] and guard(live)
    answer(live, False)
    assert live.apart == [win] and live.vm("editVM").title == "Half typed"
    win.close()
    settle()
    answer(live, True)
    assert not live.apart and not live.vm("editVM").isDirty


def test_a_window_goes_with_its_last_panel(live):
    win = together(live, "queue", "lyrics")
    live.dock.dismiss(live.dock.panelOf("queue"), False)
    settle()
    assert live.inside(win) == ["lyrics"]
    live.dock.dismiss(live.dock.panelOf("lyrics"), False)
    settle()
    assert not live.apart and live.tree == "songs"
    # The main window's Back opens it with the one it closed with, and then its own the other.
    live.back()
    assert live.inside(live.apart[0]) == ["lyrics"]


def test_a_record_deleted_while_its_window_is_closed(live):
    live.lay("songs", "home")
    live.content.openAlbum(1)
    settle()
    win = live.detach("album")
    win.close()
    settle()
    session = live.backend.get_service("db_session")
    session.delete(session.get(Album, 1))
    session.commit()
    live.backend.get_service("event_bus").emit("album.deleted", 1)
    settle()
    live.back()
    live.everywhere()
    assert "album" not in live.state("shows")["shows"].values()


# ------------------------------------------------------------------------ undoing


def test_undo_leaves_other_windows_alone(live):
    live.lay("songs", "queue", "home")
    win = live.detach("queue")
    win.setPosition(140, 90)
    win.resize(500, 520)
    wait(50)
    live.dock.dismiss(live.dock.panelOf("home"), False)
    settle()
    live.dock.undo()
    settle()
    assert live.apart == [win] and shiboken6.isValid(win)
    assert (win.x(), win.y(), win.width(), win.height()) == (140, 90, 500, 520)
    assert live.tree == ["songs", "home"]


def test_moving_a_window_is_nothing_to_undo(live):
    live.lay("songs", "queue")
    win = live.detach("queue")
    assert live.dock.saveWorkspace("Two windows")
    undos = live.undos
    win.setPosition(210, 130)
    win.resize(520, 560)
    wait(420)
    assert live.undos == undos and not live.dock.unsaved()
    saved = live.saved()["layout"]["windows"][0]
    assert (saved["width"], saved["height"]) == (520, 560), "but it is remembered"


def test_a_workspace_opens_its_windows(live):
    live.lay("songs", "queue")
    live.detach("queue")
    apart = live.dock.saveWorkspace("Apart")
    live.lay("songs", "lyrics")
    assert not live.apart
    together_ = live.dock.saveWorkspace("Together")
    assert live.dock.openWorkspace(apart)
    settle()
    assert live.inside(live.apart[0]) == ["queue"] and live.tree == "songs" and not live.dock.unsaved()
    assert live.dock.openWorkspace(together_)
    settle()
    assert not live.apart and live.tree == ["songs", "lyrics"] and not live.dock.unsaved()


# ---------------------------------------------------------------- the next start


def test_windows_manages_each_as_it_does_the_main_one(live, monkeypatch):  # noqa: F811
    """What that takes is in test_native_window.py. It needs a window that is on screen."""
    adopted = []
    monkeypatch.setattr("app.gui.native_window.enable_native_frameless",
                        lambda window: adopted.append((window, window.isVisible())))
    live.lay("songs", "queue", "home")
    first, second = live.detach("queue"), live.detach("home")
    assert adopted == [(first, True), (second, True)]


def restart(live, backend, compiled):  # noqa: F811
    live.window.close()
    settle()
    shiboken6.delete(live.window)
    compiled[2].store.__init__()
    return Windows(backend, compiled)


def test_windows_come_back_after_a_restart(live, backend, compiled):  # noqa: F811
    win = together(live, "queue", "details")
    win.resize(700, 520)
    live.detach("songs")
    other = live.panel("songs").window()
    other.showMaximized()
    # On a screen that has gone by then.
    win.setPosition(5000, -5000)
    wait(420)
    again = restart(live, backend, compiled)
    assert not shiboken6.isValid(win)
    wins = again.apart
    assert [again.inside(one) for one in wins] == [["queue", "details"], ["songs"]]
    assert wins[0].width() == 700 and wins[1].visibility() == other_max(wins[1])
    assert wins[0].screen().availableGeometry().contains(wins[0].geometry())
    again.everywhere()
    again.window.close()
    settle()
    assert not again.warnings


def other_max(win):
    return win.Visibility.Maximized


def test_what_an_older_version_saved_apart_still_opens(live):
    """Windows have no ids in one, and only Lyrics and Artwork were ever in them."""
    state = live.dock.snapshot().toVariant()
    live.put_up({**json.loads(json.dumps(state)), "recent": ["panel-1", "panel-2"],
                 "shows": {"panel-1": "songs", "panel-2": "lyrics"}, "homes": {},
                 "layout": {"version": 1, "closed": [], "main": {"tabs": ["panel-1"], "current": "panel-1"},
                            "windows": [{"x": 10, "y": 60, "width": 456, "height": 432,
                                         "layout": {"tabs": ["panel-2"], "current": "panel-2"}}]}})
    win, = live.apart
    assert live.inside(win) == ["lyrics"] and win.width() == 456


def test_a_damaged_window_never_replaces_the_layout(live):
    live.lay("songs", "queue")
    live.detach("queue")
    before = live.dock.snapshot().toVariant()
    bad = json.loads(json.dumps(before))
    bad["layout"]["windows"][0]["layout"]["tabs"].append(live.ids[0])
    assert not live.dock.replace(bad, "Invalid")
    assert live.dock.snapshot().toVariant() == before


# --------------------------------------------------------------------- its dialogs


def test_the_filters_use_the_height_of_the_window(live):  # noqa: F811
    """Search has half of it here, and the list of filters may cover the panel below."""
    win = together(live, "search", "queue")
    win.resize(900, 900)
    wait(20)
    search = live.panel("search")
    live.dock.carry({"panel": live.dock.panelOf("queue")}, win.property("windowId"))
    live.dock.preview(search.width() / 2, search.height() - 5, win.property("windowId"))
    assert live.dock.release()
    settle()
    assert search.height() < 460
    live.press(win, "searchFilterButton")
    fields = live.find(win, "filterFieldList")
    bottom = fields.mapToScene(QPointF(0, fields.height())).y()
    assert bottom > search.mapToScene(QPointF(0, search.height())).y() + 100
    assert fields.height() == fields.property("contentHeight") or win.height() - 80 < bottom < win.height()


def dialogs(item):
    return [one for one in item.findChildren(QObject) if one.inherits("QQuickPopup") and one.property("modal")]


@pytest.mark.parametrize("page", ["songs", "albums", "artists", "playlists", "playlist", "search results", "queue", "lyrics",
                                  "home", "statistics", "import list", "album", "artist", "album editing", "artist editing",
                                  "songs editing", "extra album", *(f"settings {tab}" for tab in ("Library", "Plugins", "System"))])
def test_a_page_brings_its_dialogs(live, library, source, page):  # noqa: F811
    panel = show(live, page, 420, source)
    # What is edited is beside the page, or over it.
    room = panel.property("side" if page.endswith(" editing") else "body")
    item = next(i for i in room.childItems() if i.isVisible())
    found = dialogs(item)
    win = live.detach(panel.property("page"))
    win.resize(320, 480)
    wait(30)
    for one in found:
        one.open()
        wait(20)
        box = one.property("contentItem")
        assert box.window() == win, (page, one.metaObject().className())
        where = box.mapRectToScene(box.boundingRect())
        assert 0 <= where.left() and where.right() <= win.width(), (one.metaObject().className(), where)
        one.close()
        wait(5)


def test_it_opens_and_closes_without_leaving_anything(live, qt_app):
    live.lay("songs", "queue")
    count = len(qt_app.topLevelWindows())
    for _ in range(5):
        win = live.detach("queue")
        assert len(qt_app.topLevelWindows()) == count + 1
        live.dock.undo()
        settle()
        assert not shiboken6.isValid(win) and len(qt_app.topLevelWindows()) == count
