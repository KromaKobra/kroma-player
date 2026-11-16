"""Importing an instrumental for one track.

An instrumental is not a track. It is a second file for a track the library
already has: the same recording without vocals, stored in ``bt/`` under the
mix's own id. That identity is the whole design — nothing pairs the two files
except their name, so nothing can get out of step, and there is no row, no
metadata and no search anywhere in it.

Which is why this moved off the import screen. There it was a mode over a whole
matched batch, so every file had to be searched online first just to work
out which library track it belonged to: a network round trip to answer a
question the user could already answer, and a batch of guesses where one
certainty would do. On the edit page the track is simply the one on screen.

Three things are then required of the file, and all three are tested here
against real audio rather than a stub, because all three are claims about what
ends up on disk:

* it is the same length as the mix, or the mid-playback toggle is not seamless;
* it is Opus, whatever it arrived as;
* it carries no tags at all.

The last one is the one that was quietly untrue: `ensure_opus` strips tags on
the paths that re-encode, but copies an already-Opus source verbatim — which is
exactly what a user handing over an instrumental they exported themselves has.
"""
from __future__ import annotations

import subprocess
import sys
from pathlib import Path

import pytest

from tests.fakes.providers import INSTRUMENTAL, FakeAudio, FakeRegistry, held_id
from mutagen.oggopus import OggOpus

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.events.event_bus import EventBus  # noqa: E402
from app.importer.tagging import strip_opus_tags  # noqa: E402
from app.services.backing_track_service import BackingTrackService  # noqa: E402
from app.utils.binaries import ffmpeg_path  # noqa: E402
from app.utils.library_paths import track_path  # noqa: E402
from app.utils.proc import no_window  # noqa: E402

FFMPEG = ffmpeg_path()
needs_ffmpeg = pytest.mark.skipif(
    not FFMPEG, reason="ffmpeg is not available; it ships in release builds"
)

TRACK_ID = 0x2A


def _tone(path: Path, seconds: float, codec: str) -> Path:
    """Write a silent test file of an exact length in the requested codec."""
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            FFMPEG or "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo",
            "-t", f"{seconds}", "-c:a", codec, str(path),
        ],
        check=True, capture_output=True, **no_window(),
    )
    return path


@pytest.fixture
def vault(isolated_library_root):
    """A vault with one track's mix in it, so there is something to match."""
    return isolated_library_root


@pytest.fixture
def mix(vault):
    path = track_path(TRACK_ID)
    path.parent.mkdir(parents=True, exist_ok=True)
    return _tone(path, 3.0, "libopus")


@pytest.fixture
def backing(vault):
    return BackingTrackService(EventBus())


# -- the pairing ----------------------------------------------------------


def test_the_instrumental_takes_the_mixs_own_filename(backing):
    """The only thing that pairs the two files, so it is worth asserting.

    Same shard, same id, same extension — one hex name in two trees. Nothing
    else records the relationship, which is what makes it impossible to have a
    stale one.
    """
    assert backing.path(TRACK_ID).name == track_path(TRACK_ID).name
    assert backing.path(TRACK_ID) != track_path(TRACK_ID)
    assert backing.path(TRACK_ID).suffix == ".opus"


# -- what lands on disk ---------------------------------------------------


@needs_ffmpeg
def test_a_matching_file_is_installed_as_the_instrumental(backing, mix, tmp_path):
    source = _tone(tmp_path / "instrumental.opus", 3.0, "libopus")

    installed = backing.import_file(TRACK_ID, source)

    assert installed == backing.path(TRACK_ID)
    assert installed.exists()
    assert backing.has(TRACK_ID)


@needs_ffmpeg
def test_any_format_arrives_as_opus(backing, mix, tmp_path):
    """No web search, no metadata lookup — just a transcode."""
    source = _tone(tmp_path / "instrumental.flac", 3.0, "flac")

    installed = backing.import_file(TRACK_ID, source)

    assert installed is not None
    assert installed.suffix == ".opus"
    assert OggOpus(str(installed)).info.length == pytest.approx(3.0, abs=0.05)


