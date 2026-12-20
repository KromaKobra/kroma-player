"""Native wheel behavior plus the missing Wayland finger-release contract."""
from pathlib import Path
import time

import pytest
from PySide6.QtCore import QCoreApplication, QEvent, QMetaObject, QObject, QPoint, QPointF, Qt, QUrl, Q_ARG
from PySide6.QtGui import QInputDevice, QPointingDevice, QWheelEvent
from PySide6.QtQml import QQmlApplicationEngine
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
from shiboken6 import delete

from app.gui.scroll_gesture import ScrollGestureController, configure_wheel_scrolling


@pytest.fixture(params=['list', 'grid'])
def scrolling(qt_app, request):
    directory = Path(__file__).resolve().parents[1] / 'gui/nocturne'
    grid = request.param == 'grid'
    view = 'LibraryGrid' if grid else 'LibraryList'
    native = 'GridView' if grid else 'ListView'
    geometry = 'cellWidth: 150; cellHeight: 150' if grid else ''
    library_geometry = 'tileSize: 150; labelHeight: 0' if grid else 'rowHeight: 50'
    qml = '''
import QtQuick
import QtQuick.Controls
import Nocturne
import "components/library"
import "components/tracks"
Window {
    width: 700; height: 420; visible: true
    property int clicks: 0
    property int doubles: 0
    ListModel { id: rows }
    function setRowCount(count) {
        rows.clear()
        for (var i = 0; i < count; ++i) rows.append({title: "Track " + i})
    }
    Component.onCompleted: setRowCount(400)
    Window {
      width: 340; height: 420; visible: true
      NATIVE {
        id: reference; objectName: "reference"
        x: 20; y: 80; width: 300; height: 320
        model: rows; clip: true; GEOMETRY
        maximumFlickVelocity: 6000; flickDeceleration: 3000
        boundsBehavior: Flickable.StopAtBounds
        delegate: Item { width: 150; height: ROWHEIGHT }
      }
    }
    VIEW {
        id: view; objectName: "view"
        x: 360; y: 80; width: 300; height: 320
        model: rows; LIBRARY_GEOMETRY
        boundsBehavior: Flickable.StopAtBounds
        delegate: Item {
            width: 150; height: ROWHEIGHT
            MouseArea {
                anchors.fill: parent
                onClicked: clicks += 1
                onDoubleClicked: doubles += 1
            }
        }
    }
    TrackColumnHeader {
        objectName: "header"
        x: view.x; y: 20; width: view.width; height: 30
        target: view
    }
}
'''.replace('NATIVE', native).replace('VIEW', view).replace(
        'LIBRARY_GEOMETRY', library_geometry).replace('GEOMETRY', geometry).replace(
        'ROWHEIGHT', '150' if grid else '50')
    engine = QQmlApplicationEngine()
    engine.addImportPath(str(directory))
    warnings = []
    engine.warnings.connect(lambda entries: warnings.extend(w.toString() for w in entries))
    engine.loadData(qml.encode(), QUrl.fromLocalFile(str(directory / '__native_scroll.qml')))
    assert engine.rootObjects(), warnings
    window = engine.rootObjects()[0]
    reference = window.findChild(QQuickItem, 'reference')
    reference_window = reference.window()
    view = window.findChild(QQuickItem, 'view')
    header = window.findChild(QQuickItem, 'header')
    QTest.qWait(60)
    for item in (reference, view):
        item.setProperty('contentY', 5000)
    touchpad = QPointingDevice(
        'test touchpad', 987, QInputDevice.DeviceType.TouchPad,
        QPointingDevice.PointerType.Finger, QInputDevice.Capability.Position, 2, 0)
    touchpad.reference = QPointingDevice(
        "reference touchpad", 988, QInputDevice.DeviceType.TouchPad,
        QPointingDevice.PointerType.Finger, QInputDevice.Capability.Position, 2, 0)
    yield window, reference, view, header, touchpad
    reference_window.close()
    window.close()
    delete(engine)
    assert not warnings, warnings


