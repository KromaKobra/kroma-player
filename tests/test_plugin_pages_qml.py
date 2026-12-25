"""What plugins add to the window without changing a file of Kroma's: pages and commands.

A page is like one of Kroma's own until its plugin is off.
"""
from __future__ import annotations

import json
import sys

import pytest
from PySide6.QtCore import Qt
from PySide6.QtQuick import QQuickItem

from app.gui.quilt import runtime_root
from test_quilt_music_panels import below, settle
from test_quilt_shell import WORKSPACE, compiled  # noqa: F401
from test_quilt_windows import Windows
from test_tile_size import backend  # noqa: F401
from tests.fakes.plugin_env import isolate, write_plugin

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")

DANCE, NOTES, HIDES, BROKEN, SHAKE = "test.dance", "test.notes", "test.hides", "test.broken", "test.shake"
FLOOR, PAD, TORN = f"{DANCE}/floor", f"{NOTES}/pad", f"{BROKEN}/torn"


def page(name, title, file, **more):
    return {"contributes": {"pages": [{"id": name, "title": title, "icon": "disc", "file": f"pages/{file}", **more}]}}


@pytest.fixture
def plugins(tmp_path, monkeypatch):
    isolate(tmp_path, monkeypatch)
    write_plugin(tmp_path, DANCE, {"pages/Floor.qml": """
import QtQuick
import "@kroma/components/artwork" as Kroma
Item {
    objectName: "dancePage"
    Kroma.CoverArt { objectName: "danceCover"; width: 32; height: 32 }
}
"""}, **page("floor", "Dance floor", "Floor.qml", section="Now playing"))
    write_plugin(tmp_path, NOTES, {"pages/Pad.qml": """
import QtQuick
TextInput { objectName: "notesPage"; focus: true }
"""}, **page("pad", "Notes", "Pad.qml"))
    write_plugin(tmp_path, HIDES, {}, hides={"pages": ["import"]})
    write_plugin(tmp_path, BROKEN, {"pages/Torn.qml": "import QtQuick\nItem { nonsense: 3 }\n"},
                 **page("torn", "Torn", "Torn.qml"))
    write_plugin(tmp_path, SHAKE, {"inside/__init__.py": "", "inside/moves.py": """
seen = []
def shake(kroma, item):
    seen.append(item)
"""}, contributes={"actions": [{"id": "shake", "label": "Shake it", "run": "moves:shake"}]})
    monkeypatch.setenv("KROMA_PLUGIN_DIR", str(tmp_path / "checkouts"))


class Plugged(Windows):
    @property
    def plugins(self):
        return self.backend.get_service("plugins_view_model")

    @property
    def shown(self):
        return self.state("shows")["shows"]

    def listed(self):
        """The sidebar's entries, from the top."""
        rail = self.window.findChild(QQuickItem, "navRail")
        return [entry["label"] for entry in rail.property("items").toVariant()]

    def named(self, name):
        return self.window.findChildren(QQuickItem, name)


def opened(backend, compiled):  # noqa: F811
    made = Plugged(backend, compiled)
    made.queue.appendEntries([{"id": i} for i in [1, 2, 3]])
    made.play(1)
    return made


@pytest.fixture
def live(plugins, backend, compiled):  # noqa: F811
    backend.get_service("inside_plugins").attach(compiled[0])
    for plugin_id in (DANCE, NOTES):
        backend.get_service("plugins_view_model").setEnabled(plugin_id, True)
    made = opened(backend, compiled)
    yield made
    made.window.close()
    settle()
    assert not made.warnings


# ------------------------------------------------------------------ like Kroma's own


def test_a_page_is_in_the_sidebar_and_opens_in_a_panel(live):
    assert live.listed()[-3:] == ["Import", "Notes", "Settings"]
    assert live.listed().index("Dance floor") == live.listed().index("Artwork") + 1
    assert not live.named("dancePage"), "built when it is opened, and not before"

    live.click("nav_Dance floor")

    assert live.shown == {"panel-1": FLOOR}
    dance = live.seen("dancePage")
    body = live.panel(FLOOR).property("body")
    assert dance.width() == body.width() > 0 and dance.height() == body.height() > 0
    assert live.seen("danceCover").width() == 32, "a part of Kroma, by @kroma/"
    assert live.panel(FLOOR).property("title") == "Dance floor"


def test_two_of_them_are_side_by_side_and_one_has_a_window(live):
    live.lay("queue", "songs")

    live.click("nav_Dance floor")                       # about what is playing, so there
    assert live.pages == [FLOOR, "songs"]
    live.click("nav_Notes")
    assert live.pages == [FLOOR, PAD]
    live.everywhere()

    win = live.detach(FLOOR)
    assert live.find(win, "dancePage").isVisible() and live.inside(win) == [FLOOR]
    live.everywhere()


def test_a_page_opens_in_a_new_window_from_the_sidebar(live):
    live.click("nav_Notes", button=Qt.RightButton)
    live.click(live.row("Open in new window"))

    win, = live.apart
    assert live.inside(win) == [PAD] and live.find(win, "notesPage").isVisible()
    assert live.pages == ["home"]


def test_a_page_keeps_its_state_out_of_sight_and_back_finds_it(live):
    live.click("nav_Notes")
    live.seen("notesPage").setProperty("text", "Buy milk")
    live.click("nav_Dance floor")
    assert live.pages == [FLOOR]

    live.back()

    assert live.pages == [PAD] and live.seen("notesPage").property("text") == "Buy milk"