@needs_ffmpeg
def test_an_instrumental_arrives_with_no_metadata_at_all(backing, mix, tmp_path):
    """The mix holds the metadata. A second copy here could only go stale.

    An already-Opus source is the case that matters: `ensure_opus` copies it
    verbatim, so without an explicit strip its tags would ride into the vault.
    """
    source = _tone(tmp_path / "tagged.opus", 3.0, "libopus")
    tagged = OggOpus(str(source))
    tagged.add_tags() if tagged.tags is None else None
    tagged["TITLE"] = ["Someone else's title"]
    tagged["ARTIST"] = ["Someone else"]
    tagged["ALBUM"] = ["Some album"]
    tagged.save()
    assert OggOpus(str(source)).tags, "the fixture failed to tag anything"

    installed = backing.import_file(TRACK_ID, source)

    assert installed is not None
    assert not OggOpus(str(installed)).tags, "the instrumental kept its tags"


@needs_ffmpeg
def test_strip_leaves_the_audio_alone(tmp_path):
    """Tags go; the stream does not get re-encoded on the way past."""
    path = _tone(tmp_path / "a.opus", 2.0, "libopus")
    audio = OggOpus(str(path))
    audio.add_tags() if audio.tags is None else None
    audio["TITLE"] = ["x"]
    audio.save()
    before = OggOpus(str(path)).info.length

    strip_opus_tags(path)

    assert not OggOpus(str(path)).tags
    assert OggOpus(str(path)).info.length == pytest.approx(before, abs=0.001)


# -- the length rule ------------------------------------------------------


@needs_ffmpeg
def test_a_different_length_file_is_refused(backing, mix, tmp_path):
    """The toggle happens mid-playback; a drifting instrumental is unusable."""
    source = _tone(tmp_path / "too-long.opus", 4.0, "libopus")

    with pytest.raises(ValueError, match="length"):
        backing.import_file(TRACK_ID, source)

    assert not backing.path(TRACK_ID).exists(), "a refused file was installed anyway"
    assert not backing.has(TRACK_ID)


@needs_ffmpeg
def test_a_missing_file_is_refused_before_anything_is_written(backing, mix, tmp_path):
    with pytest.raises(FileNotFoundError):
        backing.import_file(TRACK_ID, tmp_path / "nope.opus")
    assert not backing.path(TRACK_ID).exists()


@needs_ffmpeg
def test_a_stopped_import_leaves_the_vault_untouched(backing, mix, tmp_path):
    """Same boundary contract as every other import — see `stash.StopCheck`."""
    source = _tone(tmp_path / "instrumental.opus", 3.0, "libopus")

    assert backing.import_file(TRACK_ID, source, lambda: True) is None
    assert not backing.path(TRACK_ID).exists()
    assert not backing.has(TRACK_ID)


# -- the edit page's end of it --------------------------------------------


def _pump_until(qt_app, predicate, timeout: float = 15.0) -> bool:
    import time

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        qt_app.processEvents()
        if predicate():
            return True
        time.sleep(0.005)
    return False


@pytest.fixture
def edit_vm(qt_app, db, event_bus, backing):
    from app.models.track import Artist, Track
    from app.repositories.artist_repository import ArtistRepository
    from app.repositories.genre_repository import GenreRepository
    from app.repositories.track_repository import TrackRepository
    from app.services.track_service import TrackService
    from app.viewmodels.track_edit_view_model import TrackEditViewModel

    artist = Artist(name="Someone")
    db.session.add(artist)
    db.session.flush()
    track = Track(title="A Song", duration_seconds=3, artists=[artist])
    db.session.add(track)
    db.session.commit()

    service = TrackService(
        TrackRepository(db.session),
        ArtistRepository(db.session),
        GenreRepository(db.session),
        event_bus,
    )
    model = TrackEditViewModel(
        service, backing, registry=FakeRegistry(audio=FakeAudio()),
    )
    model.load(track.id)
    assert model.hasTrack
    return model


def test_the_button_has_nothing_to_offer_without_a_track(qt_app, backing, db, event_bus):
    from app.repositories.artist_repository import ArtistRepository
    from app.repositories.genre_repository import GenreRepository
    from app.repositories.track_repository import TrackRepository
    from app.services.track_service import TrackService
    from app.viewmodels.track_edit_view_model import TrackEditViewModel

    service = TrackService(
        TrackRepository(db.session),
        ArtistRepository(db.session),
        GenreRepository(db.session),
        event_bus,
    )
    model = TrackEditViewModel(service, backing)

    assert model.hasInstrumental is False
    model.importInstrumental("/music/anything.opus")
    assert model.isImportingInstrumental is False, "started without a track open"


