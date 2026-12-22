"""The rows of a list opened from the Statistics page."""
from PySide6.QtCore import QAbstractListModel, QModelIndex, Qt


class StatsListModel(QAbstractListModel):
    FIELDS = ('title', 'subtitle', 'coverHash', 'listenedMs', 'plays', 'share', 'kind', 'available')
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

    def set_rows(self, rows):
        self.beginResetModel()
        self.rows = list(rows)
        self.endResetModel()
