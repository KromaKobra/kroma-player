"""The listener's choices live in the GUI's ``App`` module, under the keys they always had.

Phase 2 of docs/quilt/theme-migration.md moved them out of Nocturne's
``Theme.prefs`` into three singletons: ``Appearance``, ``ViewPrefs`` and
``Session``. Nothing about storage was meant to change, so these tests hold the
contract the move had to keep: every key and default as before, durable choices
in settings.json and session state in session.json, and nothing written just
because the singletons were created.
"""

import copy
import re
from pathlib import Path

import pytest
from PySide6.QtCore import Q_ARG, QMetaObject, QUrl
from PySide6.QtGui import QColor
from PySide6.QtQml import QQmlComponent

from app.artwork.palette import accent_palette
from conftest import GUI, REPO_ROOT, gui_engine
from nocturne_shell import wait
from test_artwork_palette import assert_reads_on_light, assert_suits_light_mode

PACKAGE = "nocturne"

# Every key, its default, and the file it is kept in.
APPEARANCE = {"accent": "aurora", "customAccent": "", "followArtwork": True, "themeMode": "system",
              "ambient": True, "reducedMotion": False, "playerLayout": "deck",
              "playerArc": True, "playerArcAmount": 60, "playerCompact": False,
              "playerSeekBar": "straight", "playerCoverColours": False}
VIEW_PREFS = {"librarySort": "", "librarySortAsc": False,
              "artistSort": "trackCount", "artistSortAsc": False,
              "albumSort": "trackCount", "albumSortAsc": False,
              "playlistSort": "recentlyModified", "playlistSortAsc": False,
              "artistTileSize": 170, "albumTileSize": 200, "songTileSize": 200, "playlistTileSize": 200,
              "songGrid": False, "artistGrid": True, "albumGrid": True, "playlistGrid": True,
              "songCompact": False, "artistCompact": False, "albumCompact": False, "playlistCompact": False,
              "albumArtwork": False}
SESSION = {"navIndex": 0, "settingsTab": 0, "libraryMode": 0}

# Something other than the default for each, as a file written by an earlier run would hold.
STORED = {
    "accent": "ember", "customAccent": "#f97316", "followArtwork": False, "themeMode": "light", "ambient": False, "reducedMotion": True,
    "playerLayout": "edge", "playerArc": False, "playerArcAmount": 37.5, "playerCompact": True, "playerSeekBar": "bars", "playerCoverColours": True,
    "librarySort": "title", "librarySortAsc": True, "artistSort": "name", "artistSortAsc": True,
    "albumSort": "dateAdded", "albumSortAsc": True, "playlistSort": "name", "playlistSortAsc": True,
    "artistTileSize": 150, "albumTileSize": 240, "songTileSize": 180, "playlistTileSize": 260,
    "songGrid": True, "artistGrid": False, "albumGrid": False, "playlistGrid": False,
    "songCompact": True, "artistCompact": True, "albumCompact": True, "playlistCompact": True,
    "albumArtwork": True,
}
STORED_SESSION = {"navIndex": 4, "settingsTab": 2, "libraryMode": 1}

HOLDER = b"""import QtQuick
import App
import Quilt.Style as S
QtObject {
    property QtObject appearance: Appearance
    property QtObject viewPrefs: ViewPrefs
    property QtObject session: Session
    property color bg: S.Theme.palette.canvas
    property color accent: S.Theme.palette.accent
    property color accent2: S.Theme.palette.accent2
    property color accentInk: S.Theme.palette.accentInk
    property color words: Ink.accent(S.Theme.instance)
    property color words2: Ink.accent2(S.Theme.instance)
    property color panelLine: S.Theme.instance.look.panelDivider.rest.fill
}
"""


@pytest.fixture
def store(qml_settings):
    """The store behind ``Kroma.Settings``, put back as it was afterwards.

    Every QML test in the process shares it, so this one starts each test from
    documents of its own and leaves the others' alone.
    """
    store = qml_settings.store
    saved = copy.deepcopy(store._settings), copy.deepcopy(store._session)
    store._settings, store._session = {}, {}
    yield store
    store._settings, store._session = saved


@pytest.fixture
def load(qml_settings):
    """Build a fresh engine, and with it fresh singletons that read the store anew."""
    held = []
    writes = []
    qml_settings.valueChanged.connect(writes.append)

    def load():
        engine = gui_engine()
        component = QQmlComponent(engine)
        component.setData(HOLDER, QUrl.fromLocalFile(str(GUI / "__app_module.qml")))
        holder = component.create()
        assert holder is not None, component.errorString()
        held.append((engine, component, holder))
        return holder

    yield load, writes
    qml_settings.valueChanged.disconnect(writes.append)
    for engine, component, holder in reversed(held):
        del holder, component
        engine.deleteLater()


def values(obj, keys):
    return {key: obj.property(key) for key in keys}


