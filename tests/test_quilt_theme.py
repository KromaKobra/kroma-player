"""Nocturne's Quilt theme: drawn right from the first frame, and followed live.

Runs the compiled preview, which puts each Quilt control beside the Nocturne
control it is themed after. Needs the native modules from scripts/fetch-quilt.
"""
import importlib.machinery
import importlib.util
import os
from pathlib import Path
import re
import subprocess
import sys

from PySide6.QtCore import QPointF, Qt, qInstallMessageHandler
from PySide6.QtGui import QColor, QImage
from PySide6.QtQuick import QQuickItem
from PySide6.QtTest import QTest
import pytest
import shiboken6

from app.gui.quilt import runtime_root
from test_gui_bundle import rcc  # noqa: F401

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "preview-quilt"
DEFAULTS = {"themeMode": "dark", "accent": "aurora", "followArtwork": True, "ambient": True, "reducedMotion": False}

needs_quilt = pytest.mark.skipif(not (runtime_root() / "Quilt").exists(), reason="run scripts/fetch-quilt")


def load_script():
    loader = importlib.machinery.SourceFileLoader("preview_quilt", str(SCRIPT))
    module = importlib.util.module_from_spec(importlib.util.spec_from_loader("preview_quilt", loader))
    loader.exec_module(module)
    return module


class Preview:
    def __init__(self, script, engine, window, messages):
        self.script, self.engine, self.window, self.messages = script, engine, window, messages
        self.prefs = script.appearance(engine)

    def set(self, cover=-1, **prefs):
        self.window.setProperty("cover", cover)
        for key, value in {**DEFAULTS, **prefs}.items():
            self.prefs.setProperty(key, value)
        QTest.qWait(260)        # past Theme.normal, the longest control animation

    def control(self, name, kit):
        return self.window.findChild(QQuickItem, name).property(kit)

    def pixel(self, shot, item, x, y):
        point = item.mapToScene(QPointF(x, y))
        return shot.pixelColor(point.toPoint() * self.window.effectiveDevicePixelRatio())

    def crop(self, name, kit="quilt"):
        rect = self.script.scene_rect(self.control(name, kit)).toAlignedRect()
        return self.window.grabWindow().copy(rect)


@pytest.fixture(scope="module")
def preview(qt_app, rcc, tmp_path_factory):  # noqa: F811
    script = load_script()
    messages = []
    previous = qInstallMessageHandler(lambda kind, context, text: messages.append(text))
    engine, window = script.build_engine(tmp_path_factory.mktemp("preview"))
    shown = Preview(script, engine, window, messages)
    shown.first = window.property("themed")     # before any event is processed, so before any frame
    assert QTest.qWaitForWindowExposed(window)
    yield shown
    # The per-test vault has already been restored at module teardown.
    # Keep the delayed settings flush in a disposable directory too.
    from app.utils import library_paths
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(library_paths, "_library_root", tmp_path_factory.mktemp("theme-reset"))
        shown.set()
    shown.window = shown.engine = shown.prefs = None
    window.close()
    del window
    shiboken6.delete(engine)
    qInstallMessageHandler(previous)
    assert problems(messages) == []


def problems(messages):
    # What the offscreen platform says about itself: it has no size hints, and on
    # Windows no font folder (QT_QPA_FONTDIR). Nor is an optional library Qt
    # Multimedia looks for and does without, such as PipeWire on a CI runner.
    ignored = ("propagateSizeHints", "QFontDatabase: Cannot find font directory",
               "qt.multimedia.symbolsresolver:")
    return [text for text in messages if not any(one in text for one in ignored)]


def close_to(a, b, tolerance=6):
    return all(abs(x - y) <= tolerance for x, y in zip(a.getRgb()[:3], b.getRgb()[:3]))


# A point inside each control's fill, clear of its text.
SAMPLES = {"button": (6, 6), "primary": (8, 18), "field": (8, 6), "choice": (8, 6)}


@needs_quilt
def test_theme_is_set_before_the_first_frame(preview):
    assert preview.first is True
    assert problems(preview.messages) == []


@needs_quilt
@pytest.mark.parametrize("look", [
    {}, {"themeMode": "light"}, {"accent": "ember"}, {"cover": 1}, {"cover": 1, "themeMode": "light"},
    {"ambient": False}, {"ambient": False, "themeMode": "light"},
], ids=str)
def test_quilt_controls_match_nocturnes(preview, look):
    preview.set(**look)
    assert preview.window.property("themed") is True
    shot = preview.window.grabWindow()
    for name, (x, y) in SAMPLES.items():
        theirs, ours = (preview.pixel(shot, preview.control(name, kit), x, y) for kit in ("nocturne", "quilt"))
        assert close_to(theirs, ours), f"{name}: {theirs.name()} and {ours.name()}"
    assert problems(preview.messages) == []


@needs_quilt
def test_changes_keep_the_panels_and_controls(preview):
    preview.set()
    seek = preview.window.findChild(QQuickItem, "seekBar")
    volume = preview.window.findChild(QQuickItem, "volume")
    field = preview.control("field", "quilt")
    field.setProperty("text", "kept")
    seek.parentItem().setProperty("position", 120.0)
    before = {shiboken6.getCppPointer(item)[0] for item in preview.window.findChildren(QQuickItem)}
    accents = set()
    for look in ({"themeMode": "light"}, {"accent": "gold"}, {"cover": 0}, {"cover": 2}, {"ambient": False},
                 {"reducedMotion": True}, {}):
        preview.set(**look)
        shot = preview.window.grabWindow()
        accents.add(preview.pixel(shot, preview.control("primary", "quilt"), 8, 18).name())
    assert len(accents) == 5        # light, gold, two covers and the default
    after = {shiboken6.getCppPointer(item)[0] for item in preview.window.findChildren(QQuickItem)}
    assert before <= after
    assert field.property("text") == "kept"
    assert seek.property("position") == 120.0 and volume.property("volume") == pytest.approx(0.6)
    field.setProperty("text", "")


