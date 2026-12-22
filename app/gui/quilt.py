"""The native Quilt modules shipped with the application, and Nocturne's previews of them."""
from pathlib import Path
import sys

# Which Quilt is pinned lives in packaging/quilt/quilt.lock.json; scripts/fetch-quilt
# installs it into runtime_root(), scripts/build-quilt builds one there from source.

# These are relative to app.gui.nocturne.gui_root(). No launch loads them.
# Quilt's standard controls in Nocturne's theme: scripts/preview-quilt, the smoke
# test and the theme tests.
PREVIEW_ENTRY = "previews/QuiltPreview.qml"
# The three-panel dock: scripts/preview-quilt --dock.
DOCK_ENTRY = "previews/DockPreview.qml"
# Every Quilt control in Nocturne's theme, in one window: scripts/preview-quilt --showcase.
SHOWCASE_ENTRY = "previews/QuiltShowcase.qml"


def runtime_root() -> Path:
    if getattr(sys, "frozen", False):
        base = Path(sys._MEIPASS)
    else:
        base = Path(__file__).resolve().parents[2] / "build"
    return base / "quilt-runtime"


def add_import_path(engine):
    # addImportPath prepends. Call this *after* adding any other import path.
    root = runtime_root()
    if root.is_dir():
        engine.addImportPath(str(root))
