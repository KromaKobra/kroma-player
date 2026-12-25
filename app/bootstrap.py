"""Dependency injection bootstrap for Kroma Player."""

import atexit
import logging
import sys
import threading
import weakref
from collections import deque
from functools import partial
from typing import Callable

from PySide6.QtCore import QCoreApplication, QObject, Qt, Signal, Slot

from app.database.connection import DatabaseManager
from app.repositories.track_repository import TrackRepository
from app.repositories.album_repository import AlbumRepository
from app.repositories.artist_repository import ArtistRepository
from app.repositories.genre_repository import GenreRepository
from app.repositories.lyrics_repository import LyricsRepository
from app.repositories.playlist_repository import PlaylistRepository
from app.gui.nocturne import gui_root
from app.plugins.host import PluginHost, safe_mode_requested
from app.plugins.inside import InsidePlugins
from app.plugins.launch_guard import LaunchGuard
from app.plugins.program_versions import ProgramVersions
from app.plugins.providers import ProviderRegistry
from app.services.album_service import AlbumService
from app.services.artist_service import ArtistService
from app.services.track_service import TrackService
from app.services.import_service import ImportService
from app.services.lyrics_service import LyricsService
from app.services.playlist_service import PlaylistService
from app.audio.qt_multimedia_backend import QtMultimediaBackend
from app.queue.queue_manager import QueueManager
from app.queue.session import restore_queue, save_queue
from app.events.event_bus import EventBus
from app.viewmodels.player_view_model import PlayerViewModel
from app.viewmodels.search_view_model import SearchViewModel
from app.viewmodels.track_source_view_model import TrackSourceViewModel
from app.viewmodels.queue_view_model import QueueViewModel
from app.viewmodels.history_view_model import HistoryViewModel
from app.viewmodels.sidebar_view_model import SidebarViewModel
from app.viewmodels.pins_view_model import PinsViewModel
from app.repositories.sidebar_pin_repository import SidebarPinRepository
from app.viewmodels.album_edit_view_model import AlbumEditViewModel, AlbumJobs
from app.viewmodels.album_tracks_view_model import AlbumTracksViewModel
from app.viewmodels.albums_view_model import AlbumsViewModel
from app.viewmodels.artist_edit_view_model import ArtistEditViewModel
from app.viewmodels.artists_view_model import ArtistsViewModel
from app.viewmodels.track_edit_view_model import TrackEditViewModel
from app.viewmodels.library_view_model import LibraryViewModel
from app.viewmodels.import_view_model import ImportViewModel
from app.viewmodels.settings_view_model import SettingsViewModel
from app.viewmodels.loudness_view_model import LoudnessViewModel
from app.viewmodels.volume_leveling_view_model import VolumeLevelingViewModel
from app.viewmodels.lyrics_timing_view_model import LyricsTimingViewModel
from app.viewmodels.lyrics_view_model import LyricsViewModel
from app.viewmodels.playlists_view_model import PlaylistsViewModel
from app.viewmodels.playlist_edit_view_model import PlaylistEditViewModel
from app.viewmodels.playlist_tracks_view_model import PlaylistTracksViewModel
from app.artwork.cover_store import CoverStore
from app.audio.loudness_store import LoudnessStore
from app.artwork.cover_service import CoverService
from app.artwork.cover_provider import CoverImageProvider
from app.viewmodels.artwork_palette_view_model import ArtworkPaletteViewModel
from app.utils.library_paths import covers_db_path, data_root, loudness_db_path, tracks_db_path
from app.system.mpris import MprisService
from app.system.mpris_art import CACHE_DIR_NAME
from app.system.smtc import SmtcService
from app.session import load_session
from app.settings.file import load_settings
from app.library.context import LibraryContext, set_library_context
from app.library.row_cache import TrackRowCache
from app.settings.store import SettingsStore
from app.settings.playback import PlaybackSettings
from app.settings.backing_track import BackingTrackSettings
from app.settings.backup import BackupSettings
from app.settings.export import ExportSettings
from app.settings.imports import ImportSettings
from app.settings.lyrics import LyricsSettings
from app.settings.updates import UpdateSettings
from app.services.backing_track_service import BackingTrackService
from app.viewmodels.backing_track_view_model import BackingTrackViewModel
from app.viewmodels.dependencies_view_model import DependenciesViewModel
from app.viewmodels.plugins_view_model import PluginsViewModel
from app.viewmodels.backup_view_model import BackupViewModel
from app.viewmodels.export_view_model import ExportViewModel
from app.viewmodels.updates_view_model import UpdatesViewModel

