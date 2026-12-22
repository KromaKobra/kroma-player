"""Qt-free, failure-isolated facade. No method may interrupt playback."""
import logging
import weakref
import time
from .catalog import CATALOG, TITLE_FIELDS
from .sanitize import sanitize
from .semantics import local_day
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
    def usage(self, *args):
        return False
    def suggest(self, *args):
        return False
    def seen(self, *args):
        return False
    def event(self, *args, **kwargs):
        return False
    def job(self, *args, **kwargs):
        return ActivityJob(self, *args, **kwargs)
    def read_diagnostics(self, *args):
        return False
    def clear_diagnostics(self, *args):
        return False
    def shutdown(self):
        return True


class ActivityRecorder:
    def __init__(self, writer, settings):
        self.writer, self.settings = writer, settings
        self._private = False
        self.on_mode_change = []
        self.on_before_mode_change = []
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
        def before_mode_changed():
            recorder = owner()
            if recorder is not None:
                recorder._before_mode_changed()
        settings.on_before_change.append(before_mode_changed)
        self.run_id = uuid4().hex
        self._run = None
        self._jobs = weakref.WeakSet()
        self._closed = False

    def start_run(self):
        from app.versions import APP_VERSION, version_report
        import sys
        self._run = ActivityJob(self, 'app.run', op_id=self.run_id, version=APP_VERSION, platform=sys.platform,
                             versions=version_report())

    def job(self, kind, **detail):
        return ActivityJob(self, kind, **detail)

    def event(self, kind, *, detail=None, op_id=None, ok=None, finalized=True,
              item=None, context=None, sensitive=(), _finish=False, _history_allowed=True):
        """The sole persistence boundary for journal data. Fail closed on bad payloads."""
        try:
            spec = CATALOG[kind]
            history = self.settings.enabled and not self.private and _history_allowed
            diagnostics = self.settings.diagnostics_enabled
            if spec.category == 'history' and not history:
                return False
            if spec.category == 'diagnostic' and not diagnostics and not _finish:
                return False
            if spec.category == 'both' and not (history or diagnostics or _finish):
                return False
            category = 'history' if history and spec.category != 'diagnostic' else 'diagnostic'
            cleaned = {}
            vault = self.writer.path.parent.parent
            for key, value in (detail or {}).items():
                if key not in spec.fields or (key in TITLE_FIELDS and not history):
                    continue
                if key == 'versions':
                    cleaned[key] = {str(k): sanitize(v) for k, v in value.items()}
                elif key == 'clauses':
                    from app.search.search_query import FIELDS
                    cleaned[key] = [{'field': c['field'], 'op': c['op']} for c in value[:50]
                                    if isinstance(c, dict) and c.get('field') in FIELDS
                                    and c.get('op') in FIELDS[c['field']].ops]
                elif isinstance(value, (bool, int, float)):
                    cleaned[key] = value
                else:
                    cleaned[key] = sanitize(value, vault=vault, sensitive=sensitive)
            if self.private:
                for key in ('message', 'reason'):
                    cleaned.pop(key, None)
            if not history:
                # Diagnostics may refer to an item, but never copy its name.
                item = {k: v for k, v in item.items() if k in ('kind', 'library_id')} if item else None
                context = {k: v for k, v in context.items() if k in ('kind', 'library_id')} if context else None
            stamp = int(time.time()*1000)
            return self._send('event', dict(at=stamp, local_day=local_day(stamp)[0], kind=kind,
                category=category, op_id=op_id, ok=ok, finalized=int(finalized),
                detail=cleaned, item=item, context=context, update_only=_finish))
        except Exception:
            log.warning('Journal update failed', exc_info=True)
            return False

    def read_diagnostics(self, request_id):
        return self._send('diagnostics_read', request_id)

    def clear_diagnostics(self, request_id):
        return self._send('diagnostics_clear', request_id)

    def _event(self, kind, data):
        for callback in self.on_event:
            try:
                callback(kind, data)
            except Exception:
                log.warning('Activity notification failed', exc_info=True)

    def clear(self, since, request_id, period=None):
        period = period or ('everything' if since is None else 'range')
        return self._send('clear', since, period, request_id)

    def prune(self, days, request_id):
        return self._send('prune', days, request_id)

    def usage(self, rows):
        if self.settings.enabled and not self.private:
            return self._send('usage', rows)
        return False

    def suggest(self, rows):
        """Keep what Home offers, as `ActivityStore.add_suggestions()` takes it."""
        if self.settings.enabled and not self.private:
            return self._send('suggest', rows, int(time.time()*1000))
        return False

    def seen(self, day, surface, kind, library_id):
        """Say that a suggestion from *day* has been on screen for a while."""
        if self.settings.enabled and not self.private:
            return self._send('seen', day, surface, kind, library_id, int(time.time()*1000))
        return False

    def _before_mode_changed(self):
        for callback in self.on_before_mode_change:
            try:
                callback()
            except Exception:
                log.warning('Usage flush failed', exc_info=True)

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
            self._before_mode_changed()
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
            if not self._closed:
                self._closed = True
                for job in list(self._jobs):
                    if job is not self._run:
                        job.finish(outcome='interrupted')
                if self._run:
                    self._run.finish(ok=True, outcome='clean_close')
            return self.writer.shutdown()
        except Exception:
            log.warning('Activity shutdown failed', exc_info=True)
            return False


class ActivityJob:
    """One attempt, one idempotent row; no reference from the recorder to jobs."""
    def __init__(self, recorder, kind, op_id=None, sensitive=(), **detail):
        self._recorder, self.kind = weakref.ref(recorder), kind
        self.history_allowed = not recorder.private and getattr(getattr(recorder, 'settings', None), 'enabled', False)
        if not self.history_allowed:
            detail = {k: v for k, v in detail.items() if k not in TITLE_FIELDS}
        self.detail = detail
        self.sensitive = tuple(sensitive)
        self.op_id = op_id or uuid4().hex
        self.started = time.monotonic()
        self.done = False
        self.accepted = recorder.event(kind, detail=detail, op_id=self.op_id, finalized=False)
        if self.accepted:
            recorder._jobs.add(self)

    def finish(self, *, ok=False, item=None, **detail):
        if self.done:
            return
        self.done = True
        recorder = self._recorder()
        if self.accepted and recorder is not None:
            recorder._jobs.discard(self)
            recorder.event(self.kind, detail=dict(self.detail, **detail,
                duration_ms=round((time.monotonic()-self.started)*1000)),
                op_id=self.op_id, ok=int(ok), item=item, sensitive=self.sensitive, _finish=True,
                _history_allowed=self.history_allowed)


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
    recorder = ActivityRecorder(writer, settings)
    try:
        recorder.start_run()
    except Exception as exc:
        log.warning('Run diagnostics unavailable (%s)', type(exc).__name__)
    return recorder