def wheel(window, item, *, angle=0, pixels=0, phase=Qt.NoScrollPhase,
          device=None, inverted=False, modifiers=Qt.NoModifier, source=None,
          timestamp=None, x_pixels=0, x_angle=0):
    point = item.mapToScene(QPointF(60, item.height() / 2))
    event = QWheelEvent(
        point, window.mapToGlobal(point), QPoint(x_pixels, pixels), QPoint(x_angle, angle),
        Qt.NoButton, modifiers, phase, inverted,
        source if source is not None else (
            Qt.MouseEventSynthesizedBySystem if device else Qt.MouseEventNotSynthesized),
        device or QPointingDevice.primaryPointingDevice())
    event.setTimestamp(timestamp if timestamp is not None else int(time.monotonic() * 1000))
    QCoreApplication.sendEvent(window, event)
    return event


def paired(scrolling, *, over_header=False, **kwargs):
    window, reference, view, header, _ = scrolling
    reference_kwargs = dict(kwargs)
    if kwargs.get("device"):
        reference_kwargs["device"] = kwargs["device"].reference
    wheel(reference.window(), reference, **reference_kwargs)
    wheel(window, header if over_header else view, **kwargs)
    QTest.qWait(20)


def assert_native(scrolling):
    _, reference, view, _, _ = scrolling
    QTest.qWait(450)
    expected = reference.property('contentY')
    actual = view.property('contentY')
    assert actual == pytest.approx(expected, abs=1)
    QTest.qWait(400)
    assert view.property('contentY') == pytest.approx(actual, abs=0.5)
    return actual


@pytest.mark.parametrize('pixels', [0, -15, -120])
@pytest.mark.parametrize('over_header', [False, True])
def test_mouse_notch_with_or_without_driver_pixel_delta(scrolling, pixels, over_header):
    paired(scrolling, over_header=over_header, angle=-120, pixels=pixels)
    position = assert_native(scrolling)
    assert 5000 < position < 5300, 'one notch must not launch a long coast'


@pytest.mark.parametrize('over_header', [False, True])
def test_fractional_wheel_burst_and_reversal(scrolling, over_header):
    for angle in (-40, -40, -40, -120, -120, 120, 120):
        paired(scrolling, over_header=over_header, angle=angle)
    assert_native(scrolling)


@pytest.mark.parametrize('over_header', [False, True])
def test_trackpad_phases_momentum_then_mouse(scrolling, over_header):
    device = scrolling[-1]
    for phase, pixels in [(Qt.ScrollBegin, 0), (Qt.ScrollUpdate, -20),
                          (Qt.ScrollUpdate, -30), (Qt.ScrollUpdate, -35),
                          (Qt.ScrollUpdate, -25), (Qt.ScrollMomentum, -16),
                          (Qt.ScrollMomentum, -8), (Qt.ScrollMomentum, -3),
                          (Qt.ScrollEnd, 0)]:
        paired(scrolling, over_header=over_header, pixels=pixels, angle=-120 if pixels else 0, phase=phase, device=device)
    position = assert_native(scrolling)
    assert position > 5000, 'the touchpad sequence must actually scroll'
    paired(scrolling, over_header=over_header, angle=120)
    assert assert_native(scrolling) < position


@pytest.mark.parametrize('inverted', [False, True])
def test_platform_direction_is_preserved(scrolling, inverted):
    paired(scrolling, over_header=True, angle=-120, inverted=inverted)
    assert_native(scrolling)


@pytest.mark.parametrize('target_state', ['visible', 'enabled', 'interactive'])
def test_header_does_not_scroll_inactive_target(scrolling, target_state):
    window, _, view, header, _ = scrolling
    view.setProperty(target_state, False)
    wheel(window, header, angle=-120)
    QTest.qWait(450)
    assert view.property('contentY') == 5000


def test_empty_short_and_resized_content(scrolling):
    window, reference, view, _, _ = scrolling
    QMetaObject.invokeMethod(window, 'setRowCount', Q_ARG('QVariant', 1))
    for item in (reference, view):
        item.setProperty('contentY', 0)
    QTest.qWait(30)
    paired(scrolling, over_header=True, angle=-120)
    assert assert_native(scrolling) == 0
    QMetaObject.invokeMethod(window, 'setRowCount', Q_ARG('QVariant', 400))
    for item in (reference, view):
        item.setProperty('height', 200)
    QTest.qWait(30)
    paired(scrolling, over_header=True, angle=-120)
    assert assert_native(scrolling) > 0
    QMetaObject.invokeMethod(window, 'setRowCount', Q_ARG('QVariant', 0))
    QTest.qWait(30)
    paired(scrolling, angle=-120)
    assert assert_native(scrolling) == 0


