"""Home snapshots and search buckets, rebuilt off the UI thread."""
from datetime import date, datetime, timezone
from PySide6.QtCore import QObject, Property, QThread, QTimer, Signal, Slot
from app.activity.workers import HomeBuildWorker, PlayBucketWorker
from app.library.list_model import TrackListModel
from app.viewmodels.worker_threads import own_worker


class HomeViewModel(QObject):
    changed = Signal()
    open_requested = Signal(str, int)
    _library_event = Signal(str, int)

    def __init__(self, paths, row_cache, event_bus, activity, search, player,
                 album_service, artist_service, playlist_service, parent=None):
        super().__init__(parent)
        self.paths, self.activity, self.search, self.player = paths, activity, search, player
        self._albums, self._artists, self._playlists = album_service, artist_service, playlist_service
        self._models = {key: TrackListModel(row_cache, parent=self) for key in
                        ('recently_played', 'on_rotation', 'rediscover', 'overlooked', 'more_from_artists', 'from_playlists', 'recently_added')}
        self._sections, self._cards, self._stats = [], {}, {}
        self._reasons, self._recap = {}, {}
        self._state = 'loading'
        self._today = (date.today(), datetime.now(timezone.utc).date())
        self._calendar = QTimer(self)
        self._calendar.setInterval(60000)
        self._calendar.timeout.connect(self._check_day)
        self._calendar.start()
        self._active = False
        self._stale = True
        self._pending = False
        self._closing = False
        self._generation = 0
        self._thread = self._worker = None
        self._debounce = QTimer(self)
        self._debounce.setInterval(2000)
        self._debounce.setSingleShot(True)
        self._debounce.timeout.connect(self.refresh)
        activity.history_changed.connect(self.invalidate)
        activity.cleared_all.connect(self._cleared)
        activity.clear_finished.connect(self.refresh)
        self._library_event.connect(self._on_library_event)
        for name in ('track.added', 'track.updated', 'track.deleted', 'album.created', 'album.updated', 'album.deleted',
                     'artist.updated', 'artist.deleted', 'playlist.updated', 'playlist.deleted',
                     'playlist.created', 'playlist.reordered', 'playlist.track_added', 'playlist.track_removed'):
            event_bus.subscribe(name, self._bounce(name))
        QTimer.singleShot(0, self._initial_refresh)

    @Slot()
    def _initial_refresh(self):
        if self._thread is None:
            self.refresh()

    def _bounce(self, name):
        def handle(obj=None, *args, **kwargs):
            identifier = obj if isinstance(obj, int) else getattr(obj, 'id', -1)
            self._library_event.emit(name, int(identifier))
        return handle

    @Property('QVariantList', notify=changed)
    def sections(self):
        return self._sections

    @Property('QVariantMap', notify=changed)
    def stats(self):
        return self._stats

    @Property('QVariantMap', notify=changed)
    def recap(self):
        return self._recap

    @Property('QVariantMap', notify=changed)
    def reasons(self):
        return self._reasons

    @Property(str, notify=changed)
    def state(self):
        return self._state

    @Property(str, notify=changed)
    def trackingSince(self):
        return self.activity.trackingSince

    @Slot(str, result=QObject)
    def tracks(self, key):
        return self._models.get(key)

    @Slot(str, result='QVariantList')
    def cards(self, key):
        return self._cards.get(key, [])

    @Slot(bool)
    def setActive(self, active):
        self._active = bool(active)
        self._check_day()
        if self._active and self._stale:
            self.refresh()

    @Slot()
    def _check_day(self):
        today = (date.today(), datetime.now(timezone.utc).date())
        if today != self._today:
            self._today = today
            self.invalidate()

    @Slot()
    def invalidate(self):
        if self._closing:
            return
        self._generation += 1
        self._stale = True
        if self._thread is not None:
            self._pending = True
        self._debounce.start()

    @Slot()
    def _cleared(self):
        self.search.set_play_buckets({})
        for model in self._models.values():
            model.set_ids([])
        self._sections, self._cards, self._stats = [], {}, {}
        self._reasons, self._recap = {}, {}
        self.changed.emit()

    @Slot(str, int)
    def _on_library_event(self, name, identifier):
        if name == 'track.deleted':
            for model in self._models.values():
                model.set_ids([i for i in model.track_ids() if i != identifier])
        elif name == 'track.updated':
            for model in self._models.values():
                model.invalidate_track(identifier)
        self.invalidate()

    @Slot()
    def refresh(self):
        if self._closing:
            return
        self._debounce.stop()
        if self._thread is not None:
            self._pending = True
            return
        worker = (HomeBuildWorker(self.paths, generation=self._generation) if self._active else
                  PlayBucketWorker(self.paths, generation=self._generation))
        thread = QThread(self)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(self._on_result)
        worker.failed.connect(self._on_failed)
        own_worker(thread, worker, self._on_stopped)
        self._thread, self._worker = thread, worker
        self._pending = False
        thread.start()

    @Slot()
    def _on_result(self):
        worker = self._worker
        if self._closing or worker is None or worker.generation != self._generation:
            return
        snapshot = worker.snapshot
        self.search.set_play_buckets(snapshot.buckets)
        self.activity.update_status(snapshot.status)
        if worker.include_home:
            for key, model in self._models.items():
                model.set_ids(snapshot.tracks.get(key, []))
            self._sections, self._cards, self._stats = snapshot.sections, snapshot.cards, snapshot.stats
            self._recap = snapshot.recap
            self._reasons = {key: {str(i): text for i, text in reasons.items()}
                             for key, reasons in snapshot.explanations.items()}
            self._stale = False
            if snapshot.suggestions:
                self.activity.record_suggestions(snapshot.suggestions)
        self._state = 'ready'
        self.changed.emit()

    @Slot(str)
    def _on_failed(self, error):
        if not self._closing:
            self._stale = True
            self._state = 'error'
            self.activity.update_status(dict(reason=error))
            self.changed.emit()

    @Slot()
    def _on_stopped(self):
        self._worker = self._thread = None
        if self._pending and not self._closing:
            self.refresh()

    @Slot(str, int)
    def openCard(self, key, index):
        cards = self._cards.get(key, [])
        if 0 <= index < len(cards):
            card = cards[index]
            self.open_requested.emit(card['kind'], card['id'])

    @Slot(str, int)
    def playCard(self, key, index):
        cards = self._cards.get(key, [])
        if not 0 <= index < len(cards):
            return
        card = cards[index]
        kind, identifier = card['kind'], card['id']
        if kind == 'album':
            ids = self._albums.get_track_ids(identifier)
        elif kind == 'playlist':
            ids = self._playlists.get_track_ids(identifier)
        else:
            ids = self._artists.get_track_ids(identifier)
        self.player.playCollection([dict(id=i, sourceType=kind, sourceId=identifier, surface=key) for i in ids])

    @Slot(str, int)
    def playTrack(self, key, row):
        model = self._models.get(key)
        if model and 0 <= row < len(model.track_ids()):
            self.player.playEntries([dict(id=model.track_ids()[row], sourceType='home', surface=key)])

    @Slot(int)
    def playRecapTrack(self, row):
        tracks = self._recap.get('tracks', [])
        if 0 <= row < len(tracks) and tracks[row]['id'] is not None:
            self.player.playEntries([dict(id=tracks[row]['id'], sourceType='home', surface='weekly_recap')])

    @Slot()
    def continueListening(self):
        current = self.player.queue_manager.current()
        if current is None:
            return
        if self.player.has_current_track and self.player.current_track_id != current['id']:
            self.player.play_queue_rows([0])
        else:
            self.player.play()

    def shutdown(self):
        self._closing = True
        self._debounce.stop()
        self._calendar.stop()
        if self._worker is not None:
            self._worker.cancel()
        if self._thread is not None:
            self._thread.quit()
            self._thread.wait()
            self._thread = self._worker = None
