"""What kind of answer a library search gives: ``kind`` and the top-matches strip.

The track table is tracks and only tracks. Under ``all`` the artists, albums
and playlists whose *name* answers the query sit above it in a short strip,
never interleaved — so a name can be a way in without ever pushing a track off
the top of the list, and "Play all" over the table means one thing. The other
kinds swap the table for rows of that kind alone.
"""
from __future__ import annotations

import pytest

from app.events.event_bus import EventBus
from app.library.roles import FIELD_TO_ROLE
from app.library.row_cache import MISS, TrackRowCache
from conftest import make_track

from app.models.track import Artist
from app.repositories.album_repository import AlbumRepository
from app.repositories.artist_repository import ArtistRepository
from app.repositories.genre_repository import GenreRepository
from app.repositories.track_repository import TrackRepository
from app.services.album_service import AlbumService
from app.services.artist_service import ArtistService
from app.services.track_service import TrackService
from app.viewmodels.search_view_model import SearchViewModel


class _Playlists:
    """The one method of `PlaylistService` the search reads."""

    def __init__(self, rows):
        self.rows = rows

    def get_summaries(self):
        return [dict(r) for r in self.rows]


@pytest.fixture
def search(tmp_path):
    """A library where one query matches artists, albums, a playlist and tracks."""
    from app.database.connection import DatabaseManager

    manager = DatabaseManager.from_path(tmp_path / "tracks.db")
    session = manager.create_session()

    skrillex = Artist(name="Skrillex")
    duo = Artist(name="Skrillex & Diplo")
    nero = Artist(name="Nero")
    session.add_all([skrillex, duo, nero])
    session.flush()
    session.add_all([
        # An exact *track* title match, by a different artist.
        make_track(session, title="Skrillex", album="Tribute", duration_seconds=100, artists=[nero]),
        make_track(session, title="Bangarang", album="Bangarang EP", duration_seconds=215,
                   artists=[skrillex]),
        make_track(session, title="Kyoto", album="Bangarang EP", duration_seconds=190,
                   artists=[skrillex]),
        make_track(session, title="Take U There", album="Skrillex Mix", duration_seconds=180,
                   artists=[duo]),
    ])
    session.commit()

    bus = EventBus()
    track_repo = TrackRepository(session)
    artist_repo = ArtistRepository(session)
    album_repo = AlbumRepository(session)
    track_service = TrackService(track_repo, artist_repo, GenreRepository(session), bus)
    artist_service = ArtistService(artist_repo, bus, track_service=track_service)
    album_service = AlbumService(album_repo, bus, track_service=track_service)
    playlists = _Playlists([
        {"id": 7, "name": "Skrillex Workout", "track_count": 3, "cover_hash": "abc"},
        {"id": 8, "name": "Sunday", "track_count": 9, "cover_hash": ""},
    ])

    vm = SearchViewModel(
        track_repo, bus, TrackRowCache(track_repo),
        artist_service=artist_service, album_service=album_service,
        playlist_service=playlists,
    )
    yield vm, session
    session.close()


def _kinds(vm):
    return [vm.row_value(i, "rowKind") for i in range(vm.rowCount())]


def _titles(vm, session):
    from app.models.track import Track

    return [session.get(Track, vm.trackIdAt(i)).title for i in range(vm.rowCount())]


# ---------------------------------------------------------------------------
# All: tracks in the table, names in the strip
# ---------------------------------------------------------------------------


def test_the_default_kind_is_all_and_the_table_is_tracks_only(search):
    vm, session = search
    assert vm.kind == "all"
    assert vm.effectiveKind == "all"

    vm.query = "skrillex"
    assert set(_kinds(vm)) == {"track"}
    assert all(vm.trackIdAt(i) for i in range(vm.rowCount()))
    # The title itself, then the artist's own catalogue, then the credit that
    # only starts with the name.
    assert _titles(vm, session) == ["Skrillex", "Bangarang", "Kyoto", "Take U There"]


def test_track_rows_miss_into_the_row_cache(search):
    """A track row must miss into the row cache, not answer from a dict.

    If it answered from an (empty) row dict instead, the miss that triggers
    the fetch would never happen and every cell would stay blank forever.
    """
    vm, _ = search
    vm.query = "bangarang"
    assert vm.local_value(0, "title") is MISS


def test_the_strip_holds_the_names_and_never_the_table(search):
    vm, _ = search
    vm.query = "skrillex"

    strip = [(m["kind"], m["name"]) for m in vm.topMatches]
    assert strip == [
        ("artist", "Skrillex"),
        ("artist", "Skrillex & Diplo"),
        ("album", "Skrillex Mix"),
        ("playlist", "Skrillex Workout"),
    ]
    assert vm.topMatches[0]["count"] == 2
    assert vm.topMatches[3]["art"] == "abc"
    assert "artist" not in _kinds(vm)


def test_kind_counts_say_how_many_of_each_matched(search):
    vm, _ = search
    vm.query = "skrillex"
    assert vm.kindCounts == {"tracks": 4, "artists": 2, "albums": 1, "playlists": 1}


def test_the_strip_never_guesses(search):
    """A name found only inside another word is not offered in six slots."""
    vm, _ = search
    vm.query = "rill"
    assert vm.topMatches == []


def test_play_all_is_the_table(search):
    vm, _ = search
    vm.query = "skrillex"
    assert vm.trackIds() == [vm.trackIdAt(i) for i in range(vm.rowCount())]


# ---------------------------------------------------------------------------
# One kind at a time
# ---------------------------------------------------------------------------


