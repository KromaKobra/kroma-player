"""Reading a ``.kpp``. The other half, which writes one, is ``sdk/python/kroma_package.py``.

What a package looks like is described there. **Nothing in one is trusted.** Its names
are paths that somebody else wrote, and the classic attack is ``../../.bashrc``, so every
one is refused before anything is written if it could lead out of the plugin's folder or
be another file by a second name. Sizes and hashes are held to while the contents are
unpacked, so a file that swells runs out of allowance rather than out of disk.
"""
from __future__ import annotations

import hashlib
import json
import re
import struct
import sys
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, BinaryIO, List, Mapping, Tuple

from PySide6.QtCore import qVersion

from app.plugins.manifest import (
    MADE_FOR_ANOTHER, MANIFEST_FILENAME, PluginManifest, PluginManifestError, parse,
)

_MAGIC = b"KROMAKPP"
_LENGTHS = struct.Struct(">II")
#: How a package began before it had a form of its own, when it was a zip.
_ZIP = b"PK"

_MAX_HEADER = 4 * 1024 * 1024
_MAX_SIGNATURES = 64 * 1024
_CHUNK = 256 * 1024

#: Ceilings for one package. Generous for a plugin that brings a handful of Python
#: packages along, and small enough that a hostile one cannot fill a disk.
MAX_FILES = 10_000
MAX_TOTAL_BYTES = 512 * 1024 * 1024
MAX_FILE_BYTES = 256 * 1024 * 1024

_SHA256_RE = re.compile(r"[0-9a-f]{64}")
# What no name may hold. A backslash or a colon leads elsewhere on Windows, and half of a
# character cannot be written at all.
_UNSAFE_RE = re.compile(r"[\\:\x00-\x1f\ud800-\udfff]")


class PackageError(Exception):
    """This file cannot be used. The text is for the user."""


@dataclass(frozen=True)
class PackageFile:
    path: str
    size: int
    sha256: str
    executable: bool = False


@dataclass(frozen=True)
class Package:
    """What a package says about itself, checked. Its contents are not, until unpacked."""

    path: Path
    #: As it is in the file, which is what a signature is made over.
    header: bytes
    manifest: PluginManifest
    #: ``{}`` for one with its source in it, which runs anywhere.
    built_for: Mapping[str, str]
    files: Tuple[PackageFile, ...]
    signatures: Tuple[Mapping[str, str], ...]

    @property
    def size(self) -> int:
        """Bytes, once unpacked."""
        return sum(file.size for file in self.files)


def built_for_problem(built_for: Mapping[str, str]) -> str:
    """Why a plugin that was compiled for this Python and Qt cannot run here, or ``""``.

    Bytecode is for one version and no other. One with its source in it says nothing here.
    """
    here = {"python": "{}.{}".format(*sys.version_info), "qt": ".".join(qVersion().split(".")[:2])}
    if all(here.get(what) == version for what, version in built_for.items()):
        return ""
    return "Needs a build for this version of Kroma."


def _damaged(what: str = "") -> PackageError:
    return PackageError(f"The package is damaged{f': {what}' if what else ''}")


def _start(source: BinaryIO) -> Tuple[bytes, bytes]:
    """The header and the signatures. Leaves *source* where the contents begin."""
    start = source.read(len(_MAGIC) + _LENGTHS.size)
    if start.startswith(_ZIP):
        raise PackageError(MADE_FOR_ANOTHER)
    if not start.startswith(_MAGIC) or len(start) < len(_MAGIC) + _LENGTHS.size:
        raise PackageError("Not a Kroma plugin package")
    sizes = _LENGTHS.unpack_from(start, len(_MAGIC))
    if sizes[0] > _MAX_HEADER or sizes[1] > _MAX_SIGNATURES:
        raise _damaged("its header is too long")
    header, signatures = (source.read(size) for size in sizes)
    if (len(header), len(signatures)) != sizes:
        raise _damaged("it ends early")
    return header, signatures


