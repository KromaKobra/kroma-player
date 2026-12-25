"""The outside programs a plugin needs: where they are, and whether they are new enough.

A plugin names its programs in ``requires.programs``; the host finds each one
with exactly the rule the core uses for ffmpeg —
:func:`app.utils.binaries.resolve_program`, bundled then beside the executable
then PATH — and passes the paths in ``initialize``. A plugin therefore never
searches PATH itself, and the Dependencies page and the plugin cannot disagree
about which copy is in use.

A program can carry a ``minVersion``. Some go stale rather than old — a
downloader whose upstream changes every few weeks does not degrade when it falls
behind, it stops working, with an error that names nothing about versions — so
the floor is shown on the Dependencies page *before* anything fails.

ADR 0012's rule carries over unchanged and is the reason :func:`is_stale` is
shaped the way it is: **a version this cannot read is never called stale**.
Telling someone a perfectly good program is too old sends them off updating
something that was never the problem, which is worse than missing the warning
for the few builds that print something odd.
"""
from __future__ import annotations

import re
import subprocess
import threading
import time
from dataclasses import dataclass
from typing import Dict, Optional, Sequence, Tuple

from app.utils.binaries import clear_cache as _clear_paths, resolve_program
from app.utils.proc import no_window

_NUMBER_RUN_RE = re.compile(r"\d+(?:\.\d+)+")


@dataclass(frozen=True)
class ProgramStatus:
    """One program as the Dependencies page shows it."""

    name: str
    path: str
    available: bool
    version: str
    minimum_version: str
    stale: bool
    needed_by: Tuple[str, ...] = ()

    def as_dict(self) -> Dict[str, object]:
        return {
            "name": self.name,
            "path": self.path,
            "available": self.available,
            "version": self.version,
            "minimumVersion": self.minimum_version,
            "stale": self.stale,
            "neededBy": list(self.needed_by),
        }


def path_of(name: str) -> Optional[str]:
    """Where *name* is, by the core's own rule, or None."""
    return resolve_program(name)


def read_version(executable: str, args: Sequence[str], cancelled: threading.Event,
                 timeout: float = 10) -> str:
    """The first line *executable* prints for *args*, or ``""`` when it cannot be asked.

    Runs it, which can take seconds: for a worker thread, see
    :mod:`app.plugins.program_versions`. It is ended when *cancelled* is set, or after
    *timeout* seconds.
    """
    try:
        process = subprocess.Popen(
            [executable, *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, encoding="utf-8", errors="replace", **no_window(),
        )
    except OSError:
        return ""
    deadline = time.monotonic() + timeout
    while True:
        try:
            output, errors = process.communicate(timeout=0.1)
            break
        except subprocess.TimeoutExpired:
            if cancelled.is_set() or time.monotonic() > deadline:
                process.kill()
                # Not for the rest of its output: what it started itself still holds
                # that open, and goes on. A single-file program on Windows is often two.
                process.wait()
                return ""
    text = (output or errors or "").strip()
    return text.splitlines()[0].strip() if text and process.returncode == 0 else ""


def _numbers(version: str) -> Optional[Tuple[int, ...]]:
    """The dotted number in *version* as a tuple, or None when there is none.

    Takes the first run of dotted digits, so ``ffmpeg version 7.1`` and
    ``deno 2.4.1 (stable, …)`` both read; a string with no such run is
    unreadable, and unreadable is never stale.
    """
    found = _NUMBER_RUN_RE.search(version or "")
    if not found:
        return None
    try:
        return tuple(int(part) for part in found.group(0).split("."))
    except ValueError:
        return None


def is_stale(version: str, minimum: str) -> bool:
    """True when *version* is readably older than *minimum*.

    False for no minimum, for an unreadable version, and for an unreadable
    minimum. Both are padded to the same length so ``2026.8`` against
    ``2026.08.19`` compares as the dates they are.
    """
    if not minimum:
        return False
    have, want = _numbers(version), _numbers(minimum)
    if have is None or want is None:
        return False
    width = max(len(have), len(want))
    return have + (0,) * (width - len(have)) < want + (0,) * (width - len(want))


def status(
    name: str,
    *,
    minimum: str = "",
    version: str = "",
    needed_by: Sequence[str] = (),
) -> ProgramStatus:
    """Everything the Dependencies page draws for one program. Runs nothing: *version* is
    what :class:`~app.plugins.program_versions.ProgramVersions` knows."""
    path = path_of(name) or ""
    return ProgramStatus(
        name=name,
        path=path,
        available=bool(path),
        version=version,
        minimum_version=minimum,
        stale=bool(path) and is_stale(version, minimum),
        needed_by=tuple(needed_by),
    )


def clear_cache() -> None:
    """Forget every path, so a re-check sees what is installed now."""
    _clear_paths()