class WheelRecorder(QObject):
    def __init__(self, item):
        super().__init__(item)
        self.events = []
        item.installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Wheel:
            self.events.append((event.pixelDelta(), event.angleDelta(), event.phase(),
                                event.timestamp(), event.pointingDevice(), event.source(),
                                event.inverted(), event.modifiers(), event.position()))
        return False


@pytest.mark.parametrize('sticky', [False, True])
def test_header_forwards_complete_event_exactly_once(scrolling, sticky):
    window, _, view, header, device = scrolling
    if sticky:
        header.setY(view.y())
        header.setZ(1)
    recorder = WheelRecorder(view)
    for phase, pixels in [(Qt.ScrollBegin, 0), (Qt.ScrollUpdate, -25),
                          (Qt.ScrollMomentum, -7), (Qt.ScrollEnd, 0)]:
        original = wheel(window, header, pixels=pixels, angle=-15 if pixels else 0,
                         phase=phase, device=device, inverted=True, modifiers=Qt.ShiftModifier)
        assert len(recorder.events) == 1
        pixel, angle, actual_phase, timestamp, actual_device, source, inverted, modifiers, pos = recorder.events.pop()
        assert (pixel, angle, actual_phase, timestamp, actual_device, source, inverted, modifiers) == (
            original.pixelDelta(), original.angleDelta(), phase, original.timestamp(), device,
            original.source(), True, Qt.ShiftModifier)
        assert pos == QPointF(60, header.height() / 2 if sticky else 0)
        QTest.qWait(20)


def test_click_and_double_click_after_wheel(scrolling):
    window, _, view, _, _ = scrolling
    wheel(window, view, angle=-120)
    QTest.qWait(400)
    point = view.mapToScene(QPointF(60, 60)).toPoint()
    QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, point)
    assert window.property('clicks') == 1
    QTest.mouseDClick(window, Qt.LeftButton, Qt.NoModifier, point)
    assert window.property('doubles') == 1


@pytest.mark.parametrize('bottom', [False, True])
def test_wheel_stops_at_viewport_boundaries(scrolling, bottom):
    _, reference, view, _, _ = scrolling
    for item in (reference, view):
        origin = item.property('originY')
        end = origin + item.property('contentHeight') - item.height()
        item.setProperty('contentY', end - 10 if bottom else origin + 10)
    paired(scrolling, over_header=True, angle=-120 if bottom else 120)
    position = assert_native(scrolling)
    expected = (view.property('originY') + view.property('contentHeight') - view.height()
                if bottom else view.property('originY'))
    assert position == pytest.approx(expected, abs=0.5)


def test_lyrics_ctrl_wheel_zooms_while_plain_wheel_scrolls(qt_app):
    directory = Path(__file__).resolve().parents[1] / 'gui/nocturne'
    engine = QQmlApplicationEngine()
    engine.addImportPath(str(directory))
    warnings = []
    engine.warnings.connect(lambda entries: warnings.extend(w.toString() for w in entries))
    engine.loadData(b'''
import QtQuick
import "components/playback"
Window {
    width: 600; height: 400; visible: true
    ListModel {
        id: rows
        ListElement { words: "one"; time: "00:10.00" }
        ListElement { words: "two"; time: "00:16.00" }
        ListElement { words: "three"; time: "00:24.00" }
    }
    LyricsTimeline {
        objectName: "timeline"; anchors.fill: parent
        model: rows; seconds: [10, 16, 24]; extent: 29; pxPerSec: 100
    }
}
''', QUrl.fromLocalFile(str(directory / '__wheel_zoom.qml')))
    assert engine.rootObjects(), warnings
    window = engine.rootObjects()[0]
    timeline = window.findChild(QQuickItem, 'timeline')
    flick = window.findChild(QQuickItem, 'lyricsTimelineFlick')
    QTest.qWait(60)
    QMetaObject.invokeMethod(timeline, '_setContentY', Q_ARG('QVariant', 200))
    moment = (flick.property('contentY') + flick.height() / 2) / 100
    wheel(window, flick, angle=120, modifiers=Qt.ControlModifier)
    QTest.qWait(400)
    assert timeline.property('pxPerSec') == pytest.approx(125)
    assert (flick.property('contentY') + flick.height() / 2) / 125 == pytest.approx(moment, abs=0.02)
    assert timeline.property('follow') is True

    before = flick.property('contentY')
    wheel(window, flick, angle=-120)
    QTest.qWait(400)
    assert timeline.property('pxPerSec') == pytest.approx(125)
    assert flick.property('contentY') > before
    assert timeline.property('follow') is False
    window.close()
    delete(engine)
    assert not warnings, warnings


