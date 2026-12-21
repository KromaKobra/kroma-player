"""The Quilt shell in a compiled Nocturne bundle over a disposable library."""
import json
import shutil
import os
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
import pytest
import shiboken6

from app.gui.bundle import unmount
from app.gui.compiler import build_bundle
from app.gui.gui_paths import bundled_gui_source
from app.gui.quilt import runtime_root
from app.gui.resolver import ResolvedGui, inspect_bundle
from app.main import _build_engine, _load_gui
from nocturne_shell import active, wait
from test_gui_bundle import rcc  # noqa: F401
from test_tile_size import backend  # noqa: F401


@pytest.fixture
def compiled(qt_app, backend, rcc, tmp_path, request):  # noqa: F811
    # The engine requires a GUI application. Request it explicitly so the
    # collection hook also classifies every fixture using this shell as GUI.
    bundle = tmp_path / "nocturne.kpi"
    source = bundled_gui_source("nocturne")
    if getattr(request, "param", None) == "missing":
        # Native modules may already be registered by another engine. Give
        # the dock an unresolvable import in this test copy.
        source = shutil.copytree(source, tmp_path / "nocturne")
        dock = source / "components/docking/DockShell.qml"
        dock.write_text(dock.read_text(encoding="utf-8").replace(
            "import Quilt as Q", "import Quilt.Missing as Q"), encoding="utf-8")
    build_bundle(source, bundle)
    candidate = inspect_bundle(bundle)
    resolved = ResolvedGui(candidate.manifest, bundle, candidate.build_id, "nocturne")
    backend.get_service("plugins_view_model").dismissNotice()
    backend.get_service("updates_view_model").checkOnLaunch = False
    engine = _build_engine(backend)
    warnings = []
    engine.warnings.connect(lambda group: warnings.extend(w.toString() for w in group))
    try:
        yield engine, resolved, backend.get_service("settings_view_model"), warnings
    finally:
        shiboken6.delete(engine)
        unmount(bundle, resolved.mount_root)


@pytest.mark.parametrize("compiled", ["missing"], indirect=True)
def test_missing_runtime_prevents_startup(compiled):
    engine, resolved, _, warnings = compiled
    assert not _load_gui(engine, resolved)
    assert not engine.rootObjects()
    assert any("Quilt" in message for message in warnings)