def test_a_page_is_back_after_a_restart(live, backend, compiled):  # noqa: F811
    live.lay("queue", "songs")
    live.click("nav_Dance floor")
    live.dock.put(live.dock.panelOf(FLOOR), FLOOR)
    saved = live.saved()
    assert FLOOR in saved["shows"].values() and saved["homes"][FLOOR]
    assert live.settings.sessionValue("navIndex", 0) < 22, "a plugin's page has no number to save"

    again = live.restart(backend, compiled)

    assert again.pages == [FLOOR, "songs"] and again.seen("dancePage")
    live.window = again.window


def test_a_page_that_is_open_is_in_use(live):
    inside = live.backend.get_service("inside_plugins")
    assert not inside.loaded(NOTES)

    live.click("nav_Notes")

    assert inside.loaded(NOTES) and not inside.loaded(DANCE)


# ------------------------------------------------------------- when its plugin is off


def test_a_page_goes_with_its_plugin(live):
    live.lay("queue", "home")
    live.click("nav_Notes")
    live.click("nav_Dance floor")
    assert live.pages == [FLOOR, PAD]
    live.seen("notesPage").setProperty("text", "Buy milk")

    live.plugins.setEnabled(DANCE, False)
    settle()

    assert live.pages == ["queue", PAD], "the page before it"
    assert not live.named("dancePage") and "Dance floor" not in live.listed()
    assert live.seen("notesPage").property("text") == "Buy milk"
    live.everywhere()


def test_and_no_way_leads_back_to_it(live):
    live.click("nav_Dance floor")
    live.click("nav_Notes")
    live.click("nav_Queue")
    live.back()
    assert live.pages == [PAD]

    live.plugins.setEnabled(DANCE, False)
    settle()
    live.back()
    assert live.pages == ["home"] and not live.can("Back")

    live.forward()
    live.plugins.setEnabled(NOTES, False)
    settle()
    assert live.pages == ["home"]
    live.forward()
    assert live.pages == ["queue"] and not live.can("Forward")


def test_a_page_in_a_window_or_a_closed_panel_goes_too(live):
    live.lay("queue", "home")
    live.click("nav_Dance floor")
    live.close(FLOOR)
    live.click("nav_Notes")
    win = live.detach(PAD)

    live.plugins.setEnabled(NOTES, False)
    live.plugins.setEnabled(DANCE, False)
    settle()
    assert live.inside(win) and not set(live.shown.values()) & {PAD, FLOOR}

    live.dock.undo()
    live.dock.undo()
    settle()
    live.everywhere()
    assert not set(live.shown.values()) & {PAD, FLOOR}


def test_a_page_returns_with_its_plugin(live):
    live.click("nav_Dance floor")
    live.plugins.setEnabled(DANCE, False)
    settle()
    live.plugins.setEnabled(DANCE, True)
    settle()

    live.click("nav_Dance floor")

    assert live.pages == [FLOOR] and live.seen("dancePage")


def test_a_saved_workspace_waits_for_its_plugin(live):
    live.click("nav_Dance floor")
    mine = live.dock.saveWorkspace("Dancing")
    live.plugins.setEnabled(DANCE, False)
    settle()
    assert live.dock.openWorkspace(mine)
    settle()
    assert FLOOR not in live.pages
    live.everywhere()

    live.plugins.setEnabled(DANCE, True)
    live.show("songs")
    assert live.dock.openWorkspace(mine)
    settle()
    assert live.pages == [FLOOR]


# ------------------------------------------------------------- hidden, and broken


def test_a_hidden_page_is_not_offered_and_still_opens(live):
    def offered():
        menu = live.window.findChild(QQuickItem, "navRail").property("workspace").property("sections")
        return [name for section in menu.toVariant() for name in section["pages"]]

    assert "Import" in live.listed() and "import" in offered()

    live.plugins.setEnabled(HIDES, True)
    settle()
    assert "Import" not in live.listed() and "import" not in offered()

    live.content.go(8, None)                                  # as an album's Import does
    settle()
    assert live.pages == ["import"]
    live.plugins.setEnabled(HIDES, False)
    settle()
    assert "Import" in live.listed() and live.pages == ["import"]


def test_a_page_with_a_mistake_says_so(live):
    live.plugins.setEnabled(BROKEN, True)
    settle()

    live.click("nav_Torn")

    assert live.pages == [TORN] and "could not be opened" in live.text("brokenPage")
    assert any("Torn.qml:2" in said for said in live.warnings)
    live.warnings.clear()


def test_a_page_saved_in_a_session_that_has_no_such_plugin(live, backend, compiled):  # noqa: F811
    live.click("nav_Notes")
    saved = live.saved()
    live.plugins.setEnabled(NOTES, False)
    live.settings.setSessionValue(WORKSPACE, json.dumps(saved))
    live.window.close()
    live.settings.setSessionValue(WORKSPACE, json.dumps(saved))
    import shiboken6
    shiboken6.delete(live.window)

    again = opened(backend, compiled)
    settle()

    assert PAD not in again.pages
    again.everywhere()
    live.window = again.window


# ------------------------------------------------------------------------- commands


def test_a_command_is_in_the_menu_of_a_song_and_runs_for_it(live):
    live.lay("songs")
    table = live.item("libraryTable")

    def menu(track):
        table.openTrackMenu(track, track, track - 1, f"Track {track - 1}", "track", track)
        settle()
        return [item.property("text") for item in below(live.window.contentItem())
                if item.isVisible() and item.inherits("QQuickMenuItem")]

    assert "Shake it" not in menu(2) and "Edit" in menu(2)
    live.key(Qt.Key_Escape)
    live.plugins.setEnabled(SHAKE, True)

    assert "Shake it" in menu(3)
    live.click(live.row("Shake it"))

    assert sys.modules["inside:test/shake.moves"].seen == [{"context": "track", "id": 3}]
    live.plugins.setEnabled(SHAKE, False)
    assert "Shake it" not in menu(3)
    live.key(Qt.Key_Escape)
