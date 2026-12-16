import tempfile, pathlib, sys, time, random
sys.path.insert(0, "/home/kroma/Development/kroma-player")
from app.utils.library_paths import set_library_root
d = pathlib.Path(tempfile.mkdtemp()); set_library_root(d)
from sqlalchemy import text
from app.database.connection import DatabaseManager
db = DatabaseManager.from_path(d / "t.db"); s = db.create_session()
N, A, AL = 20000, 3000, 2000
random.seed(1)
with db.engine.begin() as c:
    c.execute(text("INSERT INTO artists(id,name) VALUES (:i,:n)"), [{"i":i,"n":f"Artist {i}"} for i in range(1,A+1)])
    c.execute(text("INSERT INTO albums(id,name,cover_hash,is_complete) VALUES (:i,:n,:h,0)"), [{"i":i,"n":f"Album {i}","h":f"{i:032x}"} for i in range(1,AL+1)])
    c.execute(text("INSERT INTO tracks(id,title,duration_seconds,cover_hash,gain_db,release_date) VALUES (:i,:t,200,:h,0,20200101)"), [{"i":i,"t":f"Song {i}","h":f"{(i%AL)+1:032x}"} for i in range(1,N+1)])
    c.execute(text("INSERT INTO track_artists(track_id,artist_id,position) VALUES (:t,:a,0)"), [{"t":i,"a":(i%A)+1} for i in range(1,N+1)])
    c.execute(text("INSERT INTO track_albums(track_id,album_id,position,album_position) VALUES (:t,:a,:p,0)"), [{"t":i,"a":(i%AL)+1,"p":i} for i in range(1,N+1)])
    c.execute(text("INSERT INTO playlists(id,name,created_at,updated_at) VALUES (1,'p',20200101,1)"))
    c.execute(text("INSERT INTO playlist_tracks(playlist_id,track_id,position) VALUES (1,:t,:t)"), [{"t":i} for i in range(1,N+1)])
from app.repositories.album_repository import AlbumRepository
from app.repositories.artist_repository import ArtistRepository
from app.repositories.track_repository import TrackRepository
from app.repositories.collection_summaries import album_metadata, artist_durations
from app.services.album_service import AlbumService
from app.events.event_bus import EventBus
ar, alr, tr = ArtistRepository(s), AlbumRepository(s), TrackRepository(s)
asvc = AlbumService(alr, EventBus())
def t(label, f, n=3):
    best = 1e9
    for _ in range(n):
        t0=time.perf_counter(); f(); best=min(best,time.perf_counter()-t0)
    print(f"{label:55s} {best*1000:8.1f} ms")
t("AlbumsVM._reload (list_all + album_metadata)", lambda: album_metadata(s, asvc.list_all()))
t("ArtistsVM._reload (list_all + artist_durations)", lambda: artist_durations(s, ar.list_all()))
t("TrackQuery.query_ids (no sort)", lambda: tr.query_ids([], "", True))
t("TrackQuery.query_ids (sort artist)", lambda: tr.query_ids([], "artist", True))
ids = tr.query_ids([], "", True)
t("totalDuration: fetch_durations(all ids)", lambda: tr.fetch_durations(ids))
from app.repositories.playlist_repository import PlaylistRepository
pr = PlaylistRepository(s)
t("touch_for_track_removal (no idx on track_id)", lambda: pr.touch_for_track_removal(N-5), 5)
from app.services.track_service import TrackService
from app.repositories.genre_repository import GenreRepository
ts = TrackService(tr, ar, GenreRepository(s), EventBus(), album_repo=alr)
t("_referenced_cover_hashes (per delete)", lambda: ts._referenced_cover_hashes(), 5)
# Search has its own, fuller benchmark: bench_search.py beside this one.
from app.search.library_search import LibrarySearch
ls = LibrarySearch(tr)
t("LibrarySearch first search (index build)", lambda: LibrarySearch(tr).tracks("so"), 1)
def search(q):
    ls._memo.clear()
    return ls.tracks(q)
t("LibrarySearch.tracks 'so'", lambda: search("so"))
t("LibrarySearch.tracks 'song 1'", lambda: search("song 1"))
from app.viewmodels.sidebar_view_model import _file_size_bytes
def multi(n):
    s.expunge_all()
    total = 0
    for tid in range(1, n + 1):
        trk = ts.get_track_by_id(tid); total += (trk.duration_seconds or 0) + _file_size_bytes(trk)
t("sidebar _build_multi, 20k selected (select-all)", lambda: multi(20000), 1)
from app.services.playlist_service import PlaylistService
from app.artwork.cover_store import CoverStore
psvc = PlaylistService(pr, EventBus(), CoverStore(d / "covers.db"))
pid = pr.create_playlist("bulk").id
t("PlaylistService.add_tracks(2000 ids) [repo+commits only, no UI]", lambda: psvc.add_tracks(pid, list(range(1, 2001))), 1)
t("PlaylistsVM-style get_summaries (x1; queued once per added track)", lambda: psvc.get_summaries(), 3)
