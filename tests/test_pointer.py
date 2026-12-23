"""What the pointer helper says about the buttons. See DockShell.land()."""
import ctypes
from types import SimpleNamespace

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QCursor
from PySide6.QtQuick import QQuickWindow
from PySide6.QtTest import QTest

from app.gui.pointer import VK_LBUTTON, VK_RBUTTON, Pointer


def test_a_button_is_held(qt_app, monkeypatch):
    monkeypatch.setattr("sys.platform", "linux")
    pointer, window = Pointer(), QQuickWindow()
    window.show()
    assert not pointer.held()
    QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, QPoint(5, 5))
    assert pointer.held()
    QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, QPoint(5, 5))
    assert not pointer.held()
    window.close()


def test_wayland_cannot_say(qt_app, monkeypatch):
    """The desktop keeps the end of a drag to itself, so to Qt the button stays down."""
    monkeypatch.setattr("sys.platform", "linux")
    monkeypatch.setattr("app.gui.pointer.QGuiApplication.platformName", lambda: "wayland")
    window = QQuickWindow()
    window.show()
    QTest.mousePress(window, Qt.LeftButton, Qt.NoModifier, QPoint(5, 5))
    assert not Pointer().held()
    QTest.mouseRelease(window, Qt.LeftButton, Qt.NoModifier, QPoint(5, 5))
    window.close()


@pytest.mark.parametrize("down, held", [(None, False), (VK_LBUTTON, True), (VK_RBUTTON, True)])
def test_windows_is_asked_itself(qt_app, monkeypatch, down, held):
    # The low bit says that it was pressed since the last time, which is no matter here.
    keys = SimpleNamespace(GetAsyncKeyState=lambda key: -32768 if key == down else 1)
    monkeypatch.setattr(ctypes, "windll", SimpleNamespace(user32=keys), raising=False)
    monkeypatch.setattr("sys.platform", "win32")
    assert Pointer().held() is held


def test_where_it_is(qt_app):
    assert Pointer().position() == QCursor.pos()
