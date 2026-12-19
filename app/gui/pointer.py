"""Pointer positioning for Qt Quick views."""

from PySide6.QtCore import QObject, Slot
from PySide6.QtGui import QCursor
from PySide6.QtQuick import QQuickItem

from app.utils.qml_lifetime import empty_when_destroyed


class Pointer(QObject):
    def __init__(self, parent=None):
        super().__init__(parent)
        empty_when_destroyed(self)

    @Slot(QQuickItem)
    def centerOn(self, item):
        if item and item.window() and item.isVisible() and not item.boundingRect().isEmpty():
            QCursor.setPos(item.mapToGlobal(item.boundingRect().center()).toPoint())
