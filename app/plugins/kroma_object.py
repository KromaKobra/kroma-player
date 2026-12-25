"""What a plugin's ``activate(kroma)`` is given.

This is the part of Kroma that is promised to plugins, together with the manifest,
``@kroma/`` and the rows. Whatever a plugin reaches through :meth:`Kroma.service` is
Kroma's own and may change with any version.

Everything a plugin asks for here is taken back when it is switched off, and what it
is called with comes on the main thread, whichever thread it happened on.
"""
from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any, Callable, Mapping, Optional

from PySide6.QtCore import QObject, Signal

from app.plugins import paths

if TYPE_CHECKING:
    from app.plugins.host import PluginHost
    from app.plugins.inside import InsidePlugins, Running


class PluginSettings(QObject):
    """The plugin's own settings, as its manifest declares them."""

    #: The user changed one.
    changed = Signal()

    def __init__(self, host: PluginHost, plugin_id: str) -> None:
        super().__init__()
        self._host = host
        self._id = plugin_id

    def get(self, key: str, default: Any = None) -> Any:
        return self._host.settings(self._id).get(key, default)


class Kroma:
    """Kroma, as one plugin sees it."""

    def __init__(self, inside: InsidePlugins, running: Running, registry: Any) -> None:
        self._inside = inside
        self._running = running
        self._registry = registry
        plugin_id = running.manifest.id
        self.settings = PluginSettings(inside.host, plugin_id)
        self.log = logging.getLogger(f"plugin.{plugin_id}")

    @property
    def data_dir(self) -> Path:
        """A folder of the plugin's own, on this computer."""
        return paths.plugin_data_dir(self._running.manifest.id)

    def on(self, event: str, function: Callable) -> None:
        """Call *function* with whatever Kroma says about *event*, ``"track.added"`` say."""
        self._inside.listen(self._running, self.service("event_bus"), event, function)

    def call(self, method: str, params: Optional[Mapping[str, Any]] = None,
             done: Optional[Callable[[Any, str], None]] = None) -> None:
        """Ask the plugin's own ``main.py``, without holding up the window.

        *done* gets the result and ``""``, or ``None`` and what went wrong.
        """
        self._inside.ask(self._running, method, params, done)

    def expose(self, obj: QObject) -> None:
        """Make *obj* what ``pluginsVM.part("<plugin id>")`` gives in QML."""
        self._inside.expose(self._running, obj)

    def service(self, name: str) -> Any:
        """One of Kroma's own objects, by its name in ``app/bootstrap.py``."""
        found = self._registry.get_service(name)
        if found is None:
            raise LookupError(f"There is no service {name!r} in this version of Kroma")
        return found

    def on_off(self, function: Callable[[], None]) -> None:
        """Call *function* when the plugin is turned off, or Kroma closes.

        For what it did itself, and only it can undo: a connection to one of Kroma's
        signals, a timer, a thread.
        """
        self._inside.on_off(self._running, function)

    def on_window(self, function: Callable[[QObject], None]) -> None:
        """Call *function* with the main window once it is up."""
        self._inside.on_window(self._running, function)