@needs_ffmpeg
def test_the_edit_page_imports_one_and_says_so(qt_app, edit_vm, backing, tmp_path):
    """The whole feature, end to end, off the UI thread."""
    track_id = edit_vm.trackId
    _tone(track_path(track_id), 3.0, "libopus")          # the mix
    source = _tone(tmp_path / "instrumental.flac", 3.0, "flac")

    assert edit_vm.hasInstrumental is False

    imported: list[int] = []
    edit_vm.instrumental_imported.connect(imported.append)
    edit_vm.importInstrumental(str(source))

    assert edit_vm.isImportingInstrumental is True
    assert _pump_until(qt_app, lambda: not edit_vm.isImportingInstrumental)

    assert imported == [track_id]
    assert edit_vm.hasInstrumental is True
    assert backing.path(track_id).exists()
    assert not OggOpus(str(backing.path(track_id))).tags


def test_the_button_is_on_the_edit_page_and_follows_the_track(qt_app, tmp_path):
    """The feature's surface, on the real loaded GUI.

    `test_gui_packages` loads this same window but cannot catch a mistake here:
    a misspelt property is not a QML error, it is `undefined`, and the button
    would simply sit there in its default state forever. This drives the view
    model and watches the button answer.
    """
    from PySide6.QtCore import QObject, QUrl
    from PySide6.QtQml import QQmlApplicationEngine

    from app.artwork.cover_provider import CoverImageProvider
    from app.artwork.local_art_provider import LocalArtImageProvider
    from app.gui.gui_paths import bundled_gui_root
    from app.main import CONTEXT_PROPERTIES, _register_qml_types
    from app.models.track import Artist, Track
    from app.utils.library_paths import set_library_root

    vault = tmp_path / "venomvault"
    (vault / ".data").mkdir(parents=True)
    set_library_root(vault)

    from app.bootstrap import create_service_registry

    registry = create_service_registry()
    _register_qml_types(registry)

    directory = bundled_gui_root() / "nocturne"
    engine = QQmlApplicationEngine()
    engine.addImageProvider(
        "cover", CoverImageProvider(registry.get_service("cover_store"))
    )
    engine.addImageProvider("localart", LocalArtImageProvider())
    context = engine.rootContext()
    for qml_name, service in CONTEXT_PROPERTIES.items():
        context.setContextProperty(qml_name, registry.get_service(service))
    engine.addImportPath(str(directory))
    engine.load(QUrl.fromLocalFile(str(directory / "main.qml")))

    roots = engine.rootObjects()
    assert roots, "the GUI failed to load"
    qt_app.processEvents()

    button = roots[0].findChild(QObject, "importInstrumentalButton")
    assert button is not None, "the instrumental button is gone or renamed"

    def state():
        qt_app.processEvents()
        return button.property("text"), button.property("enabledAction")

    edit = registry.get_service(CONTEXT_PROPERTIES["editVM"])
    session = registry.get_service("db_session")
    artist = Artist(name="Someone")
    session.add(artist)
    session.flush()
    track = Track(title="A Song", duration_seconds=3, artists=[artist])
    session.add(track)
    session.commit()

    edit.load(track.id)
    text, enabled = state()
    assert text.startswith("Import") and enabled is True, text

    registry.get_service("backing_track_service").mark_available(track.id)
    edit.instrumental_changed.emit()
    text, enabled = state()
    assert text.startswith("Replace"), f"an existing instrumental is not shown: {text}"

    def find_item(name):
        # A Repeater's delegates are children of its parent *item*, not QObject
        # children of anything `findChild` walks — so walk the item tree.
        stack = [roots[0].contentItem()]
        while stack:
            item = stack.pop()
            if item.objectName() == name:
                return item
            stack.extend(item.childItems())
        return None

    # No plugin, no way to fetch one: the row and its button are not drawn.
    assert find_item("fetchInstrumentalButton") is None

    # An enabled audio source that can fetch instrumentals brings both.
    from tests.fakes.providers import FakeAudio, FakeRegistry, use_registry

    use_registry(edit, FakeRegistry(audio=FakeAudio()))
    for _ in range(5):
        qt_app.processEvents()
    fetch = find_item("fetchInstrumentalButton")
    assert fetch is not None, "the fetch button is gone or renamed"
    assert fetch.property("text") == "Fetch"
    assert fetch.property("enabledAction") is False, "enabled with no id typed"

    del engine


