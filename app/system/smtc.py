"""Windows System Media Transport Controls for the main Qt window."""

from __future__ import annotations

import io
import logging
from contextlib import ExitStack
from datetime import timedelta
from functools import partial

from PySide6.QtCore import QObject, Qt, QThreadPool, QTimer, Signal, Slot

from app.artwork import LARGE_SIZE
from app.system import MediaControlsUnavailable

logger = logging.getLogger(__name__)

# Kroma's repeat modes and the names of MediaPlaybackAutoRepeatMode.
_AUTO_REPEAT = {"off": "NONE", "one": "TRACK", "all": "LIST"}


def _open_controls(window):
    # The desktop API needs an HWND. GetForCurrentView is for UWP apps.
    from winrt.windows import media
    from winrt.windows.media.interop import get_for_window

    return media, get_for_window(int(window.winId()))


def _thumbnail(data: bytes):
    """Make a Windows-readable stream on a worker, where store_async can block."""
    from PIL import Image
    from winrt.runtime import ApartmentType, init_apartment, uninit_apartment
    from winrt.windows.storage.streams import (
        DataWriter, InMemoryRandomAccessStream, RandomAccessStreamReference,
    )

    png = io.BytesIO()
    with Image.open(io.BytesIO(data)) as image:
        image.convert("RGB").save(png, format="PNG")

    init_apartment(ApartmentType.MULTI_THREADED)
    try:
        stream = InMemoryRandomAccessStream()
        writer = DataWriter(stream)
        writer.write_bytes(png.getvalue())
        writer.store_async().get()
        writer.detach_stream()
        stream.seek(0)
        return RandomAccessStreamReference.create_from_stream(stream)
    finally:
        uninit_apartment()


