"""Installing a plugin from a ``.kpp``, and removing one.

A ``.kpp`` is a zip of the plugin's folder: ``plugin.json``, the backend, its
vendored ``lib/``.

**Nothing in the archive is trusted to name its own location.** A zip entry is a
path the author wrote, and the classic attack is ``../../.bashrc``. Every name
is refused before anything is written if it is absolute, carries a drive letter
or a backslash, climbs out with ``..``, is a symlink, or duplicates another name
— case-insensitively, because on Windows and macOS ``Main.py`` and ``main.py``
are one file and the second write would silently replace the first. Totals are
capped too, so a zip bomb runs out of allowance rather than out of disk.

**Installing is atomic.** The package is extracted into a staging folder beside
the real one, its manifest is validated there, the running plugin is stopped,
and only then is the old folder moved aside and the new one moved in. The old
copy is kept until that move has succeeded, and put back if it has not — so a
failed upgrade leaves the previous version installed and working, never a
folder half one and half the other.

**A plugin whose code is running inside Kroma is changed at the next launch.** Its
folder has to stay as it is until then: a page or a module of it may be loaded at any
moment. ``later=True`` puts the new copy, or a note to remove the old one, beside it,
and :func:`finish_pending` does the rest before the host looks at the folder.

**Uninstalling removes code, never data.** Whether the plugin was on, its
consent and its settings live in the vault and stay there, and the ids it
identified tracks with are columns the core owns. Reinstalling brings all of it
back exactly as it was.
"""
from __future__ import annotations

import logging
import shutil
import stat
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import Callable, Optional

from app.plugins.manifest import (
    MANIFEST_FILENAME,
    PluginManifest,
    PluginManifestError,
    load_manifest,
    parse,
)
from app.plugins.paths import plugin_dir, plugins_root

logger = logging.getLogger(__name__)

KPP_SUFFIX = ".kpp"

#: Ceilings for one package. Generous for a plugin that vendors a handful of
#: pure-Python wheels — the official one is a few megabytes — and small enough
#: that a hostile archive cannot fill a disk.
MAX_FILES = 10_000
MAX_TOTAL_BYTES = 512 * 1024 * 1024
MAX_FILE_BYTES = 256 * 1024 * 1024

STAGING_PREFIX = ".new-"
BACKUP_PREFIX = ".old-"
# What waits for the next launch: a whole new copy, and an empty note.
NEXT_PREFIX = ".next-"
REMOVE_PREFIX = ".remove-"


class InstallError(Exception):
    """The package cannot be installed. Nothing was changed."""


@dataclass(frozen=True)
class Inspection:
    """What the install screen shows before anything is written."""

    manifest: PluginManifest
    path: Path
    files: int
    size: int
    installed_version: str = ""


def _check_names(archive: zipfile.ZipFile) -> tuple[int, int]:
    """Refuse every unsafe entry. Returns ``(file count, uncompressed bytes)``."""
    seen: set[str] = set()
    files = 0
    total = 0
    for info in archive.infolist():
        # As the package has it. On Windows zipfile makes "\\" a "/" in `filename`.
        name = info.orig_filename
        if not name or "\\" in name or name.startswith("/") or "\x00" in name:
            raise InstallError(f"The package contains an unsafe path: {name!r}")
        path = PurePosixPath(name)
        if any(part == ".." for part in path.parts):
            raise InstallError(f"The package contains an unsafe path: {name!r}")
        if path.parts and ":" in path.parts[0]:
            raise InstallError(f"The package contains a drive-letter path: {name!r}")
        mode = (info.external_attr >> 16) & 0o170000
        if mode == stat.S_IFLNK:
            raise InstallError(f"The package contains a symbolic link: {name!r}")
        folded = name.rstrip("/").casefold()
        if folded in seen:
            raise InstallError(f"The package contains {name!r} twice")
        seen.add(folded)
        if info.is_dir():
            continue
        files += 1
        if info.file_size > MAX_FILE_BYTES:
            raise InstallError(f"{name!r} is larger than a plugin file may be")
        total += info.file_size
        if files > MAX_FILES:
            raise InstallError("The package holds more files than a plugin may")
        if total > MAX_TOTAL_BYTES:
            raise InstallError("The package is larger than a plugin may be")
    return files, total


