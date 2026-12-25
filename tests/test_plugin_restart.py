"""When a change to a plugin takes effect: at once, or at the next launch.

Kroma knows what it loaded, so it works this out for itself, and until the restart a
plugin stays entirely as it was at launch. Half a plugin is what must never happen.
"""
from __future__ import annotations

import json

import pytest

from app.plugins import installer
from app.plugins.paths import plugin_dir
from app.plugins.providers import ProviderRegistry
from app.settings.store import SettingsStore
from app.system import restart
from app.viewmodels.plugins_view_model import PluginsViewModel
from tests.fakes.plugin_env import ECHO, PUPPET, copy_fixture, kroma_package, write_plugin
from tests.test_plugin_inside import BAR, GOOD, HERE, NAME, code, fresh, kroma  # noqa: F401

# With a background part and declarations beside what needs the restart, to see that
# they wait with it.
WHOLE = {
    **GOOD, "main.py": "", BAR: "import QtQuick\nItem { }",
}
MENU = {"externalIds": [{"entity": "track", "provider": "p", "kind": "k", "label": "K",
                         "url": "https://example.org/{value}"}]}


class Launch:
    """Kroma running, with the view model that Settings talks to."""

    def __init__(self, running, store):
        self.running = running
        self.host = running.host
        self.inside = running.inside
        self.vm = PluginsViewModel(
            self.host, ProviderRegistry(self.host), store, inside=self.inside)
        self.errors = []
        self.vm.error_occurred.connect(self.errors.append)

    def row(self, plugin_id):
        return next(row for row in self.vm.plugins if row["id"] == plugin_id)

    def state(self, plugin_id):
        """What it waits for, whether it is used, and whether what it goes around still does."""
        return (self.inside.pending(plugin_id), self.host.usable(plugin_id), self.running.thing())


@pytest.fixture
def launch(kroma):                                      # noqa: F811
    """Starts Kroma with every plugin on but *off*. One that cannot be is *left_on* instead."""
    def start(*, off=(), left_on=()):
        store = SettingsStore({}, {})
        for plugin_id in left_on:
            store.plugin_set(plugin_id, "enabled", True)
        return Launch(kroma(store=store, off=(*off, *left_on)), store)
    return start


# -- on and off --------------------------------------------------------------


def test_one_that_needs_a_restart_stays_on_until_then(tmp_path, launch):
    write_plugin(tmp_path, "test.whole", WHOLE, functions=NAME, **MENU)
    now = launch()
    assert now.state("test.whole") == ("", True, "kroma+good")

    now.vm.setEnabled("test.whole", False)

    assert now.state("test.whole") == ("off", True, "kroma+good")
    assert now.row("test.whole")["restart"] == "Restart Kroma to turn this off."
    assert not now.row("test.whole")["enabled"]
    assert now.inside.part("test.whole") is not None and now.host.declarations("track")

    now.vm.setEnabled("test.whole", True)
    assert now.state("test.whole") == ("", True, "kroma+good")
    assert now.row("test.whole")["restart"] == ""


def test_and_one_that_is_turned_on_stays_off(tmp_path, launch):
    write_plugin(tmp_path, "test.whole", WHOLE, functions=NAME, **MENU)
    now = launch(off=("test.whole",))

    now.vm.setEnabled("test.whole", True)

    assert now.state("test.whole") == ("on", False, "kroma")
    assert now.row("test.whole")["restart"] == "Restart Kroma to turn this on."
    assert now.row("test.whole")["enabled"] and now.host.declarations("track") == []
    assert "start" in now.host.unusable_reason("test.whole")

    now.vm.setEnabled("test.whole", False)
    assert now.state("test.whole") == ("", False, "kroma")


def test_one_that_says_so_itself_waits_as_well(tmp_path, launch):
    write_plugin(tmp_path, "test.asks", {"inside/__init__.py": ""}, restart=True)
    now = launch(off=("test.asks",))

    now.vm.setEnabled("test.asks", True)

    assert now.inside.pending("test.asks") == "on"


def test_one_with_only_code_inside_goes_off_and_on_at_once(tmp_path, launch):
    write_plugin(tmp_path, "test.good", GOOD)
    now = launch()
    seen = code("test.good").seen

    now.vm.setEnabled("test.good", False)
    now.running.bus.emit("track.added", 1)
    assert now.state("test.good")[:2] == ("", False) and now.inside.part("test.good") is None

    now.vm.setEnabled("test.good", True)
    now.running.bus.emit("track.added", 2)
    assert now.state("test.good")[:2] == ("", True) and now.inside.part("test.good") is not None
    assert code("test.good").seen is seen == [2]        # activated again, not loaded again


