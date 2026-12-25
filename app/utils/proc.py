"""Running child processes without a console window flashing in the user's face.

Every ffmpeg call in the app used to carry its own copy of the same
``subprocess.run`` wrapper, and none of them passed the Windows flags that keep
a console window from appearing. That was tolerable while ffmpeg only ran during
an import — one flash, buried under a progress bar — but export runs it once per
track, on demand, so the flashing became impossible to ignore.

The two halves live here together because they are only ever correct together:
:func:`no_window` is what makes a child process invisible, and :func:`run_ffmpeg`
is the only reason most callers spawn one. :func:`read_ffmpeg` is for the caller
that wants what ffmpeg writes, and may have to stop it halfway.
"""
from __future__ import annotations

import os
import subprocess
import sys
import threading
import time

# The message is the same wherever ffmpeg turns out to be missing, and it needs
# to distinguish "you are running a release build and something is broken" from
# "you are running from source and skipped a setup step".
FFMPEG_MISSING = (
    "ffmpeg is not available — it ships inside release builds, so from "
    "source you need it installed and on PATH"
)


def no_window() -> dict:
    """Keyword arguments that keep a child process off the screen on Windows.

    Empty everywhere else, so callers can splat it unconditionally.
    """
    if sys.platform != "win32":
        return {}
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    return {"startupinfo": startupinfo,
            "creationflags": subprocess.CREATE_NO_WINDOW}


def _environment() -> dict[str, str] | None:
    """What ffmpeg is started with: this process's environment, but for one thing.

    A Linux release starts with its own libraries in front of the system's. The
    user's ffmpeg would load those, and stop when they are not the ones it was
    built with. PyInstaller keeps what the variable was before.
    """
    if not getattr(sys, "frozen", False):
        return None
    environment = dict(os.environ)
    environment.pop("LD_LIBRARY_PATH", None)
    if "LD_LIBRARY_PATH_ORIG" in environment:
        environment["LD_LIBRARY_PATH"] = environment["LD_LIBRARY_PATH_ORIG"]
    return environment


def run_ffmpeg(command: list[str]) -> None:
    """Run ffmpeg to completion, surfacing a readable error on failure.

    ffmpeg writes everything interesting to stderr and says nothing at all on
    success, so output is captured and only replayed as part of an exception.
    """
    try:
        subprocess.run(command, check=True, capture_output=True, text=True,
                       env=_environment(), **no_window())
    except FileNotFoundError as exc:
        raise RuntimeError(FFMPEG_MISSING) from exc
    except subprocess.CalledProcessError as exc:
        message = (exc.stderr or exc.stdout or str(exc)).strip()
        raise RuntimeError(f"ffmpeg failed: {message}") from exc


def read_ffmpeg(command: list[str], cancelled: threading.Event | None = None, timeout: float = 60,
                background: bool = False) -> bytes:
    """Run ffmpeg and return what it writes to its output.

    Fails as :func:`run_ffmpeg` does. ffmpeg is ended, and that is a failure too,
    when *cancelled* is set or after *timeout* seconds. In the *background* it has a
    low priority.
    """
    options = no_window()
    if background and sys.platform == "win32":
        options["creationflags"] |= subprocess.BELOW_NORMAL_PRIORITY_CLASS
    try:
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                   stderr=subprocess.PIPE, env=_environment(), **options)
    except FileNotFoundError as exc:
        raise RuntimeError(FFMPEG_MISSING) from exc
    if background and sys.platform != "win32":
        try:
            os.setpriority(os.PRIO_PROCESS, process.pid, 19)
        except OSError:
            pass    # It has ended already, or this is not allowed. It runs as it is then.
    deadline = time.monotonic() + timeout
    with process:
        while True:
            try:
                output, errors = process.communicate(timeout=0.1)
                break
            except subprocess.TimeoutExpired:
                if time.monotonic() > deadline or (cancelled is not None and cancelled.is_set()):
                    process.kill()
                    process.communicate()
                    raise RuntimeError("ffmpeg was stopped") from None
    if process.returncode:
        message = errors.decode(errors="replace").strip() or f"exit code {process.returncode}"
        raise RuntimeError(f"ffmpeg failed: {message}")
    return output
