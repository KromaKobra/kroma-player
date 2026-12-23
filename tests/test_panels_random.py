"""Hundreds of random things done to the panels, and after each one none is empty.

A file of its own, because scripts/test-gui runs files side by side and this is slow.
"""
import random

from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
import pytest

from app.gui.quilt import runtime_root
from test_editing import one_row, say
from test_panels import RAIL, live, remove_album  # noqa: F401
from test_quilt_music_panels import settle, wait
from test_quilt_navigation import guard, wall  # noqa: F401
from test_quilt_shell import compiled  # noqa: F401
from test_tile_size import backend  # noqa: F401

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")

SHAPES = ["one", "columns-2", "columns-3", "columns-4", "wide-stack", "grid"]
LINKS = [("openAlbum", 40), ("openArtist", 1), ("editTrack", 3), ("editAlbum", 40), ("editArtist", 1),
         ("openPlaylist", 2), ("editPlaylist", 2)]


@pytest.mark.parametrize("seed", range(4))
def test_no_panel_is_ever_empty(live, wall, backend, seed):  # noqa: F811
    pick = random.Random(seed)
    playlists = backend.get_service("playlist_service")
    for name_ in ("One", "Two"):
        playlists.add_tracks(playlists.create_playlist(name_), [1, 2, 3])
    albums = list(range(5, 40))
    done = []

    def anywhere():
        at = live.dock.mapToScene(live.dock.boundingRect().topLeft()).toPoint()
        return at + QPoint(pick.randrange(int(live.dock.width())), pick.randrange(int(live.dock.height())))

    def shown():
        return pick.choice(live.state("shows")["shows"][pick.choice(live.ids)].split())

    def visit():
        live.click("nav_" + pick.choice(RAIL))

    def drag_page():
        live.drag("nav_" + pick.choice(RAIL), anywhere())

    def drag_panel():
        live.drag("heading-" + shown(), anywhere())

    def edge():
        live.drag("nav_" + pick.choice(RAIL), live.edge(pick.choice(["left", "right", "top", "bottom"])))

    def close():
        page = shown()
        if live.there("close-" + page):
            live.click("close-" + page)

    def pull():
        """A line between panels, any distance, which may close the ones on one side of it."""
        x, y, width, height = live.rect(shown())
        at, across = pick.choice([(QPoint(x, y + height // 2), True), (QPoint(x + width // 2, y), False)])
        if (x if across else y) < 1:
            return
        start = live.dock.mapToScene(live.dock.boundingRect().topLeft()).toPoint() + at
        far = pick.randrange(-900, 900)
        end = start + (QPoint(far, 0) if across else QPoint(0, far))
        QTest.mousePress(live.window, Qt.LeftButton, Qt.NoModifier, start)
        for part in range(1, 7):
            QTest.mouseMove(live.window, start + (end - start) * part / 6)
            wait(5)
        live.let_go(end)

    def link():
        command, most = pick.choice(LINKS)
        live.link(shown(), command, pick.randint(1, most))

    def new():
        live.dock.add({"view": 11, "entityId": pick.randint(1, 40)})
        settle()

    def step():
        live.key(pick.choice([Qt.Key_Left, Qt.Key_Right]), Qt.AltModifier)

    def layout():
        live.dock.shape(pick.choice(SHAPES))
        settle()

    def undo():
        live.dock.undo()
        settle()

    def workspace():
        live.dock.openWorkspace(pick.choice(["default", "listening", "library"]))
        settle()

    def delete():
        """One that is on screen, if there is one."""
        seen = [live.vm("albumVM").albumId] if live.panel("album") else []
        number = next((one for one in seen if one in albums), None) or pick.choice(albums)
        albums.remove(number)
        remove_album(backend.get_service("album_service"), number)
        settle()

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
        one_row(live, pick, live.editor[0] if live.editor and pick.random() < .8 else shown())

    def button():
        """One of the editor's, if it is open and has that now."""
        name = pick.choice(["editorPrevious", "editorNext", "editorSave", "editorRevert", "editorClose"])
        if live.editor and live.there(name):
            live.click(name)

    def key():
        live.key(*pick.choice([(Qt.Key_S, Qt.ControlModifier), (Qt.Key_Up, Qt.AltModifier),
                               (Qt.Key_Down, Qt.AltModifier), (Qt.Key_Escape,)]))

    def search():
        live.key(Qt.Key_F, Qt.ControlModifier)
        live.type("a")
        live.key(Qt.Key_Escape)

    def resize():
        live.window.resize(pick.randrange(1000, 1600), pick.randrange(620, 1000))
        settle()

    often = [visit, drag_page, drag_panel, link] * 3 + [edge, close, pull, step, undo, layout] * 2
    for _ in range(300):
        act = pick.choice(often + [edit, row, row, button, button, key] * 2 + [new, workspace, delete, delete_playlist, search, resize])
        if act is delete and len(albums) < 5:
            continue
        done.append(act.__name__)
        act()
        while guard(live):
            say(live, pick.choice(["Save", "Discard", "Keep editing"]))
        try:
            live.sound()
        except AssertionError as error:
            raise AssertionError(f"after {len(done)} steps: {done[-6:]}") from error
