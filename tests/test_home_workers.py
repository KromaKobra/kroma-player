"""A burst of changes cannot apply a stale snapshot or start parallel builds."""
import sqlite3
import threading
import time
from types import SimpleNamespace
import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtTest import QTest
from app.activity.home import HomeSnapshot
from app.activity.recorder import create_recorder
from app.library.row_cache import TrackRowCache
from app.repositories.track_repository import TrackRepository
from app.events.event_bus import EventBus
from app.settings.activity import ActivitySettings
from app.settings.store import SettingsStore
from app.viewmodels.activity_view_model import ActivityViewModel
from app.viewmodels.home_view_model import HomeViewModel
from test_home_queries import home_library  # noqa: F401


class Activity(QObject):
    history_changed = Signal()
    cleared_all = Signal()
    clear_finished = Signal(str)
    changed = Signal()
    suggestions_seen = Signal()
    trackingSince = ''
    enabled, privateSession = True, False
    def update_status(self, status):
        self.status = status


def wait_for(predicate):
    until = time.monotonic() + 3
    while not predicate() and time.monotonic() < until:
        QTest.qWait(1)
        time.sleep(.01)     # qWait holds the GIL, so a worker gets nowhere during it
    assert predicate()


def test_changes_during_build_queue_one_fresh_build(qt_app, home_library, monkeypatch):
    from app.activity import workers
    f = home_library
    entered, release = threading.Event(), threading.Event()
    calls = []
    def build(paths, include_home, cancel, widgets):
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


def test_playing_from_home_names_the_widget(qt_app, home_library, monkeypatch):
    from app.activity import workers
    from app.queue.entries import saved_entry
    f = home_library
    played = []
    player = SimpleNamespace(playEntries=played.extend, playCollection=played.extend)
    albums = SimpleNamespace(get_track_ids=lambda identifier: f['ids'][:3])
    home = HomeViewModel(f['paths'], TrackRowCache(TrackRepository(f['session'])), EventBus(), Activity(),
                         SimpleNamespace(set_play_buckets=lambda mapping: None), player, albums, albums, albums)
    shelves, collections = list(home._models), ['jump_back_in', 'albums_on_rotation', 'album_today']
    snapshot = HomeSnapshot(tracks={key: [f['ids'][0]] for key in shelves},
                            cards={key: [dict(id=1, kind='album')] for key in collections},
                            recap=dict(start='2026-11-09', end='2026-11-15', busiest_day='20261112', listened_ms=1, plays=1,
                                       first_heard=0, artists=[], open_ms=0, foreground_ms=0,
                                       tracks=[dict(id=f['ids'][0], title='', plays=1)]))
    monkeypatch.setattr(workers, 'build_home', lambda *args, **kwargs: snapshot)
    try:
        home.setActive(True)
        wait_for(lambda: home.state == 'ready' and home._thread is None)
        for key in shelves:
            home.playTrack(key, 0)
        for key in collections:
            home.playCard(key, 0)
        home.playRecapTrack(0)
    finally:
        home.shutdown()
    # As the queue saves them, so a widget missing from its list fails here.
    assert [saved_entry(e).get('surface') for e in played] == [
        *shelves, *(key for key in collections for _ in range(3)), 'weekly_recap']


@pytest.mark.parametrize('private', [False, True])
def test_what_home_suggests_is_kept_unless_the_session_is_private(qt_app, home_library, private):
    f = home_library
    store = SettingsStore({}, {})
    settings = ActivitySettings(store)
    recorder = create_recorder(f['paths'].activity, settings)
    recorder.private = private
    activity = ActivityViewModel(settings, recorder, SimpleNamespace(discard=lambda: None), store)
    home = HomeViewModel(f['paths'], TrackRowCache(TrackRepository(f['session'])), EventBus(), activity,
                         SimpleNamespace(set_play_buckets=lambda mapping: None), None, None, None, None)
    home.widgets.restore([dict(name='from_playlists')])
    try:
        home.setActive(True)
        wait_for(lambda: home.state == 'ready' and home._thread is None)
        for song in home.tracks('from_playlists').track_ids():
            home.markSeen('from_playlists', song)
        recorder.writer.queue.join()
        with sqlite3.connect(f['paths'].activity) as conn:
            kept = conn.execute("""SELECT surface,library_id,seen_at IS NOT NULL FROM suggestions JOIN items USING(item_id)
                ORDER BY position""").fetchall()
        shown = [('from_playlists', i, 1) for i in home.tracks('from_playlists').track_ids()]
        assert len(shown) == (0 if private else 4)
        assert kept == shown
    finally:
        home.shutdown()
        activity.shutdown()
        recorder.shutdown()
