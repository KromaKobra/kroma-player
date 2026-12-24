"""Exercise chrome hit testing and route restoration with real QML controls."""
from pathlib import Path

import pytest
from PySide6.QtCore import QObject, QPoint, QPointF, QUrl, Qt
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent, qmlEngine
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
from test_album_search_rows import backend, _load
from nocturne_shell import edited
from test_tab_navigation import _call, trail
from conftest import gui_engine

GUI = Path(__file__).resolve().parents[1] / "gui"


def item(window, name):
    found = window.findChild(QQuickItem, name)
    assert found is not None, name
    return found


def click(window, control):
    point = control.mapToScene(QPointF(control.width() / 2, control.height() / 2))
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, point.toPoint())
    QTest.qWait(20)


@pytest.fixture
def chrome(qt_app):
    engine = QQmlApplicationEngine()
    gui_engine(engine)
    warnings = []
    engine.warnings.connect(lambda errors: warnings.extend(e.toString() for e in errors))
    engine.loadData(b'''
import QtQuick
import Quilt.Controls as C
import "components/shell"
C.ApplicationWindow {
    id: window
    width: 940; height: 400; visible: true
    frameless: true
    menuBar: PlayerMenuBar {
        id: bar
        objectName: "titleBar"
        leading: NavigationTools {
            objectName: "navigationTools"
            width: window.width - bar.trailingWidth
        }
        tools: C.IconButton { iconName: "panel" }
    }
}
''', QUrl.fromLocalFile(str(GUI / "title-bar-test.qml")))
    assert engine.rootObjects(), warnings
    window = engine.rootObjects()[0]
    # Let the compositor place the window before measuring movement.
    assert QTest.qWaitForWindowExposed(window)
    assert QTest.qWaitForWindowActive(window)
    QTest.qWait(100)
    qt_app.processEvents()
    yield window, qt_app
    assert not warnings, warnings
    window.close()
    del engine


def test_controls_and_search_do_not_start_window_drag(chrome):
    window, app = chrome
    position = window.position()
    click(window, item(window, "globalSearchField"))
    QTest.keyClick(window, Qt.Key_A)
    assert item(window, "globalSearchField").property("text") == "a"
    assert window.position() == position


def test_sidebar_header_is_draggable_and_double_click_maximizes(chrome):
    window, app = chrome
    point = QPointF(200, 32).toPoint()
    QTest.mouseDClick(window, Qt.LeftButton, Qt.NoModifier, point)
    QTest.qWait(150)
    assert item(window, "titleBar").property("maximized")
    assert not item(window, "resizeFrame").isVisible()
    maximize = item(window, "windowControls").childItems()[1]
    assert maximize.property("glyph") == "restore"
    click(window, maximize)
    QTest.qWait(150)
    assert not item(window, "titleBar").property("maximized")
    assert item(window, "resizeFrame").isVisible()


def test_window_controls(chrome):
    window, app = chrome
    minimize, maximize, close = item(window, "windowControls").childItems()
    click(window, minimize)
    QTest.qWait(100)
    # Wayland leaves minimization state private to the compositor.
    if app.platformName() != "wayland":
        assert window.visibility() == window.Visibility.Minimized
    window.showNormal()
    QTest.qWait(100)
    assert close.activeFocusOnTab()
    close.forceActiveFocus(Qt.TabFocusReason)
    QTest.keyClick(window, Qt.Key_Space)
    assert not window.isVisible()


def test_enter_presses_a_window_control(chrome):
    window, app = chrome
    maximize = item(window, "windowControls").childItems()[1]
    maximize.forceActiveFocus(Qt.TabFocusReason)
    for shown in (True, False):
        QTest.keyClick(window, Qt.Key_Return)
        QTest.qWait(150)
        assert item(window, "titleBar").property("maximized") == shown


def test_the_chrome_stays_without_the_frameless_flag(chrome):
    """On Windows native_window.py takes the flag off once the window is there."""
    window, app = chrome
    window.setFlags(window.flags() & ~Qt.FramelessWindowHint)
    QTest.qWait(100)
    frame, corners = item(window, "resizeFrame"), item(window, "windowCorners")
    assert not item(window, "titleBar").property("frameless")
    assert item(window, "windowControls").isVisible()
    assert frame.isVisible() and corners.isVisible()
    grips = [one for one in frame.childItems() if one.property("edges") is not None]
    assert len(grips) == 8 and all(grip.isVisible() for grip in grips)
    window.showMaximized()
    QTest.qWait(150)
    assert not frame.isVisible() and not corners.isVisible()
    window.showNormal()
    QTest.qWait(150)
    assert frame.isVisible() and corners.isVisible()


def test_the_corner_closes_a_maximized_window(chrome):
    window, app = chrome
    window.showMaximized()
    QTest.qWait(150)
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, QPoint(window.width() - 1, 0))
    assert not window.isVisible()


