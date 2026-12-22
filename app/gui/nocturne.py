"""Where Nocturne, the one interface Kroma ships, is on disk.

Its QML is plain files under ``gui/``, at the same relative path in a checkout
and in a frozen build. The location comes from the application itself, never
from the working directory, the vault or an environment variable.
"""

from __future__ import annotations

import sys
from pathlib import Path


def application_root() -> Path:
    """The folder the application's data files are relative to."""
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return Path(__file__).resolve().parents[2]


def gui_root() -> Path:
    """The folder holding ``main.qml`` and the ``App`` and ``Nocturne`` modules."""
    return application_root() / "gui"