class SmtcService(QObject):
    """Mirror PlayerViewModel and deliver WinRT events on the Qt thread."""

    _button = Signal(str)
    _seek = Signal(object, float)
    _shuffle = Signal(bool)
    _repeat = Signal(str)
    _art_ready = Signal(str, object)

    def __init__(self, player, queue, cover_store):
        super().__init__()
        self._player = player
        self._queue = queue
        self._cover_store = cover_store
        self._controls = None
        self._track_id = None
        self._cleanup = ExitStack()
        self._timer = QTimer(self)
        self._timer.setInterval(5000)
        self._timer.timeout.connect(self._update_timeline)
        self._button.connect(self._on_button, Qt.ConnectionType.QueuedConnection)
        self._seek.connect(self._on_seek, Qt.ConnectionType.QueuedConnection)
        self._shuffle.connect(self._on_shuffle, Qt.ConnectionType.QueuedConnection)
        self._repeat.connect(self._on_repeat, Qt.ConnectionType.QueuedConnection)
        self._art_ready.connect(self._set_art, Qt.ConnectionType.QueuedConnection)

    def start(self, window) -> None:
        if self._controls is not None:
            return
        if window is None:
            raise MediaControlsUnavailable("SMTC requires a window")
        try:
            self._media, controls = _open_controls(window)
            self._controls = controls
            self._cleanup.callback(setattr, controls, "is_enabled", False)
            token = controls.add_button_pressed(self._button_pressed)
            self._cleanup.callback(controls.remove_button_pressed, token)
            token = controls.add_playback_position_change_requested(self._position_requested)
            self._cleanup.callback(controls.remove_playback_position_change_requested, token)
            token = controls.add_shuffle_enabled_change_requested(self._shuffle_requested)
            self._cleanup.callback(controls.remove_shuffle_enabled_change_requested, token)
            token = controls.add_auto_repeat_mode_change_requested(self._repeat_requested)
            self._cleanup.callback(controls.remove_auto_repeat_mode_change_requested, token)

            vm = self._player
            for signal, slot in (
                (vm.current_track_changed, self._update_track),
                (vm.is_playing_changed, self._update_state),
                (vm.duration_changed, self._update_timeline),
                (vm.seeked, self._update_timeline),
                (self._queue.countChanged, self._update_buttons),
                (vm.can_go_next_changed, self._update_buttons),
                (vm.shuffle_changed, self._update_modes),
                (vm.repeat_mode_changed, self._update_modes),
            ):
                self._cleanup.callback(QObject.disconnect, signal.connect(slot))
            self._update_track()
            # Windows asks for no change to a value that was never set.
            self._update_modes()
        except Exception as exc:
            self.stop()
            raise MediaControlsUnavailable(f"SMTC registration failed: {exc}") from exc

    def stop(self) -> None:
        self._controls = None
        self._timer.stop()
        try:
            self._cleanup.close()
        except Exception:
            logger.debug("Could not release SMTC", exc_info=True)

    # WinRT callbacks can run on arbitrary threads. Only copy event data here.
    def _button_pressed(self, sender, args):
        self._button.emit(args.button.name)

    def _position_requested(self, sender, args):
        self._seek.emit(self._track_id, args.requested_playback_position.total_seconds())

    def _shuffle_requested(self, sender, args):
        self._shuffle.emit(args.requested_shuffle_enabled)

    def _repeat_requested(self, sender, args):
        self._repeat.emit(args.requested_auto_repeat_mode.name)

    @Slot(str)
    def _on_button(self, button):
        if self._controls is None:
            return
        vm = self._player
        if button == "PLAY":
            vm.play()
        elif button == "PAUSE":
            vm.pause()
        elif button == "STOP":
            vm.stop_player()
        elif button == "NEXT" and vm.can_go_next:
            vm.next()
        elif button == "PREVIOUS" and vm.can_go_previous:
            vm.previous()

    @Slot(object, float)
    def _on_seek(self, track_id, seconds):
        vm = self._player
        if self._controls is None or not vm.has_current_track or track_id != vm.current_track_id:
            return
        if 0 <= seconds <= (vm.duration or 0.0):
            vm.seek(seconds)

    @Slot(bool)
    def _on_shuffle(self, enabled):
        if self._controls is not None:
            self._player.shuffle = enabled

    @Slot(str)
    def _on_repeat(self, name):
        if self._controls is None:
            return
        for mode, windows_name in _AUTO_REPEAT.items():
            if windows_name == name:
                self._player.repeatMode = mode

    @Slot()
    def _update_modes(self):
        vm = self._player
        try:
            self._controls.shuffle_enabled = vm.shuffle
            self._controls.auto_repeat_mode = getattr(
                self._media.MediaPlaybackAutoRepeatMode, _AUTO_REPEAT[vm.repeatMode])
        except Exception:
            logger.debug("Could not update SMTC shuffle and repeat", exc_info=True)

    @Slot()
    def _update_buttons(self):
        vm, controls = self._player, self._controls
        try:
            can_play = vm.has_current_track or self._queue.count > 0
            controls.is_play_enabled = can_play
            controls.is_pause_enabled = controls.is_stop_enabled = vm.has_current_track
            controls.is_next_enabled = vm.can_go_next
            controls.is_previous_enabled = vm.can_go_previous
            controls.is_enabled = can_play
        except Exception:
            logger.debug("Could not update SMTC buttons", exc_info=True)

    @Slot()
    def _update_state(self):
        vm = self._player
        status = self._media.MediaPlaybackStatus
        try:
            if not vm.has_current_track:
                self._controls.playback_status = status.STOPPED
            elif vm.is_playing:
                self._controls.playback_status = status.PLAYING
            else:
                self._controls.playback_status = status.PAUSED
        except Exception:
            logger.debug("Could not update SMTC playback state", exc_info=True)
        if vm.is_playing:
            self._timer.start()
        else:
            self._timer.stop()
        self._update_timeline()

    @Slot()
    def _update_timeline(self):
        # Windows interpolates between updates. Resync every five seconds while
        # playing and immediately on a seek, duration change or state change.
        vm = self._player
        try:
            duration = max(0.0, vm.duration or 0.0)
            timeline = self._media.SystemMediaTransportControlsTimelineProperties()
            timeline.start_time = timeline.min_seek_time = timedelta()
            timeline.end_time = timeline.max_seek_time = timedelta(seconds=duration)
            timeline.position = timedelta(seconds=max(0.0, min(vm.position, duration)))
            self._controls.update_timeline_properties(timeline)
        except Exception:
            logger.debug("Could not update SMTC timeline", exc_info=True)

    @Slot()
    def _update_track(self):
        vm = self._player
        self._track_id = vm.current_track_id
        self._update_buttons()
        self._update_state()
        try:
            display = self._controls.display_updater
            display.clear_all()
            if vm.has_current_track:
                display.type = self._media.MediaPlaybackType.MUSIC
                music = display.music_properties
                music.title = vm.current_track_title or "Unknown Title"
                music.artist = vm.current_track_artist or ""
                music.album_title = vm.current_track_album or ""
            display.update()
            cover_hash = vm.current_track_cover_hash
            if cover_hash:
                QThreadPool.globalInstance().start(partial(self._load_art, cover_hash))
        except Exception:
            logger.debug("Could not update SMTC metadata", exc_info=True)

    def _load_art(self, cover_hash):
        try:
            data = self._cover_store.get(cover_hash, LARGE_SIZE)
            if data:
                self._art_ready.emit(cover_hash, _thumbnail(data))
        except Exception:
            logger.debug("Could not load SMTC artwork", exc_info=True)

    @Slot(str, object)
    def _set_art(self, cover_hash, thumbnail):
        # A skip or an edit can outrun the worker.
        if self._controls is None or cover_hash != self._player.current_track_cover_hash:
            return
        try:
            display = self._controls.display_updater
            display.thumbnail = thumbnail
            display.update()
        except Exception:
            logger.debug("Could not display SMTC artwork", exc_info=True)
