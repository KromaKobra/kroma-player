"""How loud a song is along its length: measured, kept, and shown for the right song.

What the player draws from it is `test_player_bar.py`'s business.
"""
from __future__ import annotations

import array
import math
import os
import sqlite3
import subprocess
import sys
import threading
import time
import wave

import pytest
from PySide6.QtCore import QObject, Signal

from app.audio import loudness
from app.audio.loudness import BARS, measure
from app.audio.loudness_store import LoudnessStore
from app.utils.binaries import ffmpeg_path
from app.utils.proc import FFMPEG_MISSING, read_ffmpeg, run_ffmpeg
from app.viewmodels import loudness_view_model
from app.viewmodels.loudness_view_model import LoudnessViewModel

needs_ffmpeg = pytest.mark.skipif(ffmpeg_path() is None, reason="needs ffmpeg on PATH")
RATE = 8000


def write(path, *parts):
    """A sound file of (seconds, loudness from 0 to 1) parts, one after another."""
    samples = array.array("h")
    for seconds, level in parts:
        samples.extend(round(32767 * level * math.sin(i / 3)) for i in range(round(seconds * RATE)))
    with wave.open(str(path), "wb") as file:
        file.setnchannels(1)
        file.setsampwidth(2)
        file.setframerate(RATE)
        file.writeframes(samples.tobytes())
    return path


# ------------------------------------------------------------- measuring


@needs_ffmpeg
def test_a_loud_middle_gives_tall_bars_in_the_middle(tmp_path):
    levels = measure(write(tmp_path / "a.wav", (4, .1), (4, .8), (4, .1)))
    assert len(levels) == BARS == 400
    first, middle, last = levels[5:128], levels[139:261], levels[272:395]
    assert min(middle) >= 250
    assert 0 < max(first) < 25 and 0 < max(last) < 25


@needs_ffmpeg
def test_one_loud_click_does_not_flatten_the_rest(tmp_path):
    levels = measure(write(tmp_path / "a.wav", (6, .1), (.05, 1), (6, .1)))
    assert sorted(levels)[50] > 240


@needs_ffmpeg
def test_noise_between_a_few_loud_moments_stays_low(tmp_path):
    """Loud for under a twentieth of the song, so most of it is what a percentile sees."""
    levels = measure(write(tmp_path / "a.wav", (10, .002), (.3, .9), (10, .002)))
    assert max(levels) == 255 and sorted(levels)[200] < 5


@needs_ffmpeg
@pytest.mark.parametrize("made", ["silent", "short", "damaged", "empty", "missing"])
def test_silent_short_and_damaged_files(tmp_path, made):
    path = tmp_path / "a.wav"
    if made == "silent":
        write(path, (5, 0))
    elif made == "short":
        write(path, (.02, .8))
    elif made != "missing":
        path.write_bytes(b"" if made == "empty" else b"OggS not really" * 50)
    assert measure(path) == b""


def test_reading_without_ffmpeg_says_so(tmp_path):
    with pytest.raises(RuntimeError, match="ffmpeg is not available") as failed:
        read_ffmpeg([str(tmp_path / "no-such-program")])
    assert str(failed.value) == FFMPEG_MISSING


def test_reading_returns_what_was_written_and_a_failure_says_why():
    assert read_ffmpeg([sys.executable, "-c", "import sys; sys.stdout.buffer.write(bytes(range(256)) * 999)"]) \
        == bytes(range(256)) * 999
    with pytest.raises(RuntimeError, match="ffmpeg failed: it broke"):
        read_ffmpeg([sys.executable, "-c", "import sys; sys.exit('it broke')"])


