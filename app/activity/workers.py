"""Read-only query workers. Each owns and closes its SQLite connections."""
import logging
import random
import threading
from PySide6.QtCore import QObject, Signal, Slot
from .home import build_home
from .similar import find_similar

log = logging.getLogger(__name__)


class HomeBuildWorker(QObject):
    finished = Signal()
    failed = Signal(str)
    done = Signal()

    def __init__(self, paths, include_home=True, generation=0, widgets=None):
        super().__init__()
        self.paths = paths
        self.widgets = widgets
        self.include_home = include_home
        self.generation = generation
        self.snapshot = None
        self._stop = threading.Event()

    def cancel(self):
        self._stop.set()

    @Slot()
    def run(self):
        try:
            self.snapshot = build_home(self.paths, include_home=self.include_home, cancel=self._stop.is_set,
                                       widgets=self.widgets)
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


class SimilarWorker(QObject):
    """Looks for the songs Autoplay is to add. One search, then it is done."""
    finished = Signal()
    failed = Signal()
    done = Signal()

    def __init__(self, paths, wanted, use_history, adapt, only=None):
        super().__init__()
        self.paths, self.wanted = paths, wanted
        self.use_history, self.adapt, self.only = use_history, adapt, only
        self.found = None
        self._stop = threading.Event()

    def cancel(self):
        self._stop.set()

    @Slot()
    def run(self):
        try:
            self.found = find_similar(self.paths, self.wanted.like, self.wanted.without,
                                      use_history=self.use_history, adapt=self.adapt, only=self.only,
                                      rng=random.Random(), cancel=self._stop.is_set)
            if not self._stop.is_set():
                self.finished.emit()
        except Exception as exc:
            if not self._stop.is_set():
                log.warning('Autoplay could not look for songs (%s)', type(exc).__name__)
                self.failed.emit()
        finally:
            self.done.emit()
