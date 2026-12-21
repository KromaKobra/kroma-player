"""Run the same real-window fixtures against either Nocturne layout."""
import os

from PySide6.QtCore import QEventLoop, QTimer, QUrl
from PySide6.QtQuick import QQuickItem

from conftest import GUI, gui_engine


def load_window(engine, directory=GUI):
    """Load the GUI's main window into *engine*, in the fixed shell unless
    KROMA_TEST_QUILT_SHELL=1 asks for Quilt's."""
    candidate = os.environ.get("KROMA_TEST_QUILT_SHELL") == "1"
    gui_engine(engine, directory)
    engine.setInitialProperties({"quiltShell": candidate})
    engine.load(QUrl.fromLocalFile(str(directory / "main.qml")))
    if engine.rootObjects():
        dock = engine.rootObjects()[0].findChild(QQuickItem, "nocturneDock")
        assert (dock is not None) == candidate, "wrong shell loaded, check scripts/fetch-quilt"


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
