"""Starting Kroma again: what is run, and with what around it."""
from __future__ import annotations

import sys

import pytest

from app.system import restart
from app.system.restart import restart_command


@pytest.fixture
def frozen(monkeypatch):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", "/opt/kroma/kroma-player")


def test_from_source_it_is_the_same_interpreter_and_script(monkeypatch):
    monkeypatch.delattr(sys, "frozen", raising=False)
    # A terminal inside another AppImage has this set, and Kroma is not that program.
    command, _ = restart_command(["python", "run.py", "a b"], {"APPIMAGE": "/apps/editor"})
    assert command == [sys.executable, "run.py", "a b"]

    command, _ = restart_command(["python", "-m", "app.main"], {})
    assert command == [sys.executable, "-m", "app.main"]


def test_a_release_runs_its_own_executable(frozen):
    command, _ = restart_command(["kroma-player", "a b"], {})

    assert command == ["/opt/kroma/kroma-player", "a b"]


def test_an_appimage_runs_the_file_and_not_what_is_mounted_from_it(frozen):
    command, _ = restart_command(["/tmp/.mount_x/kroma-player"], {"APPIMAGE": "/home/me/Kroma.AppImage"})

    assert command == ["/home/me/Kroma.AppImage"]


def test_what_was_asked_of_one_launch_is_not_asked_of_the_next(frozen):
    command, _ = restart_command(["kroma-player", "--safe-mode", "--reset-layout", "--other"], {})

    assert command == ["/opt/kroma/kroma-player", "--other"]


def test_the_environment_is_a_clean_one(frozen):
    _, environment = restart_command(["kroma-player"], {"_PYI_ARCHIVE_FILE": "x", "HOME": "/home/me"})

    assert "_PYI_ARCHIVE_FILE" not in environment and environment["HOME"] == "/home/me"


def test_it_happens_only_when_it_was_asked_for(monkeypatch):
    started = []
    monkeypatch.setattr(restart, "_start", lambda *what: started.append(what))
    monkeypatch.setattr(restart, "_requested", False)

    restart.restart_if_requested()
    assert started == []

    restart.request()
    restart.restart_if_requested()
    assert len(started) == 1


def test_one_that_cannot_start_does_not_fail(monkeypatch, caplog):
    def refuse(*_what):
        raise OSError("moved away")

    monkeypatch.setattr(restart, "_start", refuse)
    monkeypatch.setattr(restart, "_requested", True)

    restart.restart_if_requested()

    assert "moved away" in caplog.text
