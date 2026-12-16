import tempfile, pathlib, sys, shutil
sys.path.insert(0, "/home/kroma/Development/kroma-player")
from app.utils.library_paths import set_library_root
d = pathlib.Path(tempfile.mkdtemp()); set_library_root(d)
from sqlalchemy import text
from app.database.connection import DatabaseManager
from app.repositories.track_repository import TrackRepository
from app.repositories.artist_repository import ArtistRepository
from app.repositories.genre_repository import GenreRepository
from app.repositories.album_repository import AlbumRepository
from app.services.track_service import TrackService
from app.events.event_bus import EventBus
from app.importer import stash
db = DatabaseManager.from_path(d / ".data" / "tracks.db"); s = db.create_session()
with db.engine.begin() as c:   # simulate a library whose ids reached the ceiling
    c.execute(text("INSERT INTO tracks(id,title,duration_seconds,gain_db) VALUES (65535,'last',1,0)"))
ts = TrackService(TrackRepository(s), ArtistRepository(s), GenreRepository(s), EventBus(), album_repo=AlbumRepository(s))
opus = d / "x.opus"; opus.write_bytes(b"not really opus")
stash.tag_opus_file = lambda *a, **k: None    # tagging irrelevant to the failure
try:
    stash.finalize_and_stash(opus, {"title": "new song", "duration_seconds": 100, "artists": "A"}, None, ts)
except Exception as e:
    print("stash raised:", type(e).__name__, e)
print("rows now:", s.execute(text("select id, title from tracks order by id")).all())
print("file for 65536 exists:", any(d.rglob("10000.opus")))