logger = logging.getLogger(__name__)


class ServiceRegistry:
    """Manages service instances and dependency injection."""
    
    def __init__(self):
        """Initialize service registry."""
        self._services = {}
    
    def register(self, name: str, service) -> None:
        """Register a service."""
        self._services[name] = service
    
    def get_service(self, name: str):
        """Get a registered service."""
        return self._services.get(name)
    
    def has_service(self, name: str) -> bool:
        """Check if service is registered."""
        return name in self._services


class _Releases(QObject):
    """Releases what a registry had running, once the registry is garbage.

    Python collects garbage on any thread and between any two steps, so also on the
    history writer's while that holds the lock of its queue. A release there would wait
    for that lock for ever, and stop timers from a thread that is not theirs. So it is
    done on the thread this was made on, the main one, and left for later if that is in
    the middle of writing to the history itself.
    """
    _asked = Signal()

    def __init__(self) -> None:
        super().__init__()
        self._thread = threading.get_ident()
        self._watched = []
        self._waiting = deque()                 # appending to it takes no lock
        self._asked.connect(self._release_waiting, Qt.ConnectionType.QueuedConnection)
        # Set after Qt's own, so it runs before that: Qt's objects are still there.
        atexit.register(self._release_all)

    def watch(self, registry: ServiceRegistry, release: Callable[[], None], writing=None) -> None:
        """Call *release* when *registry* has gone. *writing* is the lock it needs."""
        dropped = weakref.finalize(registry, self._dropped, release, writing)
        dropped.atexit = False
        self._watched = [other for other in self._watched if other.alive] + [dropped]

    def _dropped(self, release, writing) -> None:
        if threading.get_ident() == self._thread and not (writing and writing.locked()):
            release()
        else:
            self._waiting.append(release)
            self._asked.emit()

    @Slot()
    def _release_waiting(self) -> None:
        while self._waiting:
            try:
                self._waiting.popleft()()
            except Exception:  # noqa: BLE001 — the others are to be released all the same
                logger.exception("Could not release a dropped registry")

    def _release_all(self) -> None:
        self._waiting.extend(kept[2][0] for kept in (one.detach() for one in self._watched) if kept)
        self._release_waiting()


_releases = None


def _release_when_dropped(registry: ServiceRegistry, recorder, *others) -> None:
    global _releases
    if _releases is None:
        _releases = _Releases()
    writer = getattr(recorder, 'writer', None)      # there is none without a history
    _releases.watch(registry, partial(_release_activity, *others), writer and writer._lock)


def _release_activity(leaning, autoplay, home, stats, activity, tracker):
    leaning.shutdown()
    autoplay.shutdown()
    home.shutdown()
    stats.shutdown()
    activity.shutdown()
    tracker.shutdown()