def test_a_first_launch_reads_the_defaults_and_writes_nothing(store, load):
    load, writes = load
    holder = load()

    assert values(holder.property("appearance"), APPEARANCE) == APPEARANCE
    assert values(holder.property("viewPrefs"), VIEW_PREFS) == VIEW_PREFS
    assert values(holder.property("session"), SESSION) == SESSION
    assert writes == []
    assert (store._settings, store._session) == ({}, {})


def test_a_launch_over_existing_files_reads_them_and_leaves_them_unchanged(store, load):
    load, writes = load
    for key, value in STORED.items():
        store.gui_set(key, value)
    for key, value in STORED_SESSION.items():
        store.session_gui_set(key, value)
    before = copy.deepcopy(store._settings), copy.deepcopy(store._session)

    holder = load()

    assert values(holder.property("appearance"), APPEARANCE) == {k: STORED[k] for k in APPEARANCE}
    assert values(holder.property("viewPrefs"), VIEW_PREFS) == {k: STORED[k] for k in VIEW_PREFS}
    assert values(holder.property("session"), SESSION) == STORED_SESSION
    assert writes == []
    assert (store._settings, store._session) == before


@pytest.mark.parametrize("key, start", [("playerLayout", "deck"), ("playerSeekBar", "straight"),
                                        ("playerArcAmount", 60)])
@pytest.mark.parametrize("stored", ["spiral", "", 3, None, 101])
def test_a_player_choice_nobody_knows_is_the_starting_one_and_is_left_alone(store, load, key, start, stored):
    """Written by a newer version, or by hand. It may mean something again later."""
    load, writes = load
    store.gui_set(key, stored)

    assert load().property("appearance").property(key) == start
    assert writes == [] and store.gui_get(key) == stored


@pytest.mark.parametrize("singleton, key, value, session", [
    ("appearance", "accent", "bloom", False),
    ("appearance", "customAccent", "#f97316", False),
    ("appearance", "reducedMotion", True, False),
    ("appearance", "playerLayout", "inline", False),
    ("appearance", "playerArc", False, False),
    ("appearance", "playerArcAmount", 42.5, False),
    ("appearance", "playerCompact", True, False),
    ("appearance", "playerSeekBar", "wave", False),
    ("appearance", "playerCoverColours", True, False),
    ("viewPrefs", "albumTileSize", 260, False),
    ("viewPrefs", "artistSortAsc", True, False),
    ("session", "navIndex", 5, True),
    ("session", "libraryMode", 2, True),
])
def test_a_change_is_kept_under_its_key_in_its_file(store, load, singleton, key, value, session):
    load, _ = load
    holder = load()

    holder.property(singleton).setProperty(key, value)

    kept, other = (store.session_gui_get, store.gui_get) if session else (store.gui_get, store.session_gui_get)
    assert kept(key) == value
    assert other(key) is None


def test_theme_draws_with_the_listeners_choices(store, load):
    """The theme holds looks only, and picks its tones from Appearance."""
    load, _ = load
    holder = load()
    appearance = holder.property("appearance")
    appearance.setProperty("reducedMotion", True)       # no fade: the colours are there at once
    appearance.setProperty("followArtwork", False)

    appearance.setProperty("themeMode", "dark")
    assert holder.property("bg") == QColor("#08090D")
    appearance.setProperty("themeMode", "light")
    assert appearance.property("isLight")
    assert holder.property("bg") == QColor("#F1F2F7")

    appearance.setProperty("accent", "ember")
    assert holder.property("accent") == QColor("#FF7B47")
    appearance.setProperty("artworkPalette", {"a": "#112233", "b": "#223344", "la": "#334455", "lb": "#445566"})
    assert holder.property("accent") == QColor("#FF7B47"), "not following the artwork"
    appearance.setProperty("followArtwork", True)
    assert holder.property("accent") == QColor("#334455")

    appearance.setProperty("ambient", True)
    over_artwork = holder.property("panelLine")
    appearance.setProperty("ambient", False)
    assert holder.property("panelLine").alphaF() < over_artwork.alphaF(), "softer over solid panels"


@pytest.mark.parametrize("key", ["aurora", "ember", "bloom", "verdant", "ice", "gold"])
def test_presets_are_bright_in_light_mode(store, load, key):
    """They were the dark mode's colours taken deeper, which looked almost black."""
    holder = load[0]()
    appearance = holder.property("appearance")
    appearance.setProperty("reducedMotion", True)
    appearance.setProperty("followArtwork", False)
    appearance.setProperty("accent", key)
    appearance.setProperty("themeMode", "light")
    for role in ("accent", "accent2"):
        assert_suits_light_mode(holder.property(role))
    assert holder.property("accentInk") == QColor("#111318")
    for role in ("words", "words2"):
        assert_reads_on_light(holder.property(role))

    appearance.setProperty("themeMode", "dark")
    assert holder.property("words") == holder.property("accent"), "one colour for both in dark mode"
    assert holder.property("words2") == holder.property("accent2")


def choose(appearance, key):
    QMetaObject.invokeMethod(appearance, "setAccent", Q_ARG("QVariant", key))