@needs_ffmpeg
def test_a_rejected_file_is_explained_not_swallowed(qt_app, edit_vm, backing, tmp_path):
    track_id = edit_vm.trackId
    _tone(track_path(track_id), 3.0, "libopus")
    source = _tone(tmp_path / "wrong.opus", 5.0, "libopus")

    complaints: list[str] = []
    edit_vm.error_occurred.connect(complaints.append)
    edit_vm.importInstrumental(str(source))

    assert _pump_until(qt_app, lambda: not edit_vm.isImportingInstrumental)
    assert len(complaints) == 1 and "length" in complaints[0]
    assert edit_vm.hasInstrumental is False


# -- fetching one from an audio source -------------------------------------
#
# A separate upload of an instrumental is almost never the mix's length to the
# frame, so a fetched one is installed whatever its length. The file import
# keeps its rule; only the caller that asks for it gets the exception.

VIDEO_ID = "Xq7Lm2Pz9Ka"


@needs_ffmpeg
def test_a_mismatched_file_is_refused_by_default(backing, mix, tmp_path):
    source = _tone(tmp_path / "longer.opus", 3.5, "libopus")

    with pytest.raises(ValueError, match="length"):
        backing.import_file(TRACK_ID, source)
    assert not backing.has(TRACK_ID)


@needs_ffmpeg
def test_a_mismatched_file_is_installed_when_the_length_is_not_asked_for(
    backing, mix, tmp_path
):
    source = _tone(tmp_path / "longer.opus", 3.5, "libopus")
    tagged = OggOpus(str(source))
    tagged.add_tags() if tagged.tags is None else None
    tagged["TITLE"] = ["Someone else's title"]
    tagged.save()

    installed = backing.import_file(TRACK_ID, source, match_length=False)

    assert installed == backing.path(TRACK_ID)
    assert backing.has(TRACK_ID)
    assert OggOpus(str(installed)).info.length == pytest.approx(3.5, abs=0.05)
    assert not OggOpus(str(installed)).tags


def test_without_an_audio_source_the_fetch_is_refused(backing):
    """No plugin that can fetch an instrumental is a refusal, never a free pass."""
    from app.importer.import_workers import InstrumentalFetchWorker

    worker = InstrumentalFetchWorker(TRACK_ID, INSTRUMENTAL, VIDEO_ID, backing, FakeRegistry())
    failures: list[str] = []
    finished: list = []
    worker.failed.connect(failures.append)
    worker.finished.connect(lambda *args: finished.append(args))
    worker.run()

    assert failures == ["No enabled plugin can fetch an instrumental from that"]
    assert finished == []
    assert not backing.has(TRACK_ID)


def _source_with_audio(tmp_path, seconds: float):
    """An audio source whose fetch writes a tone where the plugin would."""
    tone = _tone(tmp_path / "fetched.opus", seconds, "libopus")
    return FakeAudio(source_file=tone)


@needs_ffmpeg
def test_the_worker_installs_what_it_fetched(backing, mix, tmp_path):
    from app.importer import import_workers

    audio = _source_with_audio(tmp_path, 3.4)
    worker = import_workers.InstrumentalFetchWorker(
        TRACK_ID, INSTRUMENTAL, VIDEO_ID, backing, FakeRegistry(audio=audio),
    )
    finished: list = []
    worker.finished.connect(lambda *args: finished.append(args))
    worker.run()

    assert finished == [(TRACK_ID, INSTRUMENTAL, VIDEO_ID)]
    assert audio.calls == [("instrumental", {INSTRUMENTAL: VIDEO_ID})]
    assert backing.has(TRACK_ID)


@needs_ffmpeg
def test_the_edit_page_fetches_one_and_records_the_id(
    qt_app, edit_vm, backing, db, tmp_path
):
    """End to end, off the UI thread — and nothing else staged is lost."""
    from app.models.track import Track

    edit_vm._registry.audio = _source_with_audio(tmp_path, 3.4)
    track_id = edit_vm.trackId
    _tone(track_path(track_id), 3.0, "libopus")          # the mix

    edit_vm.title = "Still typing"

    imported: list[int] = []
    edit_vm.instrumental_imported.connect(imported.append)
    edit_vm.fetchInstrumental(f"https://fake.example/watch?v={VIDEO_ID}")

    assert edit_vm.isFetchingInstrumental is True
    assert edit_vm.isImportingInstrumental is True
    assert _pump_until(qt_app, lambda: not edit_vm.isImportingInstrumental)

    assert imported == [track_id]
    assert edit_vm.hasInstrumental is True
    assert edit_vm.isFetchingInstrumental is False
    db.session.expire_all()
    assert held_id(db.session.get(Track, track_id), INSTRUMENTAL) == VIDEO_ID
    # The id settled, the title did not.
    field = next(f for f in edit_vm.externalIdFields if f["key"] == INSTRUMENTAL)
    assert field["saved"] == VIDEO_ID
    assert edit_vm.title == "Still typing"
    assert edit_vm.isDirty is True


