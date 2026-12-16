"""Library search timings on synthetic libraries of 5k, 20k and 65k tracks.

Run it from the repository root::

    .venv/bin/python docs/code-analysis/scripts/bench_search.py [5000 20000 65535]

and compare with the budget table in the search plan (also in
``docs/architecture/03-components/search.md``). ``tests/test_search_performance.py``
imports `measure` and holds the 5k column to that budget with slack to spare.

The names are made to look like a real library rather than ``Song 1``: several
words, some accents and curly apostrophes, multi-artist credits, version
qualifiers — because the scan's cost is per character and per token, and a
library of short ASCII titles would flatter it.

Every timing is of a cold answer: the result memo is cleared first, so what is
measured is the work and not the cache in front of it.
"""
from __future__ import annotations

import random
import statistics
import sys
import tempfile
import time
from pathlib import Path
from typing import Callable, Dict, List

ROOT = Path(__file__).resolve().parents[3]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

WORDS = (
    "love night summer fire heart dream light dance city rain gold wild sky "
    "ocean blue lost home young electric forever shadow echo golden river "
    "midnight star storm paradise ghost neon velvet thunder silver crystal "
    "heaven bloom tokyo kyoto paris berlin sunrise sunset frequency signal "
    "pulse wave rhythm groove bass drop rise fall run away together alone"
).split()
# Rare on purpose: about one title in sixty in a real library has a letter
# outside ASCII, and the fold takes a slower path for those.
ACCENTED = "don’t can’t won’t café naïve señorita über brøwns avø ānahata".split()
ACCENT_RATE = 0.005
QUALIFIERS = ("", "", "", "", " (Remix)", " (feat. {a})", " - Radio Edit", " (Live)",
              " (Extended Mix)", " [VIP]")
GENRES = ("House", "Deep House", "Tropical House", "Techno", "Dubstep", "Drum & Bass",
          "Pop", "Indie", "Hip Hop", "Ambient", "Trance", "Electro")

# Queries a person types, of two characters or more.
QUERIES = (
    "lo", "love", "dont wake", "summer night", "kyoto", "browns", "avo", "fire hea",
    "electric dream", "golden river remix", "night", "the", "dance 4", "neon velvet",
    "artist 12", "midnight star live", "ocean blue extended", "cafe", "paradise",
    "ghost echo",
)
ONE_CHARACTER = tuple("aeiostlnrd")
TYPOS = ("midnigth", "thundr", "paradyse", "electirc", "silvr crystal")


def _word(rng: random.Random) -> str:
    return rng.choice(ACCENTED if rng.random() < ACCENT_RATE else WORDS)


def _name(rng: random.Random, low: int, high: int) -> str:
    return " ".join(_word(rng) for _ in range(rng.randint(low, high))).title()


def _unique_names(rng: random.Random, count: int, low: int, high: int) -> List[str]:
    """*count* distinct names. A repeat gets a number, as real libraries do."""
    names, seen = [], set()
    for i in range(count):
        name = _name(rng, low, high)
        if name.casefold() in seen:
            name = f"{name} {i}"
        seen.add(name.casefold())
        names.append(name)
    return names


