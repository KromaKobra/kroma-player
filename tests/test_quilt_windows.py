"""Opt-in native DockWindows, using the compiled GUI and disposable session."""
import json

import pytest
import shiboken6
from PySide6.QtCore import QObject, Qt
from PySide6.QtTest import QTest

from app.gui.quilt import runtime_root
from nocturne_shell import active, wait
from test_gui_bundle import rcc  # noqa: F401
from test_quilt_music_panels import LYRICS, Shell, below, settle
from test_quilt_shell import WORKSPACE, compiled  # noqa: F401
from test_tile_size import backend  # noqa: F401

pytestmark = pytest.mark.skipif(
    not (runtime_root() / "Quilt").exists(), reason="run scripts/build-quilt")


@pytest.fixture
def floating(backend, compiled):  # noqa: F811
    compiled[0].setInitialProperties({"quiltShell": True, "quiltWindows": True})
    shell = Shell(backend, compiled)
    shell.store.save(1, LYRICS, "manual", write_tag=False)
    shell.play(1)
    shell.lay(["home"], ["lyrics"], ["artwork"])
    yield shell
    for window in compiled[0].rootObjects():
        window.close()
    settle()
    assert not shell.warnings


def detach(shell):
    shell.panel("lyrics").popOut()
    settle()
    win = shell.panel("lyrics").window()
    assert win.objectName() == "detachedMusic"
    return win


def test_detaching_the_lyrics_page_leaves_a_browsing_tab(floating):
    shell = floating
    shell.dock.reset()
    shell.window.go(0)
    settle()
    assert shell.dock.property("mainViewId") == "lyrics"
    win = detach(shell)
    assert shell.dock.property("mainViewId") == "home"
    assert shell.panel("home").isVisible()
    shell.window.go(0)
    settle()
    assert shell.item("lyricsEditor").window() == win
    assert shell.panel("home").isVisible()


def test_draft_and_keys(floating):
    shell = floating
    pane = shell.item("lyricsEditor")
    pane.beginEdit()
    draft = shell.window.findChild(QObject, "lyricsDraft")
    role = next(r for r, name in draft.roleNames().items() if bytes(name) == b"words")
    assert draft.setData(draft.index(0), "Changed", role)
    win = detach(shell)
    assert pane.window() == win
    pane.forceActiveFocus()
    shell.player.set_volume(0.5)
    QTest.keyClick(win, Qt.Key_Down)
    assert shell.player.volume == pytest.approx(0.45)
    win.close()
    settle()
    assert pane.window() == shell.window
    assert shell.words()[0] == "Changed"


def move(shell, panel, area, target=None):
    manager = shell.dock.property("manager")
    if hasattr(manager, "toQObject"):
        manager = manager.toQObject()
    manager.movePanel(panel, area, target or {"kind": "edge", "side": "bottom", "fraction": 0.5})
    settle()


def test_the_question_is_asked_in_the_main_window(floating):
    """A view in a window of its own is neither a place to put one nor lost."""
    shell = floating
    win = detach(shell)

    def choices(window):
        return sorted(i.objectName() for i in below(window.contentItem())
                      if i.objectName().startswith("choose-") and i.isVisible())

    assert active(shell.window)
    shell.dock.add("queue")
    settle()
    shell.dock.request("queue", "tab", "")
    settle()
    assert choices(shell.window) == ["choose-artwork", "choose-home"] and not choices(win)
    QTest.keyClick(shell.window, Qt.Key_Escape)
    settle()
    assert not choices(shell.window) and win.isVisible() and shell.panel("lyrics").window() == win
    # Asking for it again brings its window forward and makes no second one.
    shell.dock.add("lyrics")
    settle()
    assert shell.panel("lyrics").window() == win and shell.panel("lyrics").property("isOpen")


def test_restart_and_return(floating, backend, compiled):  # noqa: F811
    shell = floating
    win = detach(shell)
    area = shell.panel("lyrics").property("dockArea")
    move(shell, "queue", area)
    assert not shell.panel("queue").property("isPoppedOut")
    move(shell, "artwork", area)
    assert shell.panel("artwork").window() == win
    settle()
    assert shell.dock.saveWorkspace("Second screen")
    win.setPosition(5000, -5000)
    shell.window.close()
    settle()
    assert not shiboken6.isValid(win)
    shiboken6.delete(shell.window)
    compiled[2].store.__init__()
    again = Shell(backend, compiled)
    settle()
    win = again.panel("lyrics").window()
    assert win != again.window and win.isVisible()
    assert again.panel("artwork").window() == win
    assert win.screen().availableGeometry().contains(win.geometry())
    win.close()
    settle()
    for name in ("lyrics", "artwork"):
        assert again.panel(name).window() == again.window
        assert again.panel(name).property("isOpen")
    assert again.dock.unsaved()
    assert again.dock.openWorkspace("own-1")
    settle()
    assert again.panel("lyrics").window() != again.window
    move(again, "lyrics", again.dock)
    move(again, "artwork", again.dock)
    assert not again.dock.saveLayout().toVariant()["windows"]