@pytest.fixture
def wayland(scrolling, monkeypatch):
    # Exercise real wheel delivery offscreen without needing a desktop window.
    monkeypatch.setattr(ScrollGestureController, '_needs_release_flick', staticmethod(lambda: True))
    return scrolling


def finger_gesture(scrolling, *, deltas=(-20, -25, -30, -30), over_header=False,
                   mouse_seat=False, pause=0, end=True, horizontal=False):
    window, _, view, header, touchpad = scrolling
    item = header if over_header else view
    device = None if mouse_seat else touchpad
    stamp = int(time.monotonic() * 1000)
    wheel(window, item, phase=Qt.ScrollBegin, device=device,
          source=Qt.MouseEventNotSynthesized, timestamp=stamp)
    for delta in deltas:
        stamp += 20
        wheel(window, item, phase=Qt.ScrollUpdate, device=device,
              source=Qt.MouseEventSynthesizedBySystem, timestamp=stamp,
              pixels=0 if horizontal else delta, x_pixels=delta if horizontal else 0,
              angle=0 if horizontal else delta * 3, x_angle=delta * 3 if horizontal else 0)
        QTest.qWait(20)
    if end:
        wheel(window, item, phase=Qt.ScrollEnd, device=device,
              source=Qt.MouseEventNotSynthesized, timestamp=stamp + pause)
    return item


@pytest.mark.parametrize('over_header', [False, True])
@pytest.mark.parametrize('mouse_seat', [False, True])
def test_wayland_release_without_platform_momentum_coasts(wayland, over_header, mouse_seat):
    window, _, view, _, _ = wayland
    finger_gesture(wayland, over_header=over_header, mouse_seat=mouse_seat)
    released = view.property('contentY')
    assert 5050 < released < 5200, 'finger pixels should move the content directly'
    QTest.qWait(100)
    assert view.property('contentY') > released + 50
    assert view.property('moving')
    QTest.qWait(650)
    settled = view.property('contentY')
    assert not view.property('moving')
    QTest.qWait(80)
    assert view.property('contentY') == pytest.approx(settled, abs=0.5)


@pytest.mark.parametrize('deltas,pause', [((-1, -1, -1), 0), ((-30, -30, -30), 100),
                                        ((-30,), 0), ((-30, -30, 10), 0)])
def test_slow_paused_or_unestablished_release_does_not_coast(wayland, deltas, pause):
    view = wayland[2]
    finger_gesture(wayland, deltas=deltas, pause=pause)
    released = view.property('contentY')
    QTest.qWait(150)
    assert view.property('contentY') == pytest.approx(released, abs=0.5)


def test_reversal_uses_only_new_direction(wayland):
    view = wayland[2]
    finger_gesture(wayland, deltas=(-40, -40, 10, 12))
    released = view.property('contentY')
    QTest.qWait(100)
    assert view.property('contentY') < released - 10


@pytest.mark.parametrize('pixels', [0, -15, -120])
def test_wayland_mouse_pixel_delta_never_starts_release_flick(wayland, pixels):
    window, _, view, header, _ = wayland
    wheel(window, header, angle=-120, pixels=pixels)
    QTest.qWait(400)
    settled = view.property('contentY')
    assert 5000 < settled < 5300
    QTest.qWait(150)
    assert view.property('contentY') == pytest.approx(settled, abs=0.5)


def test_wayland_platform_momentum_is_not_extended(wayland):
    device = wayland[-1]
    for phase, pixels in [(Qt.ScrollBegin, 0), (Qt.ScrollUpdate, -30),
                          (Qt.ScrollUpdate, -40), (Qt.ScrollMomentum, -15),
                          (Qt.ScrollMomentum, -5), (Qt.ScrollEnd, 0)]:
        paired(wayland, pixels=pixels, phase=phase, device=device)
    assert_native(wayland)


def test_other_backends_keep_platform_release_handling(scrolling, monkeypatch):
    monkeypatch.setattr(ScrollGestureController, '_needs_release_flick', staticmethod(lambda: False))
    finger_gesture(scrolling)
    view = scrolling[2]
    released = view.property('contentY')
    QTest.qWait(150)
    assert view.property('contentY') == pytest.approx(released, abs=0.5)


