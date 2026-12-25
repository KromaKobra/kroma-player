"""Playing every song at one loudness: measured, kept, scanned for, and heard.

What it sounds like is checked at the output's level, which is where the player's
volume, a track's own gain and the leveling meet.
"""
from __future__ import annotations

import os
import sqlite3
import threading
import time
from types import SimpleNamespace

import pytest

from app.audio.gain import MAX_GAIN_DB, leveling_gain_db
from app.audio.loudness import SILENT_LUFS, integrated_loudness
from app.audio.loudness_store import LoudnessStore
from app.events.event_bus import EventBus
from app.settings.playback import (
    DEFAULT_LEVELING_TARGET, MAX_LEVELING_TARGET, MIN_LEVELING_TARGET, PlaybackSettings,
)
from app.utils.binaries import ffmpeg_path
from app.viewmodels import volume_leveling_view_model as module
from app.viewmodels.volume_leveling_view_model import VolumeLevelingViewModel
from test_loudness import write

needs_ffmpeg = pytest.mark.skipif(ffmpeg_path() is None, reason="needs ffmpeg on PATH")


# ------------------------------------------------------------- measuring


@needs_ffmpeg
def test_half_the_amplitude_is_six_decibels_less(tmp_path):
    loud = integrated_loudness(write(tmp_path / "a.wav", (4, .8)))
    quiet = integrated_loudness(write(tmp_path / "b.wav", (4, .4)))
    assert -12 < loud < 0
    assert loud - quiet == pytest.approx(6.02, abs=.1)


@needs_ffmpeg
def test_silence_is_an_answer_and_a_damaged_file_is_not(tmp_path):
    assert integrated_loudness(write(tmp_path / "a.wav", (4, 0))) == SILENT_LUFS
    broken = tmp_path / "b.wav"
    broken.write_bytes(b"not a song" * 50)
    assert integrated_loudness(broken) is None
    assert integrated_loudness(tmp_path / "missing.wav") is None


def test_the_gain_is_the_way_to_the_target():
    assert leveling_gain_db(-8.0, -14.0) == -6.0
    assert leveling_gain_db(-18.0, -14.0) == 4.0
    assert leveling_gain_db(-5.0, -24.0) == -19.0, "turning down has no limit"
    assert leveling_gain_db(-50.0, -14.0) == MAX_GAIN_DB, "a near-silent recording is not blown up"
    assert leveling_gain_db(SILENT_LUFS, -14.0) == 0.0


# --------------------------------------------------------------- keeping


def test_measurements_are_kept_beside_the_bars(tmp_path):
    path = tmp_path / "loudness.db"
    # What an earlier version left: the bars' table and nothing else.
    with sqlite3.connect(path) as old:
        old.execute("CREATE TABLE loudness (track_id INTEGER NOT NULL, category TEXT NOT NULL, "
                    "size INTEGER NOT NULL, modified INTEGER NOT NULL, levels BLOB NOT NULL, "
                    "PRIMARY KEY (track_id, category))")
    old.close()
    store = LoudnessStore(path)
    assert store.all_integrated() == {}
    store.put_integrated(1, (10, 20), -8.5)
    store.put_integrated(1, (11, 21), -9.5)
    store.close()
    assert store.all_integrated() == {1: ((11, 21), -9.5)}
    store.close()


# -------------------------------------------------------------- settings


class Kept:
    def __init__(self, **values):
        self.values = values

    def app_get(self, key, default=None):
        return self.values.get(key, default)

    def app_set(self, key, value):
        self.values[key] = value


def test_it_is_off_until_asked_for_and_nonsense_is_the_default():
    for settings in (PlaybackSettings(None), PlaybackSettings(Kept())):
        assert settings.leveling is False
        assert settings.leveling_target_lufs == DEFAULT_LEVELING_TARGET == -14.0
    settings = PlaybackSettings(Kept(volume_leveling="maybe", volume_leveling_target="loud"))
    assert settings.leveling is False and settings.leveling_target_lufs == -14.0
    settings.leveling_target_lufs = 5
    assert settings.leveling_target_lufs == MAX_LEVELING_TARGET
    settings.leveling_target_lufs = -99
    assert settings.leveling_target_lufs == MIN_LEVELING_TARGET


