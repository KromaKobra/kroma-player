"""Structured filters: what each one selects, and what it says it left out.

Every expected set here is worked out independently of the code under test —
by hand for the date table, by plain SQL over the raw columns elsewhere — so a
compiler and an oracle that share a mistake cannot agree with each other.
"""
from __future__ import annotations

import pytest
from sqlalchemy import text

from app.database.connection import DatabaseManager
from app.events.event_bus import EventBus
from app.library.row_cache import TrackRowCache
from app.models.track import Genre, Track
from app.repositories.artist_repository import ArtistRepository
from app.repositories.track_repository import TrackRepository
from app.search.library_search import LibrarySearch
from app.services.artist_service import ArtistService
from app.search.search_query import (
    Clause,
    ClauseError,
    find_conflicts,
    parse_clause,
)
from app.viewmodels.search_view_model import SearchViewModel


def clause(field, op, value=None):
    return parse_clause({"field": field, "op": op, "value": value})


def sql_ids(session, where: str) -> set:
    return {row[0] for row in session.execute(text(f"SELECT id FROM tracks WHERE {where}"))}


# ----------------------------------------------------------------------
# A library with gaps in it
# ----------------------------------------------------------------------

BPMS = [None, 0, 90, 121, 140, 120]
DATES = [0, None, 20240000, 20240615, 20250000, 20251201, 20260000, 20231231]


@pytest.fixture
def gappy(db):
    """The seeded library, with tempo and release date as patchy as a real one."""
    bpm = " ".join(f"WHEN {i} THEN {'NULL' if v is None else v}" for i, v in enumerate(BPMS))
    date = " ".join(f"WHEN {i} THEN {'NULL' if v is None else v}" for i, v in enumerate(DATES))
    db.session.execute(text(
        f"UPDATE tracks SET bpm = CASE (id - 1) % {len(BPMS)} {bpm} END, "
        f"release_date = CASE (id - 1) % {len(DATES)} {date} END"
    ))
    db.session.commit()
    return db


@pytest.fixture
def search(gappy):
    return LibrarySearch(TrackRepository(gappy.session))


# ----------------------------------------------------------------------
# The acceptance case
# ----------------------------------------------------------------------


def test_bpm_above_120_released_after_2024(gappy, search):
    """Exactly ``bpm > 120 AND release_date >= 20250000`` — the plan's §4 case."""
    clauses = [clause("bpm", "gt", "120"), clause("date", "gt", "2024")]
    expected = sql_ids(gappy.session, "bpm > 120 AND release_date >= 20250000")

    found = search.tracks("", clauses).ids
    assert expected and set(found) == expected
    assert len(found) == len(set(found)), "no row twice"

    unknown_bpm = sql_ids(gappy.session, "bpm IS NULL OR bpm = 0")
    assert not set(found) & unknown_bpm


def test_the_date_added_is_never_consulted_for_a_release_filter(gappy, search):
    clauses = [clause("bpm", "gt", 120), clause("date", "gt", 2024)]
    before = set(search.tracks("", clauses).ids)

    gappy.session.execute(text("UPDATE tracks SET created_at = 20300101"))
    gappy.session.commit()
    search.invalidate()

    assert set(search.tracks("", clauses).ids) == before


def test_with_nothing_typed_the_order_is_newest_added_first(gappy, search):
    gappy.session.execute(text("UPDATE tracks SET created_at = 20200101 + id"))
    gappy.session.commit()
    found = search.tracks("", [clause("bpm", "gt", 120)]).ids
    assert found == sorted(found, reverse=True)


# ----------------------------------------------------------------------
# Dates are spans
# ----------------------------------------------------------------------

# Y is known only to the year, M to the month, D to the day.
STORED = {"Y": 20240000, "M": 20240600, "D": 20240615}

# Worked by hand from the rule: a stored date matches only when every day it
# could mean is a day the filter accepts.
DATE_TABLE = [
    ("gt", "2024", ""), ("gt", "2024-06", ""), ("gt", "2024-06-15", ""),
    ("gt", "2023", "YMD"), ("gt", "2024-05", "MD"), ("gt", "2024-06-14", "D"),
    ("gte", "2024", "YMD"), ("gte", "2024-06", "MD"), ("gte", "2024-06-15", "D"),
    ("lt", "2024", ""), ("lt", "2024-06", ""), ("lt", "2024-06-15", ""),
    ("lt", "2025", "YMD"), ("lt", "2024-07", "MD"), ("lt", "2024-06-16", "D"),
    ("lte", "2024", "YMD"), ("lte", "2024-06", "MD"), ("lte", "2024-06-15", "D"),
    ("eq", "2024", "YMD"), ("eq", "2024-06", "MD"), ("eq", "2024-06-15", "D"),
    ("eq", "2023", ""), ("eq", "2024-07", ""),
]