@pytest.mark.parametrize("why", ["cancelled", "too long"])
def test_reading_can_be_stopped(tmp_path, why):
    """And the program is gone, not left running."""
    pid = tmp_path / "pid"
    code = f"import os, time; open({str(pid)!r}, 'w').write(str(os.getpid())); time.sleep(60)"
    cancelled = threading.Event()
    if why == "cancelled":
        threading.Timer(.8, cancelled.set).start()
    started = time.monotonic()
    with pytest.raises(RuntimeError, match="stopped"):
        read_ffmpeg([sys.executable, "-c", code], cancelled, timeout=60 if why == "cancelled" else .8)
    assert time.monotonic() - started < 5
    if os.name == "posix":
        with pytest.raises(ProcessLookupError):
            os.kill(int(pid.read_text()), 0)


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no such variable")
@pytest.mark.parametrize("before", [None, "/usr/local/lib"])
@pytest.mark.parametrize("run", [run_ffmpeg, read_ffmpeg])
def test_ffmpeg_does_not_get_the_libraries_of_a_release(tmp_path, monkeypatch, run, before):
    """A release starts with its own in front, and the system's ffmpeg stops when it is given those."""
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("LD_LIBRARY_PATH", "/release/_internal")
    if before is None:
        monkeypatch.delenv("LD_LIBRARY_PATH_ORIG", raising=False)
    else:
        monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", before)
    said = tmp_path / "said"
    run([sys.executable, "-c", f"import os; open({str(said)!r}, 'w').write(str(os.environ.get('LD_LIBRARY_PATH')))"])
    assert said.read_text() == str(before)
    assert os.environ["LD_LIBRARY_PATH"] == "/release/_internal", "the app itself still needs them"


# --------------------------------------------------------------- keeping


@pytest.fixture
def store(tmp_path):
    made = LoudnessStore(tmp_path / ".data" / "loudness.db")
    yield made
    made.close()


def test_levels_are_kept_until_the_file_changes(store, tmp_path):
    song = tmp_path / "0001.opus"
    song.write_bytes(b"one")
    assert store.get(1, "mix", song) is None
    store.put(1, "mix", song, bytes(400))
    store.close()
    again = LoudnessStore(tmp_path / ".data" / "loudness.db")
    assert again.get(1, "mix", song) == bytes(400)
    assert again.get(1, "bt", song) is None and again.get(2, "mix", song) is None

    before = song.stat()
    song.write_bytes(b"two")    # the same size
    os.utime(song, ns=(before.st_atime_ns, before.st_mtime_ns + 1_000_000))
    assert again.get(1, "mix", song) is None
    again.put(1, "mix", song, bytes([9]) * 400)
    assert again.get(1, "mix", song) == bytes([9]) * 400
    again.close()


def test_a_damaged_store_is_made_again(tmp_path):
    """It only holds what can be measured again, so it is never a reason to stop."""
    path, song = tmp_path / "loudness.db", tmp_path / "0001.opus"
    path.write_bytes(b"not a database, whatever it is called" * 100)
    song.write_bytes(b"one")
    store = LoudnessStore(path)
    assert store.get(1, "mix", song) is None
    store.put(1, "mix", song, bytes(400))
    assert store.get(1, "mix", song) == bytes(400)
    store.close()


# ---------------------------------------------------------- the right song


class Player(QObject):
    current_track_changed = Signal()
    backing_track_changed = Signal()
    audio = None

    def current_audio(self):
        return self.audio

    def play(self, track, category="mix"):
        self.audio = track, category
        self.current_track_changed.emit()


class Meter:
    """In place of ffmpeg: every song's level is its number. Holds until let go."""

    def __init__(self):
        self.asked, self.go = [], threading.Event()
        self.go.set()

    def __call__(self, path, cancelled=None):
        self.asked.append(path.name)
        while not self.go.wait(.01):
            if cancelled is not None and cancelled.is_set():
                raise RuntimeError("ffmpeg was stopped")
        return bytes([int(path.name.split("-")[0])]) * BARS


@pytest.fixture
def meter(monkeypatch):
    made = Meter()
    monkeypatch.setattr(loudness_view_model, "measure", made)
    return made


@pytest.fixture
def vm(qt_app, tmp_path, store, meter, monkeypatch):
    def path(track, category):
        found = tmp_path / f"{track}-{category}"
        if not found.exists():
            found.write_bytes(b"song")
        return found

    monkeypatch.setattr(loudness_view_model.AudioImportService, "get_track_path", staticmethod(path))
    made = LoudnessViewModel(Player(), store)
    made.player = made._player
    made.wanted = True
    yield made
    meter.go.set()
    made.shutdown()


def settle(vm, qt_app):
    vm._pool.waitForDone()
    qt_app.processEvents()


def shown(vm):
    """The number of the song whose levels are shown."""
    assert len(vm.levels) in (0, BARS)
    return round(vm.levels[0] * 255) if vm.levels else None


def test_a_song_is_measured_once(vm, qt_app, meter):
    vm.player.play(7)
    assert vm.levels == []
    settle(vm, qt_app)
    assert shown(vm) == 7
    vm.player.play(8)
    assert vm.levels == [], "the last song's bars never show for this one"
    settle(vm, qt_app)
    vm.player.play(7)
    settle(vm, qt_app)
    assert shown(vm) == 7 and meter.asked == ["7-mix", "8-mix"]


