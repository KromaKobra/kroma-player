"""Exporting the playing track's lyrics to a file, as whichever type is stored."""
from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QUrl
from test_lyrics_edit import PLAIN, SYNCED, _vm, service, track  # noqa: F401

from app.models.track import Track
from app.services.lyrics_service import SOURCE_SEARCH


def _outcomes(vm):
    exported, failed = [], []
    vm.lyrics_exported.connect(exported.append)
    vm.export_failed.connect(failed.append)
    return exported, failed


@pytest.mark.parametrize("document, synced, suffix", [
    (SYNCED, True, ".lrc"), (SYNCED, False, ".txt"), (PLAIN, False, ".txt")])
def test_the_suggested_file_is_of_the_kind_asked_for(qt_app, track, service, document, synced, suffix):  # noqa: F811
    vm = _vm(qt_app, track, service, stored=document)
    name = Path(QUrl(vm.suggestedExportFile(synced)).toLocalFile()).name
    assert track.title in name
    assert name.endswith(suffix)


def test_a_title_full_of_url_characters_survives(qt_app, track, service):  # noqa: F811
    track.title = "100% #1 — é"
    vm = _vm(qt_app, track, service, stored=PLAIN)
    assert QUrl(vm.suggestedExportFile(False)).toLocalFile().endswith("100% #1 — é.txt")


def test_nothing_is_suggested_without_lyrics(qt_app, track, service):  # noqa: F811
    assert _vm(qt_app, track, service).suggestedExportFile(True) == ""


@pytest.mark.parametrize("document, synced, written", [
    ("[ar:Someone]\n" + SYNCED + "\n\n[00:12.00]", True, None),
    ("[ar:Someone]\n" + SYNCED + "\n\nçà et là", False, PLAIN + "\n\nçà et là"),
    (PLAIN + "\n\nçà et là", False, None),
])
def test_what_each_kind_of_file_holds(  # noqa: F811
    qt_app, track, service, tmp_path, document, synced, written,  # noqa: F811
):
    """An .lrc is the document as it is stored. A .txt is only its words."""
    vm = _vm(qt_app, track, service, stored=document)
    exported, failed = _outcomes(vm)
    target = tmp_path / "some #1 song"

    vm.exportLyricsFor(int(track.id), QUrl.fromLocalFile(str(target)).toString(), synced)

    assert target.read_bytes().decode("utf-8") == (written or document) + "\n"
    assert (exported, failed) == ([str(target)], [])
    # The next dialog opens where this one ended.
    assert Path(QUrl(vm.suggestedExportFile(synced)).toLocalFile()).parent == tmp_path


def test_the_export_stays_with_the_track_it_was_opened_on(qt_app, track, service, db, tmp_path):  # noqa: F811
    vm = _vm(qt_app, track, service, stored=SYNCED)
    other = db.session.query(Track).order_by(Track.id).offset(1).first()
    service.save(int(other.id), "theirs", SOURCE_SEARCH, write_tag=False)
    vm._test_player._current_track = other
    vm._test_player.current_track_changed.emit()

    vm.exportLyricsFor(int(track.id), str(tmp_path / "mine.lrc"), True)

    assert (tmp_path / "mine.lrc").read_text(encoding="utf-8") == SYNCED + "\n"


def test_a_file_that_cannot_be_written_is_reported(qt_app, track, service, tmp_path):  # noqa: F811
    vm = _vm(qt_app, track, service, stored=SYNCED)
    exported, failed = _outcomes(vm)
    vm.exportLyricsFor(int(track.id), str(tmp_path / "missing" / "song.lrc"), True)
    assert exported == []
    assert len(failed) == 1


def test_lyrics_that_are_gone_leave_an_existing_file_alone(qt_app, track, service, tmp_path):  # noqa: F811
    vm = _vm(qt_app, track, service)
    exported, failed = _outcomes(vm)
    target = tmp_path / "song.txt"
    target.write_text("already here")
    vm.exportLyricsFor(int(track.id), str(target), False)
    assert target.read_text() == "already here"
    assert exported == [] and len(failed) == 1
