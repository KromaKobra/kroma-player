"""The Quilt showcase: every public Quilt control in Nocturne's theme, in one window.

Runs scripts/preview-quilt --showcase in its own process, offscreen. Needs the
native modules from scripts/fetch-quilt.
"""
from pathlib import Path
import re
import subprocess
import sys

from PySide6.QtGui import QImage
import pytest

from app.gui.quilt import runtime_root
from test_quilt_theme import SCRIPT, needs_quilt, problems

ROOT = Path(__file__).resolve().parents[1]
SHOWCASE = ROOT / "gui" / "nocturne" / "previews" / "QuiltShowcase.qml"

# Public types the showcase does not place, and why.
NOT_PLACED = {
    "ApplicationWindow": "a plain Window keeps the ambient backdrop behind the title bar",
    "MenuBar": "the TitleBar holds one",
    "MenuBarItem": "the TitleBar's MenuBar makes them",
    "TrackPart": "a part the controls draw with",
    "SwitchPart": "a part the controls draw with",
    "CheckPart": "a part the controls draw with",
    "DialPart": "a part the controls draw with",
    "Spinner": "a part the controls draw with",
    "WindowOverlay": "a part the controls draw with",
    "Rebind": "a helper with nothing to see",
}


def public_types(module):
    """Each public QML type a staged Quilt module lists, without singletons or scripts."""
    qmldir = runtime_root() / Path(*module.split(".")) / "qmldir"
    found = (re.match(r"(\w+) [\d.]+ \w+\.qml$", line) for line in qmldir.read_text(encoding="utf-8").splitlines())
    return {match.group(1) for match in found if match}


@needs_quilt
@pytest.mark.parametrize("module, prefix", [("Quilt.Controls", "C"), ("Quilt.Style", "S")])
def test_every_public_control_is_in_the_showcase(module, prefix):
    source = SHOWCASE.read_text(encoding="utf-8")
    missing = {name for name in public_types(module) - NOT_PLACED.keys()
               if not re.search(rf"\b{prefix}\.{name}\b", source)}
    assert missing == set(), f"add these to {SHOWCASE.name}, or to NOT_PLACED with a reason"


@needs_quilt
def test_showcase_loads_themed_and_closes_cleanly(tmp_path):
    """Loads, has Nocturne's colours, follows each appearance, and exits without a warning."""
    ran = subprocess.run([sys.executable, SCRIPT, "--showcase", "--capture", tmp_path, "--only", "dark", "light"],
                         capture_output=True, text=True, timeout=120)
    assert ran.returncode == 0, ran.stderr
    assert problems(ran.stderr.splitlines()) == []
    shots = sorted(path.name for path in tmp_path.glob("*.png"))
    assert shots == sorted(f"{mode}-{page}.png" for mode in ("dark", "light")
                           for page in ("controls", "fields", "tokens", "icons", "lists"))
    image = QImage(str(tmp_path / "dark-controls.png"))
    assert (image.width(), image.height()) == (1440, 900)
