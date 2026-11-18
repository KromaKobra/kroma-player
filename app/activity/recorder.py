"""Qt-free, failure-isolated facade. No method may interrupt playback."""
import logging
import weakref
from uuid import uuid4
from .writer import ActivityWriter

log = logging.getLogger(__name__)


class NullRecorder:
    private = False
    available = False
    def __init__(self, reason='History unavailable'):
        self.reason = reason
    def start(self, *args):
        return False
    def write(self, *args):
        return False
    def discard(self, *args):
        return False
    def tombstone(self, *args):
        return False
    def shutdown(self):
        return True


class ActivityRecorder:
    def __init__(self, writer, settings):
        self.writer, self.settings = writer, settings
        self._private = False
        self.on_mode_change = []
        self.on_event = []
        owner = weakref.ref(self)
        def dispatch(kind, data):
            recorder = owner()
            if recorder is not None:
                recorder._event(kind, data)
        writer.on_event = dispatch
        self._cleanup = weakref.finalize(self, writer.closing.set)
        def mode_changed():
            recorder = owner()
            if recorder is not None:
                recorder._mode_changed()
        settings.on_change.append(mode_changed)
        self.run_id = uuid4().hex

    def _event(self, kind, data):
        for callback in self.on_event:
            try:
                callback(kind, data)
            except Exception:
                log.warning('Activity notification failed', exc_info=True)

    def clear(self, since, request_id):
        return self._send('clear', since, request_id)

    def prune(self, days, request_id):
        return self._send('prune', days, request_id)

    def _mode_changed(self):
        for callback in self.on_mode_change:
            try:
                callback()
            except Exception:
                log.warning('Activity mode update failed', exc_info=True)

    @property
    def private(self):
        return self._private

    @private.setter
    def private(self, value):
        value = bool(value)
        if value != self._private:
            self._private = value
            self._mode_changed()

    @property
    def available(self):
        return not self.writer.error

    @property
    def reason(self):
        return self.writer.error

    def _send(self, operation, *args):
        try:
            return self.writer.submit(operation, *args)
        except Exception:
            log.warning('Activity update failed', exc_info=True)
            return False

    def start(self, key, track, context=None):
        try:
            if self.settings.enabled and not self.private:
                return self._send('start', key, dict(track), dict(context) if context else None)
        except Exception:
            log.warning('Activity start failed', exc_info=True)
        return False

    def write(self, play):
        try:
            if self.settings.enabled and not self.private:
                return self._send('play', dict(play))
            self.discard(play['play_key'])
        except Exception:
            log.warning('Activity write failed', exc_info=True)
        return False

    def discard(self, key):
        return self._send('discard', key)

    def tombstone(self, kind, library_id):
        # Identity maintenance continues even with collection disabled.
        try:
            return self._send('tombstone', kind, int(library_id))
        except Exception:
            log.warning('Activity identity update failed', exc_info=True)
            return False

    def shutdown(self):
        try:
            return self.writer.shutdown()
        except Exception:
            log.warning('Activity shutdown failed', exc_info=True)
            return False


def create_recorder(path, settings, library_path=None):
    try:
        writer = ActivityWriter(path, library_path, settings.retention_days)
        writer.start()
    except Exception as exc:
        reason = 'Listening history could not start. Recording is unavailable for this session.'
        log.warning('%s (%s)', reason, type(exc).__name__)
        return NullRecorder(reason)
    if not writer.ready.wait(2):
        writer.closing.set()
        log.warning('History unavailable (startup timed out)')
        return NullRecorder('History startup timed out')
    if writer.error:
        return NullRecorder(writer.error)
    return ActivityRecorder(writer, settings)
