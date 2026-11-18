"""Owned, cancellable history readers and exporters."""
import threading
from PySide6.QtCore import QObject, Signal, Slot
from .history import history_page, export_history


class HistoryWorker(QObject):
    finished = Signal()
    failed = Signal(str)
    done = Signal()

    def __init__(self, paths, generation=0, cursor=None, destination=None):
        super().__init__()
        self.paths, self.generation, self.cursor, self.destination = paths, generation, cursor, destination
        self.result = None
        self._stop = threading.Event()

    def cancel(self):
        self._stop.set()

    @Slot()
    def run(self):
        try:
            self.result = (export_history(self.paths, self.destination, self._stop.is_set) if self.destination else
                           history_page(self.paths, self.cursor, cancel=self._stop.is_set))
            if not self._stop.is_set():
                self.finished.emit()
        except Exception:
            if not self._stop.is_set():
                self.failed.emit('History could not be exported. Check the destination and available space.' if self.destination
                                 else 'History could not be read. Try refreshing again.')
        finally:
            self.done.emit()
