"""The engine every GUI test builds, with `gui_engine` in tests/conftest.py.

A component drawn with Quilt reads its theme from `S.ThemeScope`. In the
application something always sets one first, but a test that loads a component
on its own would get none, and nothing would fail: the component loads without a
warning and draws in the wrong colours. So the helper sets Nocturne's theme
before it loads anything, and these tests hold it to that.
"""
import shiboken6
from PySide6.QtCore import QUrl
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent

from app.gui import quilt
from conftest import GUI, gui_engine

# A Quilt label, as a component built the way Quilt's are would draw its text.
PROBE = b"""import QtQuick
import Nocturne
import Quilt.Controls as C
Item {
    // Its own spec, not Appearance: reading Appearance would install the theme
    // and invalidate the unthemed case.
    Nocturne { id: reference }
    readonly property color nocturne: (label.theme.dark ? reference.dark : reference.light).text
    readonly property color drawn: label.color
    C.Label { id: label; text: "On its own" }
}
"""


def load(engine):
    """The probe in *engine*, the component it dies with, and any warnings."""
    warnings = []
    engine.warnings.connect(lambda found: warnings.extend(w.toString() for w in found))
    component = QQmlComponent(engine)
    component.setData(PROBE, QUrl.fromLocalFile(str(GUI / "__GuiEngineProbe.qml")))
    item = component.create()
    assert item is not None, component.errorString()
    return item, component, warnings


def test_a_component_on_its_own_gets_nocturnes_text_colour(qt_app):
    engine = gui_engine()
    item, component, warnings = load(engine)
    assert item.property("drawn") == item.property("nocturne")
    assert not warnings
    shiboken6.delete(item)


def test_without_a_theme_nothing_fails_and_the_colour_is_wrong(qt_app):
    """What the helper prevents, so the test above cannot pass by accident."""
    engine = QQmlApplicationEngine()
    engine.addImportPath(str(GUI))
    quilt.add_import_path(engine)
    item, component, warnings = load(engine)
    assert item.property("drawn") != item.property("nocturne")
    assert not warnings
    shiboken6.delete(item)
