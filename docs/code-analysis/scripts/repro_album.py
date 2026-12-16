import tempfile, pathlib, sys
sys.path.insert(0, "/home/kroma/Development/kroma-player")
from app.utils.library_paths import set_library_root
d = pathlib.Path(tempfile.mkdtemp())
set_library_root(d)
from app.database.connection import DatabaseManager
from app.repositories.track_repository import TrackRepository
from app.repositories.artist_repository import ArtistRepository
from app.repositories.genre_repository import GenreRepository
from app.repositories.album_repository import AlbumRepository
from app.services.track_service import TrackService
from app.events.event_bus import EventBus
db = DatabaseManager.from_path(d / "t.db"); s = db.create_session()
ts = TrackService(TrackRepository(s), ArtistRepository(s), GenreRepository(s), EventBus(), album_repo=AlbumRepository(s))
for name in ("Discovery", "Évolution"):
    for i in range(3):
        ts.create_track_with_relationships({"title": f"t{i}", "duration_seconds": 100, "artists": "Some Artist", "album": name})
from app.models.track import Album
for a in s.query(Album).all(): print(a.id, a.name, len(a.tracks))
