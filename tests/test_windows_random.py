"""Hundreds of random things done to panels in several windows, and nothing is ever lost.

After each one no panel is empty, no page is in two places, no window is without a panel
and the main one is still there. What one window can do is in test_panels_random.py. A file
of its own, because scripts/test-gui runs files side by side and this is slow.
"""
import random

import pytest
import shiboken6
from PySide6.QtCore import QPoint, Qt

from app.gui.quilt import runtime_root
from nocturne_shell import wait
from test_editing import one_row, say
from test_panels import RAIL, guard, remove_album
from test_quilt_music_panels import below, settle
from test_quilt_navigation import wall  # noqa: F401
from test_quilt_shell import compiled  # noqa: F401
from test_quilt_windows import live  # noqa: F401
from test_tile_size import backend  # noqa: F401
from test_window_drag import Desktop

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")

LINKS = [("openAlbum", 40), ("openArtist", 1), ("editTrack", 3), ("editAlbum", 40), ("editArtist", 1),
         ("openPlaylist", 2), ("editPlaylist", 2)]


@pytest.mark.parametrize("seed", range(6))
def test_nothing_is_ever_lost(live, wall, backend, seed):  # noqa: F811
    pick = random.Random(seed)
    playlists = backend.get_service("playlist_service")
    for name_ in ("One", "Two"):
        playlists.add_tracks(playlists.create_playlist(name_), [1, 2, 3])
    routes = live.content.property("routes")
    albums, done, most = list(range(5, 40)), [], 0

    def windows():
        return [live.window, *live.apart]

    def name(win):
        return "main" if win == live.window else win.property("windowId")

    def inside(win):
        """The panels in a window, by id."""
        return live.ids if win == live.window else live.panels_in(win)

    def someone():
        return pick.choice(inside(pick.choice(windows())))

    def page(one):
        return live.state("shows")["shows"][one]

    def anywhere(win):
        return QPoint(pick.randrange(win.width()), pick.randrange(win.height()))

    def detach():
        live.dock.detach(someone())

    def move():
        live.dock.moveTo([someone()], name(pick.choice(windows())))

    def drag(win, what):
        """Over some windows, or none, and let go of or Escape."""
        desktop, to = Desktop(live), pick.choice([*windows(), None])
        steps = [lambda one=one: desktop.over(one, one and anywhere(one)) for one in pick.sample([*windows(), None], 2)]
        end = [lambda: desktop.drop(to, anywhere(to))] if to else [lambda: desktop.over(None, None), desktop.release]
        desktop.carry(win, what, *steps, *(end if pick.random() < .9 else []))

    def drag_panel():
        win = pick.choice(windows())
        drag(win, "heading-" + page(pick.choice(inside(win))))

    def drag_page():
        what = "nav_" + pick.choice(RAIL)
        if any(i.objectName() == what for i in live.window.findChildren(type(live.dock)) if i.isVisible()):
            drag(live.window, what)

    def home():
        if live.apart:
            live.dock.sendBack(name(pick.choice(live.apart)))

    def close_window():
        if live.apart:
            pick.choice(live.apart).close()

    def close():
        live.dock.dismiss(someone(), False)

    def link():
        command, many = pick.choice(LINKS)
        live.link(page(someone()).split()[0], command, pick.randint(1, many))

    def visit():
        live.click("nav_" + pick.choice(RAIL))

    def visit_from():
        pick.choice(windows()).requestActivate()
        wait(10)
        visit()

    def step():
        routes.step(pick.choice([-1, 1]), name(pick.choice(windows())))

    def undo():
        live.dock.undo()

    def workspace():
        live.dock.openWorkspace(pick.choice(["default", "listening", "library"]))

    def delete():
        number = pick.choice(albums)
        albums.remove(number)
        remove_album(backend.get_service("album_service"), number)

    def delete_playlist():
        """One of them for good, and there is always another."""
        kept = [one["playlistId"] for one in backend.get_service("playlists_view_model").playlistList()]
        playlists.add_tracks(playlists.create_playlist("Another"), [2, 3])
        playlists.delete_playlist(pick.choice(kept))
        settle()

    def edit():
        if live.vm("editVM").hasTrack:
            live.vm("editVM").title = pick.choice(["Half typed", "Half"])

    def row():
        one_row(live, pick, live.editor[0] if live.editor and pick.random() < .8 else page(someone()))

    def button():
        """One of the editor's, if it is open and has that now."""
        name = pick.choice(["editorPrevious", "editorNext", "editorSave", "editorRevert", "editorClose"])
        if live.editor and any(i.objectName() == name and i.isVisible() for i in below(live.item("editSheet"))):
            live.press(live.item("editSheet").window(), name)

    def resize():
        win = pick.choice(windows())
        win.resize(pick.randrange(win.minimumWidth(), 1500), pick.randrange(win.minimumHeight(), 1000))

    often = [detach] * 5 + [move, drag_panel, link, visit_from] * 3 + [drag_page, step, undo] * 2
    for _ in range(160):
        act = pick.choice(often + [home, close_window, close, workspace, resize, delete_playlist] + [edit, row, row, button] * 2
                          + [delete] * (len(albums) > 5))
        done.append(act.__name__)
        act()
        settle()
        while guard(live):
            say(live, pick.choice(["Save", "Discard", "Keep editing"]))
        try:
            assert shiboken6.isValid(live.window) and live.window.isVisible()
            assert not live.dock.property("carried")
            live.everywhere()
            assert all(inside(win) for win in live.apart)
            assert not live.warnings
        except AssertionError as error:
            raise AssertionError(f"after {len(done)} steps: {done[-6:]}") from error
        most = max(most, len(live.apart))
    assert most > 1
