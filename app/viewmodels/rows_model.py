"""A list of plain rows for QML, each a dict with the same few fields."""
from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt


class RowsModel(QAbstractListModel):
    def __init__(self, fields, parent=None):
        super().__init__(parent)
        self._roles = {int(Qt.UserRole)+n+1: name for n, name in enumerate(fields)}
        self.rows = []

    def roleNames(self):  # noqa: N802
        return {role: name.encode() for role, name in self._roles.items()}

    def rowCount(self, parent=QModelIndex()):  # noqa: N802
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.DisplayRole):
        if 0 <= index.row() < len(self.rows):
            return self.rows[index.row()].get(self._roles.get(role, ''))
        return None

    def set_rows(self, rows):
        """Rows that are the same leave the list where it is scrolled to."""
        rows = list(rows)
        if rows != self.rows:
            self.beginResetModel()
            self.rows = rows
            self.endResetModel()


__all__ = ['RowsModel']
