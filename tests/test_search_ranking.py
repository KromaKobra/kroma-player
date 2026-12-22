"""Relevance: one golden table of query → order, and the rules around it.

Each row of the table names the tier or tie-break it is there for, so a change
that reorders one says which rule it broke. The library is small and built by
hand; every expected order can be checked against the tier list atop
`app/search/ranking.py` with a pencil.
"""
from __future__ import annotations

import random

import pytest
from sqlalchemy import text

from app.repositories.track_repository import TrackRepository
from app.search.index import SearchIndex
from app.search.library_search import LibrarySearch
from app.search.normalize import fold
from app.search.search_query import parse_clause


def _row(id, title, artists, *, albums=(), position=0, genres=(), date=0):
    return {
        "id": id, "title": title, "artists": list(artists), "albums": list(albums),
        "album_position": position, "genres": list(genres), "release_date": date,
    }


ROWS = [
    _row(1, "Kyoto", ["Skrillex"], albums=["Bangarang EP"], position=1, date=20120000),
    _row(2, "Kyoto Nights", ["Other"]),
    _row(3, "Bangarang", ["Skrillex", "Sirah"], albums=["Bangarang EP"], position=0,
         date=20111223),
    _row(4, "Work It Out (Pink Panda Remix) (feat. Emelie Cyréus)", ["Moguai"], date=20200000),
    _row(5, "Work It Out (feat. Emelie Cyréus)", ["Moguai"], date=20190000),
    _row(6, "Don’t Wake Me Up", ["Chris Brown"], date=20120000),
    _row(7, "Wake Me Up", ["Avicii"], date=20130000),
    _row(8, "Summit", ["Sirah", "Skrillex"], date=20110000),
    _row(9, "Ghosts n Stuff", ["deadmau5"], genres=["Electro House"], date=20080000),
    _row(10, "Strobe", ["deadmau5"], genres=["Progressive House"], date=20100000),
    _row(11, "Sunrise", ["Someone"], genres=["Tropical House"]),
    _row(12, "Take U There", ["Skrillex & Diplo"], date=20150000),
    _row(13, "Echo", ["A"], date=20200000),
    _row(14, "Echo", ["B"]),
    _row(15, "Echo", ["C"], date=20210000),
    _row(16, "Same", ["D"]),
    _row(17, "Same", ["D"]),
]

GOLDEN = [
    # Tier 1 (the title) before tier 2 (the title starts with it).
    ("kyoto", [1, 2]),
    # Tier 1: the artist and the title with nothing left over, either way round.
    ("skrillex kyoto", [1]),
    ("kyoto skrillex", [1]),
    # Tier 1 tie: the original, with fewer qualifiers, before the remix.
    ("work it out", [5, 4]),
    # Tier 1 (exactly the title) before tier 3 (every word in the title).
    ("wake me up", [7, 6]),
    # Tier 3, word order free.
    ("wake dont", [6]),
    # Tier 3 tie: equal whole words, so the shorter core title first.
    ("wa me", [7, 6]),
    # Tier 4 (title and artist) before tier 6 (an album was needed).
    ("skrillex banga", [3, 1]),
    # Tier 5: the artist named exactly, then lead credit before a feature,
    # then the longer name; inside the first, newest release first.
    ("skrillex", [1, 3, 8, 12]),
    # Tier 6: the album's own running order.
    ("bangarang ep", [3, 1]),
    # Tier 7: only inside a word; shorter title first.
    ("mau", [10, 9]),
    # Tier 8: a genre was needed.
    ("tropical", [11]),
    ("house", [10, 11, 9]),
    # Tier 1 tie down to the date: newest first, unknown last.
    ("echo", [15, 13, 14]),
    # Everything equal: title, then id.
    ("same", [16, 17]),
    # Tier 5: the lead credit before the feature, even though the feature is
    # the newer release — credit outranks date.
    ("sirah", [8, 3]),
]


@pytest.fixture(scope="module")
def index():
    built = SearchIndex()
    built.load_tracks(ROWS)
    return built


@pytest.mark.parametrize("query, expected", GOLDEN, ids=[q for q, _ in GOLDEN])
def test_the_golden_order(index, query, expected):
    assert index.search_tracks(fold(query)) == expected


def test_the_order_does_not_depend_on_load_order(index):
    for seed in range(5):
        shuffled = list(ROWS)
        random.Random(seed).shuffle(shuffled)
        other = SearchIndex()
        other.load_tracks(shuffled)
        for query, _expected in GOLDEN:
            assert other.search_tracks(fold(query)) == index.search_tracks(fold(query))


def test_an_exact_title_is_first_whatever_else_matches():
    """A track called *Skrillex* by somebody else outranks Skrillex's catalogue."""
    rows = ROWS + [_row(99, "Skrillex", ["Nero"], albums=["Skrillex Mix"])]
    built = SearchIndex()
    built.load_tracks(rows)
    assert built.search_tracks("skrillex")[0] == 99


class _Corpus:
    """Just enough of a repository for a search with no filters."""

    def search_corpus(self, ids=None):
        return [dict(r) for r in ROWS if ids is None or r["id"] in ids]


