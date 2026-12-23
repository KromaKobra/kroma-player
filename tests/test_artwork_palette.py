"""Cover selection, readable accents, and asynchronous track changes."""
import colorsys
import io
import time

import pytest
from PIL import Image, ImageDraw
from PySide6.QtCore import QThreadPool, QUrl
from PySide6.QtGui import QColor
from PySide6.QtQml import QQmlComponent, QQmlEngine

from app.artwork import THUMB_SIZE
from app.artwork.cover_store import CoverStore
from app.artwork.palette import accent_palette, extract_palette, extract_panel, luminance
from app.viewmodels.artwork_palette_view_model import ArtworkPaletteViewModel
from conftest import gui_engine


def image_bytes(color):
    image = Image.new("RGBA", (64, 64), color)
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def rgb(color):
    value = QColor(color)
    return value.redF(), value.greenF(), value.blueF()


def assert_suits_light_mode(color):
    """A fill: bright, and readable under the dark ink, but not lost on white."""
    light = luminance(rgb(color))
    assert light >= .34, f"{color} is too dark for light mode"
    assert 1.05 / (light + .05) >= 2, f"{color} is lost on white"
    assert (light + .05) / (luminance(rgb("#111318")) + .05) >= 4.5, color


def assert_reads_on_light(color):
    """Words and icons: dark enough for the page and for a field."""
    for page in ("#F1F2F7", "#E7E9F0"):
        assert contrast(rgb(color), rgb(page)) >= 4.5, f"{color} is too light for words on {page}"


@pytest.mark.parametrize("color", ["red", "blue", "yellow", "black", "white", "gray"])
def test_palette_has_readable_text_and_fill_contrast(color):
    palette = extract_palette(image_bytes(color))
    for key in ("a", "b"):
        light = luminance(rgb(palette[key]))
        assert (light + .05) / (luminance(rgb("#0A0B10")) + .05) >= 4.5
        assert (light + .05) / (luminance(rgb("#1E2331")) + .05) >= 4.5
    for key in ("la", "lb"):
        assert_suits_light_mode(palette[key])
    for key in ("ia", "ib"):
        assert_reads_on_light(palette[key])
    assert luminance(rgb(palette["la"])) > luminance(rgb(palette["a"])), "lighter in light mode"


def test_colour_region_wins_over_white_border():
    image = Image.new("RGB", (64, 64), "white")
    image.paste("red", (16, 16, 48, 48))
    output = io.BytesIO()
    image.save(output, format="PNG")
    r, g, b = rgb(extract_palette(output.getvalue())["a"])
    assert r > g and r > b


@pytest.mark.parametrize("data", [b"broken", image_bytes((255, 0, 0, 0))])
def test_unusable_art_has_no_palette(data):
    assert extract_palette(data) == {}


# ------------------------------------------------------ the player's colours


def picture(background, *patches):
    """A cover with squares or discs on it: (shape, colour, box)."""
    image = Image.new("RGB", (300, 300), background)
    draw = ImageDraw.Draw(image)
    for shape, color, box in patches:
        getattr(draw, shape)(box, fill=color)
    output = io.BytesIO()
    image.save(output, format="PNG")
    return output.getvalue()


def contrast(one, other):
    one, other = sorted((luminance(one), luminance(other)))
    return (other + .05) / (one + .05)


COVERS = {name: image_bytes(name) for name in ("red", "blue", "yellow", "black", "white", "gray")} | {
    "two colours": picture("#1d3a8a", ("rectangle", "#f59e0b", (0, 150, 300, 300))),
    "red disc on cream": picture("#f3ead2", ("ellipse", "#c81e1e", (60, 60, 240, 240))),
    "almost grey": picture("#767878", ("rectangle", "#8a8686", (0, 0, 150, 300))),
}


ACCENTS = {
    "red": "#ff4545", "blue": "#7c7cff", "yellow": "#909000", "black": "#8b8b8b", "white": "#8b8b8b",
    "gray": "#8b8b8b", "two colours": "#c27d08", "red disc on cream": "#a9872d", "almost grey":
    "#8e8b8b",
}


@pytest.mark.parametrize("name", COVERS)
def test_panel_colours_are_readable(name):
    """White text goes anywhere on the background, and the play icon on the light colour."""
    panel = extract_panel(COVERS[name])
    assert set(panel) == {"deep", "mid", "hot", "warm", "light"}
    steps = [rgb(panel[key]) for key in ("deep", "mid", "hot")]
    for one, other in zip(steps, steps[1:]):
        for part in range(11):
            mixed = tuple(a + (b - a) * part / 10 for a, b in zip(one, other))
            assert contrast((1, 1, 1), mixed) >= 4.5
    assert contrast(rgb(panel["warm"]), rgb(panel["deep"])) >= 7
    # What is lit has to show on the lightest part of the panel too.
    assert contrast(rgb(panel["warm"]), rgb(panel["hot"])) >= 3


