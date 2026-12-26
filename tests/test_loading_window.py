"""The window that says Kroma is on its way, from ``run.py`` until the real one has drawn.

The launches here are of the real ``run.py`` in a process of its own: what matters is
what happens before ``app.main`` is imported, and in this process it already is.
"""
import json
import os
import subprocess
import sys
import time

import pytest

from conftest import REPO_ROOT

# Runs run.py as a user does, writing down each thing the loading window says. Once
# Kroma's own event loop runs, waits for the loading window to go, then quits.
LAUNCH = """
import json, os, runpy, sys, time
sys.path.insert(0, sys.argv.pop(1))
sys.argv[0] = os.path.join(sys.path[0], "run.py")
from PySide6.QtCore import QCoreApplication, QTimer
from PySide6.QtGui import QGuiApplication
from app.gui import loading_window

windows, said = [], []
step, run = loading_window.LoadingWindow.step, QGuiApplication.exec

def noted(window, *args):
    step(window, *args)
    windows[:] = [window]
    said.append({"text": window.text, "progress": window.progress, "visible": window.isVisible(),
                 "main": "app.main" in sys.modules, "name": QCoreApplication.applicationName(),
                 "desktop": QGuiApplication.desktopFileName(), "audio": os.environ.get("PULSE_PROP_OVERRIDE", "")})

def until_it_goes(*_):
    started, window = time.monotonic(), windows[0]
    found = {"during": window.isVisible()}
    def look():
        if window.isVisible() and time.monotonic() - started < 20:
            return
        found["after"] = window.isVisible()
        found["others"] = [w.title() for w in QGuiApplication.topLevelWindows() if w.isVisible()]
        # Long enough for Qt to have quit, had it taken that for the last window closing.
        timer.stop()
        QTimer.singleShot(300, lambda: (found.update(still_running=True), QGuiApplication.quit()))
    timer = QTimer(interval=5, timeout=look)
    timer.start()
    code = run()
    print("FOUND", json.dumps(found), flush=True)
    return code

loading_window.LoadingWindow.step = noted
QGuiApplication.exec = until_it_goes
exec(os.environ.get("KROMA_TEST_BEFORE", ""))
try:
    runpy.run_path(sys.argv[0], run_name="__main__")
finally:
    print("SAID", json.dumps(said), flush=True)
"""


@pytest.fixture
def launch(tmp_path, qt_app):       # qt_app only marks these as GUI tests, see conftest.py
    """Start Kroma on a fresh vault, and return what was said, what was found and the process."""
    home, vault = tmp_path / "home", tmp_path / "venomvault"
    (vault / ".data").mkdir(parents=True)
    (vault / ".data" / "settings.json").write_text(
        json.dumps({"version": 1, "app": {"updates_check_on_launch": False}}), encoding="utf-8")

    def start(*args, configured=True, **env):
        if configured:
            for config in (home / "config", home / "Library" / "Application Support"):
                (config / "kord").mkdir(parents=True, exist_ok=True)
                (config / "kord" / "kord-config.json").write_text(
                    json.dumps({"version": 1, "vault_path": str(vault)}), encoding="utf-8")
        process = subprocess.run(
            [sys.executable, "-c", LAUNCH, str(REPO_ROOT), *args], cwd=tmp_path,
            capture_output=True, encoding="utf-8", errors="replace", timeout=90,
            env={**os.environ, "HOME": str(home), "USERPROFILE": str(home), "APPDATA": str(home / "config"),
                 "XDG_CONFIG_HOME": str(home / "config"), "XDG_CACHE_HOME": str(home / "cache"),
                 "XDG_DATA_HOME": str(home / "data"),
                 # Not the desktop's media keys, which would show this copy as a player.
                 "DBUS_SESSION_BUS_ADDRESS": "unix:path=/nonexistent",
                 "QT_QPA_PLATFORM": "offscreen", "KROMA_TEST_VAULT": str(vault), **env})
        lines = dict(line.split(" ", 1) for line in process.stdout.splitlines() if line.startswith(("SAID ", "FOUND ")))
        assert "SAID" in lines, process.stderr
        return json.loads(lines["SAID"]), json.loads(lines.get("FOUND", "{}")), process
    return start


def test_it_is_there_from_before_kroma_loads_until_the_window_has_drawn(launch):
    said, found, process = launch()

    assert process.returncode == 0, process.stderr
    assert [step["text"] for step in said] == [
        "Loading Kroma Player…", "Opening your library…", "Starting services…", "Loading the interface…"]
    assert [step["main"] for step in said] == [False, True, True, True]
    assert all(step["visible"] for step in said)
    progress = [step["progress"] for step in said]
    assert progress == sorted(set(progress)) and 0 < progress[0] and progress[-1] < 1
    # Still there when the interface is loaded but has drawn nothing yet, so there is no gap.
    assert found == {"during": True, "after": False, "others": ["Kroma Player"], "still_running": True}


def test_the_application_is_named_before_the_first_window(launch):
    """Wayland reads the name with the first window, and the audio server once, at the first sound."""
    said, _, _ = launch()

    assert said[0]["name"] == "kord" and said[0]["desktop"] == "kroma-player"
    if sys.platform.startswith("linux"):
        assert "application.name='Kroma Player'" in said[0]["audio"]


# Stands in for a user in front of the vault picker.
PICK = """
from pathlib import Path
from app.vault import vault_setup
def pick(initial_error=""):
    print("PICKER", json.dumps(windows[0].isVisible()), flush=True)
    return Path(os.environ["KROMA_TEST_VAULT"])
vault_setup.run_vault_setup = pick
"""


