"""The backup dialog's options: what can be included, and when the button works."""
import pytest
from PySide6.QtCore import QObject, QPointF, Qt, QUrl
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest

from conftest import GUI, gui_engine

OPTIONS = ["Tracks", "Instrumentals", "Listening history and diagnostics"]

WINDOW = b"""
import QtQuick
import "components/dialogs"
Window {
    width: 800; height: 700; visible: true
    BackupDialog { objectName: "dialog" }
}
"""


def until(done, timeout=3000):
    while not done() and timeout > 0:
        QTest.qWait(10)
        timeout -= 10
    return done()


@pytest.fixture
def dialog(qt_app, tmp_path):
    """The open dialog over the real view model, in a vault that once backed up interfaces."""
    from app.settings.backup import BackupSettings
    from app.settings.store import SettingsStore
    from app.viewmodels.backup_view_model import BackupViewModel

    store = SettingsStore({}, {})
    store.app_set("backup_guis", True)
    model = BackupViewModel(BackupSettings(store))
    model.destination = str(tmp_path / "venombackup_new")
    engine = gui_engine()
    warnings = []
    engine.warnings.connect(lambda errors: warnings.extend(e.toString() for e in errors))
    engine.rootContext().setContextProperty("backupVM", model)
    engine.loadData(WINDOW, QUrl.fromLocalFile(str(GUI / "backup-dialog-test.qml")))
    assert engine.rootObjects(), warnings
    window = engine.rootObjects()[0]
    popup = window.findChild(QObject, "dialog")
    popup.openDialog()
    assert until(lambda: popup.property("opened"))
    yield window, popup, model
    assert warnings == []
    model.shutdown()
    del popup, window, engine


def test_any_one_option_enables_the_button_and_none_disables_it(dialog):
    window, popup, model = dialog
    items = popup.findChildren(QQuickItem)
    switches = {item.property("label"): item for item in items
                if item.property("checked") is not None and item.property("label") and item.isVisible()}
    assert list(switches) == OPTIONS
    assert all(item.property("checked") for item in switches.values())
    button, = (item for item in items
               if item.property("text") == "Create backup" and item.property("primary") is not None)

    def click(label):
        item = switches[label]
        before = item.property("checked")
        # The switch is at the right end of its row.
        QTest.mouseClick(window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                         item.mapToScene(QPointF(item.width() - 20, item.height() / 2)).toPoint())
        assert until(lambda: item.property("checked") is not before), label

    assert button.isEnabled()
    for label in OPTIONS:
        click(label)
    assert not button.isEnabled() and not model.canScan
    for label in OPTIONS:
        click(label)
        assert button.isEnabled(), label
        click(label)
        assert not button.isEnabled(), label
