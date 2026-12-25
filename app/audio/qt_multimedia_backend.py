"""Adapt Kroma's track, gain and output preferences to the native Qt controller."""
from pathlib import Path
import sys

from PySide6.QtCore import QObject, QPluginLoader, Signal, QMetaObject, Q_ARG, Q_RETURN_ARG
from PySide6.QtMultimedia import QMediaDevices, QMediaPlayer

from app.audio.gain import db_to_linear
from app.models.track import Track
from app.services.audio_import_service import AudioImportService
from app.utils.library_paths import BACKING_CATEGORY, DEFAULT_CATEGORY


# The stored value meaning "whatever the system is currently using". Not a
# device id, so it can never collide with one.
SYSTEM_DEFAULT_DEVICE = ""


def device_id(device) -> str:
    """A :class:`QAudioDevice`'s id as text.

    Qt hands the id back as a ``QByteArray``; everything above this module —
    settings, the view models — deals in strings.
    """
    return bytes(device.id()).decode("utf-8", "replace")


def resolve_output_device(devices, wanted_id: str, wanted_name: str):
    """Find the pinned device in *devices*, or ``None`` for the system default.

    Matched by id first and by description second, because a Bluetooth id
    carries the profile index it was connected under —
    ``bluez_output.66_78_14_B3_3A_24.1`` — and that index changes when the
    headphones reconnect. Falling through to the name is what lets the same
    pair of headphones be recognised as the ones that were pinned.

    ``None`` means "use the system default", which is both the unpinned case and
    the answer when a pinned device is not here right now. The caller keeps the
    preference either way, so the device is picked up again when it returns.
    """
    if wanted_id == SYSTEM_DEFAULT_DEVICE:
        return None

    for device in devices:
        if device_id(device) == wanted_id:
            return device

    if wanted_name:
        for device in devices:
            if device.description() == wanted_name:
                return device

    return None


def _load_controller(parent: QObject) -> QObject:
    frozen = getattr(sys, "frozen", False)
    base = Path(sys._MEIPASS) if frozen else Path(__file__).resolve().parents[2] / "build"
    filename = "kroma_playback.dll" if sys.platform == "win32" else "kroma_playback.so"
    path = base / "playback-runtime" / filename
    loader = QPluginLoader(str(path), parent)
    factory = loader.instance()
    if factory is None:
        hint = "Reinstall Kroma Player." if frozen else "Run python scripts/build-playback."
        raise RuntimeError(f"Cannot load {path}: {loader.errorString()}. {hint}")
    # PySide needs an explicit return type for a plugin's QObject* slots.
    return QMetaObject.invokeMethod(factory, "create", Q_RETURN_ARG(QObject), Q_ARG(QObject, parent))