def inspect(path: Path | str) -> Inspection:
    """Read a package without installing it. Raises :class:`InstallError`.

    What the install screen is drawn from: the manifest, how big the package
    is, and which version — if any — it would replace.
    """
    path = Path(path)
    try:
        with zipfile.ZipFile(path) as archive:
            files, size = _check_names(archive)
            try:
                raw = archive.read(MANIFEST_FILENAME)
            except KeyError as exc:
                raise InstallError(f"The package has no {MANIFEST_FILENAME}") from exc
    except zipfile.BadZipFile as exc:
        raise InstallError("Not a Kroma plugin package — it is not a zip file") from exc
    except OSError as exc:
        raise InstallError(f"Could not read the package: {exc}") from exc

    try:
        manifest = parse(raw, f"{path.name}:{MANIFEST_FILENAME}")
    except PluginManifestError as exc:
        raise InstallError(str(exc)) from exc

    installed = ""
    try:
        installed = load_manifest(plugin_dir(manifest.id)).version
    except PluginManifestError:
        pass
    return Inspection(manifest, path, files, size, installed)


def _extract(archive: zipfile.ZipFile, target: Path) -> None:
    """Extract every entry under *target*, re-checking each resolved path."""
    root = target.resolve()
    for info in archive.infolist():
        destination = (target / info.filename).resolve()
        if destination != root and not destination.is_relative_to(root):
            raise InstallError(f"The package contains an unsafe path: {info.filename!r}")
        if info.is_dir():
            destination.mkdir(parents=True, exist_ok=True)
            continue
        destination.parent.mkdir(parents=True, exist_ok=True)
        with archive.open(info) as source, open(destination, "wb") as sink:
            shutil.copyfileobj(source, sink)
        # Keep the executable bit, which zip carries in the high bits and
        # extract() would drop. Nothing else of the mode is honoured.
        if (info.external_attr >> 16) & 0o111:
            destination.chmod(destination.stat().st_mode | 0o755)


def install(
    path: Path | str, *, stop: Optional[Callable[[str], None]] = None, later: bool = False,
) -> PluginManifest:
    """Install the package at *path*, replacing any installed copy.

    *stop* is called with the plugin id after the new copy has been validated
    and before anything is moved, so the running process is not executing out
    of a folder that is about to be renamed. With *later* nothing is moved: the new
    copy waits for the next launch, and an earlier one that waited is dropped. Raises
    :class:`InstallError`; on any failure the previously installed copy is left as
    it was.
    """
    inspection = inspect(path)
    manifest = inspection.manifest
    root = plugins_root()
    root.mkdir(parents=True, exist_ok=True)
    token = uuid.uuid4().hex[:8]
    staging = root / f"{STAGING_PREFIX}{manifest.id}-{token}"

    try:
        staging.mkdir()
        with zipfile.ZipFile(inspection.path) as archive:
            _check_names(archive)
            _extract(archive, staging)
        try:
            staged = load_manifest(staging)
        except PluginManifestError as exc:
            raise InstallError(str(exc)) from exc
        if staged.id != manifest.id:
            raise InstallError("The package's manifest changed while it was being read")

        if later:
            _forget_pending(manifest.id)
            staging.rename(root / f"{NEXT_PREFIX}{manifest.id}")
            return staged
        if stop is not None:
            stop(manifest.id)
        _put_in_place(staging, manifest.id)
    except InstallError:
        shutil.rmtree(staging, ignore_errors=True)
        raise
    except (OSError, zipfile.BadZipFile) as exc:
        shutil.rmtree(staging, ignore_errors=True)
        raise InstallError(f"Could not install {manifest.name}: {exc}") from exc

    logger.info("Installed plugin %s %s", manifest.id, manifest.version)
    return staged


