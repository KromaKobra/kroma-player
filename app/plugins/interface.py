"""Taking the place of Kroma's interface files.

A plugin's ``interface/`` folder holds files at the same paths as in ``gui/``. While
the plugin is on, Qt is given its file wherever Kroma asks for its own: a page, a
``.js`` file, a file of the theme. Kroma's stays underneath.

``@kroma/`` in a plugin's file means "what would be here without me". With two
plugins on one file, the upper one gets the lower one's and the lowest gets
Kroma's, so each can put itself around what it finds rather than copying it.
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, FrozenSet, List, Sequence

from PySide6.QtCore import QUrl
from PySide6.QtQml import QQmlAbstractUrlInterceptor, QQmlComponent, QQmlEngine

from app.plugins.parts import INTERFACE_DIRNAME

logger = logging.getLogger(__name__)

_BELOW = "/@kroma/"


def _path(path: Path) -> str:
    """*path* as Qt spells it in a URL, which is what an address is compared with."""
    return QUrl.fromLocalFile(os.path.abspath(path)).toLocalFile()


@dataclass(frozen=True)
class Layer:
    """One plugin's files, over Kroma's."""

    plugin_id: str
    #: The plugin's own folder.
    folder: Path
    #: Paths in ``gui/``, as ``PluginParts.interface`` has them.
    files: FrozenSet[str]

    @property
    def home(self) -> str:
        return _path(self.folder)

    @property
    def root(self) -> str:
        return f"{self.home}/{INTERFACE_DIRNAME}"


def missing_files(gui: Path, layer: Layer) -> List[str]:
    """The files of *layer* that take the place of nothing: misspelt, or gone from Kroma."""
    return sorted(name for name in layer.files if not (gui / name).is_file())


class InterfaceStack(QQmlAbstractUrlInterceptor):
    """Every plugin's layer over ``gui/``, the first one lowest.

    With no layers it only answers ``@kroma/``, which is all that a page of a plugin
    that replaces nothing needs. The engine does not keep it alive.
    """

    def __init__(self, gui: Path, layers: Sequence[Layer]) -> None:
        super().__init__()
        self._gui = _path(gui)
        # Qt follows links for an import path, and not for a file it is given to load.
        self._roots = tuple({f"{self._gui}/", f"{_path(Path(gui).resolve())}/"})
        self._layers = list(layers)

    def _below(self, name: str, top: int, original: bool) -> str:
        """The file for *name* in the first *top* layers, or Kroma's own.

        The ``/./`` marks an original. Asked for as such, it must not be swapped a
        second time, and Qt would call it a file that contains itself.
        """
        for layer in reversed(self._layers[:top]):
            if name in layer.files:
                return f"{layer.root}/{name}"
        folder, _, file = name.rpartition("/")
        return "/".join(part for part in (self._gui, folder, "." if original else "", file) if part)

    def intercept(self, url: QUrl, _kind) -> QUrl:
        # From Qt's own loading thread. The list is replaced and never changed.
        path = url.toLocalFile()
        if _BELOW in path:
            asking, _, name = path.partition(_BELOW)
            top = next((index for index, layer in enumerate(self._layers)
                        if f"{asking}/".startswith(f"{layer.home}/")), None)
            if top is None:                 # one that replaces nothing: what is on screen
                return QUrl.fromLocalFile(self._below(name, len(self._layers), False))
            return QUrl.fromLocalFile(self._below(name, top, True))
        root = next((root for root in self._roots if path.startswith(root)), None)
        if root is not None and "/./" not in path:
            name = path[len(root):]
            if any(name in layer.files for layer in self._layers):
                return QUrl.fromLocalFile(self._below(name, len(self._layers), False))
        return url

    def drop(self, plugin_id: str) -> None:
        """Take a plugin's files out. What the engine has already loaded stays."""
        self._layers = [layer for layer in self._layers if layer.plugin_id != plugin_id]

    def check(self, engine: QQmlEngine) -> Dict[str, str]:
        """Compile each file by itself, and drop every plugin with one that does not.

        Returns why, by plugin. One broken file inside the window would otherwise
        leave no window at all. From the lowest up, so that each is compiled over
        what will really be below it.
        """
        reasons: Dict[str, str] = {}
        for layer in tuple(self._layers):
            for name in sorted(layer.files):
                if not name.endswith(".qml"):
                    continue
                component = QQmlComponent(engine, QUrl.fromLocalFile(f"{layer.root}/{name}"))
                if component.isError():
                    reasons[layer.plugin_id] = _reason(component)
                    self.drop(layer.plugin_id)
                    # Kroma's files that were compiled with it count as failed too.
                    engine.clearComponentCache()
                    break
        engine.clearComponentCache()
        return reasons


def _reason(component: QQmlComponent) -> str:
    """Where the mistake is and what: Qt lists who used the file first, and it last."""
    logger.warning("%s", component.errorString().strip())
    error = component.errors()[-1]
    return f"{error.url().fileName()}:{error.line()}: {error.description()}"