def test_the_first_time_it_is_loaded_then(tmp_path, launch):
    write_plugin(tmp_path, "test.good", GOOD)
    write_plugin(tmp_path, "test.bad", {"inside/__init__.py": "raise OSError('no luck')\n"})
    now = launch(off=("test.good", "test.bad"))

    now.vm.setEnabled("test.good", True)
    now.vm.setEnabled("test.bad", True)

    assert now.state("test.good")[:2] == ("", True) and now.inside.part("test.good") is not None
    assert "no luck" in now.row("test.bad")["error"] and not now.host.usable("test.bad")


def test_one_without_code_inside_is_as_it_was(tmp_path, launch):
    copy_fixture(tmp_path, "echo")
    now = launch()

    now.vm.setEnabled(ECHO, False)
    assert now.state(ECHO)[:2] == ("", False)
    now.vm.setEnabled(ECHO, True)
    assert now.state(ECHO)[:2] == ("", True)


def test_one_that_failed_says_that_and_nothing_else(tmp_path, launch):
    write_plugin(tmp_path, "test.whole", {**WHOLE, "inside/__init__.py": "raise OSError('no luck')\n"},
                 functions=NAME)
    now = launch()

    row = now.row("test.whole")
    assert "no luck" in row["error"] and row["restart"] == ""
    now.vm.setEnabled("test.whole", False)
    assert now.row("test.whole")["restart"] == "" and not now.host.usable("test.whole")


# -- updated and removed -----------------------------------------------------


@pytest.fixture
def package(tmp_path):
    def make(plugin_id, files, version="1.0.0", **manifest):
        folder = write_plugin(tmp_path / version, plugin_id, files, version=version, **manifest)
        return str(kroma_package.write_package(folder, tmp_path / f"{plugin_id}-{version}.kpp"))
    return make


def version(plugin_id):
    return json.loads((plugin_dir(plugin_id) / "plugin.json").read_text())["version"]


@pytest.fixture
def installed(launch, tmp_path, monkeypatch):
    """Installs a package before the launch, unless it is to come later, and turns it on."""
    from tests.fakes.plugin_env import isolate

    def go(path, **options):
        isolate(tmp_path, monkeypatch)
        installer.install(path)
        return launch(**options)
    return go


CODE = {"inside/__init__.py": GOOD["inside/__init__.py"]}


@pytest.mark.parametrize("files", [CODE, {BAR: "import QtQuick\nItem { }"}])
def test_what_was_loaded_is_updated_and_removed_at_the_next_launch(package, installed, files):
    now = installed(package("test.one", files))
    told = []
    now.vm.installed.connect(lambda *what: told.append(what))

    assert now.vm.install(package("test.one", files, "2.0.0"))
    assert version("test.one") == "1.0.0" and now.host.usable("test.one") and told == []
    assert now.row("test.one")["restart"] == "Restart Kroma to finish updating this."

    assert not now.vm.uninstall("test.one")             # it is still there
    assert version("test.one") == "1.0.0" and now.host.usable("test.one")
    assert now.row("test.one")["restart"] == "Restart Kroma to finish removing this."


def test_so_is_one_whose_page_was_open(package, installed):
    def dance(number):
        return package("test.one", {"pages/Dance.qml": "import QtQuick\nItem { }"}, number, contributes={
            "pages": [{"id": "dance", "title": "Dance floor", "icon": "disc", "file": "pages/Dance.qml"}]})

    now = installed(dance("1.0.0"))
    assert now.vm.install(dance("2.0.0"))               # nobody has looked at it yet
    assert version("test.one") == "2.0.0" and now.row("test.one")["restart"] == ""

    now.vm.pageOpened("test.one/dance")

    assert now.vm.install(dance("3.0.0")) and version("test.one") == "2.0.0"
    assert now.row("test.one")["restart"] == "Restart Kroma to finish updating this."
    assert [page["id"] for page in now.vm.pages] == ["test.one/dance"]


def test_what_was_not_loaded_is_updated_and_removed_at_once(package, installed):
    whole = {**CODE, BAR: "import QtQuick\nItem { }"}
    now = installed(package("test.one", whole), off=("test.one",))

    assert now.vm.install(package("test.one", whole, "2.0.0"))
    assert version("test.one") == "2.0.0" and now.row("test.one")["restart"] == ""
    assert now.vm.uninstall("test.one") and not plugin_dir("test.one").exists()