@pytest.mark.skipif(not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")
def test_live_placement(compiled):
    window, dock = load_workspace(compiled)
    def click(name, mods=Qt.NoModifier):
        from test_quilt_music_panels import below
        item = next(i for i in below(window.contentItem()) if i.objectName() == name and i.isVisible())
        QTest.mouseClick(window, Qt.LeftButton, mods, item.mapToScene(item.boundingRect().center()).toPoint())
        wait(100)

    def tree():
        return dock.saveLayout().toVariant()["main"]

    assert tree()["tabs"] == ["home"]
    capture(window,"home")
    click("nav_Albums")
    click("nav_Queue", Qt.ControlModifier)
    assert [g["current"] for g in tree()["row"]] == ["albums","queue"]
    click("nav_Artists")
    assert not dock.property("pending")
    assert [g["current"] for g in tree()["row"]] == ["artists","queue"]
    capture(window,"beside")
    click("close-queue")
    assert tree()["tabs"] == ["artists"]
    capture(window,"alone")
    dock.undo()
    assert [g["current"] for g in tree()["row"]] == ["artists","queue"]
    dock.reset()
    assert tree()["current"] == "home"
    window.close()
    assert not compiled[3]


@pytest.mark.skipif(not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")
def test_page_margin_drag_keeps_selection_and_escape_clears_it(compiled):
    from PySide6.QtCore import QObject, QPoint

    engine, resolved, settings, warnings = compiled
    settings.setValue("reducedMotion", True)
    assert _load_gui(engine, resolved)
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
# Closed until somebody adds them, and listed as closed in every saved layout.
MUSIC_PANELS = ["queue", "lyrics", "artwork"]


def capture(window, name):
    if location := os.getenv("KROMA_LIVE_CAPTURES"):
        out = Path(location)
        out.mkdir(exist_ok=True, parents=True)
        assert window.grabWindow().save(str(out / f"{name}.png"))


def load_workspace(compiled):
    engine, resolved, settings, _ = compiled
    settings.setValue("reducedMotion", True)
    assert _load_gui(engine, resolved)
    window = engine.rootObjects()[-1]
    assert active(window)
    dock = window.findChild(QQuickItem, "nocturneDock")
    assert dock.property("ready")
    return window, dock


@pytest.mark.skipif(not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")
def test_restart_of_an_empty_window(compiled):
    """Which an earlier version could leave behind. It comes back with Home in it."""
    window,dock = load_workspace(compiled)
    window.close()
    shiboken6.delete(window)
    state = json.loads(compiled[2].sessionValue(WORKSPACE,""))
    state["layout"]["closed"].append("home")
    state["layout"]["main"] = None
    del state["mainView"]
    compiled[2].setSessionValue(WORKSPACE,json.dumps(state))
    window,dock = load_workspace(compiled)
    assert dock.saveLayout().toVariant()["main"]["tabs"] == ["home"]
    assert dock.property("mainViewId") == "home"
    window.close()
    assert not compiled[3]


@pytest.mark.skipif(not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")
@pytest.mark.parametrize("raw", ["{", '{"version":42}'])
def test_workspace_recovery(compiled,raw):
    settings = compiled[2]
    settings.setSessionValue(WORKSPACE,raw)
    window,dock = load_workspace(compiled)
    assert dock.saveLayout().toVariant()["main"]["current"] == "home"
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
    assert json.loads(saved)["version"] == 2
    assert json.loads(settings.sessionValue(WORKSPACE+".unsaved",""))["version"] == 2
    assert settings.sessionValue(WORKSPACE+".unsaved.v1","") == raw
    assert settings.value("workspaces.v1","") == named_raw
    converted = json.loads(settings.value("workspaces",""))
    assert converted["version"] == 2 and converted["items"][0]["name"] == "Preserved"
    assert converted["items"][0]["version"] == 2
    assert settings.sessionValue(WORKSPACE+".v1","") == raw
    assert "nav" not in json.dumps(json.loads(saved)["layout"]["main"])
    shiboken6.delete(window)
    window,dock = load_workspace(compiled)
    window.close()
    assert json.loads(settings.sessionValue(WORKSPACE,"")) == json.loads(saved)
    assert not compiled[3]


@pytest.mark.skipif(not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")
def test_stack_drag_keyboard_and_details(compiled):
    from test_quilt_music_panels import below
    from PySide6.QtCore import QPoint

    window, dock = load_workspace(compiled)
    window.resize(940,600)
    wait(100)

    def item(name):
        return next(i for i in below(window.contentItem()) if i.isVisible() and i.objectName() == name)

    def drag(name, dest):
        target = item(name)
        start = target.mapToScene(target.boundingRect().center()).toPoint()
        QTest.mousePress(window,Qt.LeftButton,Qt.NoModifier,start)
        for n in range(1,7):
            QTest.mouseMove(window,start+((dest-start)*n/6))
            wait(10)
        assert dock.property("drop").toVariant()["side"] == "tab"
        QTest.mouseRelease(window,Qt.LeftButton,Qt.NoModifier,dest)
        wait(80)

    drag("nav_Queue",QPoint(565,285))
    drag("nav_Albums",QPoint(565,285))
    assert dock.saveLayout().toVariant()["main"]["tabs"] == ["home","queue","albums"]
    item("switch-albums-queue").forceActiveFocus()
    QTest.keyClick(window,Qt.Key_Return)
    wait(60)
    assert item("queueView").isVisible()
    capture(window,"narrow-stack")
    assert len([i for i in below(window.contentItem()) if i.isVisible() and i.objectName().startswith("heading-")]) == 1
    dock.reset()
    QTest.keyClick(window,Qt.Key_I,Qt.ControlModifier)
    wait(100)
    assert item("infoPanel").isVisible() and window.property("viewIndex") == 18
    window.close()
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
    assert dock.saveLayout().toVariant()["main"]["current"] == "home"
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
