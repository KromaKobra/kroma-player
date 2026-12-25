"""Letting go of a service registry, which Python does on whichever thread it likes."""
import gc
import os
import subprocess
import sys
import threading
import time

from PySide6.QtCore import QCoreApplication

from app.activity.playback_tracker import PlaybackTracker
from app.bootstrap import create_service_registry
from tests.conftest import REPO_ROOT


def test_one_can_be_collected_by_its_own_history_writer(qt_app, tmp_path, monkeypatch):
    """The writer can start a collection while it holds the lock of its queue. If the
    registry was then closed on the spot, it waited for that lock itself, for good. No
    other collection could run after that, and the process never ended."""
    monkeypatch.setenv("KROMA_DATA_DIR", str(tmp_path))
    closed_on, collected = [], threading.Event()
    close = PlaybackTracker.shutdown
    monkeypatch.setattr(PlaybackTracker, "shutdown",
                        lambda self: (closed_on.append(threading.current_thread()), close(self))[1])
    registry = create_service_registry()
    writer = registry.get_service("activity_recorder").writer
    size = writer.queue._qsize

    def collect_first():                        # get() asks this with the lock held
        if threading.current_thread() is writer and not collected.is_set():
            gc.collect()
            collected.set()
        return size()

    gc.disable()
    try:
        del registry
        writer.queue._qsize = collect_first
        ended = collected.wait(10)
        if not ended:
            writer.queue.mutex.release()        # or this run would not end either
        assert ended, "the collection is waiting for a lock of its own thread"
    finally:
        gc.enable()

    deadline = time.monotonic() + 5
    while writer.is_alive() and time.monotonic() < deadline:
        QCoreApplication.processEvents()
        time.sleep(.01)
    assert not writer.is_alive(), "it still has the database open"
    assert closed_on == [threading.main_thread()]


ENDING = """
import sys
from pathlib import Path
import sqlalchemy                           # as under pytest: its exit hook comes after Qt's
from PySide6.QtGui import QGuiApplication
from app.utils.library_paths import set_library_root
vault = Path(sys.argv[1])
(vault / ".data").mkdir(parents=True)
set_library_root(vault)
app = QGuiApplication([])
import app.bootstrap as bootstrap
kept = bootstrap.create_service_registry()
kept.get_service("shuffle_leaning")._read()          # a thread that is still running
"""


def test_one_that_is_still_there_is_released_when_the_process_ends(tmp_path):
    env = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "KROMA_DATA_DIR": str(tmp_path)}
    ended = subprocess.run([sys.executable, "-c", ENDING, str(tmp_path / "library")], cwd=REPO_ROOT, env=env,
                           capture_output=True, text=True, timeout=30)

    assert ended.returncode == 0, ended.stderr
    assert "Traceback" not in ended.stderr and "QThread" not in ended.stderr