# -------------------------------------------------------------- the scan


class Meter:
    """In place of ffmpeg: a song is as quiet as its number. Holds until let go."""

    def __init__(self):
        self.asked, self.go, self.broken = [], threading.Event(), set()
        self.go.set()

    def __call__(self, path, cancelled=None):
        number = int(path.name)
        self.asked.append(number)
        while not self.go.wait(.005):
            if cancelled is not None and cancelled.is_set():
                return None
        return None if number in self.broken else -float(number)


@pytest.fixture
def rig(qt_app, tmp_path, monkeypatch):
    songs = tmp_path / "songs"
    songs.mkdir()
    meter = Meter()
    monkeypatch.setattr(module, "integrated_loudness", meter)
    monkeypatch.setattr(module, "ffmpeg_path", lambda: "ffmpeg")
    monkeypatch.setattr(module, "SOON_MS", 0)
    monkeypatch.setattr(module.AudioImportService, "get_track_path", staticmethod(lambda track: songs / str(track)))
    made = SimpleNamespace(meter=meter, songs=songs, ids=[], queue=[], bus=EventBus(), kept=Kept(), all=[],
                           store=LoudnessStore(tmp_path / "loudness.db"))

    def add(*numbers):
        for number in numbers:
            (songs / str(number)).write_bytes(b"song")
            made.ids.append(number)

    def build(jobs=1):
        monkeypatch.setattr(module, "JOBS", jobs)
        vm = VolumeLevelingViewModel(PlaybackSettings(made.kept), made.store, made.bus,
                                     lambda: list(made.ids), lambda: list(made.queue))
        made.all.append(vm)
        return vm

    def settle(vm):
        deadline = time.monotonic() + 10
        while vm.busy:
            assert time.monotonic() < deadline, "the scan never ended"
            qt_app.processEvents()
            time.sleep(.001)

    made.add, made.build, made.settle, made.app = add, build, settle, qt_app
    yield made
    meter.go.set()
    for vm in made.all:
        vm.shutdown()


def until(rig, true):
    deadline = time.monotonic() + 10
    while not true():
        assert time.monotonic() < deadline
        rig.app.processEvents()
        time.sleep(.001)


def test_nothing_is_measured_while_it_is_off(rig):
    rig.add(8, 9)
    vm = rig.build()
    rig.bus.emit("track.added", None)
    vm.look_ahead()
    rig.settle(vm)
    assert rig.meter.asked == [] and vm.remaining == 0
    assert vm.correction_db(8) == 0.0


def test_the_library_is_measured_once(rig):
    rig.add(8, 9, 20)
    vm = rig.build(jobs=3)
    vm.enabled = True
    rig.settle(vm)
    assert sorted(rig.meter.asked) == [8, 9, 20] and vm.remaining == 0
    assert [vm.correction_db(n) for n in (8, 9, 20)] == [-6.0, -5.0, 6.0]

    again = rig.build()     # the next launch
    rig.settle(again)
    assert again.enabled and len(rig.meter.asked) == 3
    assert again.correction_db(8) == -6.0


def test_the_target_moves_every_song(rig):
    rig.add(8)
    vm = rig.build()
    vm.enabled = True
    rig.settle(vm)
    said = []
    vm.settingsChanged.connect(lambda: said.append(vm.targetLufs))
    vm.targetLufs = -18.0
    vm.targetLufs = -18.0
    assert vm.correction_db(8) == -10.0 and said == [-18.0]
    assert len(rig.meter.asked) == 1


