"""Event-bus handlers that end together.

The bus holds its handlers strongly, which suits a view model that lives as long
as the application. A list or a page that a GUI creates and destroys is another
matter: once QML has deleted it, the bus would still hold the Python half, and
the next event would call into an object whose C++ side is gone. That raises in
whichever service announced the event, not in the object at fault.
"""
from __future__ import annotations

from typing import Callable, Optional

from PySide6.QtCore import QObject

from app.events.event_bus import EventBus


class Subscriptions:
    """What one object listens to, dropped when that object is destroyed.

    Deliberately not a ``QObject``: ``destroyed`` goes out while its sender is
    being taken apart, so the receiver has to be something else.
    """

    def __init__(self, event_bus: EventBus, owner: Optional[QObject] = None) -> None:
        self._bus = event_bus
        self._handlers: list[tuple[str, Callable]] = []
        if owner is not None:
            # A closure and not the bound method, which PySide holds weakly.
            # Nobody else need keep this object for it to do its one job.
            owner.destroyed.connect(lambda *_: self.release())

    def add(self, event_type: str, handler: Callable) -> None:
        self._bus.subscribe(event_type, handler)
        self._handlers.append((event_type, handler))

    def release(self) -> None:
        """Stop listening. Safe to call more than once."""
        handlers, self._handlers = self._handlers, []
        for event_type, handler in handlers:
            self._bus.unsubscribe(event_type, handler)
