"""One artist, album or playlist, as a type a GUI declares for itself.

``artistVM``, ``albumVM``, ``albumTracksVM`` and ``playlistTracksVM`` are single
objects that each hold whatever is open, so a window can show one of each. These
are the same pages' worth of data without that limit:

.. code-block:: qml

    import Kroma.Library 1.0

    LibraryArtist { id: artist; artistId: 12 }
    TrackQuery { filters: [{ field: "artistId", op: "eq", value: artist.artistId }] }

Their members carry the names the single objects use, so a page can be handed
either. What they leave out is editing. There is one editor for each kind
(``editVM``, ``artistEditVM``, ``albumEditVM``, ``playlistEditVM``), and keeping it
that way is what stops two unsaved versions of one record from overwriting each
other. The order of an album or a playlist is the exception: a
drag is written as it lands, and every other list of it hears about that.

Each one re-reads when its record changes and stops listening when it is
destroyed.
"""
from __future__ import annotations

from typing import Any, Dict, Optional

from PySide6.QtCore import Property, QObject, Signal, Slot

from app.events.subscriptions import Subscriptions
from app.library.context import declared_id_kinds, library_context
from app.plugins import external_ids
from app.utils.qml_lifetime import empty_when_destroyed
from app.viewmodels.album_edit_view_model import contributor_rows
from app.viewmodels.album_tracks_view_model import AlbumTracksViewModel
from app.viewmodels.external_id_fields import identified_as
from app.viewmodels.playlist_tracks_view_model import PlaylistTracksViewModel


class _Record(QObject):
    """One row, read through its service. Subclasses name its properties."""

    entity = ""
    events: tuple[str, ...] = ()

    def __init__(self, service: Any, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._service = service
        self._id = 0
        self._details: Dict[str, Any] = {}
        listening = Subscriptions(library_context().event_bus, self)
        for event in self.events:
            listening.add(event, self._on_changed)
        listening.add(f"{self.entity}.deleted", self._on_deleted)
        listening.add("plugins.changed", self._announce)
        empty_when_destroyed(self)

    def _announce(self, *_args) -> None:
        raise NotImplementedError

    def _open(self, record_id: int) -> None:
        if int(record_id) == self._id and self._details:
            return
        self._id = int(record_id)
        self._read()

    def _read(self) -> None:
        self._details = self._service.details(self._id) or {} if self._id > 0 else {}
        self._announce()

    def _on_changed(self, record) -> None:
        # Nothing is read for a record that has gone. Its id can be given to a
        # new one, which is not what this was showing.
        if self._details and int(getattr(record, "id", 0)) == self._id:
            self._read()

    def _on_deleted(self, record_id: int) -> None:
        if self._details and int(record_id) == self._id:
            self._details = {}
            self._announce()

    def _identified(self) -> Dict[str, str]:
        kinds = [k for k in declared_id_kinds() if getattr(k, "entity", "") == self.entity]
        return identified_as(self._details.get("external_ids") or {}, kinds)


class LibraryArtist(_Record):
    """One artist's name and portrait."""

    entity = external_ids.ARTIST
    events = ("artist.updated",)
    artist_changed = Signal()

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(library_context().artists, parent)

    def _announce(self, *_args) -> None:
        self.artist_changed.emit()

    artistId = Property(int, lambda self: self._id, _Record._open, notify=artist_changed)
    hasArtist = Property(bool, lambda self: bool(self._details), notify=artist_changed)
    name = Property(str, lambda self: self._details.get("name", ""), notify=artist_changed)
    imageHash = Property(
        str, lambda self: self._details.get("image_hash", ""), notify=artist_changed)
    needsAttention = Property(
        bool, lambda self: bool(self._details.get("needs_attention")), notify=artist_changed)
    identifiedLabel = Property(
        str, lambda self: self._identified().get("label", ""), notify=artist_changed)
    identifiedIcon = Property(
        str, lambda self: self._identified().get("iconUrl", ""), notify=artist_changed)


class LibraryAlbum(_Record):
    """One album's name, sleeve and credits."""

    entity = external_ids.ALBUM
    events = ("album.updated",)
    album_changed = Signal()

    def __init__(self, parent: Optional[QObject] = None) -> None:
        super().__init__(library_context().albums, parent)

    def _announce(self, *_args) -> None:
        self.album_changed.emit()

    albumId = Property(int, lambda self: self._id, _Record._open, notify=album_changed)
    hasAlbum = Property(bool, lambda self: bool(self._details), notify=album_changed)
    name = Property(str, lambda self: self._details.get("name", ""), notify=album_changed)
    coverHash = Property(
        str, lambda self: self._details.get("cover_hash", ""), notify=album_changed)
    isComplete = Property(
        bool, lambda self: bool(self._details.get("is_complete")), notify=album_changed)
    needsAttention = Property(
        bool, lambda self: bool(self._details.get("needs_attention")), notify=album_changed)
    identifiedLabel = Property(
        str, lambda self: self._identified().get("label", ""), notify=album_changed)
    identifiedIcon = Property(
        str, lambda self: self._identified().get("iconUrl", ""), notify=album_changed)

    @Slot(result="QVariantList")
    def contributingArtists(self) -> list:  # noqa: N802
        """As ``albumVM.contributingArtists``."""
        return contributor_rows(self._service, self._id) if self._details else []


class AlbumTracks(AlbumTracksViewModel):
    """``albumTracksVM`` for one album of the GUI's choosing."""

    def __init__(self, parent: Optional[QObject] = None) -> None:
        context = library_context()
        super().__init__(context.albums, context.event_bus, context.row_cache, parent)
        empty_when_destroyed(self)


class PlaylistTracks(PlaylistTracksViewModel):
    """``playlistTracksVM`` for one playlist of the GUI's choosing."""

    def __init__(self, parent: Optional[QObject] = None) -> None:
        context = library_context()
        super().__init__(context.playlists, context.event_bus, context.row_cache, parent)
        empty_when_destroyed(self)


#: What ``Kroma.Library`` registers from here, under these names.
LIBRARY_TYPES = (LibraryArtist, LibraryAlbum, AlbumTracks, PlaylistTracks)
