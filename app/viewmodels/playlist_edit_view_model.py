"""Playlist ViewModel — the one playlist open in the editor.

The playlist counterpart of ``editVM``, and it keeps the same bargain: ``load()``
snapshots the playlist, ``name`` changes only the working copy, and ``save()`` sends
it. So ``isDirty`` is exact and ``revert()`` costs nothing.

A name is all of a playlist that can be edited so far. Its tracks are changed on its
page, where they are.
"""
from __future__ import annotations

from PySide6.QtCore import Property, QObject, QTimer, Signal, Slot

from app.events.subscriptions import Subscriptions
from app.services.playlist_service import PlaylistService


class PlaylistEditViewModel(QObject):
    """Holds a single playlist while it is being changed."""

    playlist_changed = Signal()
    dirty_changed = Signal()
    saving_changed = Signal()
    saved = Signal(int)                  # playlist_id
    error_occurred = Signal(str)

    # Tracks are added from whatever thread an import runs on, one by one.
    _tracks_changed = Signal(int)

    def __init__(self, playlist_service: PlaylistService, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._service = playlist_service
        self._playlist_id = -1
        self._stored = ""
        self._name = ""
        self._cover_hash = ""
        self._track_count = 0
        self._saving = False

        self._look_again = QTimer(self, singleShot=True, interval=0)
        self._look_again.timeout.connect(self._read)
        self._tracks_changed.connect(self._on_tracks_changed)

        listening = Subscriptions(playlist_service.event_bus, self)
        listening.add("playlist.updated", self._on_updated)
        listening.add("playlist.deleted", self._on_deleted)
        for event in ("playlist.track_added", "playlist.track_removed", "playlist.cover_changed"):
            listening.add(event, lambda playlist_id, *_: self._tracks_changed.emit(int(playlist_id)))

    # ==================================================================
    # Loading
    # ==================================================================

    @Slot(int)
    def load(self, playlist_id: int) -> None:
        """Open a playlist, discarding whatever was staged before it."""
        if self._service.get_playlist(int(playlist_id)) is None:
            self.error_occurred.emit("That playlist no longer exists")
            self.clear()
            return
        self._playlist_id = int(playlist_id)
        self._name = self._stored = ""
        self._read()

    @Slot()
    def revert(self) -> None:
        """Throw away the staged name, keeping the playlist open."""
        self._name = self._stored
        self._announce()

    @Slot()
    def clear(self) -> None:
        self._playlist_id = -1
        self._name = self._stored = self._cover_hash = ""
        self._track_count = 0
        self._announce()

    def _read(self) -> None:
        """What is stored now, keeping a name that has been typed over it."""
        playlist = self._service.get_playlist(self._playlist_id) if self.hasPlaylist else None
        if playlist is None:
            return
        typed = self._name != self._stored
        self._stored = playlist.name or ""
        if not typed:
            self._name = self._stored
        self._cover_hash = self._service.get_cover_hash(self._playlist_id) or ""
        self._track_count = len(self._service.get_track_ids(self._playlist_id))
        self._announce()

    def _announce(self) -> None:
        self.playlist_changed.emit()
        self.dirty_changed.emit()

    def _on_updated(self, playlist_id: int) -> None:
        if int(playlist_id) == self._playlist_id:
            self._read()

    def _on_deleted(self, playlist_id: int) -> None:
        if self.hasPlaylist and int(playlist_id) == self._playlist_id:
            self.clear()

    def _on_tracks_changed(self, playlist_id: int) -> None:
        if playlist_id == self._playlist_id:
            self._look_again.start()

    # ==================================================================
    # Saving
    # ==================================================================

    @Slot()
    def save(self) -> None:
        """Write the staged name, without the spaces around it."""
        if not self.canSave:
            return
        playlist_id = self._playlist_id
        self._saving = True
        self.saving_changed.emit()
        try:
            kept = self._service.rename_playlist(playlist_id, self._name.strip())
        finally:
            self._saving = False
            self.saving_changed.emit()
        if not kept:
            self.error_occurred.emit("That playlist no longer exists")
            return
        self.load(playlist_id)
        self.saved.emit(playlist_id)

    # ==================================================================
    # Properties
    # ==================================================================

    @Property(bool, notify=playlist_changed)
    def hasPlaylist(self) -> bool:  # noqa: N802
        return self._playlist_id > 0

    @Property(int, notify=playlist_changed)
    def playlistId(self) -> int:  # noqa: N802
        return self._playlist_id

    @Property(str, notify=playlist_changed)
    def name(self) -> str:
        return self._name

    @name.setter
    def name(self, value: str) -> None:
        value = "" if value is None else str(value)
        if self.hasPlaylist and value != self._name:
            self._name = value
            self.dirty_changed.emit()

    @Property(str, notify=playlist_changed)
    def storedName(self) -> str:  # noqa: N802
        """The name in the library, whatever has been typed over it."""
        return self._stored

    @Property(str, notify=playlist_changed)
    def coverHash(self) -> str:  # noqa: N802
        return self._cover_hash

    @Property(int, notify=playlist_changed)
    def trackCount(self) -> int:  # noqa: N802
        return self._track_count

    @Property(bool, notify=dirty_changed)
    def isDirty(self) -> bool:  # noqa: N802
        return self._name != self._stored

    @Property(bool, notify=saving_changed)
    def isSaving(self) -> bool:  # noqa: N802
        return self._saving

    @Property(bool, notify=dirty_changed)
    def canSave(self) -> bool:  # noqa: N802
        """A name is the one thing a playlist cannot be without."""
        return self.hasPlaylist and not self._saving and self.isDirty and bool(self._name.strip())
