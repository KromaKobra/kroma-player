"""Load the Quilt window for real-window tests."""
from PySide6.QtCore import QEventLoop, QTimer, QUrl
from PySide6.QtQuick import QQuickItem

from conftest import GUI, gui_engine


def load_window(engine, directory=GUI):
    gui_engine(engine, directory)
    engine.load(QUrl.fromLocalFile(str(directory / "main.qml")))
    if engine.rootObjects():
        dock = engine.rootObjects()[0].findChild(QQuickItem, "nocturneDock")
        assert dock is not None, "wrong shell loaded, check scripts/fetch-quilt"


def edited(window):
    """The page the editor is over, the kind and the record. None when nothing is edited."""
    editing = window.findChild(QQuickItem, "contentArea").property("routes").property("editing")
    shows = window.findChild(QQuickItem, "nocturneDock").property("shows")
    page = (shows.toVariant() if hasattr(shows, "toVariant") else shows).get(editing.property("panel"))
    return (page, editing.property("kind"), editing.property("entity")) if page else None


def wait(milliseconds):
    """Run the event loop for a while, as `QTest.qWait` does, and let other threads in.

    `qWait` keeps Python's lock until it returns. A cover is read on Qt's own thread
    by a Python provider, which holds Qt's pixmap lock while it waits for Python's.
    If the window then lays out a picture, each thread waits for the other for good.
    The app is not exposed to this, because `app.exec()` gives the lock up.
    """
    loop = QEventLoop()
    QTimer.singleShot(milliseconds, loop.quit)
    loop.exec()


def active(window, timeout=5000):
    """Whether `window` came to have the keyboard. For `wait`'s reason, this is not
    `QTest.qWaitForWindowActive`, which stops for good if a cover is being read."""
    window.requestActivate()
    while not window.isActive() and timeout > 0:
        wait(10)
        timeout -= 10
    return window.isActive()