@pytest.mark.parametrize("name", COVERS)
def test_panel_colours_are_light_in_light_mode(name):
    """The same with black text, on a panel that is as light as the window around it."""
    panel = extract_panel(COVERS[name])["light"]
    assert set(panel) == {"deep", "mid", "hot", "warm", "ink"}
    ink = rgb("#111318")
    steps = [rgb(panel[key]) for key in ("deep", "mid", "hot")]
    for one, other in zip(steps, steps[1:]):
        for part in range(11):
            mixed = tuple(a + (b - a) * part / 10 for a, b in zip(one, other))
            assert luminance(mixed) >= .5 and contrast(ink, mixed) >= 7
            assert contrast(rgb(panel["ink"]), mixed) >= 4.5
    assert contrast(ink, rgb(panel["warm"])) >= 4.5


def test_the_main_colour_wins():
    panel = extract_panel(COVERS["red disc on cream"])
    r, g, b = rgb(panel["mid"])
    assert r > 3 * g and r > 3 * b, panel
    r, g, b = rgb(panel["warm"])
    assert r > b and min(r, g, b) > .6 * r, panel


@pytest.mark.parametrize("name", ["black", "white", "gray", "almost grey"])
def test_a_grey_cover_gives_a_grey_panel(name):
    panel = extract_panel(COVERS[name])
    for color in (*panel.pop("light").values(), *panel.values()):
        assert max(rgb(color)) - min(rgb(color)) < .01


@pytest.mark.parametrize("data", [b"broken", b"", image_bytes((255, 0, 0, 0))])
def test_unusable_art_has_no_panel_colours(data):
    assert extract_panel(data) == {}


def test_the_accent_is_unchanged():
    """What each cover gave before the player had colours of its own."""
    assert {name: extract_palette(data)["a"] for name, data in COVERS.items()} == ACCENTS


def test_the_panel_keeps_its_colours_until_the_next_are_ready(qt_app, tmp_path, monkeypatch):
    """Without this the player would blink to its plain look between two songs."""
    jobs = []

    class Pool:
        def start(self, job):
            jobs.append(job)

    monkeypatch.setattr(QThreadPool, "globalInstance", lambda: Pool())
    store = CoverStore(tmp_path / "covers.db")
    vm = ArtworkPaletteViewModel(store)
    for name in ("red", "blue"):
        store.put(name, THUMB_SIZE, COVERS[name])
    vm.coverHash = "red"
    jobs.pop().run()
    red = vm.panel
    assert red == extract_panel(COVERS["red"]) and vm.palette == extract_palette(COVERS["red"])

    vm.coverHash = "blue"
    assert vm.panel == red
    late = jobs.pop()
    vm.coverHash = "missing"
    late.run()
    assert vm.panel == red, "a late result is not the current cover's"
    jobs.pop().run()
    assert vm.panel == {}, "a cover that cannot be read has none"
    vm.coverHash = "blue"
    assert vm.panel == extract_panel(COVERS["blue"]), "kept from its late result"
    vm.coverHash = ""
    assert vm.panel == {}
    store.close()


def test_late_results_do_not_replace_current_cover(qt_app, tmp_path, monkeypatch):
    jobs = []

    class Pool:
        def start(self, job):
            jobs.append(job)

    monkeypatch.setattr(QThreadPool, "globalInstance", lambda: Pool())
    store = CoverStore(tmp_path / "covers.db")
    store.put("red", THUMB_SIZE, image_bytes("red"))
    store.put("blue", THUMB_SIZE, image_bytes("blue"))
    vm = ArtworkPaletteViewModel(store)
    vm.coverHash = "red"
    vm.coverHash = "blue"
    jobs[1].run()
    blue = vm.palette
    jobs[0].run()
    assert vm.palette == blue
    vm.coverHash = ""
    assert vm.palette == {}
    vm.coverHash = "red"
    assert vm.palette == extract_palette(image_bytes("red"))
    assert len(jobs) == 2  # Cached when revisiting the album.