def test_window_controls_fill_the_bar(chrome):
    window, app = chrome
    controls = item(window, "windowControls").childItems()
    assert [control.height() for control in controls] == [48] * 3
    edges = [control.mapToScene(QPointF()).x() for control in controls]
    assert edges == [940 - 116, 940 - 80, 940 - 44]


@pytest.fixture
def wide(chrome):
    """A window with room for the whole search box."""
    window, app = chrome
    window.resize(1280, 400)
    QTest.qWait(100)
    return chrome


def outside(window):
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, QPoint(470, 300))


def test_the_search_box_opens_for_the_keyboard_and_closes_when_left(wide):
    window, app = wide
    pill, search = item(window, "searchPill"), item(window, "globalSearchField")
    # Its left end and the arrows stay where they are.
    left = pill.x()
    assert (pill.width(), pill.height()) == (168, 34)
    assert search.property("placeholderText") == "Search"
    click(window, search)
    assert search.hasActiveFocus()
    QTest.qWait(500)
    assert pill.width() == 420 and pill.x() == left
    assert search.property("placeholderText") == "Search music\u2026"
    outside(window)
    QTest.qWait(400)
    assert not search.hasActiveFocus() and pill.width() == 168


def test_the_search_box_stays_open_with_text(wide):
    window, app = wide
    pill, search = item(window, "searchPill"), item(window, "globalSearchField")
    click(window, search)
    QTest.keyClick(window, Qt.Key_A)
    outside(window)
    QTest.qWait(500)
    assert not search.hasActiveFocus() and pill.width() == 420
    # The clear button, which leaves the keyboard where it was.
    at = search.mapToScene(QPointF(search.width() - 12, search.height() / 2)).toPoint()
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, at)
    QTest.qWait(400)
    assert search.property("text") == "" and pill.width() == 168


def test_every_part_of_the_search_box_takes_the_press(chrome):
    window, app = chrome
    pill, search = item(window, "searchPill"), item(window, "globalSearchField")
    for x in (1, pill.width() - 2):
        QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, pill.mapToScene(QPointF(x, 17)).toPoint())
        assert search.hasActiveFocus(), x
        outside(window)
        QTest.qWait(400)


def test_text_from_elsewhere_opens_the_search_box(wide):
    window, app = wide
    item(window, "navigationTools").setProperty("searchText", "seven")
    QTest.qWait(500)
    assert item(window, "searchPill").width() == 420


def test_toolbar_fits_at_minimum_window_width_and_expanded_sidebar(chrome):
    window, app = chrome
    bar = item(window, "navigationTools")
    bar.setProperty("sidebarWidth", 360)
    app.processEvents()
    pill = item(window, "searchPill")
    minimize = item(window, "windowControls").childItems()[0]
    assert bar.height() == 48
    click(window, item(window, "globalSearchField"))
    QTest.qWait(500)
    assert pill.width() >= 180
    assert pill.x() + pill.width() + 60 <= minimize.mapToItem(bar, 0, 0).x()


@pytest.fixture
def application(qt_app, backend):
    from app.models.track import Artist, Track

    session = backend.get_service("db_session")
    second = Artist(name="Second artist")
    session.add(second)
    session.add(Track(title="Second track", duration_seconds=60, artists=[second]))
    session.commit()
    engine, window, warnings = _load(qt_app, backend)
    yield window, qt_app, backend, warnings
    window.close()
    del engine


def test_history_restores_specific_profiles_and_library_sections(application):
    window, app, registry, warnings = application
    artist = registry.get_service("artist_view_model")
    _call(window, app, "goLibrary", 2)
    _call(window, app, "openArtist", 1)
    _call(window, app, "openArtist", 2)
    _call(window, app, "step", -1)
    assert artist.artistId == 1
    _call(window, app, "step", 1)
    assert artist.artistId == 2
    _call(window, app, "step", -1)
    _call(window, app, "step", -1)
    assert window.property("viewIndex") == 4
    assert item(window, "navRail").property("libraryMode") == 2
    assert not warnings, [w.toString() for w in warnings]


def test_history_branches_and_stays_bounded(application):
    window, app, registry, warnings = application
    history = trail(window)
    history.setProperty("limit", 6)
    for index in [1, 4, 5, 0, 1, 4, 5, 0]:
        _call(window, app, "go", index)
    assert len(history.property("entries").toVariant()) == 6
    _call(window, app, "step", -1)
    _call(window, app, "step", -1)
    assert history.property("cursor") == 3
    _call(window, app, "go", 13)
    assert history.property("cursor") == 4
    assert not history.property("canGoForward")


