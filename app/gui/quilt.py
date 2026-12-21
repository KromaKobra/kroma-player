"""Host-owned Quilt modules. A GUI package never supplies the native path."""
from dataclasses import replace
from pathlib import Path
import sys

# Which Quilt is pinned lives in packaging/quilt/quilt.lock.json; scripts/fetch-quilt
# installs it into runtime_root(), scripts/build-quilt builds one there from source.

# Quilt's standard controls in Nocturne's theme, inside Nocturne's own bundle. No
# launch loads it: scripts/preview-quilt, the smoke test and the theme tests do.
PREVIEW_ENTRY = "previews/QuiltPreview.qml"
# Every Quilt control in Nocturne's theme, in one window: scripts/preview-quilt --showcase.
SHOWCASE_ENTRY = "previews/QuiltShowcase.qml"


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
        engine.addImportPath(str(root))


def preview_of(resolved, *, dock=False, showcase=False):
    """*resolved*, a Nocturne bundle, opened at its Quilt preview."""
    entry = "previews/DockPreview.qml" if dock else SHOWCASE_ENTRY if showcase else PREVIEW_ENTRY
    return replace(resolved, manifest=replace(resolved.manifest, entry=entry))
