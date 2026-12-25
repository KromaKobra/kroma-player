"""Asking the programs Kroma and its plugins need for their versions.

A program is only asked when somebody looks at Settings, and never on the GUI thread:
one that is slow to answer, as the yt-dlp of Windows is, held up every launch by that
much before. The programs here are real ones, scripts on a ``PATH`` of the test's own.
"""
import os
import sys
import time

import pytest

from app.plugins import programs
from app.plugins.program_versions import ProgramVersions
from app.plugins.providers import ProviderRegistry
from app.settings.store import SettingsStore
from app.viewmodels.dependencies_view_model import DependenciesViewModel
from app.viewmodels.plugins_view_model import PluginsViewModel
from tests.fakes.plugin_env import all_host, write_plugin

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="the programs are shell scripts")


class Machine:
    """A ``PATH`` with nothing on it but what a test puts there."""

    def __init__(self, folder):
        self.folder = folder
        folder.mkdir()

    def install(self, name, says, then="", first=""):
        path = self.folder / name
        path.write_text(f"#!/bin/sh\necho x >> '{self.folder}/{name}.runs'\n{first}\necho '{says}'\n{then}\n")
        path.chmod(0o755)

    def runs(self, name):
        runs = self.folder / f"{name}.runs"
        return len(runs.read_text().splitlines()) if runs.exists() else 0


@pytest.fixture
def machine(tmp_path, monkeypatch):
    made = Machine(tmp_path / "bin")
    monkeypatch.setenv("PATH", f"{made.folder}{os.pathsep}/usr/bin{os.pathsep}/bin")
    made.install("ffmpeg", "ffmpeg version 8.0")
    programs.clear_cache()
    yield made
    programs.clear_cache()


@pytest.fixture
def host(tmp_path, monkeypatch, machine):
    write_plugin(tmp_path, "test.fetch", {"main.py": ""}, requires={"programs": [
        {"name": "fetcher", "minVersion": "2026.08.19"}]})
    return all_host(tmp_path, monkeypatch, off=("test.fetch",))


@pytest.fixture
def versions(qt_app, host):
    made = ProgramVersions(host)
    yield made
    made.shutdown()


def until(app, true, seconds=8):
    deadline = time.monotonic() + seconds
    while not true():
        assert time.monotonic() < deadline, "it did not happen in time"
        app.processEvents()
        time.sleep(0.005)


def row(vm, name):
    return next(program for program in vm.programs if program["name"] == name)


def test_reading_what_is_installed_runs_nothing(qt_app, machine, host, versions):
    machine.install("fetcher", "2026.12.01")
    host.set_enabled("test.fetch", True)
    system = DependenciesViewModel(host, versions)
    plugins = PluginsViewModel(host, ProviderRegistry(host), SettingsStore({}, {}), versions=versions)

    assert row(system, "ffmpeg")["available"] and row(system, "fetcher")["available"]
    assert plugins.plugins[0]["programs"][0]["available"]
    qt_app.processEvents()
    versions.shutdown()

    assert (machine.runs("ffmpeg"), machine.runs("fetcher")) == (0, 0)


def test_looking_does_not_wait_for_an_answer(qt_app, machine, host, versions):
    gate = machine.folder / "gate"
    machine.install("ffmpeg", "ffmpeg version 8.0", first=f"while [ ! -e '{gate}' ]; do sleep 0.02; done")
    system = DependenciesViewModel(host, versions)
    heard = []
    system.changed.connect(lambda: heard.append(row(system, "ffmpeg")["version"]))

    system.refresh()
    assert heard == [""], "it is there, and has not said which it is"
    gate.touch()
    until(qt_app, lambda: len(heard) > 1)

    assert heard == ["", "ffmpeg version 8.0"]


