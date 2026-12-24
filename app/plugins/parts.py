"""What a plugin has, read from its folder without running any of it.

A plugin's folders say what it does: ``inside/`` is Python that runs in Kroma,
``interface/`` holds files that take the place of the ones at the same paths in
``gui/``, and ``main.py`` is a process of its own. Every part is optional.

This is also how Kroma knows that a plugin needs a restart. The plugin is not asked.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Tuple

if TYPE_CHECKING:
    from app.plugins.manifest import PluginManifest

INSIDE_DIRNAME = "inside"
INTERFACE_DIRNAME = "interface"

#: What Qt makes of a file, and reads when it stands beside one.
_COMPILED = (".qmlc", ".jsc")


@dataclass(frozen=True)
class PluginParts:
    """What a plugin's folder holds."""

    #: A process of its own.
    background: bool = False
    #: Code that runs inside Kroma.
    inside: bool = False
    #: The files that take the place of Kroma's, as paths in ``gui/``. Sorted.
    interface: Tuple[str, ...] = ()


def _python(directory: Path, name: str) -> bool:
    """Whether there is a ``name.py`` in *directory*, or a compiled one."""
    return any((directory / f"{name}{suffix}").is_file() for suffix in (".py", ".pyc"))


def read_parts(directory: Path) -> PluginParts:
    root = Path(directory)
    interface = root / INTERFACE_DIRNAME
    files = (path.relative_to(interface) for path in interface.rglob("*") if path.is_file())
    return PluginParts(
        background=_python(root, "main"),
        inside=_python(root / INSIDE_DIRNAME, "__init__"),
        interface=tuple(sorted(
            file.as_posix() for file in files
            if file.suffix not in _COMPILED and not any(part.startswith(".") for part in file.parts)
        )),
    )


def needs_restart(manifest: PluginManifest, parts: PluginParts) -> bool:
    """Whether turning this plugin on or off only takes effect at the next launch.

    By then Qt has loaded the original of a replaced file, and Kroma's own parts are
    connected to the original of a wrapped function.
    """
    return bool(parts.interface or manifest.functions or manifest.restart)
