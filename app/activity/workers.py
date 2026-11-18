"""Read-only query workers. Each owns and closes its SQLite connections."""
import logging
import threading
from PySide6.QtCore import QObject, Signal, Slot
from .home import build_home

log = logging.getLogger(__name__)


class HomeBuildWorker(QObject):
    finished = Signal()
    failed = Signal(str)
    done = Signal()

    def __init__(self, paths, include_home=True, generation=0):
        super().__init__()
        self.paths = paths
        self.include_home = include_home
        self.generation = generation
        self.snapshot = None
        self._stop = threading.Event()

    def cancel(self):
        self._stop.set()

    @Slot()
    def run(self):
        try:
            self.snapshot = build_home(self.paths, include_home=self.include_home, cancel=self._stop.is_set)
            if not self._stop.is_set():
                self.finished.emit()
        except Exception as exc:
            if not self._stop.is_set():
                log.warning('Home refresh failed (%s)', type(exc).__name__)
                self.failed.emit('Home could not read the library. Try refreshing again.')
        finally:
            self.done.emit()


class PlayBucketWorker(HomeBuildWorker):
    def __init__(self, paths, generation=0):
        super().__init__(paths, include_home=False, generation=generation)
