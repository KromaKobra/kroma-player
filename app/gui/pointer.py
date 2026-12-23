"""The pointer, for what Qt Quick does not say about it."""

import sys

from PySide6.QtCore import QObject, QPoint, Slot
from PySide6.QtGui import QCursor, QGuiApplication
from PySide6.QtQuick import QQuickItem

from app.utils.qml_lifetime import empty_when_destroyed

VK_LBUTTON, VK_RBUTTON = 0x01, 0x02


class Pointer(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        empty_when_destroyed(self)

    @Slot(QQuickItem)
    def centerOn(self, item):
        if item and item.window() and item.isVisible() and not item.boundingRect().isEmpty():
            QCursor.setPos(item.mapToGlobal(item.boundingRect().center()).toPoint())

    @Slot(result=QPoint)
    def position(self):
        """Where it is on the desktop. Wayland only knows while it is over a window."""
        return QCursor.pos()

    @Slot(result=bool)
    def held(self):
        """Whether a button is surely down, also right after a drag that the desktop had.

        Windows runs those itself, so it is asked and not Qt. Buttons can be swapped there.
        Wayland does not say that one was let go of, so to Qt it is down until the pointer
        is back over a window. That is no answer.
        """
        if sys.platform == "win32":
            import ctypes

            down = ctypes.windll.user32.GetAsyncKeyState
            return any(down(button) & 0x8000 for button in (VK_LBUTTON, VK_RBUTTON))
        if QGuiApplication.platformName().startswith("wayland"):
            return False
        return QGuiApplication.mouseButtons() != QGuiApplication.mouseButtons().NoButton