def test_a_fetch_needs_an_id(qt_app, edit_vm):
    complaints: list[str] = []
    edit_vm.error_occurred.connect(complaints.append)

    edit_vm.fetchInstrumental("")
    edit_vm.fetchInstrumental("not a video")

    assert edit_vm.isImportingInstrumental is False
    assert complaints == [
        "Enter the instrumental's Fake instrumental id first",
        "“not a video” is not a valid Fake instrumental id",
    ]


def test_the_fetch_is_only_offered_when_something_can_do_it(qt_app, edit_vm):
    assert edit_vm.canFetchInstrumental is True

    edit_vm._registry.set(audio=None)

    assert edit_vm.canFetchInstrumental is False


# -- making one with a plugin ----------------------------------------------
#
# The backing-tracks queue. An enabled plugin that makes instrumentals is handed
# a copy of each mix in turn, never the vault's own file, and what it writes is
# installed under the same length rule as a file the user picked: a made
# instrumental is the mix with something taken out, so unlike a fetched one it
# has no excuse for being any other length.

from tests.fakes.providers import FakeInstrumentalMaker  # noqa: E402


@pytest.fixture
def maker():
    return FakeInstrumentalMaker()


def _track_service(db, event_bus):
    from app.repositories.artist_repository import ArtistRepository
    from app.repositories.genre_repository import GenreRepository
    from app.repositories.track_repository import TrackRepository
    from app.services.track_service import TrackService

    return TrackService(
        TrackRepository(db.session),
        ArtistRepository(db.session),
        GenreRepository(db.session),
        event_bus,
    )


@pytest.fixture
def queue(qt_app, db, event_bus, backing, maker):
    """The queue over the seeded library — track 1 is "Track 00000", and so on."""
    from app.viewmodels.backing_track_view_model import BackingTrackViewModel

    model = BackingTrackViewModel(
        _track_service(db, event_bus), backing, FakeRegistry(instrumental=maker),
    )
    yield model
    model.shutdown()


def _column(model, role):
    return [model.data(model.index(row), role) for row in range(model.rowCount())]


def _states(model):
    from app.viewmodels.backing_track_view_model import ROLE_STATE

    return _column(model, ROLE_STATE)


def _messages(model):
    from app.viewmodels.backing_track_view_model import ROLE_MESSAGE

    return _column(model, ROLE_MESSAGE)


def _finished(qt_app, model) -> bool:
    return _pump_until(qt_app, lambda: not model.isRunning
                       and model.completedCount == model.jobCount)


def test_enqueue_skips_what_is_covered_queued_or_not_a_track(queue, backing):
    from app.viewmodels.backing_track_view_model import ROLE_TRACK_ID

    backing.mark_available(2)

    queue.enqueue([1, 1, 2, 0, -3, 0x10000, "x", None, 5000, "3"])

    assert _column(queue, ROLE_TRACK_ID) == [1, 3]
    queue.enqueue([3, 1])
    assert queue.jobCount == 2, "a queued track was queued twice"


@needs_ffmpeg
def test_jobs_run_one_at_a_time_and_say_how_far_they_are(qt_app, queue, maker):
    import threading

    for track_id in (1, 2):
        _tone(track_path(track_id), 3.0, "libopus")
    maker.gate = threading.Event()
    queue.enqueue([1, 2])

    queue.generate()

    assert _pump_until(qt_app, lambda: queue.activeStage == "Separating")
    assert queue.isRunning
    assert (queue.activeTitle, queue.activeProgress) == ("Track 00000", 40)
    assert _states(queue) == ["running", "queued"]
    assert len(maker.calls) == 1, "the second started while the first ran"

    maker.gate.set()
    assert _finished(qt_app, queue)
    assert _states(queue) == ["done", "done"]
    assert [call[3] for call in maker.calls] == ["Track 00000", "Track 00001"]