def test_songs_about_to_play_come_first(rig):
    rig.add(*range(1, 31))
    vm = rig.build()
    rig.meter.go.clear()
    vm.enabled = True
    until(rig, lambda: rig.meter.asked)
    rig.queue = [25, 12, 18]
    vm.look_ahead()
    rig.meter.go.set()
    rig.settle(vm)
    assert rig.meter.asked[:4] == [1, 25, 12, 18]
    assert sorted(rig.meter.asked) == list(range(1, 31)), "and each only once"


def test_a_changed_file_is_measured_again(rig):
    rig.add(8, 9)
    vm = rig.build()
    vm.enabled = True
    rig.settle(vm)
    song = rig.songs / "8"
    before = song.stat()
    os.utime(song, ns=(before.st_atime_ns, before.st_mtime_ns + 1_000_000))
    assert vm.correction_db(8) == 0.0, "it may be another song by now"
    rig.settle(vm)
    assert rig.meter.asked == [8, 9, 8] and vm.correction_db(8) == -6.0


def test_a_new_song_is_found_from_any_thread(rig):
    rig.add(8)
    vm = rig.build()
    vm.enabled = True
    rig.settle(vm)
    rig.add(10)
    worker = threading.Thread(target=lambda: rig.bus.emit("track.added", None))
    worker.start()
    worker.join()
    until(rig, lambda: 10 in rig.meter.asked)
    rig.settle(vm)
    assert vm.correction_db(10) == -4.0


def test_a_song_that_cannot_be_read_is_not_tried_over_and_over(rig):
    rig.add(8, 9)
    (rig.songs / "9").unlink()
    rig.meter.broken = {8}
    vm = rig.build()
    vm.enabled = True
    rig.settle(vm)
    for _ in range(3):
        rig.bus.emit("track.updated", None)
        rig.queue = [8, 9]
        vm.look_ahead()
        assert vm.correction_db(8) == vm.correction_db(9) == 0.0
        until(rig, lambda: not vm.busy)
    assert rig.meter.asked == [8]


def test_switching_off_ends_the_scan(rig):
    rig.add(*range(1, 31))
    vm = rig.build()
    rig.meter.go.clear()
    vm.enabled = True
    until(rig, lambda: rig.meter.asked)
    assert vm.remaining == 30
    vm.enabled = False
    rig.meter.go.set()
    rig.settle(vm)
    assert rig.meter.asked == [1] and vm.remaining == 0


def test_without_ffmpeg_it_says_so_and_starts_when_there_is_one(rig, monkeypatch):
    monkeypatch.setattr(module, "ffmpeg_path", lambda: None)
    rig.add(8)
    vm = rig.build()
    vm.enabled = True
    rig.settle(vm)
    assert not vm.available and rig.meter.asked == []
    monkeypatch.setattr(module, "ffmpeg_path", lambda: "ffmpeg")
    vm.look_again()
    rig.settle(vm)
    assert vm.available and vm.correction_db(8) == -6.0


def test_a_store_that_fails_only_costs_time(rig, monkeypatch):
    def broken(*_):
        raise sqlite3.OperationalError("disk I/O error")

    monkeypatch.setattr(rig.store, "all_integrated", broken)
    monkeypatch.setattr(rig.store, "put_integrated", broken)
    rig.add(8)
    vm = rig.build()
    vm.enabled = True
    rig.settle(vm)
    assert vm.correction_db(8) == -6.0


def test_closing_during_a_scan(rig):
    rig.add(*range(1, 31))
    vm = rig.build(jobs=2)
    rig.meter.go.clear()
    vm.enabled = True
    until(rig, lambda: len(rig.meter.asked) == 2)
    before = time.monotonic()
    vm.shutdown()
    assert time.monotonic() - before < 2
    rig.app.processEvents()
    assert len(rig.meter.asked) == 2


# ----------------------------------------------------- what is heard


