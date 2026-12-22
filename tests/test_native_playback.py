"""Exercise the actual plugin with silent media and the Qt event loop."""
from types import SimpleNamespace
import time
import wave

import pytest
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtTest import QTest

from app.audio.qt_multimedia_backend import QtMultimediaBackend
from app.services.audio_import_service import AudioImportService
from app.utils.library_paths import BACKING_CATEGORY, DEFAULT_CATEGORY


def wait_for(predicate):
    deadline = time.monotonic() + 5
    while not predicate():
        assert time.monotonic() < deadline, "Timed out waiting for Qt Multimedia"
        QTest.qWait(10)


@pytest.fixture
def backend(qt_app, tmp_path, monkeypatch):
    for category in (DEFAULT_CATEGORY, BACKING_CATEGORY):
        with wave.open(str(tmp_path / f"{category}.wav"), "wb") as audio:
            audio.setparams((1, 2, 16000, 0, "NONE", ""))
            audio.writeframes(bytes(16000 * 2 * 5))
    monkeypatch.setattr(AudioImportService, "resolve_track",
                        lambda track, category: tmp_path / f"{category}.wav")
    player = QtMultimediaBackend()
    player.load(SimpleNamespace(id=1))
    wait_for(player.player.isSeekable)
    yield player
    player.clear()


def test_paused_switch_restores_seek_and_uses_latest_request(backend):
    backend.seek(1.25)
    backend.crossfade_to(BACKING_CATEGORY)
    backend.seek(2.5)
    wait_for(lambda: backend.get_position() == 2.5)
    assert backend.current_category == BACKING_CATEGORY
    assert not backend.is_playing()
    backend.clear()
    assert backend.current_track is None
    assert backend.current_category == DEFAULT_CATEGORY
    assert all(p.source().isEmpty() for p in backend.findChildren(QMediaPlayer))


def test_only_active_deck_drives_the_queue(backend):
    positions, finished, states = [], [], []
    backend.position_changed.connect(positions.append)
    backend.track_finished.connect(lambda: finished.append(True))
    backend.playback_state_changed.connect(states.append)
    active = backend.player
    idle, = [p for p in backend.findChildren(QMediaPlayer) if p is not active]
    for player in (idle, active):
        player.positionChanged.emit(1250)
        player.playbackStateChanged.emit(QMediaPlayer.PlaybackState.PlayingState)
        player.mediaStatusChanged.emit(QMediaPlayer.MediaStatus.EndOfMedia)
    assert positions == [1.25]
    assert states == [True]
    assert finished == [True]


def test_live_handover_and_transport(backend):
    if not backend.available_output_devices():
        pytest.skip("Live playback needs an audio output")
    backend.set_volume(0.4)
    backend.set_backing_gain_db(6)
    states = []
    backend.playback_state_changed.connect(states.append)
    outgoing = backend.player
    backend.play()
    wait_for(lambda: backend.get_position() > 0.05)
    backend.crossfade_to(BACKING_CATEGORY)
    wait_for(lambda: backend.current_category == BACKING_CATEGORY)
    assert backend.player is not outgoing
    assert outgoing.source().isEmpty()
    assert states == [True]
    assert backend.audio_output.volume() == pytest.approx(0.4 * 10 ** 0.3)
    backend.pause()
    assert not backend.is_playing()
    backend.seek(1.5)
    backend.resume()
    wait_for(lambda: backend.get_position() > 1.5)
    backend.crossfade_to(DEFAULT_CATEGORY)
    backend.stop()
    QTest.qWait(250)
    assert not backend.is_playing()
    assert not any(p.isPlaying() for p in backend.findChildren(QMediaPlayer))


def test_reversing_a_switch_keeps_the_original_deck_until_end(backend):
    if not backend.available_output_devices():
        pytest.skip("Live playback needs an audio output")
    finished = []
    backend.track_finished.connect(lambda: finished.append(True))
    original = backend.player
    backend.play()
    wait_for(backend.is_playing)
    backend.crossfade_to(BACKING_CATEGORY)
    backend.crossfade_to(DEFAULT_CATEGORY)
    backend.seek(4.5)
    wait_for(lambda: bool(finished))
    assert finished == [True]
    assert backend.player is original
    assert backend.current_category == DEFAULT_CATEGORY
    assert not backend.is_playing()


def test_loading_the_same_file_again_when_it_ends_plays_it_again(backend):
    """What repeat one does, from inside the signal that says the track ended."""
    if not backend.available_output_devices():
        pytest.skip("Live playback needs an audio output")
    finished, positions = [], []

    def again():
        finished.append(True)
        if len(finished) < 3:
            positions.clear()
            backend.load(SimpleNamespace(id=1))
            backend.play()

    backend.track_finished.connect(again)
    backend.position_changed.connect(positions.append)
    backend.play()
    for lap in (1, 2):
        backend.seek(4.6)
        wait_for(lambda: len(finished) == lap)
        wait_for(lambda: backend.is_playing() and 0 < backend.get_position() < 2)
        assert max(positions) < 2, "it carried on from the end"
    backend.seek(4.6)
    wait_for(lambda: len(finished) == 3)
    wait_for(lambda: not backend.is_playing())
