"""The Quilt shell, loaded as a launch loads it, over a disposable library."""
import json
import shutil
import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
import pytest
import shiboken6

from app.gui.quilt import runtime_root
from app.main import _build_engine, _load_qml
from conftest import GUI
from nocturne_shell import active, wait
from test_tile_size import backend  # noqa: F401


@pytest.fixture
def compiled(qt_app, backend, tmp_path, request):  # noqa: F811
    """An engine, the GUI folder to load into it, its settings and its warnings."""
    # The engine requires a GUI application. Request it explicitly so the
    # collection hook also classifies every fixture using this shell as GUI.
    source = GUI
    if getattr(request, "param", None) == "missing":
        # Native modules may already be registered by another engine. Give
        # the dock an unresolvable import in this test copy.
        source = shutil.copytree(GUI, tmp_path / "gui", ignore=shutil.ignore_patterns("*.kpi*"))
        dock = source / "components/docking/DockShell.qml"
        dock.write_text(dock.read_text(encoding="utf-8").replace(
            "import Quilt as Q", "import Quilt.Missing as Q"), encoding="utf-8")
    backend.get_service("plugins_view_model").dismissNotice()
    backend.get_service("updates_view_model").checkOnLaunch = False
    engine = _build_engine(backend)
    warnings = []
    engine.warnings.connect(lambda group: warnings.extend(w.toString() for w in group))
    try:
        yield engine, source, backend.get_service("settings_view_model"), warnings
    finally:
        shiboken6.delete(engine)


def load(engine, source):
    """Nocturne from the folder *source*, by the loader a launch uses."""
    return _load_qml(engine, source, source / "main.qml")


@pytest.mark.parametrize("compiled", ["missing"], indirect=True)
def test_missing_runtime_prevents_startup(compiled, caplog):
    engine, source, _, warnings = compiled
    assert not load(engine, source)
    assert not engine.rootObjects()
    assert any("Quilt" in message for message in warnings)
    assert str(source / "main.qml") in caplog.text and "scripts/fetch-quilt" in caplog.text


@pytest.mark.skipif(not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")
def test_live_placement(compiled):
    window, dock = load_workspace(compiled)
    def click(name, mods=Qt.NoModifier):
        from test_quilt_music_panels import below
        item = next(i for i in below(window.contentItem()) if i.objectName() == name and i.isVisible())
        QTest.mouseClick(window, Qt.LeftButton, mods, item.mapToScene(item.boundingRect().center()).toPoint())
        wait(100)

    assert pages(dock) == ["home"]
    capture(window, "home")
    click("nav_Albums")
    assert pages(dock) == ["albums"]
    dock.add({"view": 1})
    wait(100)
    assert pages(dock) == ["albums", "queue"]
    click("nav_Artists")
    assert pages(dock) == ["artists", "queue"]
    capture(window, "beside")
    click("close-queue")
    assert pages(dock) == ["artists"]
    capture(window, "alone")
    dock.undo()
    assert pages(dock) == ["artists", "queue"]
    dock.reset()
    assert pages(dock) == ["home"]
    window.close()
    assert not compiled[3]


@pytest.mark.skipif(not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")
def test_page_margin_drag_keeps_selection_and_escape_clears_it(compiled):
    from PySide6.QtCore import QObject, QPoint

    engine, source, settings, warnings = compiled
    settings.setValue("reducedMotion", True)
    assert load(engine, source)
    window, = engine.rootObjects()
    assert active(window)
    rail = window.findChild(QQuickItem, "navRail")
    rail.libraryNavigated.emit(0)
    wait(250)
    table = window.findChild(QQuickItem, "libraryTable")
    model = window.findChild(QObject, "libraryTracks")
    uid = model.uidAt(0)
    table.handleClick(uid, False, False)
    assert model.selectedUids() == [uid]

    # Five pixels inside the page is both empty margin and resize grip.
    start = QPoint(int(rail.width()) + 5, 310)
    end = start + QPoint(40, 0)
    QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, start)
    QTest.mouseMove(window, end)
    QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, end)
    assert rail.width() == 280
    assert model.selectedUids() == [uid]
    QTest.keyClick(window, Qt.Key_Escape)
    assert model.selectedUids() == []
    table.handleClick(uid, False, False)
    assert model.selectedUids() == [uid]
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, end)
    assert model.selectedUids() == []
    assert not warnings
    window.close()


WORKSPACE = "window.workspace"
MUSIC_PANELS = ["queue", "lyrics", "artwork"]
# Every page version 2 could have named.
PAGES = ["lyrics", "queue", "search", "playlists", "songs", "settings", "backing", "trackEditor", "import",
         "artist", "artistEditor", "album", "albumEditor", "home", "source", "history", "artists", "albums",
         "details", "artwork"]


def capture(window, name):
    if location := os.getenv("KROMA_LIVE_CAPTURES"):
        out = Path(location)
        out.mkdir(exist_ok=True, parents=True)
        assert window.grabWindow().save(str(out / f"{name}.png"))