class QtMultimediaBackend(QObject):
    """Python API for the two-deck C++ playback controller."""

    position_changed = Signal(float)
    track_finished = Signal()
    playback_error = Signal(str)
    playback_state_changed = Signal(bool)
    output_devices_changed = Signal()

    def __init__(self):
        super().__init__()
        self.current_track = None
        self._device_id = SYSTEM_DEFAULT_DEVICE
        self._device_name = ""
        self._controller = _load_controller(self)
        # PySide invalidates audioOutput() when its player wrapper goes away,
        # even though both native objects are still owned by the controller.
        self._players = self._controller.findChildren(QMediaPlayer)
        self._controller.positionChanged.connect(self.position_changed)
        self._controller.playbackStateChanged.connect(self.playback_state_changed)
        self._controller.trackFinished.connect(self.track_finished)
        self._controller.playbackError.connect(self.playback_error)

        self._media_devices = QMediaDevices(self)
        self._media_devices.audioOutputsChanged.connect(self._on_audio_outputs_changed)
        self._apply_output_device()

    # ------------------------------------------------------------------
    # Output device
    # ------------------------------------------------------------------

    @property
    def output_device_id(self) -> str:
        """The pinned device's id, or ``""`` when following the system default.

        What was *asked for*, not what is in use — the two differ while a pinned
        device is disconnected. See :attr:`active_output_device_id`.
        """
        return self._device_id

    @property
    def output_device_name(self) -> str:
        """The pinned device's description, kept for the reconnect match."""
        return self._device_name

    @property
    def active_output_device_id(self) -> str:
        """The id of the device audio is actually coming out of."""
        return device_id(self.audio_output.device())

    @property
    def active_output_device_name(self) -> str:
        """The description of the device audio is actually coming out of."""
        return self.audio_output.device().description()

    @property
    def output_device_available(self) -> bool:
        """Whether the pinned device is here. Trivially true with none pinned."""
        if self._device_id == SYSTEM_DEFAULT_DEVICE:
            return True
        return resolve_output_device(
            QMediaDevices.audioOutputs(), self._device_id, self._device_name
        ) is not None

    def available_output_devices(self) -> list:
        """Every output device Qt can see, in Qt's order."""
        return list(QMediaDevices.audioOutputs())

    def set_output_device(self, device_id_: str, device_name: str = "") -> None:
        """Pin playback to a device, or to the system default with ``""``.

        Takes effect on whatever is playing rather than on the next track: this
        is chosen by ear, with something audible, and a setting that only
        applied later would be untestable by the person setting it.
        """
        self._device_id = device_id_ or SYSTEM_DEFAULT_DEVICE
        self._device_name = device_name or ""
        if self._apply_output_device():
            self.output_devices_changed.emit()

    def _on_audio_outputs_changed(self) -> None:
        """The machine's output devices changed under us.

        Re-resolving covers both directions at once: a pinned device that has
        gone hands playback to the system default, and one that comes back takes
        it again. With nothing pinned this is what follows the default around.
        """
        self._apply_output_device()
        # Emitted whether or not the active device moved: the *list* changed,
        # and anything showing it — the settings picker — is looking at it now.
        self.output_devices_changed.emit()

    def _apply_output_device(self) -> bool:
        """Point both decks at the resolved device. The only caller of setDevice.

        Both, always. The decks trade places at the end of a crossfade, so an
        output device set on one of them is a device that lasts until the next
        instrumental toggle.

        Returns whether anything moved.
        """
        target = resolve_output_device(
            QMediaDevices.audioOutputs(), self._device_id, self._device_name
        )
        if target is None:
            target = QMediaDevices.defaultAudioOutput()
        elif device_id(target) != self._device_id:
            # Found by description, so this is the pinned device back under a new
            # profile id. Adopt the new id: matching by name is the fallback, and
            # leaving the stale one stored would keep it the only thing working.
            self._device_id = device_id(target)

        return self._controller.setDevice(target)

    @property
    def current_category(self) -> str:
        return BACKING_CATEGORY if self._controller.isBacking() else DEFAULT_CATEGORY

    @property
    def player(self) -> QMediaPlayer:
        return QMetaObject.invokeMethod(self._controller, "player", Q_RETURN_ARG(QObject))

    @property
    def audio_output(self):
        return self.player.audioOutput()

    def load(self, track: Track, category: str = DEFAULT_CATEGORY, leveling_db: float = 0.0) -> None:
        """Open *track*, at its own gain and *leveling_db* on top, from the first sample."""
        path = AudioImportService.resolve_track(track, category)
        self.current_track = track
        gain = db_to_linear((getattr(track, "gain_db", 0.0) or 0.0) + leveling_db)
        self._controller.load(str(path), category == BACKING_CATEGORY, gain)

    def crossfade_to(self, category: str) -> None:
        if self.current_track is None:
            return
        path = AudioImportService.resolve_track(self.current_track, category)
        if path.exists():
            self._controller.switchVariant(str(path), category == BACKING_CATEGORY)

    def play(self) -> None:
        self._controller.play()

    def pause(self) -> None:
        self._controller.pause()

    def resume(self) -> None:
        self._controller.play()

    def stop(self) -> None:
        self._controller.stop()

    def clear(self) -> None:
        self.current_track = None
        self._controller.clear()

    def seek(self, seconds: float) -> None:
        self._controller.seek(seconds)

    def set_volume(self, volume: float) -> None:
        self._controller.setVolume(volume)

    def set_backing_gain_db(self, decibels: float) -> None:
        self._controller.setBackingGain(db_to_linear(decibels))

    def set_track_gain_db(self, decibels: float) -> None:
        self._controller.setTrackGain(db_to_linear(decibels))

    def get_position(self) -> float:
        return self._controller.position()

    def is_playing(self) -> bool:
        return self._controller.isPlaying()