@pytest.mark.parametrize("files", [CODE, {BAR: "import QtQuick\nItem { }"}])
def test_one_built_for_another_kroma_does_nothing_and_says_so(package, launch, tmp_path, monkeypatch, files):
    from tests.fakes.plugin_env import isolate

    isolate(tmp_path, monkeypatch)
    installer.install(package("test.one", files))
    note = plugin_dir("test.one") / "kpp.json"
    note.write_text(json.dumps({"trust": "", "built_for": {"python": "3.9"}}))

    now = launch(left_on=("test.one",))

    row = now.row("test.one")
    assert row["error"] == "Needs a build for this version of Kroma." and row["enabled"]
    assert not now.inside.loaded("test.one") and now.inside.layers == [] and row["restart"] == ""

    assert now.vm.install(package("test.one", files, "2.0.0"))
    waits = files is not CODE
    assert version("test.one") == "2.0.0" and now.row("test.one")["error"] == ""
    assert now.row("test.one")["restart"] == ("Restart Kroma to turn this on." if waits else "")
    assert now.host.usable("test.one") is not waits


def test_one_with_only_a_background_part_never_waits(package, installed):
    now = installed(package("test.one", {"main.py": ""}))

    assert now.vm.install(package("test.one", {"main.py": ""}, "2.0.0"))
    assert version("test.one") == "2.0.0"
    assert now.vm.uninstall("test.one")
    assert all(row["id"] != "test.one" or row["source"] == "missing" for row in now.vm.plugins)


# -- two on one file ---------------------------------------------------------


def test_settings_says_who_changes_the_same_file(tmp_path, launch):
    other = "interface/components/playback/PlayerLayout.js"
    write_plugin(tmp_path, "night.player", {BAR: "import QtQuick\nItem { }", other: ""}, name="Night Player")
    write_plugin(tmp_path, "test.off", {BAR: "import QtQuick\nItem { }"}, name="Off")
    copy_fixture(tmp_path, "puppet")
    now = launch(off=("test.off",))

    assert now.row(PUPPET)["alsoChanges"] == [{"part": "PlayerBar", "plugins": ["Night Player"]}]
    assert now.row("night.player")["alsoChanges"] == [{"part": "PlayerBar", "plugins": ["Test Puppet"]}]
    assert now.row("test.off")["alsoChanges"] == []


# -- after a launch that never finished --------------------------------------


@pytest.fixture
def held(tmp_path, monkeypatch, launch):
    """A launch after one with the puppet and a small plugin that never finished."""
    from app.plugins.launch_guard import LaunchGuard
    from tests.fakes.plugin_env import isolate

    copy_fixture(tmp_path, "puppet")
    write_plugin(tmp_path, "test.good", GOOD)
    write_plugin(tmp_path, "test.new", {"inside/__init__.py": ""})
    isolate(tmp_path, monkeypatch)
    LaunchGuard().begin(["test.good", PUPPET])
    return launch(off=("test.new",))


def note():
    from app.plugins.paths import plugins_root
    return (plugins_root() / ".starting").exists()


def test_what_was_left_out_is_named_and_does_not_creep_back(held):
    assert held.vm.heldBack == ["Test.Good", "Test Puppet"]
    assert not held.host.usable(PUPPET) and not held.host.usable("test.good")
    assert [held.row(name)["restart"] for name in (PUPPET, "test.good")] == ["", ""]

    held.vm.setEnabled("test.new", True)                # even one that needs no restart
    assert held.row("test.new")["restart"] == "Restart Kroma to turn this on."
    assert held.inside.part("test.good") is None


def test_one_with_only_pages_is_left_out_as_well(tmp_path, monkeypatch, launch):
    from app.plugins.launch_guard import LaunchGuard
    from tests.fakes.plugin_env import isolate

    write_plugin(tmp_path, "test.page", {"pages/A.qml": "import QtQuick\nItem { }"}, contributes={
        "pages": [{"id": "a", "title": "A", "file": "pages/A.qml"}]})
    isolate(tmp_path, monkeypatch)
    LaunchGuard().begin(["test.page"])
    running = launch()

    assert running.vm.heldBack == ["Test.Page"] and running.vm.pages == []
    running.vm.turnOffHeldBack()
    running.vm.setEnabled("test.page", True)
    assert [page["title"] for page in running.vm.pages] == ["A"]


def test_turning_them_off_is_the_end_of_it(held):
    changed = []
    held.vm.plugins_changed.connect(lambda: changed.append(1))

    held.vm.turnOffHeldBack()

    assert held.vm.heldBack == [] and not note() and changed
    assert not held.host.is_enabled(PUPPET) and not held.host.is_enabled("test.good")
    held.vm.setEnabled("test.good", True)
    assert held.inside.part("test.good") is not None


def test_a_restart_tries_them_again(held, monkeypatch):
    monkeypatch.setattr(restart, "_requested", False)
    asked = []
    held.vm.restart_wanted.connect(lambda: asked.append(1))

    held.vm.restart()
    assert asked and note() and not restart._requested  # the window may still say no
    held.vm.restartNow()

    assert not note() and restart._requested
