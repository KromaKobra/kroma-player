"""What the programs Kroma and its plugins need say their versions are.

Asking means running the program, and some take their time: one that is a single file
on Windows often unpacks itself on every run. So it is done on a worker thread, and only once
somebody looks at Settings. Until there is an answer :meth:`ProgramVersions.known` gives
the last one, or nothing, and a program with no known version is never called too old.
"""
from __future__ import annotations

import threading
from typing import Any, Dict, Iterator, Sequence, Set, Tuple

from PySide6.QtCore import QObject, QThreadPool, Signal, Slot

from app.plugins import programs

FFMPEG_ARGS = ("-version",)

_Key = Tuple[str, Tuple[str, ...]]      # where the program is, and what it is asked with


class ProgramVersions(QObject):
    """The answers, shared by every page that shows one."""

    #: Everything that was asked has answered, and some of it is new.
    changed = Signal()
    # From the worker to this object's thread.
    _answered = Signal(object, str)

    def __init__(self, host: Any = None, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._host = host
        self._versions: Dict[_Key, str] = {}
        self._asked: Set[_Key] = set()
        self._news = False
        self._looked = False
        self._cancelled = threading.Event()
        # One at a time: nobody is waiting, and each can be a heavy start.
        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(1)
        self._answered.connect(self._keep)
        if host is not None and hasattr(host, "plugins_changed"):
            host.plugins_changed.connect(self._on_plugins_changed)

    @property
    def busy(self) -> bool:
        return bool(self._asked)

    def known(self, name: str, args: Sequence[str]) -> str:
        """The first line *name* printed for *args*, or ``""``. Runs nothing."""
        return self._versions.get((programs.path_of(name) or "", tuple(args)), "")

    @Slot()
    def look_again(self) -> None:
        """Find every program again, and ask each for its version. Returns at once."""
        programs.clear_cache()
        self._looked = True
        self._ask(again=True)

    @Slot()
    def _on_plugins_changed(self) -> None:
        # At launch too, when nobody has looked yet.
        if self._looked:
            self._ask(again=False)

    def _wanted(self) -> Iterator[Tuple[str, Tuple[str, ...]]]:
        yield "ffmpeg", FFMPEG_ARGS
        for record in (self._host.records() if self._host is not None else ()):
            for program in (record.manifest.programs if record.manifest else ()):
                yield program.name, tuple(program.version_args)

    def _ask(self, again: bool) -> None:
        if self._cancelled.is_set():
            return
        for name, args in self._wanted():
            key = (programs.path_of(name) or "", args)
            if key[0] and key not in self._asked and (again or key not in self._versions):
                self._asked.add(key)
                self._pool.start(lambda key=key: self._read(key))

    def _read(self, key: _Key) -> None:
        """On the worker thread."""
        self._answered.emit(key, programs.read_version(*key, self._cancelled))

    @Slot(object, str)
    def _keep(self, key: _Key, version: str) -> None:
        self._asked.discard(key)
        if self._versions.get(key, "") != version:
            self._news = True
        self._versions[key] = version
        if self._news and not self._asked:
            self._news = False
            self.changed.emit()

    def shutdown(self) -> None:
        """End the program that may be running, and wait for its thread."""
        self._cancelled.set()
        self._pool.clear()
        self._pool.waitForDone()
