"""What a plugin has, read from its folder without running any of it.

A plugin's folders say what it does: ``inside/`` is Python that runs in Kroma,
``interface/`` holds files that take the place of the ones at the same paths in
``gui/``, and ``main.py`` is a process of its own. Every part is optional.

This is also how Kroma knows that a plugin needs a restart. The plugin is not asked.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Iterable, Tuple

if TYPE_CHECKING:
    from app.plugins.manifest import PluginManifest

INSIDE_DIRNAME = "inside"
INTERFACE_DIRNAME = "interface"

#: What Qt makes of a file, and reads when it stands beside one.
_COMPILED = (".qmlc", ".jsc", ".mjsc")

_BACKGROUND = ("main.py", "main.pyc")
_INSIDE = (f"{INSIDE_DIRNAME}/__init__.py", f"{INSIDE_DIRNAME}/__init__.pyc")


@dataclass(frozen=True)
class PluginParts:
    """What a plugin's folder holds."""

    #: A process of its own.
    background: bool = False
    #: Code that runs inside Kroma.
    inside: bool = False
    #: The files that take the place of Kroma's, as paths in ``gui/``. Sorted.
    interface: Tuple[str, ...] = ()


def parts_of(names: Iterable[str]) -> PluginParts:
    """What a plugin with these files has. They are named by their paths in its folder.

    Whatever their capitals, because on Windows ``Inside/`` is ``inside/``.
    """
    files = [PurePosixPath(name) for name in names]
    first = {file.as_posix().casefold() for file in files}
    interface = (file.relative_to(file.parts[0]) for file in files
                 if len(file.parts) > 1 and file.parts[0].casefold() == INTERFACE_DIRNAME)
    return PluginParts(
        background=not first.isdisjoint(_BACKGROUND),
        inside=not first.isdisjoint(_INSIDE),
        interface=tuple(sorted(
            file.as_posix() for file in interface
            if file.suffix not in _COMPILED and not any(part.startswith(".") for part in file.parts)
        )),
    )


def read_parts(directory: Path) -> PluginParts:
    root = Path(directory)
    files = [*(root / name for name in (*_BACKGROUND, *_INSIDE)), *(root / INTERFACE_DIRNAME).rglob("*")]
    return parts_of(file.relative_to(root).as_posix() for file in files if file.is_file())


def needs_restart(manifest: PluginManifest, parts: PluginParts) -> bool:
    """Whether turning this plugin on or off only takes effect at the next launch.

    By then Qt has loaded the original of a replaced file, and Kroma's own parts are
    connected to the original of a wrapped function.
    """
    return bool(parts.interface or manifest.functions or manifest.restart)
