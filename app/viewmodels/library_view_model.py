"""Library ViewModel — where the library is, and what a track list can show.

The field catalog is the counterpart to the ``TrackQuery`` QML type: the type
lets a page declare a list, and ``fields`` says which fields it can put in one,
what type each carries, and which of them can be sorted or filtered on.

Deliberately absent: labels, colours, widths, icons, renderers, and any notion
of a column. The GUI names and draws things itself. The backend's job is to say
what there is.
"""
from __future__ import annotations

from PySide6.QtCore import Property, QObject

from app.library.fields import catalog
from app.utils.library_paths import library_root


class LibraryViewModel(QObject):
    """The library's field catalog and its place on disk."""

    @Property("QVariantList", constant=True)
    def fields(self) -> list:
        """Every field a track exposes: ``{key, type, sortable, filterable}``.

        ``key`` is both the role name to read in a delegate and the value to
        pass as ``TrackQuery.sortField`` or a filter's ``field``.
        """
        return catalog()

    @Property(str, constant=True)
    def vaultPath(self) -> str:  # noqa: N802
        """The vault folder. A vault moves only while the app is closed."""
        return str(library_root())