@pytest.fixture(scope="module")
def registry(qt_app, tmp_path_factory):
    from app.bootstrap import create_service_registry
    from app.models.track import Artist
    from app.utils.library_paths import set_library_root
    from conftest import make_track

    vault = tmp_path_factory.mktemp("vault") / "venomvault"
    (vault / ".data").mkdir(parents=True)
    set_library_root(vault)
    made = create_service_registry()
    session = made.get_service("db_session")
    artist = Artist(name="Artist")
    session.add(artist)
    for n in range(3):
        session.add(make_track(session, title=f"Track {n}", duration_seconds=180, artists=[artist]))
    session.commit()
    yield made
    made.get_service("volume_leveling_view_model").shutdown()


@pytest.fixture
def heard(registry, monkeypatch):
    """The real player over made-up loudness: song 1 is at -8, song 2 at -20, song 3 unknown."""
    leveling = registry.get_service("volume_leveling_view_model")
    player = registry.get_service("player_view_model")
    backend = registry.get_service("audio_backend")
    monkeypatch.setattr(module, "ffmpeg_path", lambda: None)
    monkeypatch.setattr(leveling, "_key", lambda track: (1, 1))
    leveling.enabled = False
    leveling.targetLufs = -14.0
    leveling.enabled = True
    leveling._known = {1: ((1, 1), -8.0), 2: ((1, 1), -20.0)}
    player.set_volume(.25)

    def decibels():
        import math
        return 20 * math.log10(backend.audio_output.volume() / .25)

    yield SimpleNamespace(leveling=leveling, player=player, backend=backend, decibels=decibels, registry=registry)
    player.stop_player()
    leveling.enabled = False


def test_a_song_starts_at_the_target(heard):
    heard.player.load_track(1)
    assert heard.decibels() == pytest.approx(-6, abs=.01)
    heard.player.load_track(2)
    assert heard.decibels() == pytest.approx(6, abs=.01)
    heard.player.load_track(3)
    assert heard.decibels() == pytest.approx(0, abs=.01), "not measured yet"


def test_a_song_measured_while_it_plays_does_not_jump(heard):
    from app.models.track import Track

    heard.player.load_track(3)
    heard.leveling._known[3] = ((1, 1), -10.0)
    track = heard.registry.get_service("db_session").get(Track, 3)
    heard.registry.get_service("event_bus").emit("track.updated", track)
    assert heard.decibels() == pytest.approx(0, abs=.01)
    heard.player.load_track(3)
    assert heard.decibels() == pytest.approx(-4, abs=.01)


def test_the_switch_and_the_target_are_heard_at_once(heard):
    heard.player.load_track(1)
    heard.leveling.targetLufs = -18.0
    assert heard.decibels() == pytest.approx(-10, abs=.01)
    heard.leveling.enabled = False
    assert heard.decibels() == pytest.approx(0, abs=.01)


def test_a_tracks_own_gain_goes_on_top(heard):
    service = heard.registry.get_service("track_service")
    heard.player.load_track(1)
    heard.player.set_gain_preview(1, 3.0)
    assert heard.decibels() == pytest.approx(-3, abs=.01)
    heard.player.clear_gain_preview()
    assert heard.decibels() == pytest.approx(-6, abs=.01)
    try:
        service.update_track_metadata(1, {"gain_db": 2.0})
        assert heard.decibels() == pytest.approx(-4, abs=.01)
        heard.player.load_track(1)
        assert heard.decibels() == pytest.approx(-4, abs=.01)
    finally:
        service.update_track_metadata(1, {"gain_db": 0.0})


def test_an_instrumental_plays_at_its_mixs_level(heard, monkeypatch):
    from app.utils.library_paths import BACKING_CATEGORY

    monkeypatch.setattr(heard.player, "_category_for", lambda track: BACKING_CATEGORY)
    heard.player.load_track(1)
    assert heard.backend.current_category == BACKING_CATEGORY
    assert heard.decibels() == pytest.approx(-6, abs=.01)


def test_a_boost_ends_at_full_output(heard):
    heard.player.set_volume(.9)
    heard.player.load_track(2)
    assert heard.backend.audio_output.volume() == 1.0