def test_a_program_that_is_too_old_is_said_on_both_pages(qt_app, machine, host, versions):
    machine.install("fetcher", "2026.01.01")
    host.set_enabled("test.fetch", True)
    system = DependenciesViewModel(host, versions)
    plugins = PluginsViewModel(host, ProviderRegistry(host), SettingsStore({}, {}), versions=versions)
    heard = []
    plugins.plugins_changed.connect(lambda: heard.append(plugins.plugins[0]["programs"][0]["stale"]))

    versions.look_again()
    until(qt_app, lambda: heard)

    assert heard == [True]
    assert row(system, "fetcher")["stale"]


def test_the_plugins_page_looks_too(qt_app, machine, host, versions):
    machine.install("fetcher", "2026.01.01")
    plugins = PluginsViewModel(host, ProviderRegistry(host), SettingsStore({}, {}), versions=versions)

    plugins.refresh()

    until(qt_app, lambda: plugins.plugins[0]["programs"][0]["stale"])


def test_an_update_is_seen_and_the_old_answer_stands_until_then(qt_app, machine, versions):
    versions.look_again()
    until(qt_app, lambda: versions.known("ffmpeg", ("-version",)))
    machine.install("ffmpeg", "ffmpeg version 9.0")

    versions.look_again()
    assert versions.known("ffmpeg", ("-version",)) == "ffmpeg version 8.0"
    until(qt_app, lambda: versions.known("ffmpeg", ("-version",)) == "ffmpeg version 9.0")


def test_the_same_answer_again_is_no_change(qt_app, machine, versions):
    """A change builds every plugin's settings on the page again, under the user's hands."""
    heard = []
    versions.changed.connect(lambda: heard.append(1))
    versions.look_again()
    until(qt_app, lambda: heard)

    versions.look_again()
    until(qt_app, lambda: not versions.busy)

    assert machine.runs("ffmpeg") == 2
    assert heard == [1]


def test_looking_twice_at_once_asks_once(qt_app, machine, versions):
    versions.look_again()
    versions.look_again()
    until(qt_app, lambda: not versions.busy)

    assert machine.runs("ffmpeg") == 1


def test_a_plugin_that_arrives_while_settings_is_open_is_asked_about(qt_app, tmp_path, machine, host, versions):
    machine.install("other", "1.2.3")
    versions.look_again()
    until(qt_app, lambda: not versions.busy)
    write_plugin(tmp_path, "test.other", {"main.py": ""}, requires={"programs": [{"name": "other"}]})

    host.discover()
    until(qt_app, lambda: versions.known("other", ("--version",)) == "1.2.3")

    assert machine.runs("ffmpeg") == 1, "what is known is not asked again"


def test_a_plugin_that_changes_before_anyone_looked_runs_nothing(qt_app, machine, host, versions):
    host.discover()
    assert not versions.busy
    versions.shutdown()
    assert machine.runs("ffmpeg") == 0


def test_a_program_that_fails_has_no_version(qt_app, machine, versions):
    machine.install("ffmpeg", "cannot start", then="exit 3")
    versions.look_again()
    until(qt_app, lambda: not versions.busy)

    assert machine.runs("ffmpeg") == 1
    assert versions.known("ffmpeg", ("-version",)) == ""


def test_quitting_does_not_wait_for_a_program_that_hangs(qt_app, machine, versions):
    """Not even for what it started, which holds on to its output when it is ended."""
    machine.install("ffmpeg", "never", first="sleep 30")
    versions.look_again()
    until(qt_app, lambda: machine.runs("ffmpeg"))

    started = time.monotonic()
    versions.shutdown()

    assert time.monotonic() - started < 3


def test_the_application_shares_one_and_ends_it(qt_app, tmp_path, monkeypatch, machine):
    from app.bootstrap import create_service_registry, persist_app_state
    from tests.fakes.plugin_env import isolate

    isolate(tmp_path, monkeypatch)
    registry = create_service_registry()
    machine.install("ffmpeg", "never", first="sleep 30")
    registry.get_service("plugins_view_model").refresh()
    until(qt_app, lambda: machine.runs("ffmpeg"))
    assert registry.get_service("program_versions").busy

    started = time.monotonic()
    persist_app_state(registry)

    assert time.monotonic() - started < 5
