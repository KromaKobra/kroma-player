"""Playlists ViewModel — list model of all playlists for the Playlist tab grid.

Exposes the playlist collection to QML as a QAbstractListModel (one row per
playlist) and acts as the single QML-facing entry point for playlist operations
that originate anywhere in the app:

- The Playlist tab binds this as its grid model and calls createPlaylist /
  deletePlaylist / renamePlaylist.
- The queue / history / search / import context menus call playlistList() to
  populate their "Add to playlist" submenu, then addTracksToPlaylist().

The model fully resets itself whenever any ``playlist.*`` event fires (playlists are
few, so a reset is cheap and keeps derived counts/covers correct).
"""
from __future__ import annotations

from enum import IntEnum
from typing import List

from PySide6.QtCore import (
    QModelIndex,
    Qt,
    Property,
    Signal,
    Slot,
)

from app.viewmodels.collection_list_model import CollectionListModel
from app.services.playlist_service import PlaylistService
from app.events.event_bus import EventBus


class PlaylistRoles(IntEnum):
    PlaylistId = Qt.ItemDataRole.UserRole + 1
    Name       = Qt.ItemDataRole.UserRole + 2
    Description = Qt.ItemDataRole.UserRole + 3
    CoverHash  = Qt.ItemDataRole.UserRole + 4
    TrackCount = Qt.ItemDataRole.UserRole + 5
    TotalDuration = Qt.ItemDataRole.UserRole + 6


_ROLE_NAMES: dict[int, bytes] = {
    PlaylistRoles.PlaylistId:    b"playlistId",
    PlaylistRoles.Name:          b"name",
    PlaylistRoles.Description:   b"description",
    PlaylistRoles.CoverHash:     b"coverHash",
    PlaylistRoles.TrackCount:    b"trackCount",
    PlaylistRoles.TotalDuration: b"totalDuration",
}


