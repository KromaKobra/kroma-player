"""The folded search index: what it finds, and that it stays a true mirror.

The first half is the index alone, fed rows by hand — no database, no Qt. The
second half is `LibrarySearch` over a real library, edited underneath it, and
checks both that the answer follows the edit and what following it costs.
"""
from __future__ import annotations

import pytest

from app.models.track import Album, Artist, Track
from app.search.index import SearchIndex
from app.search.library_search import LibrarySearch
from app.search.normalize import fold
from app.search.search_query import Clause
from conftest import ARTIST_COUNT, TRACK_COUNT

ROWS = [
    {"id": 1, "title": "Kyoto", "artists": ["Skrillex"], "albums": ["Bangarang EP"],
     "genres": ["Dubstep"]},
    {"id": 2, "title": "Don’t Wake Me Up", "artists": ["Chris Brown"],
     "albums": ["Fortune", "Now That's What I Call Music 43"], "genres": []},
    {"id": 3, "title": "Midnight", "artists": ["BRØWNS"], "albums": [],
     "genres": ["Tropical House"]},
    {"id": 4, "title": "100%", "artists": ["Someone"], "albums": [], "genres": []},
    {"id": 5, "title": "1000 Days", "artists": ["Someone"], "albums": [], "genres": []},
    {"id": 6, "title": "Thunderstruck", "artists": ["AC/DC"], "albums": ["The Razors Edge"],
     "genres": ["Rock"]},
    {"id": 7, "title": "under_score", "artists": ["Someone"], "albums": [], "genres": []},
]


@pytest.fixture
def index():
    built = SearchIndex()
    built.load_tracks(ROWS)
    return built


def find(index, text, allowed=None):
    return index.search_tracks(fold(text), allowed)


@pytest.mark.parametrize("text, expected", [
    ("kyoto", [1]),                    # title
    ("skrillex", [1]),                 # artist
    ("bangarang", [1]),                # the primary album
    ("now that's what", [2]),          # a second album, not the primary
    ("tropical", [3]),                 # genre
    ("skrillex kyoto", [1]),           # split across title and artist
    ("kyoto skrillex", [1]),
    ("browns tropical", [3]),          # split across artist and genre
    ("dont wake", [2]),                # the curly apostrophe
    ("don't wake", [2]),
    ("browns", [3]),                   # Ø
    ("acdc", [6]),                     # the spaces of AC/DC closed up
    ("ac dc", [6]),
    ("razors thunder", [6]),
    ("skrillex nothing", []),          # every word has to match
])
def test_what_the_index_finds(index, text, expected):
    assert find(index, text) == expected


def test_percent_and_underscore_are_not_wildcards(index):
    """Neither is a pattern character here: there is no ``LIKE`` to escape.

    ``%`` folds away, so it asks nothing — not "everything". ``100%`` asks for
    a word starting ``100``, and the title that *is* that comes first.
    """
    assert find(index, "%") == []
    assert find(index, "_") == []
    assert find(index, "100%") == [4, 5]
    assert find(index, "under_score") == [7]
    assert find(index, "under score") == [7]


def test_a_short_word_never_matches_inside_another(index):
    """``ky`` starts *Kyoto*; ``yo`` is merely inside it, and is too short."""
    assert find(index, "ky") == [1]
    assert find(index, "yo") == []


def test_allowed_is_a_hard_constraint(index):
    assert find(index, "someone", allowed={5, 7}) == [5, 7]
    assert find(index, "kyoto", allowed={2, 3}) == []
    assert find(index, "kyoto", allowed=set()) == []


@pytest.mark.parametrize("field, query, mode, expected", [
    ("title", "dont", "contains", {2}),
    ("title", "kyo", "startsWith", {1}),
    ("title", "kyoto", "equals", {1}),
    ("title", "kyo", "equals", set()),
    ("artist", "browns", "contains", {3}),
    ("artist", "acdc", "contains", {6}),
    ("album", "what i call", "contains", {2}),
])
def test_match_text_folds_as_the_box_does(index, field, query, mode, expected):
    assert index.match_text(field, fold(query), mode=mode) == expected


def test_every_change_moves_the_generation(index):
    seen = index.generation
    index.put_track({"id": 8, "title": "New", "artists": [], "albums": [], "genres": []})
    assert index.generation > seen
    seen = index.generation
    index.remove_track(8)
    assert index.generation > seen
    seen = index.generation
    index.remove_track(8)
    assert index.generation == seen, "removing nothing changed nothing"


