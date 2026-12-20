"""Supply the release flick missing from Qt Quick's Wayland wheel gestures.

Finger movement and platform momentum still go straight to Flickable. Only a
verified finger gesture without platform momentum gets a native Qt release
flick; mouse pixel deltas alone are never evidence of a touchpad.
"""
from __future__ import annotations

from collections import deque
import sys
import time
from weakref import WeakSet

from PySide6.QtCore import (
    Property, Q_ARG, QEvent, QMetaObject, QObject, QTimer, Qt, Signal, Slot,
)
from PySide6.QtGui import QGuiApplication, QInputDevice
from PySide6.QtQuick import QQuickItem, QQuickWindow
from shiboken6 import isValid

from app.utils.qml_lifetime import empty_when_destroyed


def configure_wheel_scrolling(app: QGuiApplication) -> None:
    """Apply the app's 2x wheel distance once, before constructing viewports.

    Qt's line hint affects angular wheel steps, not finger pixel movement. The
    override is local to this application and starts from the platform hint.
    """
    if getattr(app, "_kroma_wheel_configured", False):
        return
    hints = app.styleHints()
    hints.setWheelScrollLines(max(1, hints.wheelScrollLines()) * 2)
    app._kroma_wheel_configured = True


class _ScrollInterrupts(QObject):
    """Observe input at the window before child controls can consume it."""

    def __init__(self, app):
        super().__init__(app)
        self.controllers = WeakSet()
        app.applicationStateChanged.connect(self._state_changed)

    @Slot(Qt.ApplicationState)
    def _state_changed(self, state):
        if state != Qt.ApplicationActive:
            self._cancel_all()

    def _cancel_all(self):
        for controller in tuple(self.controllers):
            if isValid(controller):
                controller.cancel()

    def watch(self, controller):
        # A Python application filter makes PySide wrap every event receiver,
        # including transient Qt Quick objects during scene construction.
        # Only a Wayland gesture needs interruption, and its window sees input
        # before the target. Qt deduplicates repeated installs on that window.
        window = controller.target.window()
        if window is not None:
            window.installEventFilter(self)
        # A weak reference is not enough, because PySide keeps the Python half of
        # a controller that QML has destroyed.
        self.controllers = WeakSet(c for c in self.controllers if isValid(c))
        self.controllers.add(controller)

    def eventFilter(self, obj, event):
        kind = event.type()
        if kind in (QEvent.MouseButtonPress, QEvent.TouchBegin, QEvent.KeyPress,
                    QEvent.WindowDeactivate):
            self._cancel_all()
        elif kind == QEvent.Wheel and isinstance(obj, QQuickWindow):
            # Even a wheel claimed by another control (e.g. lyrics zoom) must
            # interrupt our coast. Do not disturb an ongoing finger gesture.
            for controller in tuple(self.controllers):
                if isValid(controller):
                    controller._stop_coast()
        return False