def create_service_registry() -> ServiceRegistry:
    """Create and configure the service registry."""
    registry = ServiceRegistry()
    
    # Setup database connection
    db_manager = DatabaseManager.from_path(tracks_db_path())  # TODO: Move to config when settings UI exists
    session = db_manager.create_session()

    registry.register('db_manager', db_manager)
    registry.register('db_engine', db_manager.engine)
    registry.register('db_session', session)
    
    # Setup event bus
    event_bus = EventBus()
    registry.register('event_bus', event_bus)

    # A namespaced key/value store the GUI can persist anything into, and the
    # backend never interprets. This is what lets column layouts, window
    # geometry and pane state move out of the backend without losing
    # persistence along the way.
    #
    # Built early, before the plugin host: it owns both documents —
    # settings.json for preferences, session.json for where you were — and which
    # plugins are on is a key in the first. Everything that persists anything
    # reads and writes through this one object, so there is one copy of each
    # document and one path to disk.
    settings_store = SettingsStore(load_session(), load_settings())
    registry.register('settings_store', settings_store)

    # The plugin host, and the one object everything else asks for providers.
    # Built before any view model, because which plugins are on decides what a
    # good half of them offer. Nothing starts here: a plugin's process starts
    # the first time something asks it a question, and in safe mode never.
    plugin_host = PluginHost(settings_store, safe_mode=safe_mode_requested(sys.argv))
    registry.register('plugin_host', plugin_host)
    provider_registry = ProviderRegistry(plugin_host)
    registry.register('provider_registry', provider_registry)
    # Plugins that run inside Kroma go around some of its functions. That has to
    # happen before the services below are built and connected to each other.
    inside_plugins = InsidePlugins(plugin_host, gui_root(), LaunchGuard())
    registry.register('inside_plugins', inside_plugins)
    inside_plugins.prepare()
    # Said on the bus as well as by the host's own signal, so the list models
    # that already listen there — every TrackQuery a GUI declares — repaint
    # their id columns without each being handed the host.
    plugin_host.plugins_changed.connect(lambda: event_bus.emit("plugins.changed"))

    # Setup cover-art subsystem (thumbnail cache + generator + QML image provider).
    # The store is a disposable, content-addressed cache living beside tracks.db.
    cover_store = CoverStore(covers_db_path())
    cover_service = CoverService(cover_store)
    cover_provider = CoverImageProvider(cover_store)
    registry.register('cover_store', cover_store)
    registry.register('cover_service', cover_service)
    registry.register('cover_provider', cover_provider)
    registry.register('artwork_palette_view_model', ArtworkPaletteViewModel(cover_store))
    
    # Setup repositories
    track_repo = TrackRepository(session)
    album_repo = AlbumRepository(session)
    artist_repo = ArtistRepository(session)
    genre_repo = GenreRepository(session)
    playlist_repo = PlaylistRepository(session)
    lyrics_repo = LyricsRepository(session)
    registry.register('track_repository', track_repo)
    registry.register('album_repository', album_repo)
    registry.register('artist_repository', artist_repo)
    registry.register('genre_repository', genre_repo)
    registry.register('playlist_repository', playlist_repo)
    registry.register('lyrics_repository', lyrics_repo)

    # Setup services (business logic layer)
    #
    # The backing-track service comes first: TrackService needs it to take a
    # deleted track's instrumental down with it.
    backing_track_service = BackingTrackService(event_bus)
    registry.register('backing_track_service', backing_track_service)

    track_service = TrackService(
        track_repo, artist_repo, genre_repo, event_bus, cover_store,
        backing_service=backing_track_service,
        # A *repository*, not AlbumService — and that is what keeps the graph
        # acyclic. AlbumService needs TrackService for the shared cover sweep,
        # so TrackService must not need AlbumService; resolving an album name on
        # import is a repository job, exactly as resolving an artist name is.
        album_repo=album_repo,
        # What each kind of track id means — unique or not, which tag it is
        # mirrored into — is whatever the enabled plugins declare.
        id_kinds=provider_registry,
    )
    registry.register('track_service', track_service)

    playlist_service = PlaylistService(playlist_repo, event_bus, cover_store)
    registry.register('playlist_service', playlist_service)

    pin_repo = SidebarPinRepository(session)
    registry.register('sidebar_pin_repository', pin_repo)
    registry.register('pins_view_model', PinsViewModel(pin_repo, event_bus, playlist_service))

    # The only writer of the `lyrics` table. Every path that obtains lyrics —
    # a download, a metadata refresh, the Lyrics search button, the one-off
    # port of the old embedded tags — goes through this one object, which is
    # also what makes `lyrics.updated` a single emitter.
    lyrics_service = LyricsService(lyrics_repo, event_bus)
    registry.register('lyrics_service', lyrics_service)

    # After TrackService, which it borrows for the cover sweep: artist portraits
    # share the content-addressed store with album art, so only the service that
    # owns that store can decide a hash is genuinely dead.
    artist_service = ArtistService(artist_repo, event_bus, track_service=track_service)
    registry.register('artist_service', artist_service)

    # After TrackService for the same reason, and it is the stronger case of the
    # two: an album cover is very often a hash no track carries — an identified
    # album holds the release's real artwork while its files keep whatever they
    # were tagged with — so only the service that counts every table can tell a
    # dead hash from a live one.
    album_service = AlbumService(album_repo, event_bus, track_service=track_service)
    registry.register('album_service', album_service)
    
    import_service = ImportService(track_service)
    registry.register('import_service', import_service)

    # The library core. One row cache is shared by every track list, so a track
    # visible in the queue, a search result and a playlist at once is read once.
    # The context is what lets a GUI-declared TrackQuery find its services.
    row_cache = TrackRowCache(track_repo)
    registry.register('row_cache', row_cache)
    set_library_context(
        LibraryContext(
            repository=track_repo, row_cache=row_cache, event_bus=event_bus,
            # What the identity columns are filtered against at paint time.
            id_kinds=provider_registry.declarations,
            artists=artist_service, albums=album_service, playlists=playlist_service,
        )
    )
    # A track row quotes its artists and its album by name.
    event_bus.subscribe(
        'artist.updated', lambda artist: row_cache.forget(artist_service.get_track_ids(artist.id)))
    event_bus.subscribe(
        'album.updated', lambda album: row_cache.forget(album_repo.track_ids(album.id)))

    # Setup audio backend
    audio_backend = QtMultimediaBackend()
    registry.register('audio_backend', audio_backend)

    # The backend's own policy, read through typed façades rather than string
    # literals at each call site. All of it durable: these are preferences.
    playback_settings = PlaybackSettings(settings_store)
    registry.register('playback_settings', playback_settings)
    backing_track_settings = BackingTrackSettings(settings_store)
    registry.register('backing_track_settings', backing_track_settings)
    export_settings = ExportSettings(settings_store)
    registry.register('export_settings', export_settings)
    backup_settings = BackupSettings(settings_store)
    registry.register('backup_settings', backup_settings)
    import_settings = ImportSettings(settings_store)
    registry.register('import_settings', import_settings)
    # One flag: whether this library's embedded lyric tags have been ported into
    # the table yet. See the module for why losing it is harmless.
    lyrics_settings = LyricsSettings(settings_store)
    registry.register('lyrics_settings', lyrics_settings)
    # Whether to look for a newer release at launch, when that last happened,
    # and which version the user said no to. Preferences, like the rest.
    update_settings = UpdateSettings(settings_store)
    registry.register('update_settings', update_settings)

    queue_manager = QueueManager(
        max_history=playback_settings.max_history_size, read_traits=track_service.song_traits)
    registry.register('queue_manager', queue_manager)

    # Before the view models are created, so they see the lists on first render.
    restore_queue(settings_store, queue_manager, playback_settings, track_service.existing_ids)

    # Setup ViewModels
    def name_from(find):
        return lambda content_id: getattr(find(content_id), 'name', None)

    queue_vm = QueueViewModel(queue_manager, event_bus, row_cache, names={
        'album': name_from(album_service.get),
        'artist': name_from(artist_service.get),
        'playlist': name_from(playlist_service.get_playlist),
    }, existing=track_service.existing_ids)
    registry.register('queue_view_model', queue_vm)

    history_vm = HistoryViewModel(queue_manager, event_bus, row_cache)
    registry.register('history_view_model', history_vm)

    # Before the player, which asks it for each track's level.
    loudness_store = LoudnessStore(loudness_db_path())
    leveling_vm = VolumeLevelingViewModel(
        playback_settings, loudness_store, event_bus, track_repo.query_ids, queue_manager.reachable_ids)
    registry.register('volume_leveling_view_model', leveling_vm)

    player_vm = PlayerViewModel(
        track_service, queue_manager, audio_backend, event_bus,
        queue_vm, history_vm, playback_settings,
        backing_service=backing_track_service,
        backing_settings=backing_track_settings,
        leveling=leveling_vm,
    )
    player_vm.current_track_changed.connect(leveling_vm.look_ahead)
    registry.register('player_view_model', player_vm)
    registry.register('loudness_view_model', LoudnessViewModel(player_vm, loudness_store))

    from app.activity.recorder import create_recorder
    from app.activity.playback_tracker import PlaybackTracker
    from app.settings.activity import ActivitySettings
    from app.utils.library_paths import activity_db_path
    activity_settings = ActivitySettings(settings_store)
    recorder = create_recorder(activity_db_path(), activity_settings, tracks_db_path())
    tracker = PlaybackTracker(player_vm, recorder)
    registry.register('activity_settings', activity_settings)
    registry.register('activity_recorder', recorder)
    registry.register('playback_tracker', tracker)
    for kind in ('track', 'album', 'artist'):
        event_bus.subscribe(f'{kind}.deleted', lambda item_id, k=kind: recorder.tombstone(k, item_id))

    def playlist_event(kind, playlist_id, track_id=None):
        playlist = dict(kind='playlist', library_id=int(playlist_id))
        recorder.event(kind, item=dict(kind='track', library_id=int(track_id)) if track_id is not None else playlist,
                       context=playlist if track_id is not None else None)
        if kind == 'playlist.deleted':
            recorder.tombstone('playlist', playlist_id)
    for event in ('playlist.created', 'playlist.deleted', 'playlist.track_added', 'playlist.track_removed'):
        event_bus.subscribe(event, lambda *args, k=event: playlist_event(k, *args))
    player_vm.playback_error.connect(lambda track_id, reason: recorder.event('playback.failed', ok=0,
        item=dict(kind='track', library_id=track_id), detail=dict(reason=reason)))

    # Both services wait for the GUI window before joining the desktop.
    if sys.platform == "win32":
        media_controls = SmtcService(player_vm, queue_vm, cover_store)
    else:
        media_controls = MprisService(
            player_vm, cover_store=cover_store, art_cache_dir=data_root() / CACHE_DIR_NAME,
        )
    registry.register('media_controls', media_controls)

    # Library search is answered on a folded in-memory index the view model
    # keeps current from the event bus; online search is a worker thread over
    # whichever plugin track source is chosen.
    search_vm = SearchViewModel(
        track_repo, event_bus, row_cache, artist_service=artist_service,
        album_service=album_service, playlist_service=playlist_service, activity=recorder,
    )
    registry.register('search_view_model', search_vm)

    from app.activity.home import ActivityPaths
    from app.viewmodels.activity_view_model import ActivityViewModel
    from app.viewmodels.autoplay import Autoplay
    from app.viewmodels.feedback_view_model import FeedbackViewModel
    from app.viewmodels.home_view_model import HomeViewModel
    from app.viewmodels.shuffle_leaning import ShuffleLeaning
    from app.viewmodels.stats_view_model import StatsViewModel
    activity_vm = ActivityViewModel(activity_settings, recorder, tracker, settings_store,
                                    paths=ActivityPaths(activity_db_path(), tracks_db_path()), player=player_vm)
    search_vm.private_session = lambda: recorder.private
    home_vm = HomeViewModel(ActivityPaths(activity_db_path(), tracks_db_path()), row_cache,
                            event_bus, activity_vm, search_vm, player_vm,
                            album_service, artist_service, playlist_service)
    stats_vm = StatsViewModel(ActivityPaths(activity_db_path(), tracks_db_path()), event_bus, activity_vm, player_vm)
    # Reads the listening history only while there is one being kept.
    autoplay = Autoplay(ActivityPaths(activity_db_path(), tracks_db_path()), queue_manager,
                        queue_vm, player_vm, lambda: activity_settings.enabled and not recorder.private)
    registry.register('autoplay', autoplay)
    leaning = ShuffleLeaning(ActivityPaths(activity_db_path(), tracks_db_path()), event_bus, activity_vm, player_vm)
    queue_manager.leaning = leaning.current
    registry.register('shuffle_leaning', leaning)
    registry.register('activity_view_model', activity_vm)
    registry.register('home_view_model', home_vm)
    registry.register('stats_view_model', stats_vm)
    registry.register('feedback_view_model', FeedbackViewModel(track_service, player_vm, event_bus))
    # A discarded DI container must not leave a daemon holding database files.
    # Normal application shutdown still finalizes the current play explicitly.
    _release_when_dropped(registry, recorder, leaning, autoplay, home_vm, stats_vm, activity_vm, tracker)

    def clear_navigation_history():
        queue_manager.set_history([])
        history_vm.notify_reset()
        history_vm.refresh_selection()
        search_vm.clear_recent()
    activity_vm.cleared_all.connect(clear_navigation_history)


    # A plugin's track sources: what they answer with, and fetching a row into
    # the library. Apart from the library search on purpose — see both
    # classes' docstrings.
    source_vm = TrackSourceViewModel(
        provider_registry, event_bus, track_service, cover_service, row_cache,
        lyrics_service=lyrics_service, activity=recorder,
    )
    registry.register('track_source_view_model', source_vm)

    # The field catalog and where the vault is. The track lists themselves are
    # TrackQuery objects, declared by the pages that show them.
    library_vm = LibraryViewModel()
    registry.register('library_view_model', library_vm)

    import_vm = ImportViewModel(
        import_service, track_service, provider_registry, cover_service,
        import_settings=import_settings,
        lyrics_service=lyrics_service,
        # So an album search can write down that it found nothing missing. The
        # service is built well above this, with the repositories.
        album_service=album_service, activity=recorder,
    )
    registry.register('import_view_model', import_vm)

    # The versions of the programs Kroma and its plugins need, for the two pages that
    # show them. Nothing is run until one of them is looked at.
    program_versions = ProgramVersions(plugin_host)
    registry.register('program_versions', program_versions)

    # Settings → Plugins, and every slot a plugin fills in a GUI.
    plugins_vm = PluginsViewModel(
        plugin_host, provider_registry, settings_store, track_service, activity=recorder,
        inside=inside_plugins, versions=program_versions,
    )
    registry.register('plugins_view_model', plugins_vm)

    # The backing-tracks queue. What makes an instrumental is whichever enabled
    # plugin offers to, so this VM is inert — but still present — when none
    # does, and says so.
    backing_track_vm = BackingTrackViewModel(
        track_service, backing_track_service, provider_registry,
    )
    registry.register('backing_track_view_model', backing_track_vm)

    settings_vm = SettingsViewModel(settings_store)
    registry.register('settings_view_model', settings_vm)

    # Right-sidebar track-info panel. Reads full track metadata via the service
    # and falls back to the playing track when nothing is selected.
    sidebar_vm = SidebarViewModel(track_service, player_vm, event_bus)
    registry.register('sidebar_view_model', sidebar_vm)

    # The track editor's hidden tab. One track at a time; see the module docs.
    track_edit_vm = TrackEditViewModel(
        track_service, backing_track_service, cover_service, lyrics_service,
        registry=provider_registry,
    )
    registry.register('track_edit_view_model', track_edit_vm)

    # The gain slider is heard while it is dragged, so the editor has to reach
    # the transport. Signals rather than a constructor argument: the editor has
    # no business holding the player — it announces which track it has open and
    # at what level, and the player decides whether that is the one playing.
    track_edit_vm.gain_preview_requested.connect(player_vm.set_gain_preview)
    track_edit_vm.gain_preview_cleared.connect(player_vm.clear_gain_preview)

    # Artists: the whole list, the one whose page is open, and the one being edited.
    # A list is browsed and an entity is edited, and an editor holding a selection
    # would have to answer what "the name" means for forty rows at once. The page
    # has an object of its own so that it shows what is stored while something else
    # is typed beside it.
    artists_vm = ArtistsViewModel(artist_service, event_bus)
    registry.register('artists_view_model', artists_vm)

    for name in ('artist_view_model', 'artist_edit_view_model'):
        registry.register(name, ArtistEditViewModel(artist_service, provider_registry, cover_service))

    # Albums, in the same split and for the same reason: a grid that is browsed, an
    # entity that has a page, an entity that is edited, and — unlike artists — an
    # ordered track list, because an album's running order is a fact about the album
    # that no TrackQuery sort can express. The page and the editor can both work on
    # an album's files, so they share which albums are being worked on.
    albums_vm = AlbumsViewModel(album_service, event_bus)
    registry.register('albums_view_model', albums_vm)

    album_jobs = AlbumJobs()
    for name in ('album_view_model', 'album_edit_view_model'):
        registry.register(name, AlbumEditViewModel(
            album_service, provider_registry, cover_service, jobs=album_jobs))

    album_tracks_vm = AlbumTracksViewModel(album_service, event_bus, row_cache)
    registry.register('album_tracks_view_model', album_tracks_vm)

    lyrics_vm = LyricsViewModel(player_vm, lyrics_service, lyrics_settings)
    registry.register('lyrics_view_model', lyrics_vm)

    lyrics_timing_vm = LyricsTimingViewModel(player_vm, lyrics_service)
    registry.register('lyrics_timing_view_model', lyrics_timing_vm)

    # Playlist view models: the grid of all playlists, and the track list shown
    # when one playlist is opened. The grid VM is also the hub the queue/history/
    # search/import context menus use to add tracks to a playlist.
    playlists_vm = PlaylistsViewModel(playlist_service, event_bus)
    registry.register('playlists_view_model', playlists_vm)

    playlist_tracks_vm = PlaylistTracksViewModel(playlist_service, event_bus, row_cache)
    registry.register('playlist_tracks_view_model', playlist_tracks_vm)

    # The one being edited, apart from the one whose page is open.
    registry.register('playlist_edit_view_model', PlaylistEditViewModel(playlist_service))

    # Copying audio back out of the vault. Takes both services because a GUI can
    # export a whole playlist or an arbitrary selection of tracks.
    export_vm = ExportViewModel(
        playlist_service, track_service, export_settings, lyrics_service, activity=recorder,
    )
    registry.register('export_view_model', export_vm)

    # Replicating the whole vault somewhere else. Depends on no service: it
    # works off the filesystem and takes its own consistent snapshot of the
    # databases, so it neither needs nor may borrow the shared session.
    # The version is read off the application rather than imported from
    # app.main, which imports this module.
    backup_vm = BackupViewModel(
        backup_settings, QCoreApplication.applicationVersion(), activity=recorder,
    )
    registry.register('backup_view_model', backup_vm)

    # Whether ffmpeg and every program an enabled plugin needs are installed. A
    # release does not ship them, so the answer comes from the machine; the
    # host says which plugins are on and so which programs to ask about.
    dependencies_vm = DependenciesViewModel(plugin_host, program_versions)
    registry.register('dependencies_view_model', dependencies_vm)
    # A listener who installs ffmpeg and looks again gets the bars at once.
    dependencies_vm.changed.connect(registry.get_service('loudness_view_model').look_again)
    dependencies_vm.changed.connect(leveling_vm.look_again)

    # Whether there is a newer Kroma, and installing it. Beside the dependency
    # view model for the same reason it is: it depends on no service. What it
    # reads is the network and the machine — how this copy was installed decides
    # whether it can update itself at all, and no part of the library affects
    # that answer.
    registry.register('updates_view_model', UpdatesViewModel(
        update_settings, before_apply=plugin_host.shutdown,
    ))

    # Last: everything a plugin inside Kroma may ask for is there.
    inside_plugins.activate(registry)
    return registry


