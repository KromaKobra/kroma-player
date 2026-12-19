"""What a Python type owes QML when QML creates and destroys its instances."""
from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from PySide6.QtCore import QObject


def empty_when_destroyed(declared: "QObject") -> None:
    """Give back what an object held once QML has destroyed it.

    PySide never frees the Python half of an object QML created from a Python
    type. The wrapper itself is about two hundred bytes, but it keeps everything
    it refers to, and for a list that is an id per track. A page opened and
    closed all day would add up. The ``destroyed`` signal is the last chance.

    Call it at the end of ``__init__`` in every type given to ``qmlRegisterType``.
    """
    state = declared.__dict__
    declared.destroyed.connect(lambda *_: state.clear())