class ScrollGestureController(QObject):
    """Observe a viewport, then hand finger-release motion back to Qt."""

    targetChanged = Signal()
    SAMPLE_MS = 100
    RELEASE_PAUSE_MS = 80
    MIN_VELOCITY = 75.0

    def __init__(self, parent=None):
        super().__init__(parent)
        self._target = None
        self._connections = []
        self._samples = deque()
        self._begun = False
        self._finger = False
        self._momentum = False
        self._device = None
        self._coasting = False
        self._pending_velocity = None
        self._release = QTimer(self)
        self._release.setSingleShot(True)
        self._release.timeout.connect(self._start_flick)
        empty_when_destroyed(self)

    @Property(QQuickItem, notify=targetChanged)
    def target(self):
        return self._target if isValid(self._target) else None

    @target.setter
    def target(self, target):
        if target is self._target:
            return
        if target is not None and not target.inherits("QQuickFlickable"):
            raise ValueError("ScrollGestureController.target must be a Flickable viewport")
        self.cancel()
        if self.target is not None:
            self.target.removeEventFilter(self)
            for connection in self._connections:
                QObject.disconnect(connection)
        self._connections.clear()
        self._target = target
        if target is not None:
            target.installEventFilter(self)
            for name in ("visibleChanged", "enabledChanged", "interactiveChanged",
                         "windowChanged", "modelChanged", "countChanged"):
                signal = getattr(target, name, None)
                if signal is not None:
                    self._connections.append(signal.connect(self.cancel))
            self._connections.append(target.movementEnded.connect(self._movement_ended))
        self.targetChanged.emit()

    @staticmethod
    def _needs_release_flick():
        # Other backends may deliver OS momentum after an apparent ScrollEnd.
        # Do not guess there, or from phase-less X11 mouse wheel events.
        return (sys.platform.startswith("linux")
                and QGuiApplication.platformName().startswith("wayland"))

    # Declare slots before qmlRegisterType builds the metaobject. Adding slots
    # implicitly during signal connection can give QML stale method indexes.
    @Slot()
    def _movement_ended(self):
        self._coasting = False

    def _stop_coast(self):
        self._release.stop()
        self._pending_velocity = None
        if self._coasting and self.target is not None:
            self._coasting = False
            QMetaObject.invokeMethod(self.target, "cancelFlick")

    @Slot()
    def cancel(self, *_):
        self._stop_coast()
        self._samples.clear()
        self._begun = self._finger = self._momentum = False
        self._device = None

    def _active(self):
        target = self.target
        return (target is not None and target.isVisible() and target.isEnabled()
                and target.property("interactive"))

    def eventFilter(self, obj, event):
        if event.type() != QEvent.Wheel:
            return False
        if not self._needs_release_flick() or not self._active():
            self.cancel()
            return False
        phase = event.phase()
        device = event.pointingDevice().systemId()
        if phase == Qt.ScrollBegin:
            self.cancel()
            app = QGuiApplication.instance()
            if not hasattr(app, "_kroma_scroll_interrupts"):
                app._kroma_scroll_interrupts = _ScrollInterrupts(app)
            app._kroma_scroll_interrupts.watch(self)
            self._begun = True
            self._device = device
        elif phase == Qt.ScrollMomentum:
            self._stop_coast()
            self._momentum = True
            self._samples.clear()
        elif phase == Qt.ScrollUpdate:
            if not self._begun or device != self._device:
                self.cancel()
                return False
            self._finger |= (
                event.pointingDevice().type() == QInputDevice.DeviceType.TouchPad
                or event.source() == Qt.MouseEventSynthesizedBySystem)
            if self._finger and not self._momentum:
                self._sample(event)
        elif phase == Qt.ScrollEnd:
            velocity = self._velocity(event) if device == self._device else None
            self.cancel()
            if velocity is not None:
                self._pending_velocity = velocity
                # Qt must finish ScrollEnd before flick() starts. A cancellable
                # timer also prevents an end/new-gesture pair reviving old motion.
                self._release.start(0)
        else:
            self.cancel()
        return False

    def _sample(self, event):
        delta = event.pixelDelta()
        if delta.isNull():
            return
        stamp = event.timestamp() or time.monotonic() * 1000
        if self._samples:
            last_stamp, last_x, last_y = self._samples[-1]
            previous = self._samples[-2] if len(self._samples) > 1 else None
            # Ignore sign noise on the minor axis of a mostly vertical or
            # horizontal gesture; reset the estimate on a deliberate reversal.
            reversed_axis = previous is not None and (
                delta.x() * (last_x - previous[1]) < 0
                if abs(delta.x()) > abs(delta.y())
                else delta.y() * (last_y - previous[2]) < 0)
            if stamp < last_stamp or stamp - last_stamp > self.RELEASE_PAUSE_MS or reversed_axis:
                self._samples.clear()
        x, y = self._samples[-1][1:] if self._samples else (0, 0)
        self._samples.append((stamp, x + delta.x(), y + delta.y()))
        while self._samples and stamp - self._samples[0][0] > self.SAMPLE_MS:
            self._samples.popleft()

    def _velocity(self, event):
        if not self._finger or self._momentum or len(self._samples) < 2:
            return None
        first, last = self._samples[0], self._samples[-1]
        stamp = event.timestamp() or time.monotonic() * 1000
        if stamp - last[0] > self.RELEASE_PAUSE_MS or stamp < last[0] or last[0] <= first[0]:
            return None
        seconds = (last[0] - first[0]) / 1000
        limit = min(6000.0, float(self.target.property("maximumFlickVelocity")))
        velocity = tuple(max(-limit, min(limit, (last[i] - first[i]) / seconds)) for i in (1, 2))
        return tuple(v if abs(v) >= self.MIN_VELOCITY else 0.0 for v in velocity)

    @Slot()
    def _start_flick(self):
        velocity = self._pending_velocity
        self._pending_velocity = None
        if velocity is None or not self._active():
            return
        x, y = velocity
        target = self.target
        # Respect each axis' extents, including ListView's nonzero origin.
        origin_x = target.property("originX") or 0
        origin_y = target.property("originY") or 0
        cx, cy = target.property("contentX"), target.property("contentY")
        max_x = origin_x + target.property("contentWidth") - target.width()
        max_y = origin_y + target.property("contentHeight") - target.height()
        if (x > 0 and cx <= origin_x) or (x < 0 and cx >= max_x):
            x = 0.0
        if (y > 0 and cy <= origin_y) or (y < 0 and cy >= max_y):
            y = 0.0
        if x or y:
            self._coasting = True
            QMetaObject.invokeMethod(target, "flick", Q_ARG("qreal", x), Q_ARG("qreal", y))