def persist_app_state(registry: ServiceRegistry) -> None:
    """Write the state the backend owns, and flush anything the GUI stored.

    Called on shutdown. Deliberately not something the GUI has to ask for, so
    the queue is saved however the window goes.
    """
    # Before anything else: every plugin process. Their pending calls fail
    # first, so a worker blocked on one — a fetch, an identify — wakes now and
    # its thread can finish before the objects it reports to are torn down.
    plugin_host = registry.get_service('plugin_host')
    if plugin_host is not None:
        plugin_host.shutdown()
    inside_plugins = registry.get_service('inside_plugins')
    if inside_plugins is not None:
        inside_plugins.shutdown()
    source_vm = registry.get_service('track_source_view_model')
    if source_vm is not None:
        source_vm.shutdown()

    # Then the backing-tracks queue. Its job was waiting on a plugin, and the
    # host shutdown above failed that call, so the thread is free to be joined.
    backing_vm = registry.get_service('backing_track_view_model')
    if backing_vm is not None:
        backing_vm.shutdown()

    # Likewise an export: it writes into a folder outside the vault, and a
    # thread still doing that after the window is gone would be indefensible.
    export_vm = registry.get_service('export_view_model')
    if export_vm is not None:
        export_vm.shutdown()

    # And the songs being measured, for the seek bar and for leveling, or their
    # ffmpegs outlive the app.
    for name in ('loudness_view_model', 'volume_leveling_view_model'):
        measuring_vm = registry.get_service(name)
        if measuring_vm is not None:
            measuring_vm.shutdown()

    # And a program that was asked for its version, which may never answer.
    program_versions = registry.get_service('program_versions')
    if program_versions is not None:
        program_versions.shutdown()

    # And a backup, for the same reason twice over: it writes outside the vault,
    # and it holds a lock file inside the backup that nothing else will clear.
    backup_vm = registry.get_service('backup_view_model')
    if backup_vm is not None:
        backup_vm.shutdown()

    # And an update, for a third reason again: a download in flight has a
    # partial file open outside the vault, and — on Linux — an update the user
    # confirmed is *performed here*, once everything below has been written.
    # `execv` unwinds nothing, so it has to be the last thing that happens.
    updates_vm = registry.get_service('updates_view_model')

    # And the lyric tag port, which on a first run over a large library is still
    # walking files when the window closes. It writes nothing itself — the view
    # model does, on this thread — so stopping it costs only the batch in hand.
    # And a unify run, which rewrites Opus files inside the vault. A half-written
    # tag is not something to leave behind at exit.
    for name in ('album_view_model', 'album_edit_view_model'):
        album_vm = registry.get_service(name)
        if album_vm is not None:
            album_vm.shutdown()

    lyrics_vm = registry.get_service('lyrics_view_model')
    if lyrics_vm is not None:
        lyrics_vm.shutdown()

    playlist_service = registry.get_service('playlist_service')
    if playlist_service is not None:
        playlist_service.shutdown()

    for name in ('shuffle_leaning', 'autoplay'):
        service = registry.get_service(name)
        if service is not None:
            service.shutdown()

    home_vm = registry.get_service('home_view_model')
    if home_vm is not None:
        home_vm.shutdown()

    stats_vm = registry.get_service('stats_view_model')
    if stats_vm is not None:
        stats_vm.shutdown()

    activity_vm = registry.get_service('activity_view_model')
    if activity_vm is not None:
        activity_vm.shutdown()

    tracker = registry.get_service('playback_tracker')
    if tracker is not None:
        tracker.shutdown()

    store = registry.get_service('settings_store')
    queue_manager = registry.get_service('queue_manager')
    playback = registry.get_service('playback_settings')

    if store is not None:
        if queue_manager is not None:
            save_queue(store, queue_manager, playback or PlaybackSettings(store))

        store.flush()

    # Last, and after the flush above rather than beside the other shutdowns.
    # On Linux this is where a confirmed update actually happens: it replaces
    # the running AppImage and calls `execv`, which unwinds nothing — no
    # atexit, no Qt teardown, no second chance to write a file. Anything not
    # already on disk at this line is gone. Ordinarily it does nothing at all.
    if updates_vm is not None:
        updates_vm.shutdown()
