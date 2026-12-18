"""The candidate shell in a compiled Nocturne bundle over a disposable library."""
import shutil

from PySide6.QtCore import QPointF, Qt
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
from test_gui_bundle import rcc  # noqa: F401
from test_tile_size import backend  # noqa: F401


@pytest.fixture
def compiled(backend, rcc, tmp_path, request):  # noqa: F811
    bundle = tmp_path / "nocturne.kpi"
    source = bundled_gui_source("nocturne")
    if getattr(request, "param", None) == "missing":
        # Native modules may already be registered by another engine. Give
        # only the optional shell an unresolvable import in this test copy.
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
    engine.setInitialProperties({"quiltShell": True})
    warnings = []
    engine.warnings.connect(lambda group: warnings.extend(w.toString() for w in group))
    try:
        yield engine, resolved, backend.get_service("settings_view_model"), warnings
    finally:
        shiboken6.delete(engine)
        unmount(bundle, resolved.mount_root)


@pytest.mark.parametrize("compiled", ["missing"], indirect=True)
def test_missing_runtime_returns_to_fixed_shell(compiled):
    engine, resolved, _, warnings = compiled
    assert _load_gui(engine, resolved)
    window, = engine.rootObjects()
    assert QTest.qWaitForWindowExposed(window)
    assert not window.property("quiltShell")
    assert not window.findChildren(QQuickItem, "nocturneDock")
    view, = window.findChildren(QQuickItem, "contentArea")
    assert view.isVisible() and view.width() == window.width() - 240
    assert any("Quilt" in message for message in warnings)
    window.close()


@pytest.mark.skipif(not (runtime_root() / "Quilt").exists(), reason="run scripts/build-quilt")
def test_compiled_shell_restores_one_locked_row(compiled):
    engine, resolved, settings, warnings = compiled
    settings.setValue("reducedMotion", True)
    for key, value in dict(sidebarWidth=300, sidebarCollapsed=True, infoOpen=True,
                           infoWidth=420, width=1280, height=780).items():
        settings.setSessionValue(f"window.{key}", value)
    assert _load_gui(engine, resolved)
    window, = engine.rootObjects()
    window.requestActivate()
    assert QTest.qWaitForWindowActive(window)
    dock, = window.findChildren(QQuickItem, "nocturneDock")
    assert not dock.property("allowPopOut")
    views = []
    for name, panel in (("navRail", "nav"), ("contentArea", "main"), ("infoPanel", "details")):
        view, = window.findChildren(QQuickItem, name)
        views.append(view)
        host = view.parentItem()
        assert host.property("panelId") == panel
        assert not any(host.property(prop) for prop in ("closable", "movable", "floatable"))
        assert view.mapToScene(QPointF()).y() == 64
        assert view.height() == 630

    def sizes():
        QTest.qWait(40)
        return [view.width() for view in views]

    assert sizes() == [64, 796, 420]
    assert views[1].hasActiveFocus(), window.activeFocusItem()
    QTest.keyClick(window, Qt.Key_B, Qt.ControlModifier)
    assert sizes() == [300, 560, 420]
    window.resize(940, 600)
    assert sizes() == [300, 380, 260]
    window.resize(1280, 780)
    assert sizes() == [300, 560, 420]
    QTest.keyClick(window, Qt.Key_I, Qt.ControlModifier)
    assert sizes() == [300, 980, 0]
    assert not views[2].parentItem().property("isOpen")
    QTest.keyClick(window, Qt.Key_I, Qt.ControlModifier)
    assert sizes() == [300, 560, 420]
    assert views[2].isVisible()
    window.close()
    assert settings.sessionValue("window.infoWidth", 0) == 420
    assert not settings.sessionValue("window.sidebarCollapsed", True)
    assert not warnings


@pytest.mark.skipif(not (runtime_root() / "Quilt").exists(), reason="run scripts/build-quilt")
def test_page_margin_drag_keeps_selection_and_escape_clears_it(compiled):
    from PySide6.QtCore import QObject, QPoint

    engine, resolved, settings, warnings = compiled
    settings.setValue("reducedMotion", True)
    assert _load_gui(engine, resolved)
    window, = engine.rootObjects()
    window.requestActivate()
    assert QTest.qWaitForWindowActive(window)
    rail = window.findChild(QQuickItem, "navRail")
    rail.libraryNavigated.emit(0)
    QTest.qWait(250)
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
