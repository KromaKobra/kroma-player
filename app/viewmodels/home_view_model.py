"""Home: its widgets, what is in them, and playing it. Also search's play counts.

All of it is read off the UI thread. Playing music changes what Home would show, so
a new answer waits while the pointer or the keyboard is on the page. Only the charts
that stay where they are go on.
"""
from datetime import date, datetime, timezone
from PySide6.QtCore import QObject, Property, QThread, QTimer, Signal, Slot
from app.activity.home import HomeSnapshot
from app.activity.widgets import WIDGETS
from app.activity.workers import HomeBuildWorker, PlayBucketWorker
from app.library.list_model import TrackListModel
from app.viewmodels.days import day_span, full_day
from app.viewmodels.home_widgets_model import HomeWidgetsModel
from app.viewmodels.rows_model import RowsModel
from app.viewmodels.worker_threads import own_worker


CARD = ('id', 'kind', 'title', 'subtitle', 'coverHash')


class HomeViewModel(QObject):
    changed = Signal()
    open_requested = Signal(str, int)
    _library_event = Signal(str, int)
    _opinion_event = Signal()

    def __init__(self, paths, row_cache, event_bus, activity, search, player,
                 album_service, artist_service, playlist_service, parent=None):
        super().__init__(parent)
        self.paths, self.activity, self.search, self.player = paths, activity, search, player
        self._albums, self._artists, self._playlists = album_service, artist_service, playlist_service
        self._models = {w.name: TrackListModel(row_cache, parent=self) for w in WIDGETS if w.kind == 'tracks'}
        self._cards = {w.name: RowsModel(CARD, self) for w in WIDGETS if w.kind in ('cards', 'album')}
        self._widgets = HomeWidgetsModel(self)
        self._widgets.refill.connect(self._rebuild)
        # The charts that go on whatever happens, and all the rest.
        self._figures, self._page = HomeSnapshot(), HomeSnapshot()
        self._held, self._shown, self._waiting = False, False, None
        self._urgent = False    # what is being built is an answer to the listener
        self._seen = set()      # what was reported already, by day, widget and id
        self._recording = self._is_recording()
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
        self._debounce.timeout.connect(self._update)
        activity.changed.connect(self._on_activity)
        activity.history_changed.connect(self.invalidate)
        activity.cleared_all.connect(self._cleared)
        activity.clear_finished.connect(self._on_clear_finished)
        self._library_event.connect(self._on_library_event)
        for name in ('track.added', 'track.updated', 'track.deleted', 'album.created', 'album.updated', 'album.deleted',
                     'artist.updated', 'artist.deleted', 'playlist.updated', 'playlist.deleted',
                     'playlist.created', 'playlist.reordered', 'playlist.track_added', 'playlist.track_removed'):
            event_bus.subscribe(name, self._bounce(name))
        self._opinion_event.connect(self._on_opinion)
        event_bus.subscribe('track.opinion_changed', lambda ids, opinion: self._opinion_event.emit())
        QTimer.singleShot(0, self._initial_refresh)

    @Slot()
    def _initial_refresh(self):
        if self._thread is None:
            self._update()

    def _bounce(self, name):
        def handle(obj=None, *args, **kwargs):
            identifier = obj if isinstance(obj, int) else getattr(obj, 'id', -1)
            self._library_event.emit(name, int(identifier))
        return handle

    # ------------------------------------------------------- what the page reads

    @Property(QObject, constant=True)
    def widgets(self):
        return self._widgets

    @Property('QVariantMap', notify=changed)
    def reasons(self):
        """Why each song of a shelf is there, by the name of the shelf and the song's id."""
        return {name: {str(i): text for i, text in reasons.items()} for name, reasons in self._page.explanations.items()}

    @Property('QVariantMap', notify=changed)
    def played(self):
        """The songs that were played today, for a shelf that keeps them, like ``reasons``."""
        return {name: {str(i): True for i in ids} for name, ids in self._figures.played.items()}

    @Property('QVariantMap', notify=changed)
    def week(self):
        """The last seven days. ``change`` is against the seven before, if ``compared``."""
        week = self._figures.week
        if not week:
            return {}
        *before, today = week['days']
        days = [dict(label=f"{one['day']:%a}", name=f"{one['day']:%A}, {one['day']:%B} {one['day'].day}") for one in before]
        days.append(dict(label='Today', name='Today'))
        known = week['before_ms'] is not None
        return dict(days=[dict(said, ms=one['ms'], state=one['state'], day=one['day'].isoformat())
                          for said, one in zip(days, week['days'])],
                    ms=week['listened_ms'], compared=known, change=week['listened_ms'] - week['before_ms'] if known else 0)

    @Property('QVariantList', notify=changed)
    def hours(self):
        """Milliseconds for each hour of the week, from midnight on Monday."""
        return [ms for day in self._figures.hours for ms in day]

    @Property('QVariantMap', notify=changed)
    def explored(self):
        explored = self._figures.explored
        return dict(explored, since=full_day(explored['since']), unplayed=len(explored['unplayed'])) if explored else {}

    @Property('QVariantList', notify=changed)
    def artists(self):
        artists = self._page.artists
        return [dict(title=a.name, coverHash=a.cover, listenedMs=a.listened_ms, share=a.listened_ms/artists[0].listened_ms,
                     available=a.id is not None) for a in artists]

    @Property('QVariantMap', notify=changed)
    def recap(self):
        """The last whole week."""
        recap = self._page.recap
        if not recap:
            return {}
        busiest = datetime.strptime(recap['busiest_day'], '%Y%m%d')
        return dict(range=day_span(date.fromisoformat(recap['start']), date.fromisoformat(recap['end'])),
                    ms=recap['listened_ms'], plays=recap['plays'], firstPlays=recap['first_heard'],
                    artist=recap['artists'][0]['name'] if recap['artists'] else '', busiest=f'{busiest:%A}',
                    tracks=[dict(title=track['title'], plays=track['plays'], available=track['id'] is not None)
                            for track in recap['tracks']],
                    openMs=recap['open_ms'], focusMs=recap['foreground_ms'])

    @Property(int, notify=changed)
    def libraryCount(self):  # noqa: N802
        return len(self._page.library)

    @Property(str, notify=changed)
    def state(self):
        return self._state

    @Property(str, notify=changed)
    def trackingSince(self):
        return self.activity.trackingSince

    @Slot(str, result=QObject)
    def tracks(self, key):
        return self._models.get(key)

    @Slot(str, result=QObject)
    def cards(self, key):
        return self._cards.get(key)

    # -------------------------------------------------------------- reading it

    @property
    def busy(self):
        return self._thread is not None

    def _is_recording(self):
        return self.activity.enabled and not self.activity.privateSession

    @Slot(bool)
    def setActive(self, active):
        self._active = bool(active)
        if not self._active:
            self.setHeld(False)
        self._check_day()
        if self._active and self._stale:
            self.refresh()      # somebody who has just come is not reading it yet

    @Slot(bool)
    def setHeld(self, held):
        """Whether somebody is on the page, so that nothing in it may move."""
        self._held = bool(held)
        if not self._held and self._waiting is not None:
            self._show(self._waiting)

    @Slot(str, int)
    def markSeen(self, key, identifier):  # noqa: N802
        """Say that a suggestion has been on screen for long enough to be read."""
        what = (self._page.day, key, 'album' if key in self._cards else 'track', identifier)
        if identifier in self._page.explanations.get(key, ()) and what not in self._seen and self.activity.record_seen(*what):
            self._seen.add(what)

    @Slot()
    def _on_opinion(self):
        if self._active:
            self._rebuild()
        else:
            self.invalidate()

    @Slot()
    def _on_clear_finished(self):
        self._seen.clear()
        self.refresh()

    @Slot()
    def _on_activity(self):
        if self._is_recording() != self._recording:
            self._recording = not self._recording
            self._rebuild()

    @Slot()
    def _rebuild(self):
        """The listener asked for something else, and sees it at once."""
        if not self._closing:
            self._urgent = True
            self._stale = True
            self._generation += 1
            self._update()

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
        self._figures, self._shown = HomeSnapshot(), False
        self._show(self._figures)
        self._shown = False

    @Slot(str, int)
    def _on_library_event(self, name, identifier):
        if name == 'track.deleted':
            self._waiting = None        # it may have the song, and there will be another
            for model in self._models.values():
                model.change_ids([i for i in model.track_ids() if i != identifier])
        elif name == 'track.updated':
            for model in self._models.values():
                model.invalidate_track(identifier)
        self.invalidate()

    @Slot()
    def refresh(self):
        self._urgent = True
        self._update()

    @Slot()
    def _update(self):
        if self._closing:
            return
        self._debounce.stop()
        if self._thread is not None:
            self._pending = True
            return
        if self._active:
            names = [widget.name for widget, _ in self._widgets.shown() if self._recording or not widget.recorded]
            worker = HomeBuildWorker(self.paths, generation=self._generation, widgets=names)
        else:
            worker = PlayBucketWorker(self.paths, generation=self._generation)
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
            self._stale, self._figures = False, snapshot
            if self._held and self._shown and not self._urgent:
                self._waiting = snapshot
            else:
                self._show(snapshot)
        self._state = 'ready'
        self.changed.emit()

    def _show(self, page):
        self._waiting, self._urgent, self._shown, self._page = None, False, True, page
        for name, model in self._models.items():
            ids = page.tracks.get(name, [])
            if model.track_ids() != ids:
                model.change_ids(ids)
        for name, model in self._cards.items():
            model.set_rows(page.cards.get(name, []))
        if page.suggestions:
            self.activity.record_suggestions(page.suggestions)
        # Last, so that a widget that appears has what is in it.
        self.changed.emit()
        self._widgets.set_filled(page.filled)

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
            self._update()

    # ------------------------------------------------------------ playing from it

    def _rows(self, key):
        return self._cards[key].rows if key in self._cards else []

    @Slot(int)
    def openArtist(self, index):
        artists = self._page.artists
        if 0 <= index < len(artists) and artists[index].id is not None:
            self.open_requested.emit('artist', artists[index].id)

    @Slot(str, int)
    def openCard(self, key, index):
        cards = self._rows(key)
        if 0 <= index < len(cards):
            card = cards[index]
            self.open_requested.emit(card['kind'], card['id'])

    @Slot(str, int)
    def playCard(self, key, index):
        cards = self._rows(key)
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

    def _play_all(self, ids, surface, kind='home', shuffle=None):
        if ids:
            self.player.playCollection([dict(id=i, sourceType=kind, surface=surface) for i in ids], shuffle=shuffle)

    @Slot(str)
    def playShelf(self, key):
        """Every song on it, in its order unless shuffle is on."""
        if key in self._models:
            self._play_all(self._models[key].track_ids(), key)

    @Slot()
    def playUnplayed(self):
        self._play_all(self._figures.explored.get('unplayed'), 'library_explored')

    @Slot()
    def shuffleAll(self):
        self._play_all(self._page.library, 'continue_listening', 'library', shuffle=True)

    @Slot(int)
    def playRecapTrack(self, row):
        tracks = self._page.recap.get('tracks', [])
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