@needs_ffmpeg
def test_what_the_plugin_made_is_installed_in_bt_and_announced(qt_app, queue, backing, maker):
    from app.utils.library_paths import library_root

    mix = _tone(track_path(1), 3.0, "libopus")
    added: list[int] = []
    backing._event_bus.subscribe("backing_track.added", added.append)
    queue.enqueue([1])

    queue.generate()

    assert _finished(qt_app, queue)
    assert _states(queue) == ["done"]
    assert backing.has(1) and backing.path(1).exists()
    assert added == [1]
    assert not OggOpus(str(backing.path(1))).tags

    source, duration, output, title, artist = maker.calls[0]
    assert isinstance(duration, float)
    assert duration == pytest.approx(backing.mix_duration(1))
    # A copy, outside the vault, and gone again with the request.
    assert not source.is_relative_to(library_root())
    assert maker.inputs == [mix.read_bytes()]
    assert not source.exists() and not output.exists()
    assert (title, artist) == ("Track 00000", "Artist 000")


@needs_ffmpeg
def test_an_instrumental_of_the_wrong_length_is_refused(qt_app, queue, backing, maker):
    _tone(track_path(1), 3.0, "libopus")
    maker.seconds = 4.0
    queue.enqueue([1])

    queue.generate()

    assert _finished(qt_app, queue)
    assert _states(queue) == ["failed"]
    assert "length" in _messages(queue)[0]
    assert not backing.has(1), "a refused file was installed anyway"


@needs_ffmpeg
def test_a_plugin_error_fails_the_job_with_its_message(qt_app, queue, backing, maker):
    from app.plugins.process import PluginError

    _tone(track_path(1), 3.0, "libopus")
    maker.error = PluginError("PyTorch is not installed in this interpreter")
    queue.enqueue([1])

    queue.generate()

    assert _finished(qt_app, queue)
    assert _states(queue) == ["failed"]
    assert _messages(queue) == ["PyTorch is not installed in this interpreter"]
    assert queue.failedCount == 1
    assert not backing.has(1)


@needs_ffmpeg
def test_cancel_stops_the_running_job_and_the_queued_ones(qt_app, queue, backing, maker):
    import threading

    for track_id in (1, 2):
        _tone(track_path(track_id), 3.0, "libopus")
    maker.gate = threading.Event()
    queue.enqueue([1, 2])
    queue.generate()
    assert _pump_until(qt_app, lambda: queue.activeStage == "Separating")

    queue.cancel()

    assert _states(queue)[1] == "cancelled", "queued work went on being claimed"
    assert _pump_until(qt_app, lambda: not queue.isRunning)
    assert _states(queue) == ["cancelled", "cancelled"]
    assert len(maker.calls) == 1
    assert not backing.has(1)


def test_without_a_maker_nothing_is_available_and_generate_says_why(
    qt_app, db, event_bus, backing
):
    from app.viewmodels.backing_track_view_model import NO_MAKER, BackingTrackViewModel

    model = BackingTrackViewModel(_track_service(db, event_bus), backing, FakeRegistry())
    errors: list[str] = []
    model.error_occurred.connect(errors.append)
    model.enqueue([1])

    model.generate()

    assert (model.available, model.makerName) == (False, "")
    assert errors == [NO_MAKER]
    assert _states(model) == ["queued"], "the work was dropped rather than kept"
    assert not model.isRunning


def test_availability_follows_the_plugins(qt_app, queue):
    seen: list[bool] = []
    queue.availability_changed.connect(lambda: seen.append(queue.available))
    assert (queue.available, queue.makerName) == (True, "Fake Maker")

    queue._registry.set(instrumental=None)

    assert seen == [False]
    assert queue.makerName == ""


def _check(qt_app, model) -> None:
    assert _pump_until(qt_app, lambda: not model.isCheckingStatus)


def test_the_status_is_the_plugins_own_answer(qt_app, queue, maker):
    maker.ready, maker.message = False, "PyTorch is not installed in this interpreter"

    queue.checkStatus()
    assert queue.isCheckingStatus
    _check(qt_app, queue)
    assert (queue.statusReady, queue.status) == (
        False, "PyTorch is not installed in this interpreter")

    # Not ready is no answer: whatever was wrong may just have been fixed.
    maker.ready, maker.message = True, "Ready — cuda, cpu"
    queue.checkStatusIfNeeded()
    _check(qt_app, queue)
    assert (queue.statusReady, queue.status) == (True, "Ready — cuda, cpu")

    # Ready, and nothing has moved since: not asked again.
    queue.checkStatusIfNeeded()
    assert maker.status_calls == 2


