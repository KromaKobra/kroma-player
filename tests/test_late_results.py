"""An answer that arrives after the editor has moved on.

The editors show one record at a time, and a fetch takes as long as it takes.
What it brings back belongs to the record it was asked about, wherever the page
has got to by then.
"""
import threading

from PySide6.QtTest import QTest
import pytest

from app.models.track import Album, Artist, Track
from tests.fakes.providers import (
    CHANNEL, RELEASE, VIDEO, FakeIdentity, FakeMetadata, FakeRegistry, held_id, row, set_id,
)
from test_tile_size import backend  # noqa: F401

FIRST, SECOND = "UCfakeChannel0000000001A", "UCfakeChannel0000000002B"


class Late:
    """The three editors over one library, with a source that waits to answer."""

    def __init__(self, backend):  # noqa: F811
        self.backend, self.gate = backend, threading.Event()
        self.session = backend.get_service("db_session")
        for kind, model, values in (
            (CHANNEL, Artist, (FIRST, SECOND)), (RELEASE, Album, ("MPREone", "MPREtwo")),
            (VIDEO, Track, ("aaaaaaaaaaa", "bbbbbbbbbbb")),
        ):
            for number, value in enumerate(values, 1):
                set_id(self.session.get(model, number), kind, value)
        self.session.commit()

    def vm(self, kind, **answers):
        vm = self.backend.get_service(f"{kind}_edit_view_model")
        vm._registry = vm._ids._registry = FakeRegistry(
            metadata=FakeMetadata(gate=self.gate, **answers),
            identity=FakeIdentity(gate=self.gate, entities=answers.get("answers")))
        vm.said = []
        vm.error_occurred.connect(vm.said.append)
        vm.refreshed.connect(vm.said.append)
        return vm

    def answer(self, vm):
        self.gate.set()
        for _ in range(300):
            if not (vm.isBusy if hasattr(vm, "isBusy") else vm.isFetching):
                return
            QTest.qWait(10)
        raise AssertionError("the fetch never finished")

    def get(self, model, number):
        self.session.expire_all()
        return self.session.get(model, number)


@pytest.fixture
def late(qt_app, backend, monkeypatch):  # noqa: F811
    # A track refresh looks its words up itself, and not through a provider.
    monkeypatch.setattr("app.importer.import_workers.lookup_lyrics", lambda *_: "[00:01.00]Proper words")
    made = Late(backend)
    yield made
    made.gate.set()


def test_a_refresh_lands_on_the_artist_it_was_for(late):
    vm = late.vm("artist", answers={FIRST: {"name": "Proper Name"}})
    vm.load(1)
    vm.refreshFromSource()
    vm.load(2)
    vm.name = "Half typed"
    late.answer(vm)
    assert late.get(Artist, 1).name == "Proper Name"
    assert late.get(Artist, 2).name == "Artist 1"
    assert vm.artistId == 2 and vm.name == "Half typed" and vm.isDirty
    assert vm.said == []


def test_a_refresh_still_shows_when_the_page_waited(late):
    vm = late.vm("artist", answers={FIRST: {"name": "Proper Name"}})
    vm.load(1)
    vm.refreshFromSource()
    late.answer(vm)
    assert vm.name == "Proper Name" and vm.said == [1]


def test_a_failed_refresh_says_nothing_on_somebody_elses_page(late):
    vm = late.vm("artist")                                     # the source knows nobody
    vm.load(1)
    vm.refreshFromSource()
    vm.load(2)
    late.answer(vm)
    assert vm.said == []


def test_an_identity_lands_on_the_artist_it_was_for(late):
    both = [late.session.get(Artist, number) for number in (1, 2)]
    for artist in both:
        artist.external_id_rows.clear()
    late.session.commit()
    vm = late.vm("artist", answers={"Artist 0": {CHANNEL: "UCfakeChannel0000000003C"}})
    vm.load(1)
    vm.identifyFromTracks()
    vm.load(2)
    late.answer(vm)
    assert held_id(late.get(Artist, 1), CHANNEL) == "UCfakeChannel0000000003C"
    assert held_id(late.get(Artist, 2), CHANNEL) is None


def test_an_album_refresh_lands_on_the_album_it_was_for(late):
    vm = late.vm("album", answers={"MPREone": {"name": "Proper Title"}})
    vm.load(1)
    vm.refreshFromSource()
    vm.load(2)
    late.answer(vm)
    assert late.get(Album, 1).name == "Proper Title"
    assert late.get(Album, 2).name == "Album 1"
    assert vm.albumId == 2 and vm.said == []