@pytest.mark.parametrize('interrupt', ['begin', 'key', 'press', 'hide', 'disable',
                                      'interactive', 'model', 'zoom'])
def test_release_flick_is_cancelled_by_new_interaction(wayland, interrupt):
    window, _, view, _, device = wayland
    finger_gesture(wayland)
    QTest.qWait(60)
    assert view.property('moving')
    if interrupt == 'begin':
        wheel(window, view, phase=Qt.ScrollBegin, device=device)
    elif interrupt == 'key':
        QTest.keyClick(window, Qt.Key_Escape)
    elif interrupt == 'press':
        QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, QPoint(10, 10))
        QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, QPoint(10, 10))
    elif interrupt in ('hide', 'disable', 'interactive'):
        view.setProperty({'hide': 'visible', 'disable': 'enabled', 'interactive': 'interactive'}[interrupt], False)
    elif interrupt == 'model':
        QMetaObject.invokeMethod(window, 'setRowCount', Q_ARG('QVariant', 2))
    else:
        # A modified wheel may be consumed by another handler before reaching
        # the viewport. It must still stop an application-owned release flick.
        wheel(window, window.contentItem(), angle=-120, modifiers=Qt.ControlModifier)
    QTest.qWait(30)
    stopped = view.property('contentY')
    QTest.qWait(150)
    assert view.property('contentY') == pytest.approx(stopped, abs=0.5)


def test_unrelated_window_events_do_not_interrupt_a_release(wayland):
    # The reference window has no gesture controller. An application-wide
    # filter would see its events too, forcing PySide to wrap unrelated items.
    _, reference, view, _, _ = wayland
    finger_gesture(wayland)
    QCoreApplication.sendEvent(reference.window(), QEvent(QEvent.WindowDeactivate))
    QTest.qWait(60)
    assert view.property('moving')


def test_new_begin_cancels_release_before_queued_flick_starts(wayland):
    window, _, view, _, device = wayland
    finger_gesture(wayland)
    released = view.property('contentY')
    wheel(window, view, phase=Qt.ScrollBegin, device=device)
    QTest.qWait(150)
    assert view.property('contentY') == pytest.approx(released, abs=0.5)


@pytest.mark.parametrize('edge,deltas', [(0, (20, 25, 30)), (19680, (-20, -25, -30))])
def test_release_respects_viewport_edges(wayland, edge, deltas):
    window, _, view, _, _ = wayland
    # The model extent differs for list and grid, so position at its true end.
    if edge:
        QMetaObject.invokeMethod(view, 'positionViewAtEnd')
    else:
        view.setProperty('contentY', 0)
    QTest.qWait(30)
    finger_gesture(wayland, deltas=deltas)
    released = view.property('contentY')
    QTest.qWait(150)
    assert view.property('contentY') == pytest.approx(released, abs=0.5)


@pytest.mark.parametrize('lines', [2, 3, 5])
def test_wheel_distance_doubles_platform_line_hint(qt_app, lines):
    hints = qt_app.styleHints()
    original = hints.wheelScrollLines()
    configured = getattr(qt_app, '_kroma_wheel_configured', False)
    engine = None
    try:
        hints.setWheelScrollLines(lines)
        qt_app._kroma_wheel_configured = False
        configure_wheel_scrolling(qt_app)
        configure_wheel_scrolling(qt_app)
        assert hints.wheelScrollLines() == lines * 2, 'configuration must be idempotent'
        engine = QQmlApplicationEngine()
        engine.loadData(b'import QtQuick\nWindow { visible:true; width:300; height:300; Flickable { objectName:"view"; anchors.fill:parent; contentHeight:20000; contentY:5000; boundsBehavior:Flickable.StopAtBounds } }')
        window = engine.rootObjects()[0]
        view = window.findChild(QQuickItem, 'view')
        QTest.qWait(50)
        wheel(window, view, angle=-120)
        QTest.qWait(400)
        assert view.property('contentY') - 5000 == pytest.approx(lines * 2 * 24, abs=1)
        settled = view.property('contentY')
        QTest.qWait(100)
        assert view.property('contentY') == pytest.approx(settled, abs=0.5)
        window.close()
    finally:
        if engine is not None:
            delete(engine)
        hints.setWheelScrollLines(original)
        qt_app._kroma_wheel_configured = configured