def test_cancel_and_recover_without_flag(floating, backend, compiled):  # noqa: F811
    shell = floating
    win = detach(shell)
    shell.dock.undo()
    settle()
    assert not shiboken6.isValid(win)
    assert shell.panel("lyrics").window() == shell.window
    win = detach(shell)
    win.resize(456, 432)
    wait(450)
    saved = json.loads(shell.settings.sessionValue(WORKSPACE, ""))
    assert saved["layout"]["windows"][0]["width"] == 456
    shell.window.close()
    settle()
    shiboken6.delete(shell.window)
    compiled[0].setInitialProperties({"quiltShell": True, "quiltWindows": False})
    again = Shell(backend, compiled)
    assert again.panel("lyrics").property("isOpen")
    again.dock.openPanel("lyrics")
    settle()
    assert again.item("lyricsEditor").window() == again.window
    assert not again.dock.saveLayout().toVariant()["windows"]


def test_cycles(floating, qt_app):
    shell = floating
    count = len(qt_app.topLevelWindows())
    for _ in range(5):
        win = detach(shell)
        assert len(qt_app.topLevelWindows()) == count + 1
        win.close()
        settle()
        assert not shiboken6.isValid(win)
        assert len(qt_app.topLevelWindows()) == count


def test_same_content_restore(floating, qt_app):
    """Compare warm switch calls with one and two top-level windows."""
    import time
    from pathlib import Path

    shell = floating
    count = len(qt_app.topLevelWindows())
    single = shell.dock.saveWorkspace("Together")
    detach(shell)
    separate = shell.dock.saveWorkspace("Apart")
    assert single and separate
    for _ in range(5):
        for name, extra in ((single, 0), (separate, 1)):
            start = time.perf_counter()
            assert shell.dock.openWorkspace(name)
            ms = (time.perf_counter() - start) * 1000
            settle()
            assert len(qt_app.topLevelWindows()) == count + extra
            assert shell.panel("lyrics").isVisible() and shell.panel("artwork").isVisible()
            if Path("/proc/self/statm").exists():
                from nocturne_capture import rss
                print(name, round(ms, 2), rss())


def test_invalid_secondary_tree_never_replaces_the_main_one(floating):
    shell = floating
    detach(shell)
    before = shell.dock.snapshot().toVariant()
    for wrong in ("queue", "main", "artwork"):
        bad = json.loads(json.dumps(before))
        bad["layout"]["windows"][0]["layout"] = {"tabs": [wrong], "current": wrong}
        if wrong == "queue":
            bad["layout"]["closed"].remove("queue")
            bad["layout"]["closed"].append("lyrics")
        assert not shell.dock.replace(bad, "Invalid")
        assert shell.dock.snapshot().toVariant() == before


def test_secondary_tab_focus_and_playlist_popup(floating):
    shell = floating
    pane = shell.item("lyricsEditor")
    pane.beginEdit()
    win = detach(shell)
    area = shell.panel("lyrics").property("dockArea")
    field = next(i for i in below(shell.item("lyricsTimeline"))
                 if i.inherits("QQuickTextInput") and i.property("text") == "One")
    field.forceActiveFocus()
    stack = area.property("root").toVariant()["id"]
    move(shell, "artwork", area, {"kind": "tab", "stackId": stack, "index": 1})
    settle()
    assert not pane.isVisible()
    QTest.keyClick(win, Qt.Key_X)
    assert not field.hasActiveFocus()
    assert shell.words()[0] == "One"
    button = next(i for i in below(win.contentItem()) if i.property("text") == "Add to playlist")
    button.clicked.emit()
    wait(120)
    assert any(i.isVisible() and i.property("placeholder") == "New playlist name…"
               for i in below(win.contentItem()))
    QTest.keyClick(win, Qt.Key_Escape)