def test_an_album_order_lands_on_the_album_it_was_for(late):
    albums = late.backend.get_service("album_service")
    albums.add_tracks(1, [3, 2])
    albums.add_tracks(2, [4])
    before = albums.album_repo.track_ids(2)
    for track, video in ((2, "bbbbbbbbbbb"), (3, "ccccccccccc")):
        set_id(late.session.get(Track, track), VIDEO, video)
    late.session.commit()
    vm = late.vm("album", releases={"MPREone": [
        row("b", video="bbbbbbbbbbb"), row("c", video="ccccccccccc"), row("a", video="aaaaaaaaaaa")]})
    heard = []
    vm.reorder_completed.connect(lambda *a: heard.append(a))
    vm.load(1)
    vm.reorderFromSource()
    vm.load(2)
    late.answer(vm)
    assert albums.album_repo.track_ids(1) == [2, 3, 1]
    assert albums.album_repo.track_ids(2) == before
    assert heard == []


def test_one_cover_for_an_album_stays_with_that_album(late):
    """The files were rewritten for the first album, so its row has to agree."""
    late.session.get(Track, 1).cover_hash = "a" * 32
    late.session.get(Album, 2).cover_hash = "b" * 32
    late.session.commit()
    vm = late.vm("album")
    vm.load(1)
    vm._pending_unify = {"cover_hash": "c" * 32}
    vm._working_on = 1
    vm.load(2)
    vm._on_unify_finished([1])
    assert late.get(Album, 1).cover_hash == "c" * 32
    assert late.get(Album, 2).cover_hash == "b" * 32
    assert late.get(Track, 1).cover_hash == "c" * 32


def test_a_track_refresh_lands_on_the_track_it_was_for(late):
    vm = late.vm("track", answers={"aaaaaaaaaaa": {"title": "Proper Song"}})
    vm.load(1)
    vm.refreshFromSource()
    vm.load(2)
    vm.title = "Half typed"
    late.answer(vm)
    assert late.get(Track, 1).title == "Proper Song"
    assert late.get(Track, 2).title == "Track 1"
    assert vm.trackId == 2 and vm.title == "Half typed"
    words = late.backend.get_service("lyrics_service")
    assert "Proper words" in words.get(1) and not words.get(2)


# ---------------------------------------------- changes made while one is open


def test_an_open_editor_follows_changes_but_keeps_what_was_typed(late):
    artists = late.backend.get_service("artist_service")
    vm = late.vm("artist")
    vm.load(1)
    artists.update(1, name="Renamed", image_hash="d" * 32)
    assert vm.name == "Renamed" and vm.imageHash == "d" * 32 and not vm.isDirty
    vm.name = "Half typed"
    artists.update(1, name="Renamed again")
    assert vm.name == "Half typed" and vm.isDirty
    vm.revert()
    assert vm.name == "Renamed again" and not vm.isDirty


def test_a_staged_id_survives_a_change_made_elsewhere(late):
    vm = late.vm("artist")
    vm.load(1)
    vm.setExternalId(CHANNEL, "UCfakeChannel0000000009Z")
    late.backend.get_service("artist_service").update(1, name="Renamed")
    assert vm.name == "Renamed" and vm.isDirty
    vm.save()
    artist = late.get(Artist, 1)
    assert artist.name == "Renamed" and held_id(artist, CHANNEL) == "UCfakeChannel0000000009Z"


def test_an_album_edit_does_not_undo_what_another_page_did(late):
    albums = late.backend.get_service("album_service")
    albums.add_tracks(1, [2, 3])
    vm = late.vm("album")
    vm.load(1)
    vm.name = "Half typed"
    albums.update(1, is_complete=True)
    albums.remove_tracks(1, [3])                               # from a panel, say
    assert vm.trackCount == 2 and vm.name == "Half typed"
    complete = late.get(Album, 1).is_complete
    assert vm.isComplete == complete
    vm.save()
    album = late.get(Album, 1)
    assert album.name == "Half typed" and album.is_complete == complete


def test_an_album_that_goes_away_closes_its_editor(late):
    vm = late.vm("album")
    vm.load(1)
    late.backend.get_service("album_service").remove_tracks(1, [1])
    assert late.get(Album, 1) is None
    assert not vm.hasAlbum
