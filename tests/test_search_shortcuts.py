"""Typed shortcuts: every row of the table atop `app/search/shortcuts.py`.

A shortcut is only another way of entering a filter, so each case here is
"this text leaves the box and becomes this clause" — or, as often, "this text
is a song's name and stays exactly as typed".
"""
from __future__ import annotations

import pytest

from app.search.search_query import Clause, DateSpan, Relative
from app.search.shortcuts import parse

YEAR_2024 = DateSpan(20240101, 20241231, "2024")


def _span(text):
    from app.search.search_query import parse_date

    return parse_date(text)


@pytest.mark.parametrize("typed, clause", [
    ("bpm>120", Clause("bpm", "gt", 120)),
    ("bpm>=120", Clause("bpm", "gte", 120)),
    ("bpm<90", Clause("bpm", "lt", 90)),
    ("bpm<=90", Clause("bpm", "lte", 90)),
    ("bpm:120", Clause("bpm", "eq", 120)),
    ("tempo=128", Clause("bpm", "eq", 128)),
    ("bpm:120-130", Clause("bpm", "between", (120, 130))),
    ("year>2024", Clause("date", "gt", YEAR_2024)),
    ("year:2025", Clause("date", "eq", _span("2025"))),
    ("year:2020..2024", Clause("date", "between", (_span("2020"), YEAR_2024))),
    ("released<2020", Clause("date", "lt", _span("2020"))),
    ("year:2024-06", Clause("date", "eq", _span("2024-06"))),
    ("added:30d", Clause("stashedDate", "last", Relative(30, "days"))),
    ("added:2w", Clause("stashedDate", "last", Relative(2, "weeks"))),
    ("added>2026-01-01", Clause("stashedDate", "gt", _span("2026-01-01"))),
    ("longer:5:00", Clause("duration", "gt", 300)),
    ("shorter:2:30", Clause("duration", "lt", 150)),
    ("duration:3:00-4:00", Clause("duration", "between", (180, 240))),
    ('artist:"daft punk"', Clause("artist", "contains", "daft punk")),
    ("album:discovery", Clause("album", "contains", "discovery")),
    ("title:intro", Clause("title", "contains", "intro")),
    ("genre:house", Clause("genres", "contains", "house")),
    ("key:Am", Clause("key", "anyOf", ("Am",))),
    ("key:Am,C", Clause("key", "anyOf", ("Am", "C"))),
    ("isrc:GBAYE0601498", Clause("isrc", "eq", "GBAYE0601498")),
    ("has:lyrics", Clause("hasLyrics", "eq", True)),
    ("no:lyrics", Clause("hasLyrics", "eq", False)),
    ("no:artwork", Clause("hasArtwork", "eq", False)),
    ("has:cover", Clause("hasArtwork", "eq", True)),
    ("no:bpm", Clause("bpm", "unknown")),
    ("has:key", Clause("key", "known")),
    ("has:playlist", Clause("playlistId", "known")),
    ("no:album", Clause("album", "unknown")),
    # The field word is not case-sensitive.
    ("BPM>120", Clause("bpm", "gt", 120)),
])
def test_each_shortcut_becomes_its_clause(typed, clause):
    remaining, clauses = parse(typed)
    assert clauses == [clause]
    assert remaining == ""


@pytest.mark.parametrize("typed", [
    "Re: Stacks",        # a title with a colon
    "4:44",              # a title that looks like a length
    '"bpm>120"',         # quoted: the text itself
    "bpm>fast",          # a known field with a value it cannot take
    "bpm>1200",          # out of range
    "colour:blue",       # not a field
    "has:feelings",      # not something a track has
    "year:twenty",
    "http://example.com",
])
def test_text_that_is_not_a_shortcut_stays_text(typed):
    assert parse(typed) == (typed, [])


def test_shortcuts_leave_the_rest_of_the_text():
    remaining, clauses = parse("house bpm>120 year>2024 deep")
    assert remaining == "house deep"
    assert clauses == [Clause("bpm", "gt", 120), Clause("date", "gt", YEAR_2024)]


def test_the_word_being_typed_is_left_alone_until_it_is_finished():
    """``bpm>1`` is on its way to ``bpm>120`` and must not become a filter."""
    assert parse("bpm>1", final=False) == ("bpm>1", [])
    remaining, clauses = parse("bpm>120 ", final=False)
    assert clauses == [Clause("bpm", "gt", 120)]
    assert remaining == ""


def test_a_space_after_the_text_survives_for_whoever_is_typing():
    remaining, clauses = parse("deep bpm>120 ", final=False)
    assert clauses == [Clause("bpm", "gt", 120)]
    assert remaining == "deep "


def test_text_with_no_shortcut_comes_back_unchanged():
    assert parse("  skrillex   kyoto ") == ("  skrillex   kyoto ", [])
    assert parse("") == ("", [])