def _put_in_place(new: Path, plugin_id: str) -> None:
    """Make the folder *new* the installed copy. The old one is back if that fails."""
    target = plugin_dir(plugin_id)
    backup = plugins_root() / f"{BACKUP_PREFIX}{plugin_id}-{uuid.uuid4().hex[:8]}"
    moved_old = False
    if target.exists():
        target.rename(backup)
        moved_old = True
    try:
        new.rename(target)
    except OSError:
        if moved_old and not target.exists():
            backup.rename(target)
        raise
    shutil.rmtree(backup, ignore_errors=True)


def uninstall(
    plugin_id: str, *, stop: Optional[Callable[[str], None]] = None, later: bool = False,
) -> bool:
    """Remove *plugin_id*'s code, or with *later* at the next launch. Returns whether there was any.

    Its vault-side record — enabled, consent, settings — is deliberately left
    alone; see the module docstring.
    """
    target = plugin_dir(plugin_id)
    if not target.exists():
        return False
    if later:
        try:
            _forget_pending(plugin_id)
            (plugins_root() / f"{REMOVE_PREFIX}{plugin_id}").touch()
        except OSError as exc:
            raise InstallError(f"Could not remove {plugin_id}: {exc}") from exc
        return True
    if stop is not None:
        stop(plugin_id)
    graveyard = plugins_root() / f"{BACKUP_PREFIX}{plugin_id}-{uuid.uuid4().hex[:8]}"
    try:
        # Renamed first so the folder stops being a plugin in one step, then
        # deleted at leisure. A delete that fails halfway leaves a dot-folder
        # nothing will load, not a plugin missing half its files.
        target.rename(graveyard)
    except OSError as exc:
        raise InstallError(f"Could not remove {plugin_id}: {exc}") from exc
    shutil.rmtree(graveyard, ignore_errors=True)
    logger.info("Uninstalled plugin %s", plugin_id)
    return True


def pending(plugin_id: str) -> str:
    """What waits for the next launch: ``"update"``, ``"remove"`` or ``""``."""
    root = plugins_root()
    if (root / f"{REMOVE_PREFIX}{plugin_id}").exists():
        return "remove"
    return "update" if (root / f"{NEXT_PREFIX}{plugin_id}").is_dir() else ""


def _forget_pending(plugin_id: str) -> None:
    (plugins_root() / f"{REMOVE_PREFIX}{plugin_id}").unlink(missing_ok=True)
    waiting = plugins_root() / f"{NEXT_PREFIX}{plugin_id}"
    if waiting.exists():
        shutil.rmtree(waiting)


def finish_pending() -> None:
    """Do what waited for this launch. Before the host looks at the folder.

    What cannot be done now still waits, and the plugin is as it was.
    """
    root = plugins_root()
    if not root.is_dir():
        return
    for child in sorted(root.iterdir()):
        try:
            if child.name.startswith(NEXT_PREFIX):
                plugin_id = child.name.removeprefix(NEXT_PREFIX)
                _put_in_place(child, plugin_id)
                logger.info("Updated plugin %s", plugin_id)
            elif child.name.startswith(REMOVE_PREFIX):
                uninstall(child.name.removeprefix(REMOVE_PREFIX))
                child.unlink()
        except (OSError, InstallError) as exc:
            logger.warning("Could not finish %s: %s", child.name, exc)


def sweep_leftovers() -> None:
    """Delete staging and backup folders a crashed install left behind."""
    root = plugins_root()
    if not root.is_dir():
        return
    for child in root.iterdir():
        if child.name.startswith((STAGING_PREFIX, BACKUP_PREFIX)):
            shutil.rmtree(child, ignore_errors=True)