def test_a_custom_accent_draws_like_a_preset(store, load):
    holder = load[0]()
    appearance = holder.property("appearance")
    appearance.setProperty("reducedMotion", True)
    appearance.setProperty("followArtwork", False)
    appearance.setProperty("customAccent", "#FFE600")
    appearance.setProperty("customPalette", accent_palette("#FFE600"))
    choose(appearance, "custom")

    appearance.setProperty("themeMode", "dark")
    assert holder.property("accent") == QColor("#FFE600") == holder.property("words")
    appearance.setProperty("themeMode", "light")
    assert_suits_light_mode(holder.property("accent"))
    assert_reads_on_light(holder.property("words"))

    appearance.setProperty("artworkPalette", {"a": "#112233", "b": "#223344", "la": "#334455", "lb": "#445566"})
    appearance.setProperty("followArtwork", True)
    assert holder.property("accent") == QColor("#334455"), "a cover still comes first"


def test_a_new_accent_is_faded_to_and_not_worked_out_for_every_step(store, load, qt_app):
    """A colour being dragged changes more often than there are frames, and each new
    accent goes through the whole window."""
    holder = load[0]()
    appearance = holder.property("appearance")
    appearance.setProperty("themeMode", "dark")
    appearance.setProperty("followArtwork", False)
    appearance.setProperty("customPalette", accent_palette("#7C6CFF"))
    wait(700)
    seen = []
    holder.accentChanged.connect(lambda: seen.append(QColor(holder.property("accent"))))
    start = QColor(holder.property("accent"))

    choose(appearance, "custom")
    for step in range(100):
        appearance.setProperty("customPalette", accent_palette(f"#ff{step:02x}00"))
    assert seen == [] and holder.property("accent") == start, "nothing between two frames"
    for _ in range(100):
        wait(50)
        if not appearance.property("fading"):
            break
    assert holder.property("accent") == QColor("#ff6300"), "it gets all the way there"
    assert len(seen) > 3
    reds = [colour.red() for colour in seen]
    assert reds == sorted(reds) and start.red() < reds[0] < 255, "in small steps"


def test_an_accent_changes_at_once_with_reduced_motion(store, load):
    holder = load[0]()
    appearance = holder.property("appearance")
    appearance.setProperty("themeMode", "dark")
    appearance.setProperty("followArtwork", False)
    appearance.setProperty("reducedMotion", True)
    choose(appearance, "ember")
    assert holder.property("accent") == QColor("#FF7A45")


def test_a_launch_does_not_fade_in_from_the_stand_in(store, load):
    """The window brings the colours of a custom accent a moment after the start."""
    for key, value in {"accent": "custom", "customAccent": "#f97316", "followArtwork": False, "themeMode": "dark"}.items():
        store.gui_set(key, value)
    holder = load[0]()
    holder.property("appearance").setProperty("customPalette", accent_palette("#f97316"))
    assert holder.property("accent") == QColor("#F97316")


def test_the_first_custom_accent_is_the_preset_it_replaces(store, load):
    appearance = load[0]().property("appearance")
    appearance.setProperty("themeMode", "dark")
    choose(appearance, "ember")
    choose(appearance, "custom")
    assert appearance.property("accent") == "custom"
    assert QColor(appearance.property("customAccent")) == QColor("#FF7A45")

    appearance.setProperty("customAccent", "#123456")
    choose(appearance, "gold")
    choose(appearance, "custom")
    assert appearance.property("customAccent") == "#123456", "the listener's own is kept"


@pytest.mark.parametrize("stored", ["", "blurple", 3, None, ["#fff"]])
def test_a_custom_accent_that_is_no_colour_is_aurora_and_is_left_alone(store, load, stored):
    load, writes = load
    store.gui_set("accent", "custom")
    store.gui_set("customAccent", stored)
    store.gui_set("followArtwork", False)
    store.gui_set("themeMode", "dark")
    holder = load()
    assert holder.property("appearance").property("customAccent") == ""
    assert holder.property("accent") == QColor("#7C6CFF")
    assert writes == [] and store.gui_get("customAccent") == stored


def test_theme_prefs_appears_nowhere():
    """A guard from the migration plan: the choices left Theme for good.

    It covers gui/, the tests and the scripts. The design notes
    under docs/ describe earlier code and may still quote it.
    """
    roots = [GUI, REPO_ROOT / "tests", REPO_ROOT / "scripts"]
    found = [str(path.relative_to(REPO_ROOT))
             for root in roots for path in root.rglob("*")
             if path.is_file() and path.suffix in {".qml", ".js", ".py", ".md", ""}
             and path != Path(__file__) and "__pycache__" not in path.parts
             and "Theme.prefs" in path.read_text(encoding="utf-8", errors="ignore")]
    assert found == []


def test_the_theme_module_keeps_no_settings():
    """Nocturne holds looks. Storing a choice is App's job."""
    found = [path.name for path in (GUI / "Nocturne").glob("*.qml")
             if re.search(r"^import Kroma\.Settings", path.read_text(encoding="utf-8"), re.M)]
    assert found == []