class PlaylistsViewModel(CollectionListModel):
    """List model exposing every playlist (most recently modified first by default)."""

    entity_kind = "playlist"

    counts_changed   = Signal()      # any add/remove/create/delete (for empty-state)
    sort_changed = Signal()
    _reload_requested = Signal()
    _track_added = Signal(int)

    def __init__(self, playlist_service: PlaylistService, event_bus: EventBus,
                 parent=None) -> None:
        super().__init__(parent)
        self._service = playlist_service
        self._rows: List[dict] = []
        self._sort_field = "recentlyModified"
        self._sort_ascending = False
        self._reload_requested.connect(self._reload_after_change)
        self._track_added.connect(self._reload_if_newer)

        for evt in (
            "playlist.created", "playlist.deleted", "playlist.updated",
            "playlist.track_removed",
            # Leading tracks determine the artwork, so rearranging can change it.
            "playlist.reordered",
            # A deleted track cascades out of playlist_tracks at the DB level, so
            # the cached counts/covers must be refreshed too.
            "track.deleted", "track.updated",
        ):
            event_bus.subscribe(evt, self._on_playlists_changed)
        event_bus.subscribe("playlist.track_added", lambda playlist_id, _track: self._track_added.emit(playlist_id))
        event_bus.subscribe("playlist.cover_changed", self._on_cover_changed)

        self._reload()

    # ------------------------------------------------------------------
    # QAbstractListModel overrides
    # ------------------------------------------------------------------

    def rowCount(self, parent: QModelIndex = QModelIndex()) -> int:
        return len(self._rows)

    def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
        if not index.isValid() or index.row() >= len(self._rows):
            return None
        row = self._rows[index.row()]
        if role == PlaylistRoles.PlaylistId:
            return row["id"]
        if role == PlaylistRoles.Name:
            return row["name"]
        if role == PlaylistRoles.Description:
            return row["description"]
        if role == PlaylistRoles.CoverHash:
            return row["cover_hash"]
        if role == PlaylistRoles.TrackCount:
            return row["track_count"]
        if role == PlaylistRoles.TotalDuration:
            return row["total_duration"]
        return None

    def roleNames(self) -> dict[int, bytes]:
        return _ROLE_NAMES

    def _get_sort_field(self) -> str:
        return self._sort_field

    def _set_sort_field(self, value: str) -> None:
        if value not in {"name", "trackCount", "dateAdded", "recentlyModified", "totalDuration"}:
            value = "recentlyModified"
        if value != self._sort_field:
            self._sort_field = value
            self._resort()

    def _get_sort_ascending(self) -> bool:
        return self._sort_ascending

    def _set_sort_ascending(self, value: bool) -> None:
        if bool(value) != self._sort_ascending:
            self._sort_ascending = bool(value)
            self._resort()

    sortField = Property(str, _get_sort_field, _set_sort_field, notify=sort_changed)
    sortAscending = Property(bool, _get_sort_ascending, _set_sort_ascending, notify=sort_changed)

    # ------------------------------------------------------------------
    # Internal
    # ------------------------------------------------------------------

    def _reload(self) -> None:
        self._rows = self._service.get_summaries()
        self._sort_rows()

    def _sort_rows(self) -> None:
        self._sort_rows_by({
            "name": "name", "trackCount": "track_count",
            "dateAdded": "created_at", "totalDuration": "total_duration",
            "recentlyModified": "updated_at",
        })

    def _resort(self) -> None:
        self.beginResetModel()
        self._sort_rows()
        self.endResetModel()
        self.sort_changed.emit()

    def _on_playlists_changed(self, *_args) -> None:
        # Track events can originate in an import worker. Repository reads and
        # artwork scheduling must stay on this model's Qt thread.
        self._reload_requested.emit()

    @Slot()
    def _reload_after_change(self) -> None:
        """Refresh the whole model on any playlist mutation (cheap; few playlists)."""
        self.beginResetModel()
        self._reload()
        self.endResetModel()
        self.counts_changed.emit()

    @Slot(int)
    def _reload_if_newer(self, playlist_id: int) -> None:
        """Tracks that are saved together are announced one by one. Read them once."""
        playlist = self._service.get_playlist(playlist_id)
        shown = next((row["updated_at"] for row in self._rows if row["id"] == playlist_id), None)
        if playlist is None or playlist.updated_at != shown:
            self._reload_after_change()

    def _on_cover_changed(self, playlist_id: int) -> None:
        """Artwork finishing must not rebuild delegates or disturb selection."""
        for index, row in enumerate(self._rows):
            if row["id"] == playlist_id:
                cover_hash = self._service.get_cover_hash(playlist_id)
                if row["cover_hash"] != cover_hash:
                    row["cover_hash"] = cover_hash
                    model_index = self.index(index)
                    self.dataChanged.emit(model_index, model_index, [PlaylistRoles.CoverHash])
                break

    # ------------------------------------------------------------------
    # Slots called from QML
    # ------------------------------------------------------------------

    @Slot(str, result=int)
    def createPlaylist(self, name: str) -> int:
        """Create a playlist and return its new id (-1 on empty name)."""
        if not name or not name.strip():
            return -1
        return self._service.create_playlist(name)

    @Slot(int)
    def deletePlaylist(self, playlist_id: int) -> None:
        self._service.delete_playlist(playlist_id)

    @Slot(int, str)
    def renamePlaylist(self, playlist_id: int, name: str) -> None:
        self._service.rename_playlist(playlist_id, name)

    @Slot(int, "QVariantList", result=int)
    def addTracksToPlaylist(self, playlist_id: int, track_ids: list) -> int:
        """Add the given track ids to a playlist (duplicates skipped).

        Returns how many were not in it yet.
        """
        ids = [int(t) for t in track_ids if t is not None and int(t) > 0]
        return self._service.add_tracks(playlist_id, ids) if ids else 0

    @Slot(result="QVariantList")
    def playlistList(self) -> list:
        """Return [{playlistId, name}] for populating "Add to playlist" menus."""
        return [{"playlistId": r["id"], "name": r["name"]} for r in self._rows]
