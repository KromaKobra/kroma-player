"""The playlist editor. A name so far, staged like the track, artist and album editors."""
import pytest

from app.events.event_bus import EventBus
from app.repositories.playlist_repository import PlaylistRepository
from app.services.playlist_service import PlaylistService


@pytest.fixture
def editor(tmp_path, qt_app):
    from app.database.connection import DatabaseManager
    from app.viewmodels.playlist_edit_view_model import PlaylistEditViewModel

    session = DatabaseManager.from_path(tmp_path / "tracks.db").create_session()
    service = PlaylistService(PlaylistRepository(session), EventBus())
    vm = PlaylistEditViewModel(service)
    yield vm, service, service.create_playlist("Morning"), service.create_playlist("Evening")
    session.close()


def heard(signal):
    seen = []
    signal.connect(lambda *args: seen.append(args[0] if args else None))
    return seen


def test_a_name_is_staged_and_saved(editor):
    vm, service, morning, _ = editor
    vm.load(morning)
    assert vm.hasPlaylist and (vm.playlistId, vm.name, vm.trackCount) == (morning, "Morning", 0)
    assert not vm.isDirty and not vm.canSave

    vm.name = "  Sunrise "
    assert vm.isDirty and vm.canSave and vm.storedName == "Morning"
    assert service.get_playlist(morning).name == "Morning"

    saved = heard(vm.saved)
    vm.save()
    assert service.get_playlist(morning).name == "Sunrise" and saved == [morning]
    assert vm.name == "Sunrise" and not vm.isDirty


def test_a_playlist_cannot_be_without_a_name(editor):
    vm, service, morning, _ = editor
    vm.load(morning)
    vm.name = "   "
    assert vm.isDirty and not vm.canSave
    vm.save()
    assert service.get_playlist(morning).name == "Morning" and vm.name == "   "


def test_revert_puts_the_name_back(editor):
    vm, _, morning, _ = editor
    vm.load(morning)
    vm.name = "Sunrise"
    changed = heard(vm.playlist_changed)
    vm.revert()
    assert vm.name == "Morning" and not vm.isDirty and changed


def test_opening_another_drops_what_was_staged(editor):
    vm, _, morning, evening = editor
    vm.load(morning)
    vm.name = "Sunrise"
    vm.load(evening)
    assert (vm.playlistId, vm.name, vm.isDirty) == (evening, "Evening", False)


def test_a_deleted_playlist_closes(editor):
    vm, service, morning, evening = editor
    vm.load(morning)
    service.delete_playlist(evening)
    assert vm.playlistId == morning
    service.delete_playlist(morning)
    assert not vm.hasPlaylist and vm.playlistId < 1 and not vm.isDirty


def test_one_that_is_gone_says_so(editor):
    vm, _, _, _ = editor
    errors = heard(vm.error_occurred)
    vm.load(999)
    assert errors == ["That playlist no longer exists"] and not vm.hasPlaylist


def test_renamed_somewhere_else_keeps_what_was_typed(editor):
    vm, service, morning, _ = editor
    vm.load(morning)
    service.rename_playlist(morning, "Dawn")
    assert vm.name == "Dawn" and not vm.isDirty

    vm.name = "Sunrise"
    service.rename_playlist(morning, "Daybreak")
    assert vm.name == "Sunrise" and vm.isDirty
    vm.revert()
    assert vm.name == "Daybreak"


def test_a_save_of_the_name_it_has_changes_nothing(editor):
    """Typed back to what it was renamed to meanwhile."""
    vm, service, morning, _ = editor
    vm.load(morning)
    vm.name = "Dawn"
    service.rename_playlist(morning, "Dawn")
    assert not vm.isDirty and not vm.canSave