def pages(dock):
    """The page of each panel in the main window, in order."""
    shows = dock.property("shows").toVariant()
    return [shows[one] for one in dock.property("order").toVariant()]


def load_workspace(compiled):
    engine, source, settings, _ = compiled
    settings.setValue("reducedMotion", True)
    assert load(engine, source)
    window = engine.rootObjects()[-1]
    assert active(window)
    dock = window.findChild(QQuickItem, "nocturneDock")
    assert dock.property("ready")
    return window, dock


@pytest.mark.skipif(not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")
def test_restart_of_an_empty_window(compiled):
    """Which version 2 could leave behind for a while. It comes back with a page in it."""
    state = dict(version=2, preset="", rail=240, collapsed=False, routes={}, panels=[],
                 layout=dict(version=1, windows=[], main=None, closed=PAGES))
    compiled[2].setSessionValue(WORKSPACE, json.dumps(state))
    window, dock = load_workspace(compiled)
    assert pages(dock) == ["queue"] and not dock.property("protectedSession")
    window.close()
    assert not compiled[3]


@pytest.mark.skipif(not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")
@pytest.mark.parametrize("raw", ["{", '{"version":42}'])
def test_workspace_recovery(compiled,raw):
    settings = compiled[2]
    settings.setSessionValue(WORKSPACE,raw)
    window,dock = load_workspace(compiled)
    assert pages(dock) == ["home"]
    window.close()
    assert settings.sessionValue(WORKSPACE,"") == raw
    assert not compiled[3]


@pytest.mark.skipif(not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")
@pytest.mark.parametrize("index",range(3))
def test_v1(compiled,index):
    old = json.loads((Path(__file__).parent/"fixtures/quilt-v1.json").read_text())[index]
    settings = compiled[2]
    raw = json.dumps(old)
    settings.setSessionValue(WORKSPACE,raw)
    settings.setSessionValue(WORKSPACE+".unsaved",raw)
    named = dict(old, id="own-1", name="Preserved")
    named.pop("version")
    named_raw = json.dumps(dict(version=1,items=[named]))
    settings.setValue("workspaces",named_raw)
    settings.setSessionValue("navIndex",1)
    window,dock = load_workspace(compiled)
    window.close()
    saved = settings.sessionValue(WORKSPACE,"")
    assert json.loads(saved)["version"] == 3
    assert json.loads(settings.sessionValue(WORKSPACE+".unsaved",""))["version"] == 3
    assert settings.sessionValue(WORKSPACE+".unsaved.v1","") == raw
    assert settings.value("workspaces.v1","") == named_raw
    converted = json.loads(settings.value("workspaces",""))
    assert converted["version"] == 3 and converted["items"][0]["name"] == "Preserved"
    assert converted["items"][0]["version"] == 3
    assert settings.sessionValue(WORKSPACE+".v1","") == raw
    assert "nav" not in json.dumps(json.loads(saved)["layout"]["main"])
    shiboken6.delete(window)
    window,dock = load_workspace(compiled)
    window.close()
    assert json.loads(settings.sessionValue(WORKSPACE,"")) == json.loads(saved)
    assert not compiled[3]


@pytest.mark.parametrize("change", [False, True])
def test_reset_layout_protects_saved_workspace_until_layout_changes(compiled, change):
    engine, _, settings, warnings = compiled
    window, dock = load_workspace(compiled)
    window.findChild(QQuickItem, "navRail").setProperty("expandedWidth", 310)
    window.close()
    shiboken6.delete(window)
    saved = settings.sessionValue(WORKSPACE, "")
    assert json.loads(saved)["rail"] == 310

    engine.setInitialProperties({"resetLayout": True})
    window, dock = load_workspace(compiled)
    assert pages(dock) == ["home"]
    rail = window.findChild(QQuickItem, "navRail")
    assert rail.property("expandedWidth") == 240
    window.goLibrary(0)
    dock.flush()
    assert settings.sessionValue(WORKSPACE, "") == saved
    if change:
        rail.setProperty("expandedWidth", 280)
    window.close()
    current = settings.sessionValue(WORKSPACE, "")
    if change:
        assert json.loads(current)["rail"] == 280
    else:
        assert current == saved
    assert not warnings


def test_reset_layout_preserves_legacy_rail_without_a_workspace(compiled):
    engine, _, settings, warnings = compiled
    settings.setSessionValue("window.sidebarWidth", 300)
    settings.setSessionValue("window.sidebarCollapsed", True)
    engine.setInitialProperties({"resetLayout": True})
    window, dock = load_workspace(compiled)
    rail = window.findChild(QQuickItem, "navRail")
    assert rail.property("expandedWidth") == 240
    assert not rail.property("collapsed")
    window.close()
    assert settings.sessionValue("window.sidebarWidth", 0) == 300
    assert settings.sessionValue("window.sidebarCollapsed", False)
    assert not settings.sessionValue(WORKSPACE, "")
    assert not warnings
