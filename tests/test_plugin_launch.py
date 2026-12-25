"""Kroma started for real with plugins inside it, in a process of its own.

What matters is that there is always a window. A plugin may be missing from it, and
then Settings says why.
"""
from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from tests.fakes.plugin_env import PUPPET, FIXTURES, compile_plugin, copy_fixture, write_plugin
from test_startup import machine  # noqa: F401 - a fixture

# Says how the plugins stand once the window is up. More steps can add to `found`.
FOUND = """
import json, sys
from pathlib import Path
from PySide6.QtCore import QObject
from app.plugins.interface import InterfaceStack
from app.plugins.paths import plugins_root
plugins = engine.rootContext().contextProperty("pluginsVM")
inside = plugins._inside
puppet = window.findChild(QObject, "testPuppet")
found = {
    "puppet": puppet is not None,
    "bar": window.findChild(QObject, "playerPanel") is not None,
    "replaced": [layer.plugin_id for layer in inside.layers],
    # Qt has one of its own.
    "interceptors": sum(isinstance(i, InterfaceStack) for i in engine.urlInterceptors()),
    "note": (plugins_root() / ".starting").exists(),
    "held": inside.held_back,
    "errors": {r.id: r.error for r in inside.host.records()},
}
"""
# A step's own functions would keep the engine for longer than Kroma does.
TELL = """
print("FOUND", json.dumps(found), flush=True)
globals().clear()
"""


class Launches:
    def __init__(self, machine, folder):                # noqa: F811
        self.machine = machine
        self.folder = folder
        self.ids = []

    @property
    def note(self) -> Path:
        return self.machine.home / "config" / "kord" / "plugins" / ".starting"

    def turn_on(self, *ids):
        self.machine.write("settings.json", {
            "version": 1, "app": {"updates_check_on_launch": False},
            "plugins": {plugin_id: {"enabled": True} for plugin_id in ids}})

    def run(self, steps="", **env):
        if (self.folder / "checkouts").is_dir():
            env.setdefault("KROMA_PLUGIN_DIR", str(self.folder / "checkouts"))
        return self.machine.launch(KROMA_TEST_STEPS=FOUND + steps + TELL, **env)

    def found(self, steps="", **env):
        process = self.run(steps, **env)
        assert process.returncode == 0, process.stderr
        line = next(line for line in process.stdout.splitlines() if line.startswith("FOUND "))
        return json.loads(line.removeprefix("FOUND ")), process.stderr


@pytest.fixture
def kroma(machine, tmp_path):                           # noqa: F811
    return Launches(machine, tmp_path)


def test_a_plugin_is_on_the_player_bar_and_around_a_function(kroma):
    copy_fixture(kroma.folder, "puppet")
    kroma.turn_on(PUPPET)

    found, said = kroma.found("""
from app.queue.queue_manager import QueueManager
QueueManager().advance()
found["beats"] = puppet.property("beats")
found["window"] = sys.modules["inside:test/puppet.hooks"].window is window
""")

    assert found["puppet"] and found["bar"] and found["replaced"] == [PUPPET]
    assert found["interceptors"] == 1
    assert found["beats"] == 1 and found["window"]
    assert found["errors"] == {PUPPET: ""} and ".qml:" not in said
    assert found["note"] and not kroma.note.exists()    # gone once Kroma was closed


def test_a_compiled_plugin_is_the_same_plugin(kroma):
    compile_plugin(FIXTURES / "puppet", kroma.folder / "checkouts" / "puppet")
    kroma.turn_on(PUPPET)

    found, said = kroma.found("""
from app.queue.queue_manager import QueueManager
QueueManager().advance()
found["beats"] = puppet.property("beats")
""")

    assert found["puppet"] and found["bar"] and found["replaced"] == [PUPPET]
    assert found["beats"] == 1 and found["errors"] == {PUPPET: ""} and ".qml:" not in said


def test_a_plugin_folder_may_have_any_name(kroma):
    home = kroma.folder / "Plug ins – Zoë #1"
    copy_fixture(home, "puppet")
    kroma.turn_on(PUPPET)

    found, _ = kroma.found(KROMA_PLUGIN_DIR=str(home / "checkouts"))

    assert found["puppet"] and found["errors"] == {PUPPET: ""}


def test_a_plugin_folder_may_be_named_from_the_current_one(kroma):
    copy_fixture(kroma.folder, "puppet")
    kroma.turn_on(PUPPET)

    found, _ = kroma.found(KROMA_PLUGIN_DIR=os.path.relpath(
        kroma.folder / "checkouts", kroma.machine.elsewhere))

    assert found["puppet"] and found["errors"] == {PUPPET: ""}


