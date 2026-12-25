"""Whether the last launch with plugins that run something in Kroma got a window up.

A note is written before the first of them runs and removed a few seconds after the
window is there. One that is still there at the next launch means that Kroma crashed
or hung while starting, and it names the plugins that were on. That launch leaves
them out, so a plugin that crashes Kroma can always be turned off in Settings.

The note has the process id of its writer, so that a second copy of Kroma, starting
at the same moment, is not taken for a crash.
"""
from __future__ import annotations

import json
import logging
import os
import time
from pathlib import Path
from typing import List, Sequence

from app.plugins.paths import pid_alive, plugins_root

logger = logging.getLogger(__name__)

NOTE_FILENAME = ".starting"

#: No launch takes this long. The process id in an older note may since have gone to
#: another program, as they do after the computer restarts.
LAUNCH_SECONDS = 120


class LaunchGuard:
    """The note. Nothing here fails: a folder that cannot be written costs the note only."""

    def __init__(self) -> None:
        self._mine = False

    @property
    def _note(self) -> Path:
        return plugins_root() / NOTE_FILENAME

    def _read(self) -> dict:
        try:
            note = json.loads(self._note.read_text(encoding="utf-8"))
            return {"pid": int(note["pid"]), "at": float(note["at"]),
                    "plugins": [str(plugin_id) for plugin_id in note["plugins"]]}
        except (OSError, ValueError, KeyError, TypeError):
            return {}

    @staticmethod
    def _starting(note: dict) -> bool:
        """Whether another Kroma wrote it a moment ago, and is still at it."""
        return (0 <= time.time() - note["at"] < LAUNCH_SECONDS
                and note["pid"] != os.getpid() and pid_alive(note["pid"]))

    def failed(self) -> List[str]:
        """The plugins that were on when a launch never finished."""
        note = self._read()
        return [] if not note or self._starting(note) else note["plugins"]

    def begin(self, plugin_ids: Sequence[str]) -> None:
        """Say which plugins are about to run. Another Kroma's note is left alone."""
        note = self._read()
        if note and self._starting(note):
            return
        try:
            self._note.parent.mkdir(parents=True, exist_ok=True)
            self._note.write_text(json.dumps({
                "pid": os.getpid(), "at": time.time(), "plugins": list(plugin_ids),
            }), encoding="utf-8")
            self._mine = True
        except OSError as exc:
            logger.warning("Could not note that plugins are starting: %s", exc)

    def good(self) -> None:
        """The window is up. Removes the note if this launch wrote it."""
        if self._mine:
            self._mine = False
            self.forget()

    def forget(self) -> None:
        """Remove the note, whoever wrote it."""
        try:
            self._note.unlink(missing_ok=True)
        except OSError as exc:
            logger.warning("Could not remove %s: %s", self._note, exc)
