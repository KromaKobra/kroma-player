"""Starting Kroma again, once this one has closed as it always does.

:func:`request` only notes that it is wanted. ``main`` calls
:func:`restart_if_requested` when the event loop has ended, by which time the window
has asked about unsaved edits and the queue and the settings are on disk. So a restart
is an ordinary quit followed by an ordinary launch, and nothing has to survive it.
"""
from __future__ import annotations

import logging
import os
import subprocess
import sys
from typing import Dict, List, Mapping, Sequence, Tuple

from app.update.apply import handoff_environment

logger = logging.getLogger(__name__)

#: What the user asked of one launch only.
ONE_LAUNCH_FLAGS = ("--safe-mode", "--reset-layout")

_requested = False


def restart_command(
    argv: Sequence[str], environ: Mapping[str, str],
) -> Tuple[List[str], Dict[str, str]]:
    """What to run, and in which environment. *argv* is how this process was started.

    An AppImage has to be started from its file. The executable in it is in a folder
    that is unmounted when this process ends.
    """
    appimage = environ.get("APPIMAGE", "").strip() if getattr(sys, "frozen", False) else ""
    kept = [argument for argument in argv[1:] if argument not in ONE_LAUNCH_FLAGS]
    return [appimage or sys.executable, *kept], handoff_environment(dict(environ))


def request() -> None:
    """Start again when this Kroma has closed."""
    global _requested
    _requested = True


def restart_if_requested() -> None:
    """The last thing a process does. Does not return if a restart was asked for."""
    if not _requested:
        return
    # From source there may be a `-m` in front of what `sys.argv` has.
    argv = sys.argv if getattr(sys, "frozen", False) else sys.orig_argv
    command, environment = restart_command(argv, os.environ)
    logger.info("Restarting")
    try:
        _start(command, environment)
    except OSError as exc:
        logger.error("Could not start %s again: %s", command[0], exc)


def _start(command: List[str], environment: Dict[str, str]) -> None:
    if sys.platform == "win32":
        # There is no exec there. This process ends by itself in a moment.
        subprocess.Popen(  # noqa: S603
            command, env=environment, close_fds=True,
            creationflags=subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP,
        )
        return
    for stream in (sys.stdout, sys.stderr):
        if stream is not None:
            stream.flush()
    os.execve(command[0], command, environment)
