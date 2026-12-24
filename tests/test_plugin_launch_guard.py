"""A note left while Kroma starts with plugins inside it, and what one left behind means.

If it is still there at the next launch, the last one never got a window up, and one
of the plugins it names is the likely reason.
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import time

import pytest

from app.plugins.launch_guard import LaunchGuard
from app.plugins.paths import plugins_root
from tests.fakes.plugin_env import isolate, write_plugin

IDS = ["a.one", "b.two"]


@pytest.fixture
def note(tmp_path, monkeypatch):
    isolate(tmp_path, monkeypatch)
    return plugins_root() / ".starting"


@pytest.fixture
def dead_pid():
    process = subprocess.Popen([sys.executable, "-c", ""])
    process.wait()
    return process.pid


def left_by(note, pid, age=0):
    """What a launch by *pid*, *age* seconds ago, left."""
    note.parent.mkdir(parents=True, exist_ok=True)
    note.write_text(json.dumps({"pid": pid, "at": time.time() - age, "plugins": IDS}), encoding="utf-8")
    return note.read_bytes()


def test_a_launch_that_worked_leaves_nothing(note):
    guard = LaunchGuard()
    assert guard.failed() == []

    guard.begin(IDS)
    assert note.is_file()
    guard.good()

    assert not note.exists() and LaunchGuard().failed() == []


def test_one_that_never_finished_says_what_was_on(note, dead_pid):
    left_by(note, dead_pid)

    assert LaunchGuard().failed() == IDS


def test_a_restart_may_have_the_same_process_id(note):
    left_by(note, os.getpid())

    assert LaunchGuard().failed() == IDS


def test_a_second_kroma_that_is_starting_is_no_crash(note):
    other = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
    try:
        before = left_by(note, other.pid)
        guard = LaunchGuard()

        assert guard.failed() == []
        guard.begin(["c.three"])
        guard.good()

        assert note.read_bytes() == before
    finally:
        other.communicate(b"\n")


@pytest.mark.parametrize("age", [121, -3600])
def test_an_old_note_is_a_crash_whoever_has_its_process_id_now(note, age):
    other = subprocess.Popen([sys.executable, "-c", "input()"], stdin=subprocess.PIPE)
    try:
        left_by(note, other.pid, age)
        assert LaunchGuard().failed() == IDS
    finally:
        other.communicate(b"\n")


@pytest.mark.parametrize("text", ["", "{", "[]", "3", '{"pid": "x", "plugins": 4}', '{"pid": 1}'])
def test_a_damaged_note_says_nothing(note, text):
    note.parent.mkdir(parents=True)
    note.write_text(text, encoding="utf-8")

    assert LaunchGuard().failed() == []


def test_a_note_that_was_there_is_not_this_launchs_to_remove(note, dead_pid):
    left_by(note, dead_pid)
    guard = LaunchGuard()
    guard.failed()

    guard.good()
    assert note.exists()
    guard.forget()
    assert not note.exists()


def test_a_folder_that_cannot_be_written_stops_nothing(note):
    # A file where the folder should be: refused on every system, for every user.
    note.parent.parent.mkdir(parents=True, exist_ok=True)
    note.parent.write_text("", encoding="utf-8")
    guard = LaunchGuard()

    guard.begin(IDS)
    guard.good()
    guard.forget()

    assert guard.failed() == []


# -- what it means for the plugins -------------------------------------------


@pytest.fixture
def launch(tmp_path, monkeypatch, note):
    """Prepare the plugins inside Kroma, as a launch does. Says which of them ran."""
    from app.plugins.inside import InsidePlugins
    from tests.conftest import GUI
    from tests.fakes.plugin_env import all_host

    for plugin_id in IDS:
        write_plugin(tmp_path, plugin_id, {"inside/__init__.py": ""})

    def go(**options):
        inside = InsidePlugins(all_host(tmp_path, monkeypatch, **options), GUI, LaunchGuard())
        inside.prepare()
        ran = sorted(name for name in sys.modules if name.startswith("inside:"))
        for name in ran:
            del sys.modules[name]
        return inside, ran
    return go


def test_after_a_launch_that_never_finished_nothing_runs_inside(launch, note, dead_pid):
    before = left_by(note, dead_pid)

    inside, ran = launch()

    assert ran == [] and inside.held_back == IDS
    assert note.read_bytes() == before                  # until someone decides


def test_turning_them_all_off_was_deciding(launch, note, dead_pid):
    left_by(note, dead_pid)

    inside, ran = launch(off=IDS)

    assert ran == [] and inside.held_back == [] and not note.exists()


def test_safe_mode_decides_nothing(launch, note, dead_pid):
    before = left_by(note, dead_pid)

    inside, ran = launch(safe_mode=True)

    assert ran == [] and inside.held_back == [] and note.read_bytes() == before


def test_the_note_is_there_before_any_plugin_runs(tmp_path, launch, note):
    write_plugin(tmp_path, "a.zero", {"inside/__init__.py": f"""
from pathlib import Path
assert Path({str(note)!r}).is_file()
"""})
    inside, ran = launch()

    assert ran == ["inside:a/one", "inside:a/zero", "inside:b/two"]
    assert inside.host.record("a.zero").error == ""
    assert json.loads(note.read_text(encoding="utf-8"))["plugins"] == ["a.one", "a.zero", "b.two"]


def test_without_a_plugin_inside_there_is_no_note(tmp_path, launch, note):
    launch(off=IDS)

    assert not note.exists()