def test_worker_delivers_palette_and_theme_toggle_restores_preset(qt_app, tmp_path):
    store = CoverStore(tmp_path / "covers.db")
    store.put("red", THUMB_SIZE, image_bytes("red"))
    vm = ArtworkPaletteViewModel(store)
    engine = gui_engine(QQmlEngine())
    engine.rootContext().setContextProperty("artworkPaletteVM", vm)
    component = QQmlComponent(engine)
    component.setData(b'''
        import QtQuick
        import App
        import Quilt.Style as S
        QtObject {
            property color accent: S.Theme.palette.accent
            property var prefs: Appearance
            property Binding bridge: Binding {
                target: Appearance
                property: "artworkPalette"
                value: artworkPaletteVM.palette
            }
        }
    ''', QUrl())
    obj = component.create()
    assert obj is not None, component.errors()
    prefs = obj.property("prefs")
    old_mode, old_follow = prefs.property("themeMode"), prefs.property("followArtwork")
    old_motion = prefs.property("reducedMotion")
    try:
        prefs.setProperty("reducedMotion", True)        # no fade: the colours are there at once
        prefs.setProperty("themeMode", "dark")
        prefs.setProperty("followArtwork", False)
        preset = obj.property("accent")
        prefs.setProperty("followArtwork", True)
        vm.coverHash = "red"
        deadline = time.monotonic() + 5
        while not vm.palette and time.monotonic() < deadline:
            qt_app.processEvents()
            time.sleep(.01)
        assert vm.palette
        assert obj.property("accent") == QColor(vm.palette["a"])
        prefs.setProperty("themeMode", "light")
        assert obj.property("accent") == QColor(vm.palette["la"])
        prefs.setProperty("themeMode", "dark")
        prefs.setProperty("followArtwork", False)
        assert obj.property("accent") == preset
        prefs.setProperty("followArtwork", True)
        vm.coverHash = ""
        assert obj.property("accent") == preset
    finally:
        QThreadPool.globalInstance().waitForDone()
        prefs.setProperty("themeMode", old_mode)
        prefs.setProperty("followArtwork", old_follow)
        prefs.setProperty("reducedMotion", old_motion)


# The listener's own accent: as picked, unless it could not be read.

def chroma(color):
    return max(rgb(color)) - min(rgb(color))


def test_a_picked_accent_is_exact_where_it_can_be_read():
    assert accent_palette("#F97316")["a"] == accent_palette("#F97316")["la"] == "#f97316"
    assert accent_palette("#FFE600")["a"] == "#ffe600", "bright is fine in dark mode"
    assert accent_palette("#1B2A6B")["ia"] == "#1b2a6b", "and dark is, for words on a light page"


@pytest.mark.parametrize("value", [0, .1, .4, .7, 1])
@pytest.mark.parametrize("saturation", [0, .3, 1])
def test_every_picked_accent_can_be_read(saturation, value):
    for step in range(24):
        r, g, b = (round(c * 255) for c in colorsys.hsv_to_rgb(step / 24, saturation, value))
        picked = f"#{r:02x}{g:02x}{b:02x}"
        palette = accent_palette(picked)
        for key in ("a", "b"):
            assert contrast(rgb(palette[key]), rgb("#0A0B10")) >= 4.5, (picked, key)
        for key in ("la", "lb"):
            assert contrast(rgb(palette[key]), rgb("#111318")) >= 4.5, (picked, key)
            assert contrast(rgb(palette[key]), (1, 1, 1)) >= 2, (picked, key)
        for key in ("ia", "ib"):
            assert_reads_on_light(palette[key])


def test_an_accent_that_has_to_move_keeps_its_hue():
    hue = QColor("#1B2A6B").hslHue()
    lighter = accent_palette("#1B2A6B")["a"]
    assert luminance(rgb(lighter)) > luminance(rgb("#1B2A6B")) and abs(QColor(lighter).hslHue() - hue) <= 2
    darker = accent_palette("#FFE600")["ia"]
    assert abs(QColor(darker).hslHue() - QColor("#FFE600").hslHue()) <= 2


@pytest.mark.parametrize("picked", ["#000000", "#010000", "#000102", "#FFFFFF", "#FFFEFE", "#FDFEFF"])
def test_almost_black_and_almost_white_become_greys(picked):
    """Their saturation is 100% on paper, and moved as it is it would be a vivid red."""
    assert all(chroma(color) < .1 for color in accent_palette(picked).values())


def test_the_second_accent_is_lighter_and_stops_before_white():
    orange = accent_palette("#F97316")
    assert luminance(rgb(orange["b"])) > luminance(rgb(orange["a"]))
    yellow = accent_palette("#FFE600")
    assert luminance(rgb(yellow["b"])) <= .81 and chroma(yellow["b"]) > .5


@pytest.mark.parametrize("text", ["", "red", "#12", "#GGGGGG", "F97316", "#F9731680", None, 3])
def test_what_is_not_a_colour_gives_no_accent(text):
    assert accent_palette(text) == {}


def test_the_view_model_offers_it_to_the_interface(qt_app, tmp_path):
    vm = ArtworkPaletteViewModel(CoverStore(tmp_path / "covers.db"))
    assert vm.accentPalette("#F97316") == accent_palette("#F97316")
    assert vm.accentPalette("") == {}