def test_a_song_that_goes_on_keeps_its_bars(vm, qt_app, meter):
    """Both signals come for other reasons too, such as a song that repeats."""
    vm.player.play(7)
    settle(vm, qt_app)
    changes = []
    vm.levelsChanged.connect(lambda: changes.append(1))
    vm.player.current_track_changed.emit()
    vm.player.backing_track_changed.emit()
    settle(vm, qt_app)
    assert not changes and shown(vm) == 7


def test_skipping_quickly(vm, qt_app, meter):
    meter.go.clear()
    for track in range(1, 21):
        vm.player.play(track)
        qt_app.processEvents()
        if track == 1:
            while not meter.asked:
                time.sleep(.005)
    meter.go.set()
    settle(vm, qt_app)
    assert meter.asked == ["1-mix", "20-mix"] and shown(vm) == 20
    # The first was finished and kept, though nobody was waiting for it.
    vm.player.play(1)
    settle(vm, qt_app)
    assert shown(vm) == 1 and len(meter.asked) == 2


def test_the_backing_track_has_its_own_bars(vm, qt_app, meter):
    vm.player.play(3)
    settle(vm, qt_app)
    vm.player.audio = 3, "bt"
    vm.player.backing_track_changed.emit()
    assert vm.levels == []
    settle(vm, qt_app)
    assert meter.asked == ["3-mix", "3-bt"] and shown(vm) == 3


def test_nothing_is_measured_unless_bars_are_chosen(vm, qt_app, meter):
    vm.wanted = False
    vm.player.play(5)
    settle(vm, qt_app)
    assert meter.asked == [] and vm.levels == []
    vm.wanted = True
    settle(vm, qt_app)
    assert shown(vm) == 5
    vm.wanted = False
    assert vm.levels == []


def test_nothing_playing_has_no_bars(vm, qt_app, meter):
    vm.player.play(5)
    settle(vm, qt_app)
    vm.player.audio = None
    vm.player.current_track_changed.emit()
    assert vm.levels == []


def test_without_ffmpeg(vm, qt_app, monkeypatch):
    """No bars, and the setting can say why. Installed later, it is found."""
    monkeypatch.setattr(loudness_view_model, "measure", measure)
    monkeypatch.setattr(loudness_view_model, "ffmpeg_path", lambda: None)
    monkeypatch.setattr(loudness, "ffmpeg_path", lambda: None)
    monkeypatch.setenv("PATH", "")
    said = []
    vm.availableChanged.connect(lambda: said.append(vm.available))
    vm.player.play(5)
    settle(vm, qt_app)
    assert vm.levels == [] and vm.wanted and said == [False]
    monkeypatch.setattr(loudness_view_model, "ffmpeg_path", lambda: "ffmpeg")
    vm.player.play(6)
    assert said == [False, True]


def test_a_store_that_fails_only_costs_time(vm, qt_app, meter, store, monkeypatch):
    def broken(*_):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(store, "get", broken)
    monkeypatch.setattr(store, "put", broken)
    vm.player.play(4)
    settle(vm, qt_app)
    assert shown(vm) == 4


@needs_ffmpeg
def test_a_real_song_from_start_to_end(vm, qt_app, tmp_path, monkeypatch):
    monkeypatch.setattr(loudness_view_model, "measure", measure)
    write(tmp_path / "1-mix", (3, .1), (3, .8))
    vm.player.play(1)
    settle(vm, qt_app)
    assert max(vm.levels[5:190]) < .1 and min(vm.levels[210:395]) > .9


def test_closing_while_measuring(vm, qt_app, monkeypatch, tmp_path):
    """The app does not wait for the song to be read, and leaves nothing running."""
    started = []

    def slow(path, cancelled):
        code = "import time; time.sleep(60)"
        real = subprocess.Popen
        monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: started.append(real(*a, **k)) or started[-1])
        return read_ffmpeg([sys.executable, "-c", code], cancelled)

    monkeypatch.setattr(loudness_view_model, "measure", slow)
    vm.player.play(1)
    while not started:
        time.sleep(.005)
    before = time.monotonic()
    vm.shutdown()
    assert time.monotonic() - before < 2
    assert started[0].poll() is not None
    qt_app.processEvents()
    assert vm.levels == []
