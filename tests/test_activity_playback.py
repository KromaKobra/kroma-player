"""Real player navigation and tracker, with deterministic audio/time sources."""
from types import SimpleNamespace
import sqlite3
import pytest
from PySide6.QtCore import QObject, Signal
from app.events.event_bus import EventBus
from app.queue.queue_manager import QueueManager
from app.viewmodels.player_view_model import PlayerViewModel
from app.activity.playback_tracker import PlaybackTracker
from app.activity.recorder import create_recorder
from app.settings.activity import ActivitySettings


class Backend(QObject):
    position_changed = Signal(float)
    playback_state_changed = Signal(bool)
    track_finished = Signal()
    output_devices_changed = Signal()
    def load(self, *args):
        pass
    def play(self):
        self.playback_state_changed.emit(True)
    def pause(self):
        self.playback_state_changed.emit(False)
    def stop(self):
        self.playback_state_changed.emit(False)
    def clear(self):
        pass
    def seek(self, seconds):
        self.position_changed.emit(seconds)
    def set_volume(self, *args):
        pass
    set_backing_gain_db = set_output_device = set_volume


@pytest.fixture
def rig(qt_app, tmp_path):
    tracks = {n: SimpleNamespace(id=n, title=f'Track {n}', artist='Artist', duration_seconds=180) for n in range(5)}
    service = SimpleNamespace(get_track_by_id=tracks.get,
                              get_tracks_by_ids=lambda ids: [tracks[i] for i in ids if i in tracks])
    queue = QueueManager()
    queue.set_queue([{'id': i} for i in tracks])
    backend = Backend()
    queue_vm = SimpleNamespace(notify_reset=lambda: None, refresh_selection=lambda: None,
                               notify_removed=lambda *a: None, notify_inserted=lambda *a: None,
                               notify_played=lambda *a: None, drop_track=queue.remove_track)
    player = PlayerViewModel(service, queue, backend, EventBus(), queue_vm)
    path = tmp_path / 'activity.db'
    recorder = create_recorder(path, ActivitySettings(None))
    clock = [100.0]
    tracker = PlaybackTracker(player, recorder, monotonic=lambda: clock[0], wall=lambda: 1800000000 + clock[0])
    def hear(seconds):
        for _ in range(round(seconds*4)):
            clock[0] += .25
            backend.position_changed.emit(player.position + .25)
    yield SimpleNamespace(player=player, backend=backend, tracker=tracker, hear=hear, path=path, clock=clock, recorder=recorder)
    tracker.shutdown()


def rows(rig):
    rig.tracker.shutdown()
    with sqlite3.connect(rig.path) as conn:
        conn.row_factory = sqlite3.Row
        return [dict(r) for r in conn.execute('SELECT * FROM plays ORDER BY started_at')]


def test_next_natural_end_stop(rig):
    p = rig.player
    p.play()
    rig.hear(5)
    p.next()
    rig.hear(180)
    rig.backend.track_finished.emit()
    rig.hear(40)
    p.stop_player()
    result = rows(rig)
    assert [r['end_reason'] for r in result] == ['next', 'finished', 'stopped']
    assert [r['start_reason'] for r in result] == ['resume', 'next', 'auto']
    assert [r['skipped'] for r in result] == [1, 0, 0]
    assert [r['outcome'] for r in result] == ['partial', 'completed', 'play']
    assert [r['listened_ms'] for r in result] == [5000, 180000, 40000]


def test_deleting_the_playing_track_moves_on(rig):
    p = rig.player
    p.play()
    rig.hear(5)
    p.event_bus.emit('track.deleted', 0)
    assert (p.current_track_id, p.is_playing, p.position) == (1, True, 0.0)
    assert [e['id'] for e in p.queue_manager.queue_entries()] == [1, 2, 3, 4]
    assert p.queue_manager.history_entries() == [], 'gone, so not something to go back to'
    rig.hear(5)
    rig.backend.track_finished.emit()
    assert p.current_track_id == 2, 'nothing was passed over unheard'
    result = rows(rig)
    assert [r['start_reason'] for r in result[:2]] == ['resume', 'auto']
    assert [r['end_reason'] for r in result[:2]] == ['replaced', 'finished']


def test_deleting_the_paused_track_moves_on_without_playing(rig):
    p = rig.player
    p.play()
    p.pause()
    p.event_bus.emit('track.deleted', 0)
    assert (p.current_track_id, p.is_playing) == (1, False)


def test_deleting_the_last_track_stops(rig):
    p = rig.player
    p.queue_manager.set_queue([{'id': 3}])
    p.play()
    p.event_bus.emit('track.deleted', 3)
    assert not p.has_current_track and not p.is_playing


def test_deleting_another_track_leaves_playback_alone(rig):
    p = rig.player
    p.play()
    rig.hear(5)
    p.event_bus.emit('track.deleted', 2)
    assert (p.current_track_id, p.position) == (0, 5.0)
    assert [e['id'] for e in p.queue_manager.queue_entries()] == [0, 1, 3, 4]