def build_library(path: Path, tracks: int, seed: int = 1):
    """A library of *tracks* tracks at *path*, filled in bulk. Returns a session."""
    from sqlalchemy import text

    from app.database.connection import DatabaseManager

    rng = random.Random(seed)
    artists = max(50, tracks // 2)
    albums = max(40, tracks // 3)
    manager = DatabaseManager.from_path(path)
    session = manager.create_session()

    artist_names = _unique_names(rng, artists, 1, 2)
    with manager.engine.begin() as c:
        c.execute(text("INSERT INTO artists(id,name) VALUES (:i,:n)"),
                  [{"i": i + 1, "n": n} for i, n in enumerate(artist_names)])
        c.execute(text("INSERT INTO genres(id,name) VALUES (:i,:n)"),
                  [{"i": i + 1, "n": n} for i, n in enumerate(GENRES)])
        c.execute(text("INSERT INTO albums(id,name,cover_hash,is_complete) VALUES (:i,:n,'',0)"),
                  [{"i": i + 1, "n": n} for i, n in enumerate(_unique_names(rng, albums, 1, 3))])
        rows, credits, on_albums, genres = [], [], [], []
        for i in range(1, tracks + 1):
            featured = rng.choice(artist_names)
            title = _name(rng, 1, 4) + rng.choice(QUALIFIERS).format(a=featured)
            year = rng.randint(1990, 2026)
            date = year * 10000 + (rng.randint(1, 12) * 100 + rng.randint(1, 28)
                                   if rng.random() < 0.2 else 0)
            rows.append({
                "i": i, "t": title, "d": date if rng.random() > 0.01 else 0,
                "b": rng.randint(70, 180) if rng.random() < 0.05 else None,
                "c": 20200101 + i % 2000,
            })
            lead = rng.randrange(artists) + 1
            credits.append({"t": i, "a": lead, "p": 0})
            if rng.random() < 0.37:
                credits.append({"t": i, "a": (lead % artists) + 1, "p": 1})
            on_albums.append({"t": i, "a": rng.randrange(albums) + 1, "p": i % 14})
            if rng.random() < 0.3:
                genres.append({"t": i, "g": rng.randrange(len(GENRES)) + 1})
        c.execute(text(
            "INSERT INTO tracks(id,title,duration_seconds,cover_hash,gain_db,release_date,bpm,created_at) "
            "VALUES (:i,:t,200,'',0,:d,:b,:c)"), rows)
        c.execute(text("INSERT INTO track_artists(track_id,artist_id,position) VALUES (:t,:a,:p)"),
                  credits)
        c.execute(text(
            "INSERT INTO track_albums(track_id,album_id,position,album_position) VALUES (:t,:a,:p,0)"),
            on_albums)
        c.execute(text("INSERT INTO track_genres(track_id,genre_id) VALUES (:t,:g)"), genres)
    return session


def _best(f: Callable[[], object], repeat: int = 3) -> float:
    best = float("inf")
    for _ in range(repeat):
        start = time.perf_counter()
        f()
        best = min(best, time.perf_counter() - start)
    return best * 1000


def _p95(samples: List[float]) -> float:
    ordered = sorted(samples)
    return ordered[min(len(ordered) - 1, int(round(0.95 * (len(ordered) - 1))))]


def measure(tracks: int, workdir: Path) -> Dict[str, float]:
    """Milliseconds for each row of the budget table, for a library of *tracks*."""
    from app.repositories.track_repository import TrackRepository
    from app.search.library_search import LibrarySearch
    from app.search.search_query import parse_clause

    session = build_library(workdir / f"bench-{tracks}.db", tracks)
    repo = TrackRepository(session)

    def cold_build():
        LibrarySearch(repo).tracks("warm")

    search = LibrarySearch(repo)
    search.tracks("warm")

    def timed(query, clauses=(), sort=""):
        def run():
            search._memo.clear()
            return search.tracks(query, clauses, sort)
        return _best(run)

    filters = [parse_clause({"field": "bpm", "op": "gt", "value": 120}),
               parse_clause({"field": "date", "op": "gt", "value": "2024"})]

    def with_summary():
        search._memo.clear()
        search.tracks("love", filters)
        search.excluded("love", filters)

    results = {
        "index build": _best(cold_build),
        "query p95": _p95([timed(q) for q in QUERIES]),
        "query median": statistics.median(timed(q) for q in QUERIES),
        "1 character p95": _p95([timed(q) for q in ONE_CHARACTER]),
        "filter-only": timed("", filters),
        "typo fallback p95": _p95([timed(q) for q in TYPOS]),
        "text + filters + excluded": _best(with_summary),
        "explicit sort (artist)": timed("love", (), "artist"),
    }
    session.close()
    return results


#: The plan's budget, in milliseconds, per library size.
BUDGET = {
    5_000: {"index build": 50, "query p95": 8, "1 character p95": 10,
            "filter-only": 5, "typo fallback p95": 15},
    20_000: {"index build": 200, "query p95": 16, "1 character p95": 25,
             "filter-only": 10, "typo fallback p95": 30},
    65_535: {"index build": 650, "query p95": 40, "1 character p95": 80,
             "filter-only": 30, "typo fallback p95": 60},
}


def main(sizes: List[int]) -> None:
    import os

    os.environ.setdefault("KROMA_TESTING", "1")
    from app.utils.library_paths import set_library_root

    workdir = Path(tempfile.mkdtemp(prefix="kroma-bench-search-"))
    set_library_root(workdir)
    for size in sizes:
        budget = BUDGET.get(size, {})
        print(f"\n{size:,} tracks")
        for label, ms in measure(size, workdir).items():
            limit = budget.get(label)
            mark = "" if limit is None else (f"  (budget {limit} ms)" + ("" if ms <= limit else "  OVER"))
            print(f"  {label:28s} {ms:8.1f} ms{mark}")


if __name__ == "__main__":
    main([int(arg) for arg in sys.argv[1:]] or [5_000, 20_000, 65_535])
