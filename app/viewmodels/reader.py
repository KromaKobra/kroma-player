"""Reads for a page, one at a time and off the UI thread."""
import logging
import threading

from PySide6.QtCore import QObject, QThread, Signal, Slot

from app.viewmodels.worker_threads import own_worker

log = logging.getLogger(__name__)


class _Worker(QObject):
    finished = Signal()
    failed = Signal()
    done = Signal()

    def __init__(self, job):
        super().__init__()
        self.job, self.result = job, None
        self._stop = threading.Event()

    def cancel(self):
        self._stop.set()

    @Slot()
    def run(self):
        try:
            self.result = self.job(cancel=self._stop.is_set)
            if not self._stop.is_set():
                self.finished.emit()
        except Exception as exc:
            if not self._stop.is_set():
                log.warning('A page could not be read (%s)', type(exc).__name__)
                self.failed.emit()
        finally:
            self.done.emit()


class Reader(QObject):
    """Answers the last thing it was asked for.

    A job is a function that takes ``cancel``, which says whether to give up. Asking
    again stops the one that is running, and nothing is heard of it: its answer would
    be about a page that has moved on.
    """
    answered = Signal(object)
    failed = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._thread = self._worker = self._next = None
        self._closed = False

    @property
    def busy(self):
        return self._thread is not None

    def ask(self, job):
        if self._closed:
            return
        if self.busy:
            self._next = job
            self._worker.cancel()
        else:
            self._start(job)

    def stop(self):
        """Forget what was asked."""
        self._next = None
        if self.busy:
            self._worker.cancel()

    def _start(self, job):
        thread, worker = QThread(self), _Worker(job)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(self._on_finished)
        worker.failed.connect(self._on_failed)
        own_worker(thread, worker, self._on_stopped)
        self._thread, self._worker = thread, worker
        thread.start()

    # It can have been stopped after it sent its answer and before that got here.
    @Slot()
    def _on_finished(self):
        if self._worker is not None and not self._worker._stop.is_set():
            self.answered.emit(self._worker.result)

    @Slot()
    def _on_failed(self):
        if self._worker is not None and not self._worker._stop.is_set():
            self.failed.emit()

    @Slot()
    def _on_stopped(self):
        self._thread = self._worker = None
        job, self._next = self._next, None
        if job is not None and not self._closed:
            self._start(job)

    def shutdown(self):
        self._closed = True
        self.stop()
        if self.busy:
            self._thread.quit()
            self._thread.wait()
            self._thread = self._worker = None
