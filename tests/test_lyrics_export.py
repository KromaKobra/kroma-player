"""Exporting the playing track's lyrics to a file, as whichever type is stored."""
from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QObject, QUrl
from test_lyrics_edit import PLAIN, SYNCED, _vm, service, track  # noqa: F401
from test_lyrics_editor_qml import _call, editor  # noqa: F401

from app.models.track import Track
from app.services.lyrics_service import SOURCE_SEARCH


def _outcomes(vm):
    exported, failed = [], []
    vm.lyrics_exported.connect(exported.append)
    vm.export_failed.connect(failed.append)
    return exported, failed


@pytest.mark.parametrize("document, suffix", [(SYNCED, ".lrc"), (PLAIN, ".txt")])
def test_the_suggested_file_matches_what_is_stored(qt_app, track, service, document, suffix):  # noqa: F811
    vm = _vm(qt_app, track, service, stored=document)
    name = Path(QUrl(vm.suggestedExportFile()).toLocalFile()).name
    assert track.title in name
    assert name.endswith(suffix)


def test_a_title_full_of_url_characters_survives(qt_app, track, service):  # noqa: F811
    track.title = "100% #1 — é"
    vm = _vm(qt_app, track, service, stored=PLAIN)
    assert QUrl(vm.suggestedExportFile()).toLocalFile().endswith("100% #1 — é.txt")


def test_nothing_is_suggested_without_lyrics(qt_app, track, service):  # noqa: F811
    assert _vm(qt_app, track, service).suggestedExportFile() == ""


@pytest.mark.parametrize("document", ["[ar:Someone]\n" + SYNCED, PLAIN + "\n\nçà et là"])
def test_the_document_is_written_as_it_is_stored(qt_app, track, service, tmp_path, document):  # noqa: F811
    vm = _vm(qt_app, track, service, stored=document)
    exported, failed = _outcomes(vm)
    target = tmp_path / "some #1 song.lrc"

    vm.exportLyricsFor(int(track.id), QUrl.fromLocalFile(str(target)).toString())

    assert target.read_bytes().decode("utf-8") == document + "\n"
    assert (exported, failed) == ([str(target)], [])
    # The next dialog opens where this one ended.
    assert Path(QUrl(vm.suggestedExportFile()).toLocalFile()).parent == tmp_path


def test_the_export_stays_with_the_track_it_was_opened_on(qt_app, track, service, db, tmp_path):  # noqa: F811
    vm = _vm(qt_app, track, service, stored=SYNCED)
    other = db.session.query(Track).order_by(Track.id).offset(1).first()
    service.save(int(other.id), "theirs", SOURCE_SEARCH, write_tag=False)
    vm._test_player._current_track = other
    vm._test_player.current_track_changed.emit()

    vm.exportLyricsFor(int(track.id), str(tmp_path / "mine.lrc"))

    assert (tmp_path / "mine.lrc").read_text(encoding="utf-8") == SYNCED + "\n"


def test_a_file_that_cannot_be_written_is_reported(qt_app, track, service, tmp_path):  # noqa: F811
    vm = _vm(qt_app, track, service, stored=SYNCED)
    exported, failed = _outcomes(vm)
    vm.exportLyricsFor(int(track.id), str(tmp_path / "missing" / "song.lrc"))
    assert exported == []
    assert len(failed) == 1


def test_lyrics_that_are_gone_leave_an_existing_file_alone(qt_app, track, service, tmp_path):  # noqa: F811
    vm = _vm(qt_app, track, service)
    exported, failed = _outcomes(vm)
    target = tmp_path / "song.txt"
    target.write_text("already here")
    vm.exportLyricsFor(int(track.id), str(target))
    assert target.read_text() == "already here"
    assert exported == [] and len(failed) == 1


@pytest.mark.parametrize("document, suffix", [(SYNCED, "lrc"), (PLAIN, "txt")])
def test_the_button_opens_a_dialog_and_accepting_it_writes_the_file(  # noqa: F811
    editor, tmp_path, document, suffix,  # noqa: F811
):
    editor.lyrics_service.save(editor.track_id, document, "search", write_tag=False)
    editor.lyric_vm._load()
    editor.lyric_vm._export_folder = tmp_path
    editor.settle()
    button = editor.view.findChild(QObject, "lyricsExportButton")
    picker = editor.view.findChild(QObject, "lyricsExportPicker")
    assert button.property("visible") and button.property("enabled")

    button.clicked.emit()
    editor.settle()
    assert picker.property("visible")
    assert picker.property("defaultSuffix") == suffix
    target = tmp_path / f"An artist - A track.{suffix}"
    assert picker.property("selectedFile").toLocalFile() == str(target)

    _call(picker, "accept")
    editor.settle()
    assert target.read_text(encoding="utf-8") == document + "\n"
    assert editor.warnings == []

    _call(editor.view, "beginEdit")
    editor.settle()
    assert not button.property("visible")