@needs_quilt
def test_panels_let_the_backdrop_through(preview):
    """The page shows what is behind it untouched; a sidebar tints it, until Ambient is off."""
    dock = preview.window.findChild(QQuickItem, "dock")

    def behind(color):
        preview.window.setProperty("color", QColor(color))
        shot = preview.window.grabWindow()
        return shot.pixelColor(130, 42), shot.pixelColor(560, 42)     # Appearance, Controls

    preview.set()
    side_red, page_red = behind("red")
    side_blue, page_blue = behind("blue")
    dock.setVisible(False)
    _, bare_blue = behind("blue")
    dock.setVisible(True)
    assert page_blue == bare_blue and page_red != page_blue
    assert side_blue != page_blue and not close_to(side_red, side_blue, 20)
    preview.set(ambient=False)
    assert behind("red")[0] == behind("blue")[0]


@needs_quilt
@pytest.mark.parametrize("mode", ["dark", "light"])
def test_every_quilt_control_shows_its_states(preview, mode):
    preview.set(themeMode=mode)
    for state, names in (("focus", preview.script.COMPARED),
                         ("hover", ("button", "primary", "icon")),
                         ("pressed", ("button", "primary", "icon", "switch", "slider"))):
        for name in names:
            if name == "switch":    # on, it is the accent whether pressed or not
                preview.control(name, "quilt").setProperty("checked", False)
                QTest.qWait(150)
            rest = preview.crop(name)
            undo = preview.script.enter_state(preview.window, preview.control(name, "quilt"), state)
            QTest.qWait(150)
            changed = preview.crop(name)
            undo()
            QTest.qWait(150)
            assert changed != rest, f"{name} looks the same at rest and in {state}"
    assert preview.crop("disabled") != preview.crop("primary")


@needs_quilt
def test_reduced_motion_reaches_quilt(preview):
    def jumps():
        """Whether a press is drawn finished on its first frame."""
        undo = preview.script.enter_state(preview.window, preview.control("primary", "quilt"), "pressed")
        first = preview.crop("primary")
        QTest.qWait(400)
        settled = preview.crop("primary")
        undo()
        QTest.qWait(300)
        return first == settled

    preview.set()
    assert not jumps()
    preview.set(reducedMotion=True)
    assert jumps()


@needs_quilt
def test_seek_and_volume_still_work_in_a_dock_panel(preview):
    preview.set()
    seek = preview.window.findChild(QQuickItem, "seekBar")
    volume = preview.window.findChild(QQuickItem, "volume")
    preview.script.enter_state(preview.window, seek, "pressed")()
    assert seek.property("position") == pytest.approx(214 * 0.2, abs=3)
    middle = volume.mapToScene(QPointF(volume.width() - 60, volume.height() / 2)).toPoint()
    QTest.mouseClick(preview.window, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, middle)
    assert volume.property("volume") == pytest.approx(0.5, abs=0.05)


@needs_quilt
@pytest.mark.parametrize("scale", [1, 1.5, 2])
def test_preview_scales_and_closes_cleanly(tmp_path, scale):
    """In its own process, where closing the window with controls in it can be seen to crash."""
    env = dict(os.environ, QT_SCALE_FACTOR=str(scale))
    ran = subprocess.run([sys.executable, SCRIPT, "--capture", tmp_path, "--only", "artwork-dark"],
                         env=env, capture_output=True, text=True, timeout=60)
    assert ran.returncode == 0, ran.stderr
    assert problems(ran.stderr.splitlines()) == []
    image = QImage(str(tmp_path / "artwork-dark.png"))
    assert (image.width(), image.height()) == (1180 * scale, 760 * scale)


def test_the_theme_holds_no_colours_of_its_own():
    """Keep colour definitions in the palettes and presets during migration."""
    gui = ROOT / "gui/nocturne"
    allowed = {gui / "Nocturne" / name for name in (
        "NocturneDark.qml", "NocturneLight.qml", "NocturneColors.qml", "Accents.qml"
    )}
    assert all(path.is_file() for path in allowed)
    for path in gui.rglob("*"):
        if path.suffix not in {".qml", ".js", ".mjs"}:
            continue
        source = re.sub(r"//.*", "", path.read_text(encoding="utf-8"))
        if path not in allowed:
            assert not re.search(r"""["']#[0-9a-fA-F]{3,8}["']|Qt\.rgba\s*\(""", source), path
        assert "autoSaveKey" not in source, path


def test_no_legacy_theme_readers():
    """Phase 6's allowlist is empty. S.Theme is Quilt's own singleton."""
    gui = ROOT / "gui/nocturne"
    readers = []
    for path in gui.rglob("*"):
        if path.suffix not in {".qml", ".js", ".mjs"}:
            continue
        source = re.sub(r"//.*", "", path.read_text(encoding="utf-8"))
        if re.search(r"(?<!\.)\bTheme\s*\.", source):
            readers.append(path.relative_to(gui))
    assert not readers