@pytest.fixture
def dated(tmp_path):
    manager = DatabaseManager.from_path(tmp_path / "tracks.db")
    session = manager.create_session()
    ids = {}
    for name, stored in [*STORED.items(), ("unknown", 0), ("null", None)]:
        track = Track(title=name, duration_seconds=100, release_date=stored)
        session.add(track)
        session.flush()
        ids[name] = track.id
    session.commit()
    yield TrackRepository(session), ids
    session.close()


@pytest.mark.parametrize("op, value, expected", DATE_TABLE)
def test_the_date_truth_table(dated, op, value, expected):
    repo, ids = dated
    found = set(repo.query_ids([clause("date", op, value)]))
    assert found == {ids[name] for name in expected}


@pytest.mark.parametrize("value", ["2024", 2024, 2024.0, "2024-06", "2024/06/15", 20240615, "20240000"])
def test_a_date_can_be_written_several_ways(value):
    assert clause("date", "eq", value).value.lo // 10000 == 2024


@pytest.mark.parametrize("value", ["", "June", "2024-13", "2024-06-32", "24", True])
def test_a_date_that_is_not_one_is_refused_with_a_reason(value):
    with pytest.raises(ClauseError, match="2024"):
        clause("date", "eq", value)


def test_between_is_from_the_start_of_one_to_the_end_of_the_other(dated):
    repo, ids = dated
    found = set(repo.query_ids([clause("date", "between", ["2024-06", "2024-06"])]))
    assert found == {ids["M"], ids["D"]}


def test_a_reversed_range_is_refused():
    with pytest.raises(ClauseError, match="after its end"):
        clause("bpm", "between", [130, 120])


def test_a_day_filter_reports_the_dates_too_coarse_to_place(dated):
    repo, ids = dated
    lib = LibrarySearch(repo)
    clauses = [clause("date", "gt", "2024-06-14")]

    assert lib.tracks("", clauses).ids == [ids["D"]]
    assert lib.excluded("", clauses) == [{"index": 0, "unknown": 2, "imprecise": 2}]


# ----------------------------------------------------------------------
# Unknown values: reported, never guessed
# ----------------------------------------------------------------------


def test_unknown_accounting_equals_an_independent_count(gappy, search):
    clauses = [clause("bpm", "gt", 120), clause("date", "gt", 2024)]
    excluded = {row["index"]: row for row in search.excluded("", clauses)}

    no_bpm = sql_ids(gappy.session, "(bpm IS NULL OR bpm = 0) AND release_date >= 20250000")
    no_date = sql_ids(gappy.session, "(release_date IS NULL OR release_date = 0) AND bpm > 120")
    assert excluded[0]["unknown"] == len(no_bpm)
    assert excluded[1]["unknown"] == len(no_date)
    # A year-granular filter places every year-only date exactly.
    assert excluded[0]["imprecise"] == excluded[1]["imprecise"] == 0


def test_unknown_accounting_respects_the_text(gappy, search):
    clauses = [clause("bpm", "gt", 120)]
    matched = set(search.tracks("track 000").ids)
    excluded = search.excluded("track 000", clauses)

    no_bpm = sql_ids(gappy.session, "bpm IS NULL OR bpm = 0")
    assert excluded == [{"index": 0, "unknown": len(matched & no_bpm), "imprecise": 0}]


def test_an_exclusion_is_satisfied_by_absence(gappy, search):
    session = gappy.session
    bare = session.get(Track, 1)
    bare.genres = []
    bare.musical_key = None
    session.commit()

    assert 1 in search.allowed_ids([clause("genres", "noneOf", ["Genre 0"])])
    assert 1 in search.allowed_ids([clause("key", "noneOf", ["Am"])])
    assert 1 in search.allowed_ids([clause("playlistId", "noneOf", [1])])
    # ...and a comparison is never satisfied by it.
    assert 1 not in search.allowed_ids([clause("genres", "anyOf", ["Genre 0"])])
    assert 1 not in search.allowed_ids([clause("key", "anyOf", ["Am"])])
    # An exclusion leaves nobody out for want of a value, so reports nobody.
    assert search.excluded("", [clause("key", "noneOf", ["Am"])]) == []


def test_known_and_unknown_partition_the_library(gappy, search):
    known = search.allowed_ids([clause("bpm", "known")])
    unknown = search.allowed_ids([clause("bpm", "unknown")])
    assert not known & unknown
    assert len(known | unknown) == gappy.session.query(Track).count()
    assert unknown == sql_ids(gappy.session, "bpm IS NULL OR bpm = 0")


def test_the_genre_picker_offers_what_is_there(gappy):
    session = gappy.session
    session.add(Genre(name="Empty"))
    session.commit()
    values = dict(TrackRepository(session).value_counts("genres"))
    assert "Empty" not in values
    assert sum(values.values()) == session.query(Track).count()


# ----------------------------------------------------------------------
# Contradictions, and what to do about an empty answer
# ----------------------------------------------------------------------