def test_names_rank_exact_then_prefix_then_word_then_inside(index):
    index.load_names("artist", [
        {"id": 1, "name": "Skrillex", "count": 9},
        {"id": 2, "name": "Skrillex & Diplo", "count": 1},
        {"id": 3, "name": "The Skrillex Show", "count": 50},
        {"id": 4, "name": "Notskrillex", "count": 99},
        {"id": 5, "name": "Nero", "count": 2},
    ])
    assert [e.id for e in index.search_names("artist", "skrillex")] == [1, 2, 3, 4]
    # The strip asks for words only, never a name found inside another.
    assert [e.id for e in index.search_names("artist", "skrillex", max_band=2)] == [1, 2, 3]


def test_names_tie_on_catalogue_size(index):
    index.load_names("artist", [
        {"id": 1, "name": "Nero", "count": 1},
        {"id": 2, "name": "Nero", "count": 9},
    ])
    assert [e.id for e in index.search_names("artist", "nero")] == [2, 1]


def test_a_typo_is_corrected_to_a_word_the_library_has(index):
    assert index.correct("skrilex") == "skrillex"
    assert index.correct("thunderstuck") == "thunderstruck"
    # A word that already matches is left, and so is one nothing is near.
    assert index.correct("kyoto") == ""
    assert index.correct("zzzzzz") == ""
    # Too short to guess at.
    assert index.correct("kyo") == ""


# ----------------------------------------------------------------------
# Kept true over a real library
# ----------------------------------------------------------------------


@pytest.fixture
def search(repo):
    lib = LibrarySearch(repo)
    lib.tracks("warm")  # the first search reads the library
    return lib


def test_an_edit_is_patched_in_for_at_most_four_statements(db, search, queries):
    track = db.session.get(Track, 1)
    track.title = "Ünique Song"
    db.session.commit()
    search.track_changed(1)

    queries.reset()
    assert search.tracks("unique song").ids == [1]
    assert len(queries) <= 4, queries.statements
    assert 1 not in search.tracks("track 00000").ids


def test_an_added_track_is_found(db, search):
    artist = db.session.query(Artist).first()
    track = Track(title="Brand New", duration_seconds=100, artists=[artist])
    db.session.add(track)
    db.session.commit()
    search.track_changed(track.id)

    assert search.tracks("brand new").ids == [track.id]


def test_a_deleted_track_is_gone_without_asking_the_database(db, search, queries):
    assert search.tracks("track 00005").ids == [6]
    queries.reset()
    search.track_removed(6)

    # What is left is the nearest spelling, offered as approximate.
    found = search.tracks("track 00005")
    assert 6 not in found.ids
    assert found.approximate_from == 0
    assert len(queries) == 0


def test_a_track_edited_and_deleted_before_the_next_search_is_gone(db, search):
    search.track_changed(6)
    db.session.delete(db.session.get(Track, 6))
    db.session.commit()

    assert 6 not in search.tracks("track 00005").ids


def test_an_artist_rename_reaches_every_track_it_credits(db, search):
    artist = db.session.query(Artist).filter(Artist.name == "Artist 000").one()
    artist.name = "Zebra Ø"
    db.session.commit()
    search.names_changed("artist")

    credited = sorted(t.id for t in artist.tracks)
    assert len(credited) == TRACK_COUNT // ARTIST_COUNT
    assert sorted(search.tracks("zebra o").ids) == credited
    assert not set(credited) & set(search.tracks("artist 000").ids)


def test_an_album_split_moves_the_track(db, search):
    track = db.session.get(Track, 1)
    old = track.albums[0].name
    split = Album(name="Split Off")
    db.session.add(split)
    db.session.flush()
    track.albums = [split]
    db.session.commit()
    search.names_changed("album")

    assert search.tracks("split off").ids == [1]
    assert 1 not in search.tracks(old).ids


def test_a_playlist_rename_rereads_names_and_not_tracks(repo, queries):
    playlists = [{"id": 1, "name": "Before", "count": 3}]
    lib = LibrarySearch(repo, playlists=lambda: [dict(p) for p in playlists])
    lib.tracks("warm")
    assert [e.name for e in lib.names("playlist", "before")] == ["Before"]

    playlists[0]["name"] = "After"
    lib.names_changed("playlist")
    queries.reset()

    assert lib.names("playlist", "before") == []
    assert [e.name for e in lib.names("playlist", "after")] == ["After"]
    lib.tracks("track 00001")
    assert len(queries) == 0, "a playlist's name is in no track"


def test_text_filters_fold_like_the_box(db, search):
    track = db.session.get(Track, 1)
    track.title = "Don’t Stop"
    db.session.commit()
    search.track_changed(1)

    found = search.tracks("", [Clause("title", "contains", "dont")])
    assert found.ids == [1]
