"""History controls. Destructive actions complete only after a writer commit."""
from datetime import datetime, time, timedelta
from uuid import uuid4
import json
from app.activity.catalog import TITLE_FIELDS
from PySide6.QtCore import QObject, Property, QTimer, QThread, QUrl, Signal, Slot
from app.activity.history_model import ActivityHistoryModel
from app.activity.history_workers import HistoryWorker
from app.viewmodels.worker_threads import own_worker


class ActivityViewModel(QObject):
    changed = Signal()
    history_changed = Signal()
    suggestions_seen = Signal()
    cleared_all = Signal()
    clear_finished = Signal(str)
    diagnostic_report_copied = Signal()
    history_exported = Signal(str)
    _writer_event = Signal(str, object)

    def __init__(self, settings, recorder, tracker, settings_store, parent=None, paths=None, player=None):
        super().__init__(parent)
        self.settings, self.recorder, self.tracker = settings, recorder, tracker
        self._store = settings_store
        self._status = {}
        self._pending = ''
        self._error = ''
        self._closed = False
        self._event_callback = self._writer_event.emit
        self._writer_event.connect(self._on_writer_event)
        if hasattr(recorder, 'on_event'):
            recorder.on_event.append(self._event_callback)
        self._health = QTimer(self)
        self._health.setInterval(1000)
        self._health.timeout.connect(self._check_health)
        self._health.start()
        self._last_reason = recorder.reason
        self._problems = []
        self._diagnostic_request = ''
        self._copy_report_pending = False
        self._diagnostic_timer = QTimer(self)
        self._diagnostic_timer.setSingleShot(True)
        self._diagnostic_timer.setInterval(100)
        self._diagnostic_timer.timeout.connect(self.refreshProblems)
        self.refreshProblems()
        self.paths, self.player = paths, player
        self._history_model = ActivityHistoryModel(self)
        self._history_active = False
        self._history_generation = 0
        self._history_stale = True
        self._history_more = False
        self._history_cursor = None
        self._history_pending = False
        self._history_thread = self._history_worker = None
        self._export_thread = self._export_worker = None
        self._history_error = ''
        self.history_changed.connect(self._invalidate_history)

    @Property(QObject, constant=True)
    def historyModel(self):
        return self._history_model

    @Property(bool, notify=changed)
    def historyLoading(self):
        return self._history_thread is not None

    @Property(bool, notify=changed)
    def historyHasMore(self):
        return self._history_more

    @Property(bool, notify=changed)
    def exportBusy(self):
        return self._export_thread is not None

    @Property(str, notify=changed)
    def historyError(self):
        return self._history_error

    @Slot(bool)
    def setHistoryActive(self, active):
        self._history_active = bool(active)
        if active and self._history_stale:
            self.refreshHistory()

    @Slot()
    def _invalidate_history(self):
        self._history_stale = True
        self._history_generation += 1
        if self._history_active:
            self.refreshHistory()

    @Slot()
    def refreshHistory(self):
        if self._closed or self.paths is None:
            return
        if self._history_thread is not None:
            self._history_pending = True
            self._history_worker.cancel()
            return
        self._history_model.reset()
        self._history_cursor = None
        self._history_more = False
        self._start_history()

    @Slot()
    def loadMoreHistory(self):
        if self._history_more and not self.historyLoading:
            self._start_history()

    def _start_history(self):
        if self._closed or self.paths is None:
            return
        worker = HistoryWorker(self.paths, self._history_generation, self._history_cursor)
        thread = QThread(self)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(self._history_result)
        worker.failed.connect(self._history_failed)
        own_worker(thread, worker, self._history_stopped)
        self._history_thread, self._history_worker = thread, worker
        self._history_error = ''
        thread.start()
        self.changed.emit()

    @Slot()
    def _history_result(self):
        worker = self._history_worker
        if self._closed or worker.generation != self._history_generation:
            return
        self._history_model.append(worker.result['rows'])
        self._history_cursor, self._history_more = worker.result['cursor'], worker.result['more']
        self._history_stale = False
        self.changed.emit()

    @Slot(str)
    def _history_failed(self, message):
        if not self._closed:
            self._history_error = message
            self.changed.emit()

    @Slot()
    def _history_stopped(self):
        self._history_thread = self._history_worker = None
        pending, self._history_pending = self._history_pending, False
        if pending and not self._closed:
            self.refreshHistory()
        self.changed.emit()

    @Slot(int)
    def playHistoryRow(self, row):
        if self.player is not None and 0 <= row < len(self._history_model.rows):
            track_id = self._history_model.rows[row]['trackId']
            if track_id is not None:
                self.player.playEntries([dict(id=track_id, sourceType='history')])

    @Slot(str)
    def exportHistory(self, destination):
        if self._closed or self.exportBusy or self.paths is None:
            return
        url = QUrl(destination)
        path = url.toLocalFile() if url.isLocalFile() else destination
        worker = HistoryWorker(self.paths, destination=path)
        thread = QThread(self)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(self._export_result)
        worker.failed.connect(self._history_failed)
        own_worker(thread, worker, self._export_stopped)
        self._export_thread, self._export_worker = thread, worker
        self._history_error = ''
        thread.start()
        self.changed.emit()

    @Slot()
    def _export_result(self):
        if not self._closed:
            self.history_exported.emit(self._export_worker.result)

    @Slot()
    def _export_stopped(self):
        self._export_thread = self._export_worker = None
        self.changed.emit()

    @Property(bool, notify=changed)
    def diagnosticsEnabled(self):
        return self.settings.diagnostics_enabled

    @diagnosticsEnabled.setter
    def diagnosticsEnabled(self, value):
        self.settings.diagnostics_enabled = bool(value)
        self.changed.emit()

    @Property('QVariantList', notify=changed)
    def recentProblems(self):
        # Re-evaluate privacy at access time, including records collected earlier.
        return self._safe_problems()

    def _safe_problems(self):
        rows = []
        for row in self._problems:
            omitted = TITLE_FIELDS | ({'message', 'reason'} if self.privateSession else set())
            detail = {k: v for k, v in row['detail'].items() if k not in omitted}
            rows.append(dict(row, detail=detail))
        return rows

    @Slot()
    def refreshProblems(self):
        if self._closed or self._diagnostic_request:
            return
        request = uuid4().hex
        if self.recorder.read_diagnostics(request):
            self._diagnostic_request = request

    @Slot()
    def clearDiagnostics(self):
        if self.busy or not self.recorder.available:
            return
        request = uuid4().hex
        if self.recorder.clear_diagnostics(request):
            self._pending = request
            self._error = ''
        else:
            self._error = 'Diagnostics is busy. Please try again.'
        self.changed.emit()

    def diagnostic_report(self):
        from app.versions import version_report
        return json.dumps(dict(versions=version_report(), problems=self._safe_problems()),
                          ensure_ascii=False, indent=2)

    @Slot()
    def copyDiagnosticReport(self):
        # Queue a fresh snapshot behind already-submitted writes; copy on commit.
        self._copy_report_pending = True
        self._diagnostic_request = ''
        self.refreshProblems()
        if not self._diagnostic_request:
            self._copy_report_pending = False
            self._copy_report()

    def _copy_report(self):
        from PySide6.QtGui import QGuiApplication
        clipboard = QGuiApplication.clipboard()
        if clipboard:
            clipboard.setText(self.diagnostic_report())
            self.diagnostic_report_copied.emit()

    @Property(bool, notify=changed)
    def enabled(self):
        return self.settings.enabled

    @enabled.setter
    def enabled(self, value):
        self.settings.enabled = bool(value)
        self.changed.emit()

    @Property(bool, notify=changed)
    def privateSession(self):
        return self.recorder.private

    @privateSession.setter
    def privateSession(self, value):
        self.recorder.private = bool(value)
        self.changed.emit()

    @Property(int, notify=changed)
    def retentionDays(self):
        return self.settings.retention_days

    @retentionDays.setter
    def retentionDays(self, days):
        if self.busy or days not in (0, 90, 365, 730, 1825):
            return
        if not self.recorder.available:
            self._error = self.recorder.reason
            self.changed.emit()
            return
        request = uuid4().hex
        if self.recorder.prune(days, request):
            self.settings.retention_days = days
            self._pending = request
            self._error = ''
        else:
            self._error = 'History is busy. Please try again.'
        self.changed.emit()

    @Property(bool, notify=changed)
    def explainerDismissed(self):
        return str(self._store.app_get('activity_explainer_dismissed', False)).lower() in ('true', '1')

    @Slot()
    def dismissExplainer(self):
        self._store.app_set('activity_explainer_dismissed', True)
        self.changed.emit()

    @Property(bool, notify=changed)
    def busy(self):
        return bool(self._pending)

    @Property(bool, notify=changed)
    def available(self):
        return self.recorder.available and not self._status.get('reason')

    @Property(str, notify=changed)
    def trackingSince(self):
        stamp = self._status.get('tracking_since', 0)
        return datetime.fromtimestamp(stamp/1000).strftime('%b %d, %Y') if stamp else ''

    @Property(str, notify=changed)
    def status(self):
        reason = self.recorder.reason or self._status.get('reason', '')
        if reason:
            return reason
        parts = [f'History since {self.trackingSince}' if self.trackingSince else 'Listening history is ready']
        parts.append(f"{self._status.get('database_bytes', 0)/1048576:.1f} MB on this computer")
        if self.privateSession:
            parts.append('Private session: listening is not recorded')
        elif not self.enabled:
            parts.append('Recording paused; existing history is still shown')
        if self._status.get('detail_pruned_before'):
            parts.append('Older detail has been pruned; lifetime totals are retained')
        return ' · '.join(parts)

    @Property(str, notify=changed)
    def error(self):
        return self._error

    def record_suggestions(self, rows):
        """Keep what Home offers, unless the history it is based on is just being cleared."""
        if not self.busy:
            self.recorder.suggest(rows)

    def record_seen(self, day, surface, kind, identifier):
        return self.recorder.seen(day, surface, kind, identifier)

    def update_status(self, status):
        self._status = dict(status)
        self.changed.emit()

    @Slot(str)
    def clearHistory(self, period):
        if self.busy:
            return
        now = datetime.now().astimezone()
        # Converting a naive local midnight applies the offset at midnight,
        # which can differ from the current offset on a DST transition day.
        midnight = datetime.combine(now.date(), time.min).astimezone()
        periods = {'hour': now-timedelta(hours=1), 'today': midnight,
                   'week': now-timedelta(days=7), 'everything': None}
        if period not in periods:
            self._error = 'Unknown history range.'
        elif not self.recorder.available:
            self._error = self.recorder.reason
        else:
            self.tracker.discard()
            request = uuid4().hex
            since = int(periods[period].timestamp()*1000) if periods[period] else None
            if self.recorder.clear(since, request, period):
                self._pending = request
                self._error = ''
            else:
                self._error = 'History is busy. Please try again.'
        self.changed.emit()

    @Slot(str, object)
    def _on_writer_event(self, kind, data):
        if self._closed:
            return
        if kind == 'diagnostics':
            if data['id'] == self._diagnostic_request:
                self._diagnostic_request = ''
                self._problems = data['rows']
                if self._copy_report_pending:
                    self._copy_report_pending = False
                    self._copy_report()
                self.changed.emit()
            return
        if kind == 'journal':
            self._diagnostic_timer.start()
            return
        if kind == 'diagnostics_cleared':
            if data['id'] == self._pending:
                self._pending = ''
            self._problems = []
            self._diagnostic_timer.start()
            self.changed.emit()
            return
        if kind == 'changed':
            self.history_changed.emit()
            return
        if kind == 'seen':
            self.suggestions_seen.emit()
            return
        if kind in ('cleared', 'pruned'):
            self._history_model.reset()
            self._history_cursor = None
            self._history_more = False
            self._diagnostic_timer.start()
            if data['id'] == self._pending:
                self._pending = ''
            if kind == 'cleared':
                if data['all']:
                    self.cleared_all.emit()
            self.history_changed.emit()
            if kind == 'cleared':
                self.clear_finished.emit('History cleared.')
        elif kind == 'failed' and data['id'] == self._diagnostic_request:
            self._diagnostic_request = ''
            self._copy_report_pending = False
            self._error = 'Diagnostics could not be read. Please try again.'
        elif kind == 'failed' and data['id'] == self._pending:
            self._pending = ''
            self._error = 'History could not be changed. Please try again.'
        self.changed.emit()

    @Slot()
    def _check_health(self):
        reason = self.recorder.reason
        if reason != self._last_reason:
            self._last_reason = reason
            if reason:
                self._pending = ''
                self._error = reason
            self.changed.emit()

    def shutdown(self):
        self._closed = True
        self._health.stop()
        self._diagnostic_timer.stop()
        for worker, thread in ((self._history_worker, self._history_thread), (self._export_worker, self._export_thread)):
            if worker is not None:
                worker.cancel()
            if thread is not None:
                thread.quit()
                thread.wait()
        self._history_thread = self._history_worker = None
        self._export_thread = self._export_worker = None
        if hasattr(self.recorder, 'on_event') and self._event_callback in self.recorder.on_event:
            self.recorder.on_event.remove(self._event_callback)