LOOK = """
from PySide6.QtCore import QPointF, Qt
from PySide6.QtTest import QTest
def below(item):
    for child in item.childItems():
        yield child
        yield from below(child)
def named(name):
    return next((item for item in below(window.contentItem()) if item.objectName() == name), None)
def page():
    there = named("dancePage")
    return there is not None and there.isVisible() and there.width() > 100
"""
OPEN = LOOK + """
found["at first"] = page()
QTest.mouseClick(window, Qt.LeftButton, Qt.NoModifier, named("nav_Dance floor").mapToScene(QPointF(20, 9)).toPoint())
QTest.qWait(300)
found["page"] = page()
"""


@pytest.fixture
def dance(kroma):
    """A plugin with a page, and nothing else."""
    write_plugin(kroma.folder, "test.dance", {
        "pages/Dance.qml": "import QtQuick\nItem { objectName: 'dancePage' }"}, contributes={
        "pages": [{"id": "dance", "title": "Dance floor", "icon": "disc", "file": "pages/Dance.qml"}]})
    kroma.turn_on("test.dance")
    return kroma


def test_a_page_that_was_open_is_there_at_the_next_launch(dance):
    before, _ = dance.found(OPEN)
    after, said = dance.found(LOOK + 'found["page"] = page()')

    assert not before["at first"] and before["page"]
    assert after["page"] and after["errors"] == {"test.dance": ""} and ".qml:" not in said


def test_a_page_that_brings_kroma_down_is_left_out_too(dance):
    """It is in the panels that were saved, so every launch would open it again."""
    assert dance.found(OPEN)[0]["page"]
    assert dance.run(LOOK + "assert page()\nimport os\nos._exit(3)\n").returncode == 3

    found, _ = dance.found(LOOK + 'found["page"] = page()')

    assert found["bar"] and not found["page"] and found["held"] == ["test.dance"]


def test_without_plugins_inside_nothing_is_added(kroma):
    copy_fixture(kroma.folder, "puppet")                # there, and off

    found, _ = kroma.found("""
from PySide6.QtTest import QTest
QTest.qWait(1700)
found["asked"] = window.findChild(QObject, "pluginsLeftOutNotice").property("visible")
""")

    assert found["bar"] and not found["puppet"] and not found["asked"]
    assert found["interceptors"] == 0 and not found["note"]
    assert not kroma.note.parent.exists()


def test_a_file_that_does_not_compile_leaves_its_plugin_out(kroma):
    copy_fixture(kroma.folder, "puppet")
    write_plugin(kroma.folder, "test.broken", {
        "interface/components/playback/PlayerBar.qml": "import QtQuick\nItem { nonsense:: 3 }",
        "inside/__init__.py": "def activate(kroma):\n    pass\n"})
    kroma.turn_on(PUPPET, "test.broken")

    found, _ = kroma.found()

    assert found["puppet"] and found["replaced"] == [PUPPET]
    assert "PlayerBar.qml:2" in found["errors"]["test.broken"] and not found["errors"][PUPPET]


def test_a_broken_script_costs_the_plugins_that_replace_files_and_not_the_window(kroma):
    # Scripts are only compiled with the file that uses them, so nothing saw it coming.
    write_plugin(kroma.folder, "test.script", {
        "interface/components/playback/PlayerLayout.js": "function place( { broken"})
    write_plugin(kroma.folder, "test.quiet", {
        "inside/__init__.py": "ran = []\ndef activate(kroma):\n    ran.append(1)\n"})
    kroma.turn_on("test.script", "test.quiet")

    found, _ = kroma.found('found["quiet"] = sys.modules["inside:test/quiet"].ran')

    assert found["bar"] and found["replaced"] == [] and found["interceptors"] == 0
    assert found["errors"]["test.script"] and found["errors"]["test.quiet"] == ""
    assert found["quiet"] == [1]


