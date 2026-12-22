"""The widgets of Home as the page has them, from the top, and arranging them."""
from PySide6.QtCore import QAbstractListModel, QModelIndex, Property, Qt, Signal, Slot
from PySide6.QtQml import QJSValue

from app.activity.widgets import Layout


class HomeWidgetsModel(QAbstractListModel):
    """One row for each widget. A widget that moves keeps its row, and so what draws it.

    The arrangement is kept by the page, among the rest of what the listener chose:
    it says `restore` what it kept, and keeps `saved` whenever `edited` says so.
    """
    FIELDS = ('name', 'title', 'about', 'kind', 'size', 'resizable', 'filled')
    ROLES = {int(Qt.UserRole)+n+1: name for n, name in enumerate(FIELDS)}
    arranged_changed = Signal()     # their order or size, or which have something to show
    edited = Signal()               # the listener changed something
    refill = Signal()               # what each of them shows depends on this

    def __init__(self, parent=None):
        super().__init__(parent)
        self._layout = Layout()
        self._filled = frozenset()

    # ------------------------------------------------------------------ as a model

    def roleNames(self):  # noqa: N802
        return {role: name.encode() for role, name in self.ROLES.items()}

    def rowCount(self, parent=QModelIndex()):  # noqa: N802
        return 0 if parent.isValid() else len(self._layout.shown())

    def data(self, index, role=Qt.DisplayRole):
        rows = self._layout.shown()
        if not 0 <= index.row() < len(rows):
            return None
        widget, size = rows[index.row()]
        name = self.ROLES.get(role)
        return {'size': size, 'resizable': len(widget.sizes) > 1, 'filled': widget.name in self._filled}.get(
            name, getattr(widget, name, None) if name else None)

    def _row(self, name):
        return next((n for n, (widget, _) in enumerate(self._layout.shown()) if widget.name == name), -1)

    def shown(self):
        return self._layout.shown()

    # ------------------------------------------------------------------- to read

    @Property('QVariantList', notify=arranged_changed)
    def arrangement(self):
        """What the page needs to work out where each of them goes."""
        return [dict(name=widget.name, size=size, filled=widget.name in self._filled) for widget, size in self._layout.shown()]

    @Property('QVariantList', notify=arranged_changed)
    def addable(self):
        return [dict(name=widget.name, title=widget.title, about=widget.about) for widget in self._layout.addable()]

    @Property('QVariant', notify=edited)
    def saved(self):
        return self._layout.saved()

    @Property(bool, notify=arranged_changed)
    def arrangedByHand(self):  # noqa: N802
        return self._layout.saved() is not None

    def set_filled(self, names):
        names = frozenset(names)
        changed, self._filled = names ^ self._filled, names
        rows = [n for n, (widget, _) in enumerate(self._layout.shown()) if widget.name in changed]
        for row in rows:
            self.dataChanged.emit(self.index(row), self.index(row))
        if rows:
            self.arranged_changed.emit()

    # ---------------------------------------------------------------- to arrange

    def _done(self, refill=True):
        self.arranged_changed.emit()
        self.edited.emit()
        if refill:
            self.refill.emit()

    @Slot('QVariant')
    def restore(self, saved):
        """The arrangement of last time. None is how Home comes."""
        if isinstance(saved, QJSValue):
            saved = saved.toVariant()
        self.beginResetModel()
        self._layout = Layout(saved)
        self.endResetModel()
        self.arranged_changed.emit()
        self.refill.emit()

    @Slot(str, int)
    def move(self, name, to):
        row = self._row(name)
        if row < 0 or row == to or not 0 <= to < self.rowCount():
            return
        # Qt counts the place it goes to while it is still where it was.
        self.beginMoveRows(QModelIndex(), row, row, QModelIndex(), to + 1 if to > row else to)
        self._layout.move(name, to)
        self.endMoveRows()
        self._done()

    @Slot(str)
    def resize(self, name):
        if self._layout.resize(name):
            row = self.index(self._row(name))
            self.dataChanged.emit(row, row)
            self._done(refill=False)

    @Slot(str)
    def hide(self, name):
        row = self._row(name)
        if row >= 0:
            self.beginRemoveRows(QModelIndex(), row, row)
            self._layout.hide(name)
            self._filled -= {name}
            self.endRemoveRows()
            self._done()

    @Slot(str)
    def add(self, name):
        if name in {widget.name for widget in self._layout.addable()}:
            end = self.rowCount()
            self.beginInsertRows(QModelIndex(), end, end)
            self._layout.add(name)
            self.endInsertRows()
            self._done()

    @Slot()
    def reset(self):
        """Back to how Home comes."""
        if self.arrangedByHand:
            self.beginResetModel()
            self._layout.reset()
            self.endResetModel()
            self._done()


__all__ = ['HomeWidgetsModel']
