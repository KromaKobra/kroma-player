"""Show which thread the album/artist grids reset on when an import worker emits track.added."""
import os, sys, tempfile, pathlib, threading
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, "/home/kroma/Development/kroma-player")
from PySide6.QtGui import QGuiApplication
app = QGuiApplication(sys.argv)
from app.utils.library_paths import set_library_root
d = pathlib.Path(tempfile.mkdtemp()); set_library_root(d)
from app.database.connection import DatabaseManager
from app.events.event_bus import EventBus
from app.repositories.album_repository import AlbumRepository
from app.repositories.artist_repository import ArtistRepository
from app.services.album_service import AlbumService
from app.services.artist_service import ArtistService
from app.viewmodels.albums_view_model import AlbumsViewModel
from app.viewmodels.artists_view_model import ArtistsViewModel
s = DatabaseManager.from_path(d / "t.db").create_session()
bus = EventBus()
seen = []
for cls in (AlbumsViewModel, ArtistsViewModel):
    original = cls.beginResetModel
    def spy(self, _orig=original, _name=cls.__name__):
        seen.append((_name, threading.current_thread().name))
        return _orig(self)
    cls.beginResetModel = spy
albums = AlbumsViewModel(AlbumService(AlbumRepository(s), bus), bus)
artists = ArtistsViewModel(ArtistService(ArtistRepository(s), bus), bus)
worker = threading.Thread(target=lambda: bus.emit("track.added", object()), name="import-worker")
worker.start(); worker.join()
for name, thread in seen: print(f"{name}.beginResetModel ran on thread: {thread}")