@pytest.fixture
def nested_surface(qt_app, monkeypatch):
    monkeypatch.setattr(ScrollGestureController, '_needs_release_flick', staticmethod(lambda: True))
    directory = Path(__file__).resolve().parents[1] / 'gui/nocturne'
    engine = QQmlApplicationEngine()
    engine.addImportPath(str(directory))
    warnings = []
    engine.warnings.connect(lambda entries: warnings.extend(w.toString() for w in entries))
    engine.loadData(b'''
import QtQuick
import Nocturne
Window {
    visible: true; width: 600; height: 400
    Flickable {
        id: outer; objectName: "outer"; anchors.fill: parent
        contentWidth: width; contentHeight: 20000
        boundsBehavior: Flickable.StopAtBounds
        maximumFlickVelocity: 6000; flickDeceleration: 3000
        ScrollGesture { target: outer }
        Flickable {
            id: inner; objectName: "inner"; x: 20; y: 20; width: 300; height: 300
            contentWidth: 20000; contentHeight: 20000; contentX: 5000; contentY: 5000
            boundsBehavior: Flickable.StopAtBounds
            maximumFlickVelocity: 6000; flickDeceleration: 3000
            ScrollGesture { objectName: "gesture"; target: inner }
        }
    }
}
''', QUrl.fromLocalFile(str(directory / '__nested_scroll.qml')))
    assert engine.rootObjects(), warnings
    window = engine.rootObjects()[0]
    inner = window.findChild(QQuickItem, 'inner')
    outer = window.findChild(QQuickItem, 'outer')
    QTest.qWait(60)
    yield window, outer, inner
    window.close()
    delete(engine)
    assert not warnings, warnings


def test_horizontal_finger_release_and_nested_viewport(nested_surface):
    window, outer, inner = nested_surface
    finger_gesture((window, outer, inner, None, None), mouse_seat=True, horizontal=True)
    released = inner.property('contentX')
    QTest.qWait(100)
    assert inner.property('contentX') > released + 50
    assert inner.property('contentY') == 5000
    assert outer.property('contentY') == 0


def test_vertical_finger_release_does_not_move_outer_view(nested_surface):
    window, outer, inner = nested_surface
    finger_gesture((window, outer, inner, None, None), mouse_seat=True)
    released = inner.property('contentY')
    QTest.qWait(100)
    assert inner.property('contentY') > released + 50
    assert outer.property('contentY') == 0


@pytest.mark.parametrize('action', ['detach', 'destroy', 'deactivate'])
def test_release_can_be_cancelled_before_view_disposal(nested_surface, action):
    window, outer, inner = nested_surface
    finger_gesture((window, outer, inner, None, None), mouse_seat=True)
    controller = inner.findChild(ScrollGestureController, 'gesture')
    if action == 'detach':
        controller.target = None
        released = inner.property('contentY')
        QTest.qWait(120)
        assert inner.property('contentY') == pytest.approx(released, abs=0.5)
    elif action == 'destroy':
        delete(inner)
        QTest.qWait(120)
    else:
        QCoreApplication.sendEvent(window, QEvent(QEvent.WindowDeactivate))
        released = inner.property('contentY')
        QTest.qWait(120)
        assert inner.property('contentY') == pytest.approx(released, abs=0.5)


@pytest.mark.parametrize('mouse_seat', [False, True])
def test_release_respects_viewport_velocity_limit(wayland, mouse_seat):
    view = wayland[2]
    view.setProperty('maximumFlickVelocity', 400)
    finger_gesture(wayland, mouse_seat=mouse_seat)
    released = view.property('contentY')
    QTest.qWait(300)
    assert 0 < view.property('contentY') - released < 35
    assert not view.property('moving')


def test_phased_physical_mouse_pixels_are_not_finger_input(wayland):
    window, _, view, header, _ = wayland
    for phase, pixels in [(Qt.ScrollBegin, 0), (Qt.ScrollUpdate, -20),
                          (Qt.ScrollUpdate, -30), (Qt.ScrollUpdate, -30),
                          (Qt.ScrollEnd, 0)]:
        wheel(window, header, phase=phase, pixels=pixels, angle=-120 if pixels else 0)
        QTest.qWait(20)
    QTest.qWait(400)
    released = view.property('contentY')
    QTest.qWait(150)
    assert view.property('contentY') == pytest.approx(released, abs=0.5)