def test_artists_kind_returns_only_artists(search):
    vm, _ = search
    vm.kind = "artists"
    vm.query = "skrillex"

    assert _kinds(vm) == ["artist", "artist"]
    assert vm.row_value(0, "artistName") == "Skrillex"
    assert vm.row_value(0, "artistId") > 0
    assert vm.row_value(0, "artistTrackCount") == 2
    # Not a library track, and it says so rather than claiming id 0.
    assert vm.row_value(0, "trackId") is None
    # A name is a route to a page, not a track to queue.
    assert vm.trackIds() == []
    assert vm.topMatches == []


def test_artist_rows_mirror_onto_title_for_a_gui_that_has_not_learned_rowkind(search):
    vm, _ = search
    vm.kind = "artists"
    vm.query = "skrillex"
    assert vm.data(vm.index(0, 0), FIELD_TO_ROLE["title"]) == "Skrillex"


def test_albums_kind_returns_only_albums(search):
    vm, _ = search
    vm.kind = "albums"
    vm.query = "bangarang"

    assert _kinds(vm) == ["album"]
    assert vm.row_value(0, "albumName") == "Bangarang EP"
    assert vm.row_value(0, "albumId") > 0
    assert vm.row_value(0, "albumTrackCount") == 2
    assert vm.row_value(0, "trackId") is None
    assert vm.trackIds() == []


def test_album_rows_are_served_from_the_row_rather_than_the_cache(search):
    """The membership test in `local_value`, which fails silently when wrong.

    A row kind missing from it is sent to the track row cache, which has no
    `tracks` row to answer with — so every cell comes back blank and stays
    blank, with nothing logged and nothing raised.
    """
    vm, _ = search
    vm.kind = "albums"
    vm.query = "bangarang"

    assert vm.local_value(0, "title") == "Bangarang EP"
    assert vm.data(vm.index(0, 0), FIELD_TO_ROLE["title"]) == "Bangarang EP"


def test_playlists_kind_returns_only_playlists(search):
    vm, _ = search
    vm.kind = "playlists"
    vm.query = "workout"

    assert _kinds(vm) == ["playlist"]
    assert vm.row_value(0, "playlistId") == 7
    assert vm.row_value(0, "playlistName") == "Skrillex Workout"
    assert vm.row_value(0, "playlistTrackCount") == 3
    assert vm.local_value(0, "title") == "Skrillex Workout"


def test_changing_the_kind_re_runs_the_current_query(search):
    vm, _ = search
    vm.query = "skrillex"
    assert set(_kinds(vm)) == {"track"}

    vm.kind = "artists"
    assert set(_kinds(vm)) == {"artist"}

    vm.kind = "all"
    assert set(_kinds(vm)) == {"track"}
    assert vm.rowCount() == 4


def test_an_unknown_kind_is_ignored(search):
    vm, _ = search
    vm.kind = "sideways"
    assert vm.kind == "all"


def test_without_a_name_source_the_kind_is_empty_not_broken(search):
    vm, session = search
    bare = SearchViewModel(
        TrackRepository(session), EventBus(), TrackRowCache(TrackRepository(session)),
    )
    bare.kind = "albums"
    bare.query = "bangarang"

    assert bare.kind == "albums"
    assert bare.rowCount() == 0
    assert bare.state == "empty"
    assert bare.kindCounts["albums"] == 0
    assert bare.kindCounts["tracks"] == 2, "the tracks were still found"


# ---------------------------------------------------------------------------
# Filters are about tracks
# ---------------------------------------------------------------------------


def test_a_filter_makes_the_answer_tracks_whatever_kind_was_chosen(search):
    vm, _ = search
    vm.kind = "artists"
    vm.query = "skrillex"
    assert vm.addFilter({"field": "duration", "op": "gt", "value": 150}) == ""

    assert vm.kind == "artists", "the choice is kept for when the filter goes"
    assert vm.effectiveKind == "tracks"
    assert set(_kinds(vm)) == {"track"}
    assert vm.rowCount() == 3
    assert vm.topMatches == []

    vm.clearFilters()
    assert vm.effectiveKind == "artists"
    assert set(_kinds(vm)) == {"artist"}


def test_all_with_a_filter_has_no_strip(search):
    vm, _ = search
    vm.query = "skrillex"
    vm.addFilter({"field": "duration", "op": "gt", "value": 150})

    assert vm.topMatches == []
    assert vm.rowCount() == 3


def test_failed_search_journal_has_no_text_or_filter_values(search, tmp_path, monkeypatch):
    import json
    import sqlite3
    from app.activity.recorder import create_recorder
    from app.settings.activity import ActivitySettings
    from app.settings.store import SettingsStore
    from app.search.search_query import Clause
    vm, _ = search
    recorder = create_recorder(tmp_path/'activity.db', ActivitySettings(SettingsStore({}, {})))
    vm._activity = recorder
    vm._query = 'private search text'
    vm._clauses = [Clause('title', 'contains', 'private filter')]
    def fail(*args):
        raise ValueError('private search text private filter https://example.test')
    monkeypatch.setattr(vm._library, 'tracks', fail)
    try:
        vm._run_library()
        assert vm.state == 'error'
        recorder.writer.queue.join()
        with sqlite3.connect(recorder.writer.path) as conn:
            result = conn.execute("SELECT detail FROM events WHERE kind='search.failed'").fetchall()
        assert len(result) == 1
        assert json.loads(result[0][0])['clauses'] == [{'field': 'title', 'op': 'contains'}]
        assert all(secret not in result[0][0] for secret in ('private search text', 'private filter', 'example.test'))
    finally:
        recorder.shutdown()
