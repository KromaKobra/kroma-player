"""Run the same real-window fixtures against either Nocturne layout."""
import os

from PySide6.QtCore import QUrl
from PySide6.QtQuick import QQuickItem

from app.gui import quilt


def load_window(engine, directory):
    candidate = os.environ.get("KROMA_TEST_QUILT_SHELL") == "1"
    engine.addImportPath(str(directory))
    if candidate:
        quilt.add_import_path(engine)
        engine.setInitialProperties({"quiltShell": True})
    engine.load(QUrl.fromLocalFile(str(directory / "main.qml")))
    if engine.rootObjects():
        dock = engine.rootObjects()[0].findChild(QQuickItem, "nocturneDock")
        assert (dock is not None) == candidate, "wrong shell loaded, check scripts/build-quilt"
