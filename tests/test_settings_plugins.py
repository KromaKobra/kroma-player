"""A plugin's entry on the Plugins tab, with the settings its manifest asks for.

Over a stand-in for ``pluginsVM``, because what is asked is only how the page lays
a plugin out and how a search sees it. The form is the one place on the Settings
page where the settings are built by a Loader, so it is the one place where a
row's height has to be passed on by hand.
"""
import pytest
from PySide6.QtCore import Property, QObject, QUrl, Signal, Slot
from PySide6.QtQml import QQmlApplicationEngine
from conftest import GUI, gui_engine


def _plugin(**changes):
    form = [
        {"key": "mode", "type": "enum", "label": "Mode", "description": "How it works.",
         "values": ["normal", "fast"], "value": "normal"},
        {"key": "keep", "type": "bool", "label": "Keep the original", "value": True},
        {"key": "limit", "type": "int", "label": "Limit", "value": 3},
        {"key": "program", "type": "file", "label": "Downloader", "value": ""},
        {"key": "name", "type": "string", "label": "Account", "value": ""},
    ]
    return {"id": "test.one", "name": "Fetcher", "description": "Finds audio.", "enabled": True,
            "source": "installed", "provides": [], "programs": [], "settings": form, **changes}


class _PluginsVM(QObject):
    changed = Signal()
    error_occurred = Signal(str)
    installed = Signal(str, str)

    def __init__(self):
        super().__init__()
        self._plugins = [_plugin()]
        self._held = []
        self.calls = []

    def put(self, plugins):
        self._plugins = plugins
        self.changed.emit()

    plugins = Property("QVariantList", lambda self: self._plugins, notify=changed)
    contestedKinds = Property("QVariantList", lambda self: [], notify=changed)
    jobs = Property("QVariantList", lambda self: [], notify=changed)
    safeMode = Property(bool, lambda self: False, notify=changed)
    heldBack = Property("QVariantList", lambda self: self._held, notify=changed)

    def hold_back(self, names):
        self._held = names
        self.changed.emit()

    @Slot()
    def restart(self):
        self.calls.append("restart")

    @Slot()
    def turnOffHeldBack(self):  # noqa: N802
        self.calls.append("off")

    @Slot()
    def refresh(self):
        pass


@pytest.fixture
def tab(qt_app):
    engine = QQmlApplicationEngine()
    gui_engine(engine)
    warnings = []
    engine.warnings.connect(lambda errors: warnings.extend(e.toString() for e in errors))
    vm = _PluginsVM()
    engine.rootContext().setContextProperty("pluginsVM", vm)
    engine.loadData(b'''
import QtQuick
import "views/settings/tabs"
Window {
    id: window
    width: 900; height: 900; visible: true
    property int rebuilt: 0
    PluginsTab { objectName: "tab"; anchors.fill: parent; onContentsChanged: ++window.rebuilt }
}
''', QUrl.fromLocalFile(str(GUI / "settings-plugins-test.qml")))
    assert engine.rootObjects(), warnings
    window = engine.rootObjects()[0]
    window.grabWindow()
    yield window, window.findChild(QObject, "tab"), vm, qt_app
    assert not warnings
    window.close()
    del engine


def _settings(item):
    """Everything on the page that a search can find. By what it is drawn in: a
    delegate is not a QObject child of the page, so findChildren misses it."""
    for child in item.childItems():
        if child.property("searchable") and child.isVisible():
            yield child
        yield from _settings(child)


def _rows(tab):
    """Every setting on the page, by its label, as (top, bottom)."""
    return {
        item.property("label"): (item.mapToItem(tab, 0, 0).y(), item.mapToItem(tab, 0, item.height()).y())
        for item in _settings(tab)
    }


FORM = ["Mode", "Keep the original", "Limit", "Downloader", "Account", "Install from file"]


@pytest.mark.parametrize("width", [900, 360])
def test_the_rows_of_a_plugins_form_do_not_run_into_each_other(tab, width):
    window, page, _, app = tab
    window.setWidth(width)
    app.processEvents()
    window.grabWindow()
    rows = _rows(page)
    assert set(FORM) <= set(rows)
    for item in _settings(page):
        assert item.height() == item.property("implicitHeight"), item.property("label")
    for above, below in zip(FORM, FORM[1:]):
        assert rows[above][1] <= rows[below][0] + 0.5, f"{above} runs into {below}"


def test_a_search_sees_the_settings_of_a_plugin(tab):
    window, page, _, app = tab
    tree = page.searchTree().toVariant()
    installed = next(group for group in tree["children"] if group["label"] == "Installed plugins")
    fetcher = next(entry for entry in installed["children"] if entry["label"] == "Fetcher")
    assert [setting["label"] for setting in fetcher["children"]] == FORM[:-1]


def test_a_change_to_the_plugins_is_announced_for_a_search_that_is_up(tab):
    window, _, vm, app = tab
    before = window.property("rebuilt")
    vm.put([_plugin(), _plugin(id="test.two", name="Second")])
    app.processEvents()
    assert window.property("rebuilt") > before


def _texts(item):
    for child in item.childItems():
        if child.isVisible():
            if isinstance(child.property("text"), str):
                yield child.property("text"), child
            yield from _texts(child)


def _shown(page):
    return [text for text, _ in _texts(page)]


def _press(page, text):
    next(item for shown, item in _texts(page) if shown == text).clicked.emit()


def test_what_waits_for_a_restart_says_so_and_offers_one(tab):
    window, page, vm, app = tab
    assert "Restart now" not in _shown(page)

    vm.put([_plugin(restart="Restart Kroma to turn this on.",
                    alsoChanges=[{"part": "PlayerBar", "plugins": ["Night Player", "Other"]}])])
    app.processEvents()
    shown = _shown(page)

    assert "Restart Kroma to turn this on." in shown
    assert "Also changes PlayerBar: Night Player, Other" in shown
    _press(page, "Restart now")
    assert vm.calls == ["restart"]


def test_after_a_launch_that_never_finished_there_are_two_ways_on(tab):
    window, page, vm, app = tab
    assert not any("did not finish" in text for text in _shown(page))

    vm.hold_back(["Test Puppet", "Night Player"])
    app.processEvents()

    assert ("Kroma did not finish starting last time, so these plugins were left out: "
            "Test Puppet, Night Player") in _shown(page)
    _press(page, "Try again")
    _press(page, "Turn off")
    assert vm.calls == ["restart", "off"]
