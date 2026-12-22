"""What the library tells a shuffle about each track, and what asking costs."""
from __future__ import annotations

from random import Random
from time import perf_counter

import pytest

from app.events.event_bus import EventBus
from app.library.recording_match import same_recording
from app.models.track import (
    Album,
    Artist,
    Track,
    track_albums_association,
    track_artists_association,
)
from app.queue.queue_manager import QueueManager
from app.services.track_service import TrackService
from app.viewmodels.queue_view_model import QueueViewModel
from tests.conftest import ALBUM_COUNT, ARTIST_COUNT, TRACK_COUNT
from tests.speed import SLOWER_MACHINE


@pytest.fixture
def service(library):
    return TrackService(library.repository, None, None, EventBus())


def add(session, title, artists, albums=(), seconds=200):
    track = Track(title=title, duration_seconds=seconds, artists=artists, albums=list(albums))
    session.add(track)
    session.commit()
    return track.id


def test_every_artist_and_every_album_of_a_track_is_named(db, service):
    lead, guest = Artist(name="Lead"), Artist(name="Guest")
    single, compilation = Album(name="Single"), Album(name="Compilation")
    both = add(db.session, "Both", [lead, guest], [single, compilation])
    neither = add(db.session, "Neither", [])

    traits = service.song_traits([both, neither])

    assert traits[both].song == both
    assert traits[both].artists == {lead.id, guest.id}
    assert traits[both].albums == {single.id, compilation.id}
    assert traits[neither].artists == traits[neither].albums == frozenset()


def test_two_releases_of_one_recording_are_recognised(db, service):
    alan, isak = Artist(name="Alan Walker"), Artist(name="ISÁK")
    single = add(db.session, "Sorry (feat. ISÁK)", [alan, isak], seconds=201)
    on_album = add(db.session, "Sorry", [alan], seconds=200)
    cover = add(db.session, "Sorry", [isak], seconds=240)

    traits = service.song_traits([single, on_album, cover])

    assert same_recording(traits[single].recording, traits[on_album].recording)
    assert not same_recording(traits[single].recording, traits[cover].recording)


def test_a_track_that_is_gone_is_left_out(service):
    assert service.song_traits([1, 999_999]).keys() == {1}
    assert service.song_traits([]) == {}


def test_a_whole_library_is_read_in_bulk(service, queries):
    everything = list(range(1, TRACK_COUNT + 1))
    queries.reset()
    traits = service.song_traits(everything)

    assert len(traits) == TRACK_COUNT
    assert len({t.artists for t in traits.values()}) == ARTIST_COUNT
    assert len({t.albums for t in traits.values()}) == ALBUM_COUNT
    assert len(queries) == 3, "500 tracks at a time"


@pytest.mark.speed
def test_shuffle_can_be_pressed_repeatedly_with_ten_thousand_songs(qt_app, db, cache, service):
    """The whole press as a view sees it, from the tags on disk to the rows."""
    extra = range(TRACK_COUNT + 1, 10_001)
    db.session.execute(Track.__table__.insert(), [
        {"id": i, "title": f"Song {i % 9000}", "duration_seconds": 180 + i % 90} for i in extra])
    db.session.execute(track_artists_association.insert(), [
        {"track_id": i, "artist_id": 1 + i % ARTIST_COUNT, "position": 0} for i in extra])
    db.session.execute(track_albums_association.insert(), [
        {"track_id": i, "album_id": 1 + i % ALBUM_COUNT, "position": 0, "album_position": 0}
        for i in extra])
    db.session.commit()

    manager = QueueManager(rng=Random(0), read_traits=service.song_traits)
    view = QueueViewModel(manager, EventBus(), cache)
    manager.play_collection([{"id": i} for i in range(1, 10_001)], start=0)
    view.notify_reset()

    def press():
        start = perf_counter()
        manager.set_shuffle(not manager.shuffle)
        view.notify_reset()
        return perf_counter() - start

    first, *later = [press() for _ in range(11)]
    assert first < 0.3 * SLOWER_MACHINE, "the tags are read this once"
    assert sorted(later)[len(later) // 2] < 0.1 * SLOWER_MACHINE