def test_a_change_to_the_plugins_makes_the_status_stale_but_keeps_it(qt_app, queue, maker):
    maker.message = "Ready — cpu"
    queue.checkStatus()
    _check(qt_app, queue)

    queue._registry.changed.emit()

    assert queue.status == "Ready — cpu", "the last answer was thrown away"
    queue.checkStatusIfNeeded()
    _check(qt_app, queue)
    assert maker.status_calls == 2


def test_a_status_that_fails_is_shown_as_not_ready(qt_app, queue, maker):
    from app.plugins.process import PluginCrashed

    maker.status_error = PluginCrashed("Fake Maker stopped unexpectedly")

    queue.checkStatus()
    _check(qt_app, queue)

    assert (queue.statusReady, queue.status) == (False, "Fake Maker stopped unexpectedly")


# -- the provider, on its own -----------------------------------------------


class _Host:
    """Answers every call with *answer*, or raises it."""

    def __init__(self, answer) -> None:
        self.answer = answer
        self.asked: list = []

    def call(self, plugin_id, method, params=None, **kwargs):
        self.asked.append((method, dict(params or {}), kwargs))
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer


def _provider(answer):
    from app.plugins.providers import InstrumentalMaker
    from tests.fakes.providers import FAKE_MANIFEST

    return InstrumentalMaker(_Host(answer), FAKE_MANIFEST)


def test_a_plugin_without_a_status_method_has_nothing_to_report():
    """The method is optional: METHOD_NOT_FOUND is an answer, not a failure."""
    from app.plugins.process import ERROR_METHOD_NOT_FOUND, PluginError

    missing = _provider(PluginError("Method not found: instrumental.status",
                                    ERROR_METHOD_NOT_FOUND))
    assert missing.status() == (True, "")

    with pytest.raises(PluginError):
        _provider(PluginError("boom", -32000)).status()

    assert _provider({"ready": False, "message": "Set it up"}).status() == (False, "Set it up")


def test_make_sends_the_copy_the_length_and_the_folder(tmp_path):
    output = tmp_path / "out"
    output.mkdir()
    made = output / "made.opus"
    made.write_bytes(b"x")
    provider = _provider({"file": str(made)})

    answer = provider.make(tmp_path / "mix.opus", 213.42, output, title="A Song", artist="Someone")

    assert answer == made.resolve()
    method, params, kwargs = provider.host.asked[0]
    assert method == "instrumental.make"
    assert params == {"input": str(tmp_path / "mix.opus"), "duration": 213.42,
                      "outputDir": str(output),
                      "track": {"title": "A Song", "artist": "Someone"}}
    assert kwargs["timeout"] is None, "a long job was given a deadline"
    assert kwargs["job_label"] == "Making a backing track of A Song"


def test_make_refuses_a_file_outside_the_folder_it_gave(tmp_path):
    from app.plugins.providers import UnsafeOutput

    output = tmp_path / "out"
    output.mkdir()
    elsewhere = tmp_path / "escaped.opus"
    elsewhere.write_bytes(b"x")

    with pytest.raises(UnsafeOutput):
        _provider({"file": str(elsewhere)}).make(tmp_path / "mix.opus", 3.0, output)


# -- the GUI's end of it ------------------------------------------------------


def _load_window(qt_app, tmp_path):
    """The real main.qml over the real backend, as the edit-page test loads it."""
    from PySide6.QtCore import QUrl
    from PySide6.QtQml import QQmlApplicationEngine

    from app.artwork.cover_provider import CoverImageProvider
    from app.artwork.local_art_provider import LocalArtImageProvider
    from app.gui.gui_paths import bundled_gui_root
    from app.main import CONTEXT_PROPERTIES, _register_qml_types
    from app.utils.library_paths import set_library_root

    vault = tmp_path / "venomvault"
    (vault / ".data").mkdir(parents=True)
    set_library_root(vault)

    from app.bootstrap import create_service_registry

    registry = create_service_registry()
    _register_qml_types(registry)

    directory = bundled_gui_root() / "nocturne"
    engine = QQmlApplicationEngine()
    engine.addImageProvider("cover", CoverImageProvider(registry.get_service("cover_store")))
    engine.addImageProvider("localart", LocalArtImageProvider())
    context = engine.rootContext()
    for qml_name, service in CONTEXT_PROPERTIES.items():
        context.setContextProperty(qml_name, registry.get_service(service))
    engine.addImportPath(str(directory))
    engine.load(QUrl.fromLocalFile(str(directory / "main.qml")))
    roots = engine.rootObjects()
    assert roots, "the GUI failed to load"
    qt_app.processEvents()
    return engine, roots[0], registry