def test_it_makes_way_for_the_vault_picker_and_comes_back(launch):
    said, found, process = launch(configured=False, KROMA_TEST_BEFORE=PICK)

    assert "PICKER false" in process.stdout, process.stderr
    assert said[-1]["text"] == "Loading the interface…" and said[-1]["visible"]
    assert found["after"] is False


def test_it_makes_way_when_the_vault_is_refused(launch, tmp_path):
    """The other way to the picker: a vault that a newer Kroma has opened."""
    marker = tmp_path / "venomvault" / ".data" / "vault.json"
    marker.write_text(json.dumps({"vault_version": 9999}), encoding="utf-8")
    refuse_once = PICK + """
def pick_another(initial_error=""):
    Path(os.environ["KROMA_TEST_VAULT"], ".data", "vault.json").unlink()
    return pick(initial_error)
vault_setup.run_vault_setup = pick_another
"""
    said, _, process = launch(KROMA_TEST_BEFORE=refuse_once)

    assert "PICKER false" in process.stdout, process.stderr
    assert said[-1]["visible"]


def test_a_smoke_test_has_none(launch, tmp_path):
    report = tmp_path / "report.json"
    said, _, process = launch(f"--smoke-test={report}")

    assert said == [], process.stderr
    assert json.loads(report.read_text(encoding="utf-8"))["ok"], process.stderr


def test_opening_it_loads_nothing_slow():
    """It is there to cover the wait, so it cannot be part of it."""
    code = ("import sys; import app.gui.loading_window, app.application; "
            "print(*sorted({m.split('.')[0] if not m.startswith(('PySide6.', 'app.')) else m for m in sys.modules}))")
    loaded = subprocess.run([sys.executable, "-c", code], cwd=REPO_ROOT, capture_output=True,
                            encoding="utf-8", check=True).stdout.split()

    assert {m for m in loaded if m.startswith("PySide6.Qt")} <= {"PySide6.QtCore", "PySide6.QtGui"}
    assert not {"sqlalchemy", "PIL", "mutagen", "app.main", "app.bootstrap"} & set(loaded)


# ---------------------------------------------------------------------------
# The window by itself
# ---------------------------------------------------------------------------


@pytest.fixture
def window(qt_app):
    from app.gui.loading_window import LoadingWindow

    window = LoadingWindow()
    yield window
    window.hide()
    window.deleteLater()


def filled(window):
    """How many pixels of the bar are filled in, in what is on the screen."""
    image = window.screen().grabWindow(window.winId()).toImage()
    assert not image.isNull()
    bar = window.bar
    y, scale = bar.center().y(), image.width() / window.width()
    colors = [image.pixelColor(int(x * scale), int(y * scale)) for x in range(int(bar.left()), int(bar.right()))]
    return sum(color.saturation() > 100 and color.value() > 120 for color in colors)


def test_the_bar_moves_without_the_event_loop(window):
    """Nothing processes events while Kroma starts, so a step is drawn before it returns."""
    window.step(0.25, "One")
    quarter = filled(window)
    window.step(0.75, "Two")

    width = window.bar.width()
    assert abs(quarter - width * 0.25) < 6 and abs(filled(window) - width * 0.75) < 6


def test_a_step_runs_nothing_else_that_waits_for_the_event_loop(window):
    """Work the services put off until there is an interface must not run before there is one."""
    from PySide6.QtCore import QTimer

    window.step(0.1, "Showing the window may process events")
    ran = []
    QTimer.singleShot(0, lambda: ran.append(True))
    time.sleep(0.01)
    window.step(0.6, "Loading the interface…")

    assert ran == []


def test_what_a_step_drew_is_sent_off_at_once(window):
    """On Wayland it otherwise waits for the event loop, and the bar never moves.

    Nothing offscreen can show that. It takes a real compositor, and this signal is what
    Qt's Wayland and X11 plugins send what they have on.
    """
    from PySide6.QtCore import QAbstractEventDispatcher

    window.step(0.1, "One")
    sent = []
    dispatcher = QAbstractEventDispatcher.instance()
    note = lambda: sent.append(window.text)      # noqa: E731
    dispatcher.aboutToBlock.connect(note)
    window.step(0.6, "Two")
    dispatcher.aboutToBlock.disconnect(note)

    assert sent == ["Two"]


def test_one_the_user_closed_stays_closed(window, qt_app):
    from PySide6.QtQuick import QQuickWindow

    window.step(0.1, "One")
    window.close()
    window.step(0.6, "Two")
    assert not window.isVisible()
    window.finish(QQuickWindow())
    assert not window.isVisible()


def test_it_goes_even_if_the_window_never_draws(window, qt_app, monkeypatch):
    """One that opens minimised or on another desktop may not draw for a long time."""
    from PySide6.QtQuick import QQuickWindow

    from app.gui import loading_window

    monkeypatch.setattr(loading_window, "GIVE_UP_MS", 50)
    hidden = QQuickWindow()
    window.step(0.6, "Loading the interface…")
    window.finish(hidden)
    assert window.isVisible() and window.progress == 1

    deadline = time.monotonic() + 5
    while window.isVisible() and time.monotonic() < deadline:
        qt_app.processEvents()
    assert not window.isVisible()


def test_it_is_gone_before_kroma_says_it_stopped(window, monkeypatch):
    """The message box on Windows waits for a click, with the loading window in front of it."""
    from app import main

    def broken(loading):
        loading.step(0.4, "Opening your library…")
        raise RuntimeError("broken")

    seen = []
    monkeypatch.setattr(main, "configure_logging", lambda: None)
    monkeypatch.setattr(main, "_main", broken)
    monkeypatch.setattr(main, "_report_fatal", lambda: seen.append(window.isVisible()))

    assert main.main(window) == 1
    assert seen == [False]