@pytest.mark.parametrize("raws, conflicts", [
    ([("bpm", "gt", 150), ("bpm", "lt", 100)], [(0, 1)]),
    ([("bpm", "gt", 100), ("bpm", "lt", 150)], []),
    ([("bpm", "eq", 120), ("bpm", "between", [121, 130])], [(0, 1)]),
    ([("date", "gt", "2024"), ("date", "lt", "2024")], [(0, 1)]),
    ([("date", "eq", "2024"), ("date", "gt", "2024")], [(0, 1)]),
    ([("date", "eq", "2024"), ("date", "eq", "2024-06")], []),
    ([("duration", "gt", "5:00"), ("duration", "lt", "4:00")], [(0, 1)]),
    ([("key", "anyOf", ["Am"]), ("key", "noneOf", ["Am"])], [(0, 1)]),
    ([("key", "anyOf", ["Am"]), ("key", "anyOf", ["C"])], [(0, 1)]),
    ([("key", "anyOf", ["Am", "C"]), ("key", "noneOf", ["Am"])], []),
    # A track can credit two artists: "by A" and "by B" narrows, it does not conflict.
    ([("artistId", "anyOf", [1]), ("artistId", "anyOf", [2])], []),
    ([("artistId", "anyOf", [1]), ("artistId", "noneOf", [1])], [(0, 1)]),
    ([("bpm", "known"), ("bpm", "unknown")], [(0, 1)]),
    ([("bpm", "unknown"), ("bpm", "gt", 120)], [(0, 1)]),
    ([("playlistId", "unknown"), ("playlistId", "noneOf", [3])], []),
    ([("hasLyrics", "eq", True), ("hasLyrics", "eq", False)], [(0, 1)]),
    ([("bpm", "gt", 150), ("date", "lt", "2000"), ("bpm", "lt", 100)], [(0, 2)]),
])
def test_find_conflicts(raws, conflicts):
    assert find_conflicts([clause(*raw) for raw in raws]) == conflicts


def test_broaden_counts_say_what_removing_each_filter_would_find(gappy, search):
    clauses = [clause("bpm", "gt", 130), clause("date", "lt", 2024), clause("key", "anyOf", ["Am"])]
    assert search.tracks("", clauses).ids == []

    broaden = {row["index"]: row["count"] for row in search.broaden("", clauses)}
    # Every track is in Am, so dropping the key clause finds nothing and is
    # not offered.
    assert broaden == {
        0: len(sql_ids(gappy.session, "release_date > 0 AND release_date < 20240000")),
        1: len(sql_ids(gappy.session, "bpm > 130")),
    }


# ----------------------------------------------------------------------
# What the view model hands a filter editor
# ----------------------------------------------------------------------


@pytest.fixture
def vm(gappy):
    repo = TrackRepository(gappy.session)
    bus = EventBus()
    return SearchViewModel(
        repo, bus, TrackRowCache(repo),
        artist_service=ArtistService(ArtistRepository(gappy.session), bus),
    )


def test_preview_counts_what_one_filter_would_select(gappy, vm):
    preview = vm.previewFilter({"field": "bpm", "op": "gt", "value": "120"})
    assert preview == {
        "valid": True, "reason": "",
        "count": len(sql_ids(gappy.session, "bpm > 120")),
        "unknown": len(sql_ids(gappy.session, "bpm IS NULL OR bpm = 0")),
        "total": gappy.session.query(Track).count(),
    }


def test_preview_says_why_a_filter_is_not_one(vm):
    preview = vm.previewFilter({"field": "bpm", "op": "gt", "value": "fast"})
    assert preview["valid"] is False
    assert "whole number" in preview["reason"]


def test_add_filter_returns_the_reason_or_nothing(vm):
    assert vm.addFilter({"field": "bpm", "op": "gt", "value": 2000}) != ""
    assert vm.filters == []
    assert vm.addFilter({"field": "bpm", "op": "gt", "value": "120"}) == ""
    assert vm.filters == [{"field": "bpm", "op": "gt", "value": 120}]


def test_the_summary_reports_unknowns_and_conflicts(gappy, vm):
    vm.filters = [
        {"field": "bpm", "op": "gt", "value": 150},
        {"field": "bpm", "op": "lt", "value": 100},
    ]
    summary = vm.summary
    assert vm.state == "empty"
    assert summary["conflicts"] == [[0, 1]]
    # A track with no tempo fails "below 100" too, so neither clause can be
    # said to have left it out.
    assert summary["excluded"] == []


def test_the_filters_setter_takes_back_what_the_getter_gave(vm):
    vm.filters = [{"field": "artistId", "op": "anyOf", "value": [1, 2]}]
    described = vm.filters
    assert described[0]["names"] == ["Artist 000", "Artist 001"]
    vm.filters = described
    assert vm.filters == described


def test_absorbing_shortcuts_makes_filters_and_returns_the_rest(vm):
    assert vm.absorbShortcuts("deep bpm>120 year>2024 ", False) == "deep "
    assert [(f["field"], f["op"]) for f in vm.filters] == [("bpm", "gt"), ("date", "gt")]
    # Typed again, nothing is added twice.
    vm.absorbShortcuts("bpm>120 ", False)
    assert len(vm.filters) == 2
