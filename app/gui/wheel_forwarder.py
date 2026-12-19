"""Route wheel input over a fixed header to its native Qt Quick viewport."""
from __future__ import annotations

from PySide6.QtCore import Property, QCoreApplication, QPointF, Signal, Qt
from PySide6.QtGui import QWheelEvent
from PySide6.QtQuick import QQuickItem
from shiboken6 import isValid

from app.utils.qml_lifetime import empty_when_destroyed


class WheelForwarder(QQuickItem):
    """A wheel-only Item; scrolling and gesture state belong to the target.

    Deliver directly to the viewport, rather than back through the window's
    hit testing (which would find this header again). Copy only to localize
    coordinates; preserve the platform's device, source, phases and timestamp.
    """

    targetChanged = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptedMouseButtons(Qt.NoButton)
        self._target = None
        self._forwarding = False
        empty_when_destroyed(self)

    @Property(QQuickItem, notify=targetChanged)
    def target(self):
        return self._target if isValid(self._target) else None

    @target.setter
    def target(self, target):
        if target is not self._target:
            self._target = target
            self.targetChanged.emit()

    def wheelEvent(self, event):
        target = self.target
        if (self._forwarding or target is None or target is self
                or not target.inherits("QQuickFlickable")
                or not target.isVisible() or not target.isEnabled()
                or not target.property("interactive")
                or target.width() <= 0 or target.height() <= 0):
            event.ignore()
            return

        position = target.mapFromItem(self, event.position())
        # A docked header is outside the viewport. Route its input at the
        # nearest viewport edge so gesture coordinates stay within the target.
        position = QPointF(
            max(0, min(position.x(), target.width() - 1)),
            max(0, min(position.y(), target.height() - 1)),
        )
        forwarded = QWheelEvent(
            position, event.globalPosition(),
            event.pixelDelta(), event.angleDelta(), event.buttons(),
            event.modifiers(), event.phase(), event.inverted(), event.source(),
            event.pointingDevice(),
        )
        forwarded.setTimestamp(event.timestamp())
        self._forwarding = True
        try:
            QCoreApplication.sendEvent(target, forwarded)
        finally:
            self._forwarding = False
        # Even a zero-delta phase event or a boundary event may be ignored by
        # Flickable. It has already seen it: do not let bubbling deliver it twice.
        event.accept()