def test_history_does_not_replace_unsaved_entity_edits(application):
    window, app, registry, warnings = application
    artist = registry.get_service("artist_edit_view_model")
    _call(window, app, "openArtist", 1)
    _call(window, app, "openArtist", 2)
    _call(window, app, "editArtist", 2)
    artist.name = "Unsaved artist"
    history = trail(window)
    cursor = history.property("cursor")
    _call(window, app, "step", -1)
    dialog = window.findChild(QObject, "unsavedDialog")
    assert dialog.property("visible")
    assert history.property("cursor") == cursor
    assert artist.artistId == 2 and artist.isDirty
    dialog.close()
    assert artist.name == "Unsaved artist"
    _call(window, app, "step", -1)
    dialog.discarded.emit()
    dialog.close()
    QTest.qWait(250)
    assert window.property("viewIndex") == 9
    assert artist.artistId == 2 and not artist.isDirty


def test_global_search_restores_text_and_search_keyboard_focus(application):
    window, app, registry, warnings = application
    _call(window, app, "go", 4)
    QTest.keyClick(window, Qt.Key_F, Qt.ControlModifier)
    app.processEvents()
    search = item(window, "globalSearchField")
    assert search.hasActiveFocus()
    for key in (Qt.Key_S, Qt.Key_E, Qt.Key_V):
        QTest.keyClick(window, key)
    assert search.property("text") == "sev"
    search_vm = registry.get_service("search_view_model")
    # Wait for the observable result, rather than racing the page's debounce
    # against a fixed sleep on a loaded CI host.
    for _ in range(100):
        if search_vm.rowCount() > 0:
            break
        QTest.qWait(20)
    assert window.property("viewIndex") == 2
    assert search_vm.rowCount() > 0, (search.property("text"), search_vm.kind)
    _call(window, app, "go", 4)
    item(window, "navigationTools").searchAccepted.emit("seven")
    _call(window, app, "step", -1)
    _call(window, app, "step", -1)
    assert search.property("text") == "sev"
    _call(window, app, "go", 4)
    QTest.keyClick(window, Qt.Key_F, Qt.ControlModifier)
    QTest.keyClick(window, Qt.Key_A, Qt.ControlModifier)
    QTest.keyClick(window, Qt.Key_S)
    QTest.qWait(300)
    assert search.property("text") == "s"
    assert not warnings, [w.toString() for w in warnings]


def test_find_opens_the_search_box_and_escape_closes_it(application):
    window, app, registry, warnings = application
    pill = item(window, "searchPill")
    QTest.keyClick(window, Qt.Key_F, Qt.ControlModifier)
    QTest.qWait(500)
    assert pill.width() == 420
    QTest.keyClick(window, Qt.Key_Escape)
    QTest.qWait(400)
    assert not item(window, "globalSearchField").hasActiveFocus() and pill.width() == 168
    assert not warnings, [w.toString() for w in warnings]


def test_reduced_motion_opens_the_search_box_at_once(application):
    window, app, registry, warnings = application
    probe = QQmlComponent(qmlEngine(window))
    probe.setData(b"import QtQuick\nimport App\nQtObject { Component.onCompleted: Appearance.reducedMotion = true }", QUrl())
    assert probe.create() is not None, probe.errorString()
    QTest.keyClick(window, Qt.Key_F, Qt.ControlModifier)
    app.processEvents()
    assert item(window, "searchPill").width() == 420


def test_navigation_material_reaches_header_and_follows_panel_width(application):
    window, app, registry, warnings = application
    surface, panel = item(window, "navigationSurface"), item(window, "navRail")
    assert surface.y() == 0
    assert panel.mapToScene(QPointF()).y() == 48
    assert surface.width() == panel.width()


def test_history_restores_track_editors_and_albums(application):
    window, app, registry, warnings = application
    _call(window, app, "go", 4)
    _call(window, app, "editTrack", 1)
    _call(window, app, "openAlbum", 1)
    assert not edited(window)
    _call(window, app, "step", -1)
    assert edited(window) == ("songs", "track", 1)
    _call(window, app, "step", 1)
    assert not edited(window)
    _call(window, app, "openAlbum", 1)
    _call(window, app, "openAlbum", 2)
    _call(window, app, "step", -1)
    assert registry.get_service("album_view_model").albumId == 1
    assert registry.get_service("album_tracks_view_model").albumId == 1


def test_a_removed_artist_in_history_is_passed_over(application):
    from app.models.track import Artist

    window, app, registry, warnings = application
    _call(window, app, "goLibrary", 2)
    _call(window, app, "openArtist", 2)
    _call(window, app, "openArtist", 1)
    session = registry.get_service("db_session")
    removed = session.get(Artist, 2)
    session.delete(removed)
    session.commit()
    _call(window, app, "step", -1)
    assert window.property("viewIndex") == 4
    _call(window, app, "step", 1)
    assert window.property("viewIndex") == 9
    assert registry.get_service("artist_view_model").artistId == 1
