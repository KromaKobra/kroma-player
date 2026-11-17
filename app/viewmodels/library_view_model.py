"""Library ViewModel — what a GUI needs to know to build its own track lists.

This is the counterpart to the ``TrackQuery`` QML type. The type lets a GUI
declare a list; this object tells it what it can put in one — which fields
exist, what type each carries, and which of them can be sorted or filtered on.

Deliberately absent: labels, colours, widths, icons, renderers, and any notion
of a column. A GUI names and draws things itself. The backend's job is to say
what there is.
"""
from __future__ import annotations

from typing import Optional

from PySide6.QtCore import Property, QObject, Signal, Slot

from app.library.fields import catalog
from app.search.search_query import field_catalog, operators_for
from app.services.track_service import TrackService


class LibraryViewModel(QObject):
    """The library's shape and size, for a GUI building its own views."""

    stats_changed = Signal()

    def __init__(self, track_service: TrackService, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self._track_service = track_service
        self._total = 0

    @Property("QVariantList", constant=True)
    def fields(self) -> list:
        """Every field a track exposes: ``{key, type, sortable, filterable}``.

        ``key`` is both the role name to read in a delegate and the value to
        pass as ``TrackQuery.sortField`` or a filter's ``field``.
        """
        return catalog()

    @Property("QVariantList", constant=True)
    def filterFields(self) -> list:  # noqa: N802
        """Every field a filter may name: ``{key, kind, ops, nullable}``.

        Wider than the filterable entries of ``fields``: a track credits a
        *set* of artists and sits in a set of playlists, so ``artistId``,
        ``playlistId`` and their like can be filtered on without there being a
        column to show. ``kind`` says what a value looks like and ``ops`` which
        comparisons apply — the vocabulary itself is
        `app/search/search_query.py`, and this is that, handed over.
        """
        return field_catalog()

    @Property(int, notify=stats_changed)
    def trackCount(self) -> int:  # noqa: N802
        """Tracks in the library, as of the last ``refresh()``."""
        return self._total

    @Slot()
    def refresh(self) -> None:
        stats = self._track_service.get_library_stats()
        total = int(stats.get("total", 0))
        if total != self._total:
            self._total = total
            self.stats_changed.emit()

    @Slot(str, result="QVariantList")
    def operatorsFor(self, field_key: str) -> list:  # noqa: N802
        """The operators a filter on *field_key* may use, or ``[]`` for none."""
        return operators_for(field_key)
