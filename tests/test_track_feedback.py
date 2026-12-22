"""Favorites and *Suggest less*: what is kept, for how long, and who hears of it."""
import sqlite3

import pytest
from sqlalchemy import delete, inspect, text

from app.activity.store import ActivityStore
from app.backup.sqlite_copy import snapshot_database
from app.database.connection import DatabaseManager
from app.database.schema import SCHEMA_VERSION
from app.events.event_bus import EventBus
from app.models.track import Track
from app.repositories.artist_repository import ArtistRepository
from app.repositories.genre_repository import GenreRepository
from app.repositories.track_repository import TrackRepository
from app.services.track_service import TrackService
from conftest import make_track


def service_on(manager):
    session, bus = manager.create_session(), EventBus()
    return TrackService(TrackRepository(session), ArtistRepository(session), GenreRepository(session), bus), bus


@pytest.fixture
def library(tmp_path, isolated_library_root):
    manager = DatabaseManager.from_path(tmp_path / 'tracks.db')
    service, bus = service_on(manager)
    session = service.track_repo.session
    tracks = [make_track(session, title=f'Song {n}', duration_seconds=180) for n in range(4)]
    session.add_all(tracks)
    session.commit()
    heard = []
    bus.subscribe('track.opinion_changed', lambda ids, opinion: heard.append((ids, opinion)))
    yield manager, service, [int(t.id) for t in tracks], heard
    session.close()
    manager.engine.dispose()


def test_a_song_has_one_opinion_and_it_can_be_taken_back(library):
    _, service, ids, heard = library
    assert service.opinions() == {}
    service.set_opinion(ids[:2], 'favorite')
    service.set_opinion([ids[2]], 'less')
    assert service.opinions() == {ids[0]: 'favorite', ids[1]: 'favorite', ids[2]: 'less'}
    service.set_opinion([ids[0]], 'less')
    service.set_opinion([ids[1]], '')
    assert service.opinions() == {ids[0]: 'less', ids[2]: 'less'}
    assert heard == [(ids[:2], 'favorite'), ([ids[2]], 'less'), ([ids[0]], 'less'), ([ids[1]], '')]


def test_saying_the_same_again_changes_nothing(library):
    manager, service, ids, heard = library
    service.set_opinion([ids[0]], 'favorite')
    service.track_repo.session.execute(text('UPDATE track_feedback SET changed_at=5'))
    service.track_repo.session.commit()
    service.set_opinion([ids[0], ids[1]], 'favorite')
    assert heard == [([ids[0]], 'favorite'), ([ids[1]], 'favorite')]
    kept = dict(service.track_repo.session.execute(text('SELECT track_id,changed_at FROM track_feedback')).all())
    assert kept[ids[0]] == 5 < kept[ids[1]], 'when it became one is what orders the favorites'
    service.set_opinion([ids[2]], '')
    assert len(heard) == 2


def test_only_songs_in_the_library_and_only_known_opinions(library):
    _, service, ids, heard = library
    service.set_opinion([ids[0], 999, -1], 'favorite')
    assert service.opinions() == {ids[0]: 'favorite'} and heard == [([ids[0]], 'favorite')]
    with pytest.raises(ValueError):
        service.set_opinion([ids[1]], 'meh')
    service.set_opinion([], 'less')
    assert len(heard) == 1


def test_more_songs_than_sqlite_takes_in_one_question(library):
    _, service, ids, _ = library
    session = service.track_repo.session
    session.add_all([Track(title=f'Many {n}', duration_seconds=1) for n in range(1200)])
    session.commit()
    everything = [r[0] for r in session.execute(text('SELECT id FROM tracks'))]
    service.set_opinion(everything, 'favorite')
    assert len(service.opinions()) == 1204
    service.set_opinion(everything, '')
    assert service.opinions() == {}


def test_a_deleted_song_takes_it_along(library):
    """Also when nothing but the database sees the deletion, or a new song would
    be a favorite because it got the same number."""
    manager, service, ids, _ = library
    service.set_opinion(ids, 'favorite')
    assert service.delete_track(ids[0])
    session = service.track_repo.session
    session.execute(delete(Track).where(Track.id == ids[3]))
    session.commit()
    assert set(service.opinions()) == {ids[1], ids[2]}


def test_it_outlives_the_history_a_restart_a_backup_and_a_restore(library, tmp_path):
    manager, service, ids, _ = library
    service.set_opinion([ids[0]], 'favorite')
    service.set_opinion([ids[1]], 'less')
    history = ActivityStore(tmp_path / 'activity.db')
    history.clear()
    history.conn.close()
    # A restore is a vault that is a copy of the backup.
    backup, restored = tmp_path / 'backup' / 'tracks.db', tmp_path / 'restored' / 'tracks.db'
    for source, target in ((manager.db_path, backup), (backup, restored)):
        target.parent.mkdir()
        snapshot_database(source, target)
    for path in (manager.db_path, restored):
        again = DatabaseManager.from_path(path)
        other, _ = service_on(again)
        assert other.opinions() == {ids[0]: 'favorite', ids[1]: 'less'}, path
        other.track_repo.session.close()
        again.engine.dispose()


def test_a_library_from_before_gets_the_table_and_older_versions_still_open_it(library):
    manager, service, ids, _ = library
    session = service.track_repo.session
    session.execute(text('DROP TABLE track_feedback'))
    session.commit()
    version = session.execute(text('PRAGMA user_version')).scalar()
    again = DatabaseManager.from_path(manager.db_path)
    try:
        assert inspect(again.engine).has_table('track_feedback')
    finally:
        again.engine.dispose()
    # An older version refuses a library with a higher number than its own.
    with sqlite3.connect(manager.db_path) as conn:
        assert conn.execute('PRAGMA user_version').fetchone()[0] == version == SCHEMA_VERSION == 8
