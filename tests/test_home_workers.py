"""A burst of changes cannot apply a stale snapshot or start parallel builds."""
import threading
import time
from types import SimpleNamespace
from PySide6.QtCore import QObject, Signal
from PySide6.QtTest import QTest
from app.activity.home import HomeSnapshot
from app.library.row_cache import TrackRowCache
from app.repositories.track_repository import TrackRepository
from app.events.event_bus import EventBus
from app.viewmodels.home_view_model import HomeViewModel
from test_home_queries import home_library  # noqa: F401


class Activity(QObject):
    history_changed = Signal()
    cleared_all = Signal()
    clear_finished = Signal(str)
    trackingSince = ''
    def update_status(self, status):
        self.status = status


def wait_for(predicate):
    until = time.monotonic() + 3
    while not predicate() and time.monotonic() < until:
        QTest.qWait(10)
    assert predicate()


def test_changes_during_build_queue_one_fresh_build(qt_app, home_library, monkeypatch):
    from app.activity import workers
    f = home_library
    entered, release = threading.Event(), threading.Event()
    calls = []
    def build(paths, include_home, cancel):
        calls.append(len(calls))
        if len(calls) == 1:
            entered.set()
            assert release.wait(2)
        return HomeSnapshot(tracks={'recently_added': [f['ids'][len(calls)-1]]},
                            buckets={f['ids'][len(calls)-1]: -1})
    monkeypatch.setattr(workers, 'build_home', build)
    applied = []
    search = SimpleNamespace(set_play_buckets=lambda mapping: applied.append(mapping))
    home = HomeViewModel(f['paths'], TrackRowCache(TrackRepository(f['session'])), EventBus(),
                         Activity(), search, None, None, None, None)
    try:
        home.setActive(True)
        wait_for(entered.is_set)
        for _ in range(10):
            home.invalidate()
            home.refresh()
        release.set()
        wait_for(lambda: len(calls) == 2 and home._thread is None)
        assert applied == [{f['ids'][1]: -1}]
        assert home.tracks('recently_added').track_ids() == [f['ids'][1]]
    finally:
        release.set()
        home.shutdown()
