"""Exercise Windows media commands through Qt without requiring a desktop session."""

from datetime import timedelta
from threading import Thread
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from PySide6.QtCore import QObject, Signal

from app.events.event_bus import EventBus
from app.queue.queue_manager import QueueManager
from app.system import MediaControlsUnavailable, smtc
from app.viewmodels.player_view_model import PlayerViewModel
from app.viewmodels.queue_view_model import QueueViewModel


class _Audio(QObject):
    playback_state_changed = Signal(bool)


@pytest.fixture
def rig(qt_app, monkeypatch, cache):
    tracks = {
        i: SimpleNamespace(id=i, title=f"Song {i}", artist="Artist", album="Album",
                           duration_seconds=90.5, cover_hash="")
        for i in (1, 2)
    }
    events = EventBus()
    manager = QueueManager()
    manager.set_queue([{"id": i} for i in tracks])
    queue = QueueViewModel(manager, events, cache)
    signals = _Audio()
    audio = Mock()
    audio.playback_state_changed = signals.playback_state_changed
    audio.play.side_effect = lambda: signals.playback_state_changed.emit(True)
    audio.pause.side_effect = lambda: signals.playback_state_changed.emit(False)
    player = PlayerViewModel(SimpleNamespace(get_track_by_id=tracks.get),
                             manager, audio, events, queue)
    media = SimpleNamespace(
        MediaPlaybackStatus=SimpleNamespace(PLAYING="playing", PAUSED="paused", STOPPED="stopped"),
        MediaPlaybackType=SimpleNamespace(MUSIC="music"),
        SystemMediaTransportControlsTimelineProperties=SimpleNamespace,
    )
    controls = Mock()
    monkeypatch.setattr(smtc, "_open_controls", lambda window: (media, controls))
    service = smtc.SmtcService(player, queue, Mock())
    service.start(object())
    button = controls.add_button_pressed.call_args.args[0]
    seek = controls.add_playback_position_change_requested.call_args.args[0]

    def press(name):
        button(None, SimpleNamespace(button=SimpleNamespace(name=name)))

    def scrub(seconds):
        seek(None, SimpleNamespace(requested_playback_position=timedelta(seconds=seconds)))

    yield SimpleNamespace(service=service, player=player, queue=queue, controls=controls, tracks=tracks,
                          press=press, scrub=scrub, display=controls.display_updater)
    service.stop()


def test_media_buttons_use_the_player_on_the_qt_thread(qt_app, rig):
    c = rig.controls
    assert c.playback_status == "stopped" and c.is_play_enabled
    worker = Thread(target=rig.press, args=("PLAY",))
    worker.start()
    worker.join()
    assert not rig.player.has_current_track
    qt_app.processEvents()
    assert c.playback_status == "playing" and c.is_pause_enabled
    assert rig.display.type == "music"
    music = rig.display.music_properties
    assert (music.title, music.artist, music.album_title) == ("Song 1", "Artist", "Album")
    rig.press("PAUSE")
    qt_app.processEvents()
    assert c.playback_status == "paused"
    rig.press("NEXT")
    qt_app.processEvents()
    assert music.title == "Song 2" and not c.is_next_enabled and c.is_previous_enabled
    rig.press("PREVIOUS")
    qt_app.processEvents()
    assert music.title == "Song 1"
    rig.display.clear_all.reset_mock()
    rig.press("STOP")
    qt_app.processEvents()
    assert not rig.player.has_current_track and c.playback_status == "stopped"
    rig.display.clear_all.assert_called_once()


def test_queue_edits_refresh_controls_without_switching_tracks(rig):
    rig.player.play()
    assert rig.controls.is_next_enabled
    rig.queue.removeAt(1)
    assert not rig.controls.is_next_enabled
    rig.player.stop_player()
    rig.queue.removeAt(0)
    assert not rig.controls.is_enabled


def test_repeat_refreshes_next_without_switching_tracks(rig):
    rig.player.play()
    rig.queue.removeAt(1)
    assert not rig.controls.is_next_enabled
    rig.player.repeatMode = "all"
    assert rig.controls.is_next_enabled


def test_seek_updates_timeline_and_ignores_invalid_or_stale_requests(qt_app, rig):
    rig.player.play()
    rig.scrub(12.25)
    rig.scrub(-1)
    rig.scrub(91)
    qt_app.processEvents()
    assert rig.player.position == 12.25
    timeline = rig.controls.update_timeline_properties.call_args.args[0]
    assert timeline.position == timedelta(seconds=12.25)
    assert timeline.max_seek_time == timeline.end_time == timedelta(seconds=90.5)
    rig.scrub(14)
    rig.player.next()
    qt_app.processEvents()
    assert rig.player.position == 0


def test_artwork_cannot_follow_a_skip(qt_app, rig):
    rig.player.play()
    rig.tracks[1].cover_hash = "new"
    rig.service._art_ready.emit("new", "right")
    rig.service._art_ready.emit("old", "wrong")
    qt_app.processEvents()
    assert rig.display.thumbnail == "right"


def test_stop_unsubscribes_and_drops_pending_commands(qt_app, rig):
    rig.press("PLAY")
    rig.service.stop()
    rig.service.stop()
    qt_app.processEvents()
    assert not rig.player.has_current_track
    c = rig.controls
    c.remove_button_pressed.assert_called_once_with(c.add_button_pressed.return_value)
    c.remove_playback_position_change_requested.assert_called_once_with(
        c.add_playback_position_change_requested.return_value)
    rig.player.play()
    assert not c.is_enabled and c.playback_status == "stopped"


def test_partial_registration_is_rolled_back(rig):
    rig.service.stop()
    c = rig.controls
    c.reset_mock()
    c.add_playback_position_change_requested.side_effect = OSError("unavailable")
    with pytest.raises(MediaControlsUnavailable):
        rig.service.start(object())
    c.remove_button_pressed.assert_called_once()
    assert not c.is_enabled