def test_after_a_crash_kroma_starts_without_them(kroma):
    copy_fixture(kroma.folder, "puppet")
    write_plugin(kroma.folder, "test.crash", {
        "inside/__init__.py": "import os\ndef activate(kroma):\n    os._exit(3)\n"})
    kroma.turn_on(PUPPET, "test.crash")
    assert kroma.run().returncode == 3

    ask = """
from PySide6.QtTest import QTest
QTest.qWait(1700)
asked = window.findChild(QObject, "pluginsLeftOutNotice")
found["asked"] = asked.property("body") if asked.property("visible") else ""
"""
    for _ in range(2):                                  # until someone decides
        found, _said = kroma.found(ask)
        assert found["bar"] and not found["puppet"]
        assert found["held"] == ["test.crash", PUPPET] and kroma.note.exists()
        assert "Test.Crash, Test Puppet" in found["asked"]

    found, _said = kroma.found(ask + """
asked.close()
plugins.refresh()                                       # says that the plugins changed
QTest.qWait(1700)
found["again"] = asked.property("visible")
asked.other.emit()                                      # Turn off
found["held"] = inside.held_back
""")
    assert found["asked"] and not found["again"], "it asks once each time"
    assert found["held"] == [] and not kroma.note.exists()


@pytest.mark.skipif(os.name == "nt" or not hasattr(os, "geteuid") or os.geteuid() == 0,
                    reason="nothing is read-only for this user")
def test_a_plugin_folder_that_cannot_be_written_is_no_obstacle(kroma):
    import shutil

    installed = kroma.note.parent / PUPPET
    shutil.copytree(FIXTURES / "puppet", installed)
    kroma.turn_on(PUPPET)
    folders = [kroma.note.parent, installed, *(p for p in installed.rglob("*") if p.is_dir())]
    for folder in folders:
        folder.chmod(0o500)
    try:
        found, _ = kroma.found()
    finally:
        for folder in folders:
            folder.chmod(0o700)

    assert found["puppet"] and not found["note"]


# -- starting again ----------------------------------------------------------

# In the first of the two processes: change something, and press Restart now.
FIRST = """
again = Path(plugins_root()).parent / "again"
if not again.exists():
    again.touch()
    {change}
    plugins.restart()
"""
LEFT = """
from app.queue.queue_manager import QueueManager
found["wrapped"] = hasattr(QueueManager.advance, "__wrapped__")
found["imported"] = [name for name in sys.modules if name.startswith("inside:")]
found["part"] = plugins.part("test.puppet") is not None
"""


def runs(kroma, steps, **env):
    """What each process of one launch found."""
    process = kroma.run(steps, **env)
    assert process.returncode == 0, process.stderr
    return [json.loads(line.removeprefix("FOUND "))
            for line in process.stdout.splitlines() if line.startswith("FOUND ")]


def test_restart_now_turns_a_plugin_on(kroma):
    copy_fixture(kroma.folder, "puppet")

    before, after = runs(kroma, FIRST.format(change=f'plugins.setEnabled("{PUPPET}", True)'))

    assert not before["puppet"] and before["replaced"] == []
    assert after["puppet"] and after["replaced"] == [PUPPET] and not kroma.note.exists()


def test_after_it_is_turned_off_nothing_of_it_is_left(kroma):
    copy_fixture(kroma.folder, "puppet")
    kroma.turn_on(PUPPET)

    before, after = runs(kroma, FIRST.format(change=f'plugins.setEnabled("{PUPPET}", False)') + LEFT)

    assert before["puppet"] and before["wrapped"] and before["part"] and before["imported"]
    assert not after["puppet"] and after["bar"] and after["interceptors"] == 0
    assert (after["wrapped"], after["part"], after["imported"]) == (False, False, [])
    assert not after["note"] and not kroma.note.exists()


def test_trying_again_after_a_crash_runs_them(kroma):
    root = write_plugin(kroma.folder, "test.crash", {
        "inside/__init__.py": "import os\ndef activate(kroma):\n    os._exit(3)\n"})
    kroma.turn_on("test.crash")
    assert kroma.run().returncode == 3
    (root / "inside" / "__init__.py").write_text("fixed = True\n", encoding="utf-8")

    before, after = runs(kroma, FIRST.format(change="pass") + LEFT)

    assert before["held"] == ["test.crash"] and before["imported"] == []
    assert after["held"] == [] and after["imported"] == ["inside:test/crash"]
    assert not kroma.note.exists()


def test_a_removal_is_finished_by_the_restart(kroma):
    import shutil

    installed = kroma.note.parent / PUPPET
    shutil.copytree(FIXTURES / "puppet", installed)
    kroma.turn_on(PUPPET)

    before, after = runs(kroma, FIRST.format(change=f'plugins.uninstall("{PUPPET}")'))

    assert before["puppet"] and not after["puppet"] and not installed.exists()
