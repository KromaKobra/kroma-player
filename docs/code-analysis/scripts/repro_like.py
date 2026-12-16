import tempfile, pathlib, sys
sys.path.insert(0, "/home/kroma/Development/kroma-player")
from app.utils.library_paths import set_library_root
d = pathlib.Path(tempfile.mkdtemp()); set_library_root(d)
from sqlalchemy import text
from app.database.connection import DatabaseManager
from app.repositories.track_repository import TrackRepository
db = DatabaseManager.from_path(d / "t.db"); s = db.create_session()
with db.engine.begin() as c:
    for i, t in enumerate(["100% Pure", "1000 Days", "a_b", "axb"], 1):
        c.execute(text("INSERT INTO tracks(id,title,duration_seconds,gain_db) VALUES (:i,:t,1,0)"), {"i": i, "t": t})
r = TrackRepository(s)
title = {1: "100% Pure", 2: "1000 Days", 3: "a_b", 4: "axb"}
for q in ("100%", "a_b"):
    print(repr(q), "->", [title[i] for i in r.quick_search_ids(q)])