def _find_item(window, name):
    """An item by objectName, through Repeater and Loader delegates too."""
    stack = [window.contentItem()]
    while stack:
        item = stack.pop()
        if item.objectName() == name:
            return item
        stack.extend(item.childItems())
    return None


def test_making_one_is_offered_only_when_a_plugin_makes_them(qt_app, tmp_path):
    """The row and the mic button, on the real window, with and without a maker.

    A misspelt property here is not a QML error, it is `undefined`, and the row
    would simply never appear — so the window is loaded and asked.
    """
    from PySide6.QtCore import QObject

    from app.models.track import Artist, Track
    from tests.fakes.providers import use_registry

    engine, window, registry = _load_window(qt_app, tmp_path)

    session = registry.get_service("db_session")
    artist = Artist(name="Someone")
    session.add(artist)
    session.flush()
    track = Track(title="A Song", duration_seconds=3, artists=[artist])
    session.add(track)
    session.commit()

    def table_of(obj):
        while obj is not None and obj.property("_menuTrackId") is None:
            obj = obj.parent()
        return obj

    rows = window.findChildren(QObject, "generateBackingRow")
    assert rows, "the Generate row is gone or renamed"
    row = next(r for r in rows if table_of(r).property("mode") != "search")
    table_of(row).setProperty("_menuTrackId", track.id)

    button = window.findChild(QObject, "backingButton")
    assert button is not None, "the mic button is gone or renamed"
    player = registry.get_service("player_view_model")
    player._current_track = track
    player.current_track_changed.emit()

    def state():
        for _ in range(3):
            qt_app.processEvents()
        return (row.property("offered"), button.property("enabledAction"),
                button.property("tooltip"))

    # The real plugin host, with nothing installed.
    assert state() == (False, False, "No backing track for this song")

    use_registry(registry.get_service("backing_track_view_model"),
                 FakeRegistry(instrumental=FakeInstrumentalMaker()))
    assert state() == (True, True, "Generate a backing track")

    del engine


PATH_PLUGIN = {
    "id": "test.paths",
    "name": "Paths",
    "version": "1.0.0",
    "api": 14,
    "backend": {"runtime": "python", "main": "main.py"},
    "provides": {"instrumentals": {}},
    "contributes": {"settings": {
        "program": {"type": "file", "label": "Program", "filters": ["Programs (*.exe)"]},
        "workdir": {"type": "folder", "label": "Working folder"},
    }},
}


def test_a_file_setting_is_a_path_picker_and_stores_a_path(qt_app, tmp_path, monkeypatch):
    import json

    from tests.fakes.plugin_env import isolate

    isolate(tmp_path, monkeypatch)
    checkout = tmp_path / "checkouts" / "paths"
    checkout.mkdir(parents=True)
    (checkout / "plugin.json").write_text(json.dumps(PATH_PLUGIN), encoding="utf-8")
    (checkout / "main.py").write_text("", encoding="utf-8")
    monkeypatch.setenv("KROMA_PLUGIN_DIR", str(checkout))

    engine, window, registry = _load_window(qt_app, tmp_path)
    host = registry.get_service("plugin_host")
    plugins = registry.get_service("plugins_view_model")
    try:
        assert host.set_enabled("test.paths", True) == ""
        for _ in range(5):
            qt_app.processEvents()

        program = _find_item(window, "pluginPathSetting:program")
        folder = _find_item(window, "pluginPathSetting:workdir")
        assert program is not None and folder is not None, "not drawn as path pickers"
        assert program.property("placeholder") == "No file selected"
        assert folder.property("placeholder") == "No folder selected"
        assert program.property("secondaryText") == ""
        form = plugins.plugins[0]["settings"]
        assert next(s for s in form if s["key"] == "program")["filters"] == ["Programs (*.exe)"]

        # What a picker hands back is a URL; what is stored, and sent, is a path.
        chosen = tmp_path / "bin" / "tool.exe"
        plugins.setSetting("test.paths", "program", chosen.as_uri())
        for _ in range(5):
            qt_app.processEvents()

        assert host.settings("test.paths")["program"] == str(chosen)
        program = _find_item(window, "pluginPathSetting:program")
        assert program.property("path") == str(chosen)
        assert program.property("secondaryText") == "Clear"
    finally:
        host.shutdown()
        del engine