def test_the_playing_row_cannot_be_taken_from_under_the_player(rig):
    p = rig.player
    p.play()
    assert p.queue_manager.remove_rows([0, 1]) == [1]
    p.next()
    assert p.current_track_id == 2
    p.stop_player()
    assert p.queue_manager.remove_rows([0]) == [0], 'stopped, so it is a row like any other'


def test_seek_pause_mute_restart_and_double_end(rig):
    p = rig.player
    p.play()
    rig.hear(2)
    p.seek(178)
    rig.hear(1)
    p.pause()
    rig.clock[0] += 3600
    p.play()
    p.set_volume(0)
    rig.hear(10)
    p.set_volume(.5)
    p.previous()
    rig.hear(4)
    p.stop_player()
    p.stop_player()
    result = rows(rig)
    assert len(result) == 2
    assert result[0]['listened_ms'] == 3000
    assert result[0]['outcome'] == 'partial'
    assert result[0]['end_reason'] == 'restart'
    assert result[1]['start_reason'] == 'restart'


def test_ticks_never_enqueue_and_provenance(rig, monkeypatch):
    p = rig.player
    p._queue_vm = None  # navigation notifications irrelevant to this observer test
    calls = []
    real = rig.recorder.writer.submit
    def submit(*args):
        calls.append(args[0])
        return real(*args)
    monkeypatch.setattr(rig.recorder.writer, 'submit', submit)
    p.playEntries([{'id': 1, 'sourceType': 'playlist', 'sourceId': 12}])
    rig.hear(250)  # 1,000 ticks, no timer/event loop
    assert calls == ['start']
    rig.tracker.checkpoint()
    assert calls == ['start', 'play']
    result = rows(rig)
    assert result[0]['intent'] == 'direct'
    assert result[0]['context_kind'] == 'playlist'
    assert result[0]['context_id'] is not None


def test_subsecond_instances_are_absent(rig):
    rig.player.play()
    rig.hear(.5)
    rig.player.next()
    rig.hear(.5)
    assert rows(rig) == []


def test_private_discards_checkpoint_and_resumes_next_instance(rig):
    rig.player.play()
    rig.hear(40)
    rig.tracker.checkpoint()
    rig.recorder.private = True
    rig.tracker.discard()  # control's transition hook
    rig.hear(40)
    rig.recorder.private = False
    rig.player.next()
    rig.hear(5)
    result = rows(rig)
    assert len(result) == 1
    assert result[0]['listened_ms'] == 5000


def test_private_toggle_discards_automatically(rig):
    rig.player.play()
    rig.hear(40)
    rig.tracker.checkpoint()
    rig.recorder.private = True
    rig.hear(5)
    rig.recorder.private = False
    rig.hear(5)
    assert rows(rig) == []


def test_queue_replace_previous_and_queue_selection(rig):
    p = rig.player
    p.replaceQueueAndPlayEntries([{'id': 2}, {'id': 3}])
    rig.hear(4)
    p.next()
    rig.hear(1)
    p.previous()  # below navigation threshold: pull back-stack
    rig.hear(2)
    p.play_queue_rows([1])
    rig.hear(2)
    p.replaceQueueAndPlayEntries([{"id": i} for i in [4]])
    rig.hear(2)
    result = rows(rig)
    assert [r['end_reason'] for r in result] == ['next', 'previous', 'replaced', 'queue_replaced', 'app_quit']
    assert result[2]['start_reason'] == 'previous'
    assert result[3]['intent'] == 'direct'
    assert result[4]['intent'] == 'context'


def test_missing_backing_tracks_have_no_instances(rig):
    from app.settings.backing_track import BackingTrackSettings, BEHAVIOR_SKIP
    from app.settings.store import SettingsStore
    p = rig.player
    p._backing = SimpleNamespace(has=lambda track_id: track_id == 4)
    p._backing_settings = BackingTrackSettings(SettingsStore({}, {}))
    p._backing_settings.enabled = True
    p._backing_settings.missing_behavior = BEHAVIOR_SKIP
    p.play()
    rig.hear(2)
    p.next()
    assert p.current_track_id == 4
    rig.hear(2)
    assert len(rows(rig)) == 2


def test_disabling_and_reenabling_does_not_recover_private_interval(rig):
    from app.settings.store import SettingsStore
    rig.recorder.settings._store = SettingsStore({}, {})
    rig.player.play()
    rig.hear(40)
    rig.tracker.checkpoint()
    rig.recorder.settings.enabled = False
    rig.hear(5)
    rig.recorder.settings.enabled = True
    rig.hear(5)
    assert rows(rig) == []


def test_poisoned_batch_cannot_duplicate_finalized_plays(rig):
    rig.player.play()
    rig.hear(40)
    rig.recorder.writer.submit('invalid')
    rig.player.next()
    rig.hear(40)
    rig.recorder.writer.submit('invalid')
    result = rows(rig)
    assert len(result) == 2
    with sqlite3.connect(rig.path) as conn:
        assert conn.execute('SELECT SUM(play_count) FROM daily_stats').fetchone()[0] == 2
