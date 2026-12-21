"""Exercise chrome hit testing and route restoration with real QML controls."""
from pathlib import Path

import pytest
from PySide6.QtCore import QObject, QPointF, QUrl, Qt
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
from test_album_search_rows import backend, _load
from test_tab_navigation import _call
from conftest import gui_engine

GUI = Path(__file__).resolve().parents[1] / "gui" / "nocturne"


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
    property int backCount: 0
    menuBar: PlayerMenuBar {
        objectName: "titleBar"
        leading: NavigationTools {
            objectName: "navigationTools"
            width: window.width - 186
            canGoBack: true
            onBackRequested: window.backCount++
        }
        trailing: C.IconButton { iconName: "panel" }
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
    click(window, item(window, "navigationBackButton"))
    assert window.property("backCount") == 1
    click(window, item(window, "globalSearchField"))
    QTest.keyClick(window, Qt.Key_A)
    assert item(window, "globalSearchField").property("text") == "a"
    assert window.position() == position
    assert not item(window, "navigationForwardButton").isEnabled()


def test_sidebar_header_is_draggable_and_double_click_maximizes(chrome):
    window, app = chrome
    point = QPointF(200, 32).toPoint()
    QTest.mouseDClick(window, Qt.LeftButton, Qt.NoModifier, point)
    QTest.qWait(150)
    assert item(window, "titleBar").property("maximized")
    assert not item(window, "resizeFrame").isVisible()
    maximize = item(window, "windowButtons").childItems()[1]
    assert maximize.property("glyph") == "restore"
    click(window, maximize)
    QTest.qWait(150)
    assert not item(window, "titleBar").property("maximized")
    assert item(window, "resizeFrame").isVisible()


def test_window_controls(chrome):
    window, app = chrome
    minimize, maximize, close = item(window, "windowButtons").childItems()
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


def test_toolbar_fits_at_minimum_window_width_and_expanded_sidebar(chrome):
    window, app = chrome
    bar = item(window, "navigationTools")
    bar.setProperty("sidebarWidth", 360)
    app.processEvents()
    search = item(window, "globalSearchField")
    minimize = item(window, "windowButtons").childItems()[0]
    assert bar.height() == 64
    assert search.width() >= 180
    assert search.x() + search.width() + 60 <= minimize.mapToItem(bar, 0, 0).x()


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
    artist = registry.get_service("artist_edit_view_model")
    _call(window, app, "goLibrary", 2)
    _call(window, app, "openArtist", 1)
    _call(window, app, "openArtist", 2)
    history = item(window, "contentArea").property("history")
    cursor = history.property("cursor")
    _call(window, app, "visitHistory", cursor - 1)
    assert artist.artistId == 1
    _call(window, app, "visitHistory", cursor)
    assert artist.artistId == 2
    _call(window, app, "visitHistory", cursor - 2)
    assert window.property("viewIndex") == 4
    assert item(window, "navRail").property("libraryMode") == 2
    assert not warnings, [w.toString() for w in warnings]


def test_history_branches_and_stays_bounded(application):
    window, app, registry, warnings = application
    # Each destination has its own history and inherits the browsing trail.
    content = item(window, "contentArea")
    for index in [1, 4, 5, 0, 1, 4, 5, 0]:
        _call(window, app, "go", index)
        content.property("history").setProperty("limit", 6)
    assert len(content.property("history").property("entries").toVariant()) == 6
    _call(window, app, "visitHistory", 3)
    _call(window, app, "go", 13)
    history = content.property("history")
    assert history.property("cursor") == 4
    assert not history.property("canGoForward")


def test_history_does_not_replace_unsaved_entity_edits(application):
    window, app, registry, warnings = application
    artist = registry.get_service("artist_edit_view_model")
    _call(window, app, "openArtist", 1)
    _call(window, app, "openArtist", 2)
    _call(window, app, "editArtist", 2)
    artist.name = "Unsaved artist"
    history = item(window, "contentArea").property("history")
    cursor = history.property("cursor")
    _call(window, app, "visitHistory", cursor - 2)
    dialog = window.findChild(QObject, "closeGuard")
    assert dialog.property("visible")
    assert history.property("cursor") == cursor
    assert artist.artistId == 2 and artist.isDirty
    dialog.close()
    assert artist.name == "Unsaved artist"
    _call(window, app, "visitHistory", cursor - 2)
    dialog.confirmed.emit()
    dialog.close()
    assert artist.artistId == 1 and not artist.isDirty


def test_global_search_restores_text_and_search_keyboard_focus(application):
    window, app, registry, warnings = application
    _call(window, app, "go", 4)
    QTest.keyClick(window, Qt.Key_F, Qt.ControlModifier)
    app.processEvents()
    search = item(window, "globalSearchField")
    assert search.property("inputFocus")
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
    history = item(window, "contentArea").property("history")
    cursor = history.property("cursor")
    _call(window, app, "go", 4)
    item(window, "navigationTools").searchAccepted.emit("seven")
    _call(window, app, "visitHistory", cursor)
    assert search.property("text") == "sev"
    _call(window, app, "go", 4)
    QTest.keyClick(window, Qt.Key_F, Qt.ControlModifier)
    QTest.keyClick(window, Qt.Key_A, Qt.ControlModifier)
    QTest.keyClick(window, Qt.Key_S)
    QTest.qWait(300)
    assert search.property("text") == "s"
    assert not warnings, [w.toString() for w in warnings]


def test_navigation_material_reaches_header_and_follows_panel_width(application):
    window, app, registry, warnings = application
    surface, panel = item(window, "navigationSurface"), item(window, "navRail")
    assert surface.y() == 0
    assert panel.mapToScene(QPointF()).y() == 64
    assert surface.width() == panel.width()


def test_history_restores_track_editors_and_albums(application):
    window, app, registry, warnings = application
    _call(window, app, "editTrack", 1)
    _call(window, app, "editTrack", 2)
    history = item(window, "contentArea").property("history")
    track_cursor = history.property("cursor")
    _call(window, app, "visitHistory", track_cursor - 1)
    assert registry.get_service("track_edit_view_model").trackId == 1
    _call(window, app, "visitHistory", track_cursor)
    _call(window, app, "openAlbum", 1)
    _call(window, app, "openAlbum", 2)
    history = item(window, "contentArea").property("history")
    _call(window, app, "visitHistory", history.property("cursor") - 1)
    assert registry.get_service("album_edit_view_model").albumId == 1
    assert registry.get_service("album_tracks_view_model").albumId == 1


def test_removed_history_item_keeps_current_route_and_profile(application):
    from app.models.track import Artist

    window, app, registry, warnings = application
    _call(window, app, "openArtist", 2)
    _call(window, app, "openArtist", 1)
    history = item(window, "contentArea").property("history")
    cursor = history.property("cursor")
    session = registry.get_service("db_session")
    removed = session.get(Artist, 2)
    session.delete(removed)
    session.commit()
    _call(window, app, "visitHistory", cursor - 1)
    assert history.property("cursor") == cursor - 1
    assert window.property("viewIndex") == 9
    assert registry.get_service("artist_edit_view_model").artistId == 1


def test_history_popup_supports_keyboard_destination_selection(application):
    window, app, registry, warnings = application
    _call(window, app, "go", 4)
    _call(window, app, "go", 5)
    click(window, item(window, "navigationHistoryButton"))
    popup = window.findChild(QObject, "navigationHistoryPopup")
    assert popup.property("visible")
    QTest.keyClick(window, Qt.Key_Down)
    QTest.keyClick(window, Qt.Key_Return)
    app.processEvents()
    assert window.property("viewIndex") == 4
    assert not popup.property("visible")
    assert not warnings, [w.toString() for w in warnings]
