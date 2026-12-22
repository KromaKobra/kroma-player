"""Observe player transitions; position ticks do only in-memory accounting."""
import time
from uuid import uuid4
from PySide6.QtCore import QObject, QTimer
from app.queue.entries import saved_entry
from .semantics import CHECKPOINT_SECONDS, PlayMeter, local_day
from .usage import UsageMeter
from PySide6.QtCore import QCoreApplication, Qt


class PlaybackTracker(QObject):
    def __init__(self, player, recorder, parent=None, monotonic=time.monotonic, wall=time.time):
        super().__init__(parent)
        self.player, self.recorder = player, recorder
        self.monotonic, self.wall = monotonic, wall
        self.meter = PlayMeter()
        self.play = None
        self._closed = False
        if hasattr(recorder, 'on_mode_change'):
            recorder.on_mode_change.append(self.discard)
        self.number = 0
        self.run_id = getattr(recorder, 'run_id', None) or uuid4().hex
        self._app = QCoreApplication.instance()
        self._usage = UsageMeter(self.run_id, monotonic, wall, self._usage_enabled(), self._focused())
        if hasattr(recorder, 'on_before_mode_change'):
            recorder.on_before_mode_change.append(self._flush_usage)
        if self._app is not None and hasattr(self._app, 'applicationStateChanged'):
            self._app.applicationStateChanged.connect(self._focus_changed)
        player.track_started.connect(self._start)
        player.track_ending.connect(self._end)
        player.position_changed.connect(self._tick)
        player.is_playing_changed.connect(self._reset)
        player.seeked.connect(self._seek)
        player.volume_changed.connect(self._reset)
        self.timer = QTimer(self)
        self.timer.setInterval(CHECKPOINT_SECONDS * 1000)
        self.timer.timeout.connect(self.checkpoint)
        self.timer.start()

    def _usage_enabled(self):
        return bool(getattr(getattr(self.recorder, 'settings', None), 'enabled', False) and not self.recorder.private)

    def _focused(self):
        return bool(self._app is not None and hasattr(self._app, 'applicationState')
                    and self._app.applicationState() == Qt.ApplicationActive)

    def _focus_changed(self, *args):
        self._usage.tick(self._usage_enabled(), self._focused())

    def _flush_usage(self):
        self._focus_changed()
        self._usage.flush(self.recorder, force=True)

    def _start(self, track_id, reason):
        self._end('replaced')
        track = self.player.track_service.get_track_by_id(track_id)
        if track is None:
            return
        self.number += 1
        key = f'{self.run_id}:{self.number}'
        entry = self.player.current_entry()
        kind = entry.get('sourceType')
        context = None
        if kind in ('album', 'artist', 'playlist') and entry.get('sourceId', -1) >= 0:
            context = dict(kind=kind, library_id=entry['sourceId'])
        if not self.recorder.start(key, dict(library_id=track_id, title=track.title or '',
                                            subtitle=track.artist or '', duration_s=track.duration_seconds or 0), context):
            return
        started = int(self.wall()*1000)
        day, offset = local_day(started)
        intent = entry.get('via', 'context')
        self.play = dict(play_key=key, context_kind=kind, started_at=started, ended_at=started,
                         local_day=day, utc_offset_min=offset, listened_ms=0,
                         duration_ms=int((track.duration_seconds or 0)*1000), furthest_ms=0,
                         start_reason=reason, end_reason='interrupted', intent=intent, finalized=0,
                         surface=saved_entry(entry).get('surface'),
                         shuffled=int(self.player.shuffle) if intent == 'context' else None)
        self.meter = PlayMeter()
        self._reset()

    def _reset(self):
        self.meter.reset(self.player.position, self.monotonic())

    def _seek(self, position):
        self.meter.reset(position, self.monotonic())

    def _tick(self):
        if self.play:
            self.meter.tick(self.player.position, self.monotonic(), self.player.is_playing, self.player.volume)

    def checkpoint(self):
        self._focus_changed()
        self._usage.flush(self.recorder)
        if self.play:
            self.play.update(ended_at=int(self.wall()*1000), listened_ms=round(self.meter.listened*1000),
                             furthest_ms=round(self.meter.furthest*1000))
            self.recorder.write(self.play)

    def _end(self, reason):
        if self.play:
            self.play.update(end_reason=reason, finalized=1)
            self.checkpoint()
            # A sub-second instance has no stored row but must release its identity.
            self.recorder.discard(self.play['play_key'])
            self.play = None

    def discard(self):
        if hasattr(self, "_usage"):
            self._flush_usage()
            self._usage.discard(self._usage_enabled(), self._focused())
        if self.play:
            self.recorder.discard(self.play['play_key'])
            self.play = None

    def shutdown(self):
        if self._closed:
            return True
        self._closed = True
        self.timer.stop()
        self._end('app_quit')
        self._flush_usage()
        if self._app is not None and hasattr(self._app, 'applicationStateChanged'):
            self._app.applicationStateChanged.disconnect(self._focus_changed)
        return self.recorder.shutdown()
