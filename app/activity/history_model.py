"""Paged listening instances. A removed track remains visible but cannot play."""
from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt


class ActivityHistoryModel(QAbstractListModel):
    FIELDS = ('playKey', 'trackId', 'title', 'artist', 'startedAt', 'when', 'localDay',
              'listenedMs', 'outcome', 'contextKind', 'contextTitle', 'intent', 'removed')
    ROLES = {int(Qt.UserRole)+n+1: name for n, name in enumerate(FIELDS)}

    def __init__(self, parent=None):
        super().__init__(parent)
        self.rows = []

    def roleNames(self):
        return {role: name.encode() for role, name in self.ROLES.items()}

    def rowCount(self, parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def data(self, index, role=Qt.DisplayRole):
        if 0 <= index.row() < len(self.rows):
            return self.rows[index.row()].get(self.ROLES.get(role, ''))
        return None

    def reset(self):
        self.beginResetModel()
        self.rows.clear()
        self.endResetModel()

    def append(self, rows):
        if rows:
            self.beginInsertRows(QModelIndex(), len(self.rows), len(self.rows)+len(rows)-1)
            self.rows.extend(rows)
            self.endInsertRows()