def test_a_misspelling_is_answered_apart_and_said_so():
    lib = LibrarySearch(_Corpus())
    found = lib.tracks("skrilex")
    assert found.corrected == "skrillex"
    assert found.approximate_from == 0
    assert found.ids == [1, 3, 8, 12]


def test_approximate_rows_follow_the_real_ones():
    lib = LibrarySearch(_Corpus())
    # "kyoto nigths": nothing as typed; corrected, Kyoto Nights.
    found = lib.tracks("kyoto nigths")
    assert found.ids == [2]
    assert found.approximate_from == 0
    # A query with enough real answers is never second-guessed.
    assert lib.tracks("skrillex").approximate_from == -1


# ----------------------------------------------------------------------
# Over a real library: filters never relax, sorts are the same set
# ----------------------------------------------------------------------

POOL = [
    {"field": "bpm", "op": "gt", "value": 120},
    {"field": "bpm", "op": "lte", "value": 100},
    {"field": "bpm", "op": "unknown"},
    {"field": "date", "op": "gt", "value": "2024"},
    {"field": "date", "op": "lt", "value": "2025-06"},
    {"field": "duration", "op": "between", "value": ["2:00", "5:00"]},
    {"field": "artistId", "op": "anyOf", "value": [1, 2, 3]},
    {"field": "albumId", "op": "noneOf", "value": [1]},
    {"field": "genres", "op": "anyOf", "value": ["Genre 1", "Genre 2"]},
    {"field": "title", "op": "contains", "value": "0"},
    {"field": "artist", "op": "notContains", "value": "01"},
    {"field": "hasArtwork", "op": "eq", "value": True},
]


@pytest.fixture
def library(db):
    db.session.execute(text(
        "UPDATE tracks SET bpm = CASE id % 4 WHEN 0 THEN NULL ELSE 60 + id % 120 END, "
        "release_date = CASE id % 5 WHEN 0 THEN 0 ELSE 20220000 + (id % 5) * 10000 END"
    ))
    db.session.commit()
    repo = TrackRepository(db.session)
    return repo, LibrarySearch(repo)


def test_filters_never_relax(library):
    repo, lib = library
    rng = random.Random(1234)
    for _ in range(40):
        raws = rng.sample(POOL, rng.randint(1, 3))
        clauses = [parse_clause(raw) for raw in raws]
        query = rng.choice(["track", "track 00", "artist 01", "album 3", "genre"])
        # The SQL path answers every clause, text ones included; on ASCII
        # data it is an independent oracle for what the index path must keep.
        allowed = set(repo.query_ids(clauses))
        ranked = lib.tracks(query, clauses).ids
        assert set(ranked) <= allowed, (query, raws)
        assert len(ranked) == len(set(ranked))


@pytest.mark.parametrize("field", ["bpm", "date", "title", "artist", "duration"])
@pytest.mark.parametrize("ascending", [True, False])
def test_an_explicit_sort_is_the_same_set_in_another_order(library, field, ascending):
    _repo, lib = library
    relevance = lib.tracks("track 01").ids
    ordered = lib.tracks("track 01", (), field, ascending).ids
    assert relevance and set(ordered) == set(relevance)


@pytest.mark.parametrize("ascending", [True, False])
def test_unknown_values_sort_last_both_ways(library, db, ascending):
    _repo, lib = library
    ordered = lib.tracks("track", (), "bpm", ascending).ids
    bpm = dict(db.session.execute(text("SELECT id, bpm FROM tracks")).all())
    values = [bpm[i] for i in ordered]
    known = [v for v in values if v]
    assert values[:len(known)] == known, "every known tempo before any unknown one"
    assert known == sorted(known, reverse=not ascending)


def test_an_explicit_sort_drops_approximate_matches(library):
    _repo, lib = library
    guessed = lib.tracks("trakc 00001")
    assert guessed.ids and guessed.approximate_from == 0
    assert lib.tracks("trakc 00001", (), "title", True).ids == []


def test_play_bucket_breaks_ties_below_every_text_signal(index):
    index.play_buckets = {14: -3, 2: -3, 4: -3}
    assert index.search_tracks('echo') == [14, 15, 13]
    assert index.search_tracks('kyoto') == [1, 2]
    assert index.search_tracks('work it out') == [5, 4]


def test_bucket_update_invalidates_memo_without_changing_library_generation():
    lib = LibrarySearch(_Corpus())
    first = lib.tracks('echo')
    generation = lib.index.generation
    mapping = {14: -3}
    lib.set_play_buckets(mapping)
    mapping.clear()  # the search owns its snapshot
    assert lib.index.generation == generation
    assert lib.history_generation == 1
    assert lib.tracks('echo').ids == [14, 15, 13]
    assert lib.tracks('echo') is not first
    lib.set_play_buckets({})
    assert lib.tracks('echo').ids == first.ids


def test_buckets_leave_empty_queries_and_explicit_sorts_unchanged(library):
    _repo, lib = library
    clause = parse_clause({'field': 'duration', 'op': 'gt', 'value': 0})
    empty = lib.tracks('', [clause]).ids
    ordered = lib.tracks('track', (), 'title', True).ids
    lib.set_play_buckets({i: -(i % 4) for i in {*empty, *ordered}})
    assert lib.tracks('', [clause]).ids == empty
    assert lib.tracks('track', (), 'title', True).ids == ordered
