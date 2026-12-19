"""One artist, album or playlist at a time, as many times over as a GUI likes.

Two things matter. They have to keep up with changes made anywhere else, and a
GUI that creates and destroys them all day must not leave any of them listening.
"""
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtQml import QQmlApplicationEngine, QQmlComponent
from PySide6.QtTest import QTest
import pytest

from app.models.track import Track
from test_tile_size import backend  # noqa: F401

DECLARED = b"""
import QtQuick
import Kroma.Library 1.0
Item {
    id: root
    property int artist: 1
    property int album: 1
    property int playlist: 1
    property Component page: Component { Item {
        readonly property var artist: artist_
        readonly property var album: album_
        readonly property var songs: songs_
        readonly property var running: running_
        readonly property var listed: listed_
        LibraryArtist { id: artist_; artistId: root.artist }
        LibraryAlbum { id: album_; albumId: root.album }
        TrackQuery { id: songs_; filters: [{field: "artistId", op: "eq", value: artist_.artistId}] }
        AlbumTracks { id: running_; albumId: root.album }
        PlaylistTracks { id: listed_; playlistId: root.playlist }
    } }
    function make() { return page.createObject(root) }
}
"""

NAMES = ("artist", "album", "songs", "running", "listed")


def settle():
    QTest.qWait(30)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


@pytest.fixture
def made(qt_app, backend):  # noqa: F811
    playlists = backend.get_service("playlist_service")
    playlists.add_tracks(playlists.create_playlist("Evening"), [3, 1, 2])
    engine = QQmlApplicationEngine()
    component = QQmlComponent(engine)
    component.setData(DECLARED, "")
    root = component.create()
    assert root, component.errorString()
    yield backend, engine, root
    root.deleteLater()
    settle()


def listeners(backend):  # noqa: F811
    return {event: len(handlers) for event, handlers
            in backend.get_service("event_bus")._subscribers.items() if handlers}


def test_each_one_shows_its_own_record(made):
    backend, _, root = made
    first, second = root.make(), root.make()
    second.property("artist").setProperty("artistId", 2)
    second.property("running").setProperty("albumId", 2)
    settle()
    assert [p.property("artist").property("name") for p in (first, second)] == ["Artist 0", "Artist 1"]
    assert [p.property("songs").trackIds() for p in (first, second)] == [[1], [2]]
    assert [p.property("running").trackIds() for p in (first, second)] == [[1], [2]]
    assert first.property("listed").trackIds() == [3, 1, 2]
    # And neither is the object every other page shares.
    assert backend.get_service("artist_edit_view_model").artistId < 1
    first.property("songs").setSelectedExclusive(1)
    assert not second.property("songs").selectedUids()


def test_a_change_made_elsewhere_arrives_everywhere(made):
    backend, _, root = made
    pages = [root.make(), root.make()]
    settle()
    backend.get_service("artist_service").update(1, name="Renamed")
    backend.get_service("album_service").update(1, name="Retitled", is_complete=True)
    backend.get_service("playlist_service").rename_playlist(1, "Night")
    for page in pages:
        assert page.property("artist").property("name") == "Renamed"
        assert page.property("album").property("name") == "Retitled"
        assert page.property("album").property("isComplete")
        assert page.property("listed").property("playlistName") == "Night"
    # A drag in one list is written as it lands, and the other hears of it.
    pages[0].property("listed").moveRows([0], 2)
    assert pages[1].property("listed").trackIds() == [1, 2, 3]
    assert backend.get_service("playlist_service").get_track_ids(1) == [1, 2, 3]


def test_a_renamed_artist_is_renamed_on_every_row(made):
    """Their tracks were not touched, so nothing else says the rows are stale."""
    backend, _, root = made
    songs = root.make().property("songs")
    settle()
    role = next(r for r, n in songs.roleNames().items() if bytes(n) == b"artist")
    songs.data(songs.index(0), role)
    songs.flush_now()
    assert songs.data(songs.index(0), role) == "Artist 0"
    painted = []
    songs.dataChanged.connect(lambda *a: painted.append(a))
    backend.get_service("artist_service").update(1, name="Renamed")
    assert painted
    songs.data(songs.index(0), role)
    songs.flush_now()
    assert songs.data(songs.index(0), role) == "Renamed"


def test_a_track_given_to_somebody_else_changes_lists(made):
    backend, _, root = made
    first, second = root.make(), root.make()
    second.property("artist").setProperty("artistId", 2)
    settle()
    backend.get_service("track_service").update_track_metadata(1, {"artists": "Artist 1"})
    settle()
    assert first.property("songs").trackIds() == []
    assert sorted(second.property("songs").trackIds()) == [1, 2]


def test_splitting_an_artist_reaches_the_ones_it_was_split_into(made):
    backend, _, root = made
    source, target = root.make(), root.make()
    target.property("artist").setProperty("artistId", 2)
    settle()
    result = backend.get_service("artist_service").split(1, ["Artist 1", "Somebody"])
    assert not result.error
    settle()
    assert not source.property("artist").property("hasArtist")
    assert source.property("songs").trackIds() == []
    assert sorted(target.property("songs").trackIds()) == [1, 2]


def test_a_deleted_record_stays_gone_when_its_id_is_used_again(made):
    backend, _, root = made
    page = root.make()
    artist = page.property("artist")
    settle()
    backend.get_service("event_bus").emit("artist.deleted", 1)
    assert not artist.property("hasArtist") and artist.property("name") == ""
    backend.get_service("artist_service").update(1, name="Somebody new")
    assert not artist.property("hasArtist")
    backend.get_service("playlist_service").delete_playlist(1)
    assert not page.property("listed").property("hasPlaylist")
    assert page.property("listed").trackIds() == []


def test_a_missing_record_is_empty_rather_than_an_error(made):
    _, _, root = made
    for name in ("artist", "album", "playlist"):
        root.setProperty(name, 999)
    page = root.make()
    settle()
    assert not page.property("artist").property("hasArtist")
    assert not page.property("album").property("hasAlbum")
    assert page.property("album").contributingArtists() == []
    assert not page.property("listed").property("hasPlaylist")
    assert page.property("running").trackIds() == page.property("songs").trackIds() == []


def test_unrelated_changes_leave_the_list_where_it_is(made):
    """A reset sends every view of a list back to the top."""
    backend, _, root = made
    songs = root.make().property("songs")
    settle()
    resets = []
    songs.modelReset.connect(lambda: resets.append(1))
    service = backend.get_service("track_service")
    service.update_track_metadata(5, {"title": "Other"})
    backend.get_service("event_bus").emit("track.added", Track(id=77))
    settle()
    assert not resets
    songs.refresh()                                        # asked for by name, so it does
    assert len(resets) == 1


def test_destroyed_ones_stop_listening_and_are_let_go(made):
    backend, _, root = made
    before = listeners(backend)
    cache = backend.get_service("row_cache")
    watched = len(cache._lists)
    kept = []
    for _ in range(12):
        page = root.make()
        settle()
        kept += [page.property(name).__dict__ for name in NAMES]
        assert all(kept[-len(NAMES):])
        page.deleteLater()
        del page
        settle()
    assert listeners(backend) == before
    # PySide keeps the wrappers, so what counts is that they hold nothing.
    assert not any(kept)
    root.make()
    assert len(cache._lists) == watched + 3
    # And nothing is left to raise in whoever announces the next change.
    backend.get_service("artist_service").update(1, name="Still fine")
    backend.get_service("playlist_service").rename_playlist(1, "Still fine")
