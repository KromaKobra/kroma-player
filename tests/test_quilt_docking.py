"""Exercise the compiled three-panel preview through real Qt input."""
import json

from PySide6.QtCore import QCoreApplication, QEvent, QPoint, Qt
from PySide6.QtGui import QTouchEvent
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
import pytest
import shiboken6

from test_gui_bundle import rcc  # noqa: F401
from test_quilt_theme import load_script, needs_quilt

pytestmark = needs_quilt
script = load_script()


@pytest.fixture
def preview(qt_app, rcc, tmp_path):  # noqa: F811
    engine, window = script.build_engine(tmp_path, dock=True)
    prefs = script.theme_prefs(engine)
    original = prefs.property("reducedMotion")
    prefs.setProperty("reducedMotion", True)
    window.requestActivate()
    assert QTest.qWaitForWindowActive(window)
    yield window, prefs
    prefs.setProperty("reducedMotion", original)
    window.close()
    shiboken6.delete(engine)


def item(window, name):
    return window.findChild(QQuickItem, name)


def widths(window):
    QTest.qWait(30)
    return [item(window, name).width() if item(window, name).isVisible() else 0
            for name in ("nav", "main", "details")]


def drag(window, edge, delta, cancel=False):
    start = script.scene_rect(item(window, edge)).center().toPoint()
    end = start + QPoint(delta, 0)
    QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, start)
    QTest.mouseMove(window, end)
    assert window.property("moving")
    if cancel:
        QTest.keyClick(window, Qt.Key_Escape)
    QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, end)
    assert not window.property("moving")


def test_row_and_edit(preview):
    window, _ = preview
    assert widths(window) == [240, 1040, 0]
    QTest.keyClick(window, Qt.Key_I, Qt.ControlModifier)
    assert widths(window) == [240, 720, 320]
    # One divider pixel on each seam, with the normal fills on either side.
    image = window.grabWindow()
    for x in (240, 960):
        def pixel(offset):
            return image.pixelColor(QPoint(x + offset, 300) * window.effectiveDevicePixelRatio())
        assert pixel(-2) == pixel(-1) != pixel(0) != pixel(1) == pixel(2)
    layout = window.snapshot()
    height = item(window, "main").height()
    for _ in range(3):
        QTest.keyClick(window, Qt.Key_F6)
        assert widths(window) == [240, 720, 320]
        assert item(window, "main").height() < height
        QTest.keyClick(window, Qt.Key_F6)
        assert widths(window) == [240, 720, 320]
        assert item(window, "main").height() == height
        assert window.snapshot() == layout
    window.setWidth(940)
    assert widths(window) == [240, 380, 320]
    drag(window, "leftEdge", 120)
    assert widths(window) == [320, 380, 240]
    drag(window, "rightEdge", -160)
    assert widths(window) == [320, 380, 240]
    window.setWidth(1280)
    assert widths(window) == [320, 720, 240]


@pytest.mark.parametrize("edge,index,sign,initial,boundary,closed,minimum,key", [
    ("leftEdge", 0, 1, 240, 140, 64, 200, Qt.Key_B),
    ("rightEdge", 2, -1, 320, 156, 0, 240, Qt.Key_I),
])
def test_edges(preview, edge, index, sign, initial, boundary, closed, minimum, key):
    window, _ = preview
    window.toggleDetails()
    assert widths(window)[index] == initial
    drag(window, edge, sign * 30, cancel=True)
    assert widths(window)[index] == initial
    drag(window, edge, sign * 30)
    preferred = initial + 30
    assert widths(window)[index] == preferred
    drag(window, edge, sign * (boundary - preferred))
    assert widths(window)[index] == closed
    QTest.keyClick(window, key, Qt.ControlModifier)
    assert widths(window)[index] == preferred
    QTest.keyClick(window, key, Qt.ControlModifier)
    assert widths(window)[index] == closed
    drag(window, edge, sign * 63)
    assert widths(window)[index] == closed
    drag(window, edge, sign * 64)
    assert widths(window)[index] == minimum


def test_spring(preview):
    window, prefs = preview
    prefs.setProperty("reducedMotion", False)
    for expected in (320, 0):
        window.toggleDetails()
        assert window.property("moving")
        for _ in range(100):
            QTest.qWait(20)
            if not window.property("moving"):
                break
        assert not window.property("moving")
        assert widths(window)[2] == expected


def test_locked_group(preview):
    window, _ = preview
    window.setProperty("editing", True)
    window.groupDetails()
    window.setProperty("editing", False)
    assert not window.property("standard")
    widths(window)
    for _ in range(10):
        QTest.keyClick(window, Qt.Key_Tab)
        QTest.keyClick(window, Qt.Key_Right)
        if item(window, "details").isVisible():
            break
    assert item(window, "details").isVisible()
    QTest.keyClick(window, Qt.Key_Home)
    assert item(window, "main").isVisible()
    rect = script.scene_rect(item(window, "main"))
    tab = rect.topLeft().toPoint() + QPoint(24, -15)
    layout = window.snapshot()
    QTest.mouseClick(window, Qt.MiddleButton, Qt.NoModifier, tab)
    QTest.mouseDClick(window, Qt.LeftButton, Qt.NoModifier, tab)
    QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, tab)
    QTest.mouseMove(window, QPoint(100, 250))
    QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, QPoint(100, 250))
    assert window.snapshot() == layout
    assert script.scene_rect(item(window, "main")) == rect
    start = QPoint(int(rect.left()), 300)
    QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, start)
    end = start + QPoint(60, 0)
    QTest.mouseMove(window, end)
    assert item(window, "dock").property("resizing") and window.property("moving")
    QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, end)
    assert not window.property("moving")
    resized = widths(window)[0]
    assert resized > start.x()
    window.toggleDetails()
    assert "details" in json.loads(window.snapshot())["closed"]
    assert widths(window)[0] == resized
    window.toggleDetails()
    assert "details" in json.loads(window.snapshot())["main"]["row"][1]["tabs"]


def test_reset_after_group(preview):
    window, _ = preview
    window.setProperty("editing", True)
    window.groupDetails()
    assert widths(window)[0] > 0
    window.resetRow()
    assert window.property("standard")
    assert widths(window) == [240, 720, 320]
    window.toggleDetails()
    assert widths(window) == [240, 1040, 0]
    window.resetRow()
    assert widths(window) == [240, 1040, 0]


def test_split_cancel(preview):
    window, _ = preview
    window.setProperty("editing", True)
    window.groupDetails()
    start = QPoint(int(widths(window)[0]), 300)

    device = QTest.createTouchDevice()
    touch = QTest.touchEvent(window, device, False)
    touch.press(0, start, window).commit()
    touch.move(0, start + QPoint(60, 0), window).commit()
    QTest.qWait(80)
    assert window.property("moving")
    QCoreApplication.sendEvent(window, QTouchEvent(QEvent.TouchCancel, device))
    assert not window.property("moving")
