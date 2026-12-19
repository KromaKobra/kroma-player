"""Host-owned Quilt modules. A GUI package never supplies the native path."""
from dataclasses import replace
from pathlib import Path
import sys

REVISION = "b03f6a6d582c2701155824df2fbef1dad1afad2e"

# Nocturne's controls beside Quilt's, inside Nocturne's own bundle. No launch
# loads it: scripts/preview-quilt, the smoke test and the theme tests do.
PREVIEW_ENTRY = "previews/QuiltPreview.qml"


def runtime_root() -> Path:
    if getattr(sys, "frozen", False):
        base = Path(sys._MEIPASS)
    else:
        base = Path(__file__).resolve().parents[2] / "build"
    return base / "quilt-runtime"


def add_import_path(engine):
    # addImportPath prepends. Call *after* adding each bundle, including fallback.
    root = runtime_root()
    if root.is_dir():
        if sys.platform == "win32":
            _preload_backing_libraries(root)
        engine.addImportPath(str(root))


# Kept loaded for the life of the process; also stops a second engine reloading them.
_preloaded = {}


def _preload_backing_libraries(root):
    """Load each module's backing DLL (quilt.dll beside quiltplugin.dll) by full path.

    Linux finds a plugin's sibling library through $ORIGIN. Windows has no
    equivalent: Qt loads quiltplugin.dll with the standard search order, which
    looks neither beside the plugin nor in PySide6's folder, so the plugin fails
    with "The specified module could not be found". Loading the backing libraries
    first, with PySide6's Qt on the search path, lets the loader match the
    plugin's imports by name. A library that will not load is left for Qt to
    report when the import is attempted.
    """
    import ctypes
    import logging
    import os

    import PySide6

    log = logging.getLogger(__name__)
    if "PySide6" not in _preloaded:
        _preloaded["PySide6"] = os.add_dll_directory(os.path.dirname(PySide6.__file__))
    flags = 0x00000100 | 0x00001000  # LOAD_LIBRARY_SEARCH_DLL_LOAD_DIR | _DEFAULT_DIRS
    for qmldir in sorted(root.rglob("qmldir")):
        plugins = set()
        for line in qmldir.read_text(encoding="utf-8").splitlines():
            words = line.split()
            if words[:1] == ["optional"]:
                words = words[1:]
            if len(words) > 1 and words[0] == "plugin":
                plugins.add(words[1].lower() + ".dll")
        for dll in sorted(qmldir.parent.glob("*.dll")):
            key = str(dll).lower()
            if dll.name.lower() in plugins or key in _preloaded:
                continue
            try:
                _preloaded[key] = ctypes.WinDLL(str(dll), winmode=flags)
            except OSError as exc:
                log.warning("Could not preload Quilt library %s: %s", dll, exc)


def preview_of(resolved, *, dock=False):
    """*resolved*, a Nocturne bundle, opened at its Quilt preview."""
    entry = "previews/DockPreview.qml" if dock else PREVIEW_ENTRY
    return replace(resolved, manifest=replace(resolved.manifest, entry=entry))