def _files(raw: Any) -> Tuple[PackageFile, ...]:
    if not isinstance(raw, list):
        raise _damaged("it lists no files")
    if len(raw) > MAX_FILES:
        raise PackageError("The package holds more files than a plugin may")
    found: List[PackageFile] = []
    seen = {MANIFEST_FILENAME.casefold()}           # which comes from the header
    for entry in raw:
        entry = entry if isinstance(entry, dict) else {}
        name, size, digest = (entry.get(key) for key in ("path", "size", "sha256"))
        if (not isinstance(name, str) or type(size) is not int or size < 0
                or not isinstance(digest, str) or not _SHA256_RE.fullmatch(digest)):
            raise _damaged("a file is not described")
        # Windows drops a dot or a space at the end, and "main.py." is "main.py".
        if _UNSAFE_RE.search(name) or any(part != part.rstrip(". ") or not part
                                          for part in name.split("/")):
            raise PackageError(f"The package contains an unsafe path: {name!r}")
        if name.casefold() in seen:
            raise PackageError(f"The package contains {name!r} twice")
        seen.add(name.casefold())
        if size > MAX_FILE_BYTES:
            raise PackageError(f"{name!r} is larger than a plugin file may be")
        found.append(PackageFile(name, size, digest, entry.get("exec") is True))
    if sum(file.size for file in found) > MAX_TOTAL_BYTES:
        raise PackageError("The package is larger than a plugin may be")
    return tuple(found)


def open_package(path: Path) -> Package:
    """Read what a package says about itself. Nothing is unpacked or written."""
    path = Path(path)
    try:
        with open(path, "rb") as source:
            header, signed = _start(source)
    except OSError as exc:
        raise PackageError(f"Could not read the package: {exc}") from exc
    try:
        data, signatures = json.loads(header), json.loads(signed)
    except (ValueError, RecursionError) as exc:
        raise _damaged("its header cannot be read") from exc
    if not isinstance(data, dict) or not isinstance(data.get("manifest"), dict):
        raise _damaged("it has no manifest")
    if not isinstance(signatures, list) or not all(isinstance(one, dict) for one in signatures):
        raise _damaged("its signatures cannot be read")
    try:
        # First, because the rest of a package for another Kroma may be anything.
        manifest = parse(json.dumps(data["manifest"]), f"{path.name}:{MANIFEST_FILENAME}")
    except PluginManifestError as exc:
        raise PackageError(str(exc)) from exc
    built_for = data.get("built_for")
    if not isinstance(built_for, dict) or not all(isinstance(value, str) for value in built_for.values()):
        raise _damaged("it does not say what it was built for")
    return Package(path, header, manifest, built_for, _files(data.get("files")), tuple(signatures))


class _Contents:
    """The files of a package as one stream, a little at a time."""

    def __init__(self, source: BinaryIO) -> None:
        self._source = source
        self._stream = zlib.decompressobj()

    def read(self, limit: int) -> bytes:
        """Up to *limit* bytes, and none only at the end."""
        while not self._stream.eof:
            data = self._stream.unconsumed_tail or self._source.read(_CHUNK)
            try:
                out = self._stream.decompress(data, limit)
            except zlib.error as exc:
                raise _damaged() from exc
            if out:
                return out
            if not data:
                raise _damaged("it ends early")
        return b""

    def end(self) -> None:
        if self.read(1) or self._stream.unused_data or self._source.read(1):
            raise _damaged("it goes on after its last file")


def unpack(package: Package, target: Path) -> None:
    """Write every file, and ``plugin.json``, into the empty folder *target*.

    Raises :class:`PackageError` if the contents are not what the header says. What was
    written by then is the caller's to remove.
    """
    with open(package.path, "rb") as source:
        if _start(source)[0] != package.header:
            raise PackageError("The package changed while it was being read")
        contents = _Contents(source)
        for file in package.files:
            path = target / file.path
            path.parent.mkdir(parents=True, exist_ok=True)
            digest, left = hashlib.sha256(), file.size
            with open(path, "wb") as sink:
                while left:
                    data = contents.read(min(left, _CHUNK))
                    if not data:
                        raise _damaged(file.path)
                    digest.update(data)
                    sink.write(data)
                    left -= len(data)
            if digest.hexdigest() != file.sha256:
                raise _damaged(file.path)
            if file.executable:
                path.chmod(path.stat().st_mode | 0o755)
        contents.end()
    (target / MANIFEST_FILENAME).write_text(
        json.dumps(json.loads(package.header)["manifest"], indent=2), encoding="utf-8")
