"""A puppet that counts how often the queue moved on, and how many tracks were added."""
from PySide6.QtCore import Property, QObject, Signal

from . import hooks


class Puppet(QObject):
    changed = Signal()

    def __init__(self):
        super().__init__()
        self._beats = 0

    @Property(int, notify=changed)
    def beats(self):
        return self._beats

    def jump(self, *_event):
        self._beats += 1
        self.changed.emit()


def activate(kroma):
    puppet = Puppet()
    hooks.puppet = puppet
    kroma.on("track.added", puppet.jump)
    kroma.on_window(lambda window: setattr(hooks, "window", window))
    kroma.expose(puppet)
