"""Installing a plugin from a ``.kpp``, and removing one.

What a package looks like, and which ones are refused for it, is in
:mod:`app.plugins.package`. Three more are refused here: one that was changed after a key
Kroma trusts signed it, one that was compiled for another Python or Qt, and one that calls
itself Kroma's and is not.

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

**What the package said about itself is kept** beside the plugin, in ``kpp.json``: who
vouches for it, and what it was compiled for. Kroma's next release may have another
Python, and then the plugin has to stay off instead of failing somewhere inside.

**Uninstalling removes code, never data.** Whether the plugin was on, its
consent and its settings live in the vault and stay there, and the ids it
identified tracks with are columns the core owns. Reinstalling brings all of it
back exactly as it was.
"""
from __future__ import annotations

import json
import logging
import shutil
import uuid
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Optional

from app.plugins import signing
from app.plugins.manifest import PluginManifest, PluginManifestError, load_manifest
from app.plugins.package import Package, PackageError, built_for_problem, open_package, unpack
from app.plugins.paths import plugin_dir, plugins_root

logger = logging.getLogger(__name__)

#: The ids that only plugins made by Kroma may have.
OFFICIAL_PREFIX = "kroma."
#: What the package said about itself, in the folder of the plugin installed from it.
NOTE_FILENAME = "kpp.json"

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

    package: Package
    #: Who vouches for it: ``"made"``, ``"endorsed"`` or ``""``. See :mod:`app.plugins.signing`.
    trust: str
    installed_version: str = ""

    @property
    def manifest(self) -> PluginManifest:
        return self.package.manifest


def inspect(path: Path | str) -> Inspection:
    """Read a package without installing it. Raises :class:`InstallError`."""
    try:
        package = open_package(Path(path))
        trust = signing.trust(package.header, package.signatures, signing.KROMA_KEYS)
    except (PackageError, signing.Tampered) as exc:
        raise InstallError(str(exc)) from exc
    manifest = package.manifest
    if manifest.id.startswith(OFFICIAL_PREFIX) and trust != signing.MADE:
        raise InstallError(f'Only Kroma can sign plugins whose id starts with "{OFFICIAL_PREFIX}"')
    problem = built_for_problem(package.built_for)
    if problem:
        raise InstallError(problem)

    installed = ""
    try:
        installed = load_manifest(plugin_dir(manifest.id)).version
    except PluginManifestError:
        pass
    return Inspection(package, trust, installed)


def read_note(directory: Path) -> tuple[str, str]:
    """``(trust, problem)`` of the plugin installed in *directory*, both ``""`` if there is no note."""
    try:
        note: Any = json.loads((directory / NOTE_FILENAME).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        note = None
    note = note if isinstance(note, dict) else {}
    trust, built_for = note.get("trust"), note.get("built_for")
    return (trust if trust in (signing.MADE, signing.ENDORSED) else "",
            built_for_problem(built_for) if isinstance(built_for, dict) else "")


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
        unpack(inspection.package, staging)
        # Over one that the package may have brought along to vouch for itself.
        (staging / NOTE_FILENAME).write_text(json.dumps({
            "trust": inspection.trust, "built_for": dict(inspection.package.built_for),
        }), encoding="utf-8")
        load_manifest(staging)
        if later:
            _forget_pending(manifest.id)
            staging.rename(root / f"{NEXT_PREFIX}{manifest.id}")
            return manifest
        if stop is not None:
            stop(manifest.id)
        _put_in_place(staging, manifest.id)
    except (PackageError, PluginManifestError) as exc:
        shutil.rmtree(staging, ignore_errors=True)
        raise InstallError(str(exc)) from exc
    except OSError as exc:
        shutil.rmtree(staging, ignore_errors=True)
        raise InstallError(f"Could not install {manifest.name}: {exc}") from exc

    logger.info("Installed plugin %s %s", manifest.id, manifest.version)
    return manifest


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
